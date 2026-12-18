"""Strict, fully consumed single-record lookup grammar and paper-local alias resolution.

No benchmark IDs, answers, gold or model calls. Unknown words/conditions fail closed.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text


class UnsupportedTemplateQuery(ValueError):
    """A fallback cannot represent the request without broadening its meaning."""


NUM = r'[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?'
KEYS = ('c_rate', 'current_density_mA_g', 'voltage_low_V', 'voltage_high_V',
        'cycle_number', 'temperature_C')
PROPERTIES = {
    'specific capacity': ('specific_capacity', 'mAh/g'),
    'capacity': ('specific_capacity', 'mAh/g'),
    'capacity retention': ('capacity_retention', '%'),
    'initial coulombic efficiency': ('initial_coulombic_efficiency', '%'),
    'average discharge voltage': ('average_voltage', 'V'),
    'average voltage': ('average_voltage', 'V'),
    'energy density': ('energy_density', 'Wh/kg'),
    'diffusion coefficient': ('diffusion_coefficient', 'cm2/s'),
}
PROPERTY = '|'.join(sorted(PROPERTIES, key=len, reverse=True))
SOURCE = re.compile(r'^In\s+(?:the paper titled\s+)?[“"](?P<title>[^”"]+)[”"],\s*(?P<request>.+)$', re.I)
SINGLE = re.compile(rf'^what (?P<property>{PROPERTY}) (?:is reported )?for '
                    r'(?:the sample |sample )?(?P<body>.+)$', re.I)
COMPARISON = re.compile(
    rf'^what is the absolute difference in reported (?P<property>{PROPERTY}) for '
    r'(?P<sample>.+?) between the measurement (?P<one>.+?) and the measurement (?P<two>.+)$', re.I)
REVERSE = re.compile(
    rf'^Which publication reports (?:a|an) (?P<property>{PROPERTY}) of (?P<value>{NUM}) '
    r'(?P<unit>mAh/g|Wh/kg|cm2/s|%|V) for (?P<body>.+)$', re.I)
CORPUS = re.compile(rf'^Using evidence available in the parsed literature corpus, what '
                    rf'(?P<property>{PROPERTY}) does (?P<sample>.+?) deliver (?P<conditions>.+)$', re.I)
CONDITION_START = re.compile(r'\s+(?=(?:at|between|after)\s+)', re.I)
CONDITION_TOKEN = re.compile(
    rf'(?:'
    rf'(?P<temp>{NUM})\s*°C\b|'
    rf'(?P<rate>{NUM})\s*C(?![A-Za-z0-9_/])|'
    rf'(?P<density>{NUM})\s*mA/g(?![A-Za-z0-9_/])|'
    rf'(?P<low>{NUM})\s*(?:V\s*)?(?:-|~|to|and)\s*(?P<high>{NUM})\s*V\b|'
    rf'(?P<cycles>{NUM})\s*cycles?\b'
    rf')')
CONNECTOR = re.compile(r'\b(?:at|between|and|after)\b|[\s,()]', re.I)
FORMULA = re.compile(r'(?:Na|Li|K)[A-Za-z0-9()./·+\-]+')
VALUE_TOLERANCE = 1e-8  # absolute value-unit tolerance, far below one reported digit

ALIAS_RESOLUTION_QUERY = """
MATCH (m:Material)-[:HAS_MEASUREMENT]->(x:Measurement)
MATCH (x)-[support:SUPPORTED_BY]->(e:Evidence)-[:FROM]->(p:Publication)
WHERE ($paper_title IS NULL OR
  toLower(replace(replace(replace(replace(p.title, ' ', ' '), '‐', '-'), '−', '-'), '–', '-')) = $paper_title)
AND x.paper_id = p.pub_id
AND (
  any(alias IN [m.label, m.formula] WHERE toLower(replace(alias, ' ', '')) = $sample)
  OR (
    any(alias IN coalesce(m.mentions, []) WHERE toLower(replace(alias, ' ', '')) = $sample)
    AND (
      NOT EXISTS { MATCH (m)-[:HAS_MEASUREMENT]->(other:Measurement) WHERE other.paper_id <> x.paper_id }
      OR toLower(replace(coalesce(support.quote, ''), ' ', '')) CONTAINS $sample
      OR any(quote IN coalesce(e.quotes, []) WHERE toLower(replace(quote, ' ', '')) CONTAINS $sample)
    )
  )
)
RETURN DISTINCT p.pub_id AS paper_id, m.material_id AS material_id
"""

def norm(text):
    return normalize_scientific_text(str(text), case_sensitive_units=True).replace(' ', '').lower()


def finite(raw, nonnegative=False):
    try:
        exact = Decimal(raw)
        value = float(exact)
    except (InvalidOperation, OverflowError, ValueError) as error:
        raise UnsupportedTemplateQuery('invalid numeric literal') from error
    if not math.isfinite(value) or (value == 0 and exact != 0) or (nonnegative and value < 0):
        raise UnsupportedTemplateQuery('unrepresentable or negative condition')
    return value


def parse_conditions(text):
    """Consume every character, retaining numeric signs and rejecting unknown qualifiers."""
    parameters = dict.fromkeys(KEYS)
    consumed = []
    for match in CONDITION_TOKEN.finditer(text):
        if match['low'] is not None:
            low, high = finite(match['low'], True), finite(match['high'], True)
            if low >= high:
                raise UnsupportedTemplateQuery('voltage window is not increasing')
            if parameters['voltage_low_V'] is not None:
                raise UnsupportedTemplateQuery('multiple voltage windows in one measurement')
            parameters.update(voltage_low_V=low, voltage_high_V=high)
        else:
            field, raw = next((f, match[g]) for g, f in [
                ('temp', 'temperature_C'), ('rate', 'c_rate'), ('density', 'current_density_mA_g'),
                ('cycles', 'cycle_number')] if match[g] is not None)
            if parameters[field] is not None:
                raise UnsupportedTemplateQuery(f'multiple {field} conditions in one measurement')
            value = finite(raw, field != 'temperature_C')
            if field == 'cycle_number':
                if value != int(value) or value > 2**63 - 1:
                    raise UnsupportedTemplateQuery('invalid integer cycle count')
                value = int(value)
            parameters[field] = value
        consumed.append(match.span())
    residual = ''.join(' ' if any(a <= i < b for a, b in consumed) else c for i, c in enumerate(text))
    residual = CONNECTOR.sub('', residual)
    if residual:
        raise UnsupportedTemplateQuery(f'unparsed condition text: {residual[:100]}')
    if not any(parameters[k] is not None for k in ('c_rate', 'current_density_mA_g', 'cycle_number', 'temperature_C')):
        raise UnsupportedTemplateQuery('window alone has no rate, current, cycle or temperature discriminator')
    return parameters


def split_sample_conditions(body):
    # Earliest condition introducer, never a later convenient "at" inside the conditions.
    match = CONDITION_START.search(body)
    if match is None:
        raise UnsupportedTemplateQuery('explicit conditions missing')
    return body[:match.start()].strip(), body[match.end():].strip()


def parse_lookup(question):
    """Return a complete exact route, None for unrelated intents, raise on unsafe exact requests."""
    first, newline, suffix = question.partition('\n')
    if newline and suffix.strip():
        # Match the evaluator's entire fixed format suffix, never merely a prefix.
        # Extra restrictions after/before it are not discarded.
        from types import SimpleNamespace

        from backend.infrastructure.eval.qa_runner import _question_for_system

        allowed = {
            _question_for_system(SimpleNamespace(question='', answer_format=kind)).strip()
            for kind in ('numeric_record', 'set', 'rank')
        }
        if suffix.strip() not in allowed:
            raise UnsupportedTemplateQuery('unparsed multiline experimental restriction')
    text = normalize_scientific_text(first, case_sensitive_units=True)
    if text.startswith('Rank these three explicitly listed reported specific-capacity measurements from highest to lowest: '):
        prefix = 'Rank these three explicitly listed reported specific-capacity measurements from highest to lowest: '
        suffix = '. Rank only these entries, without claiming they are the best in the entire corpus.'
        if not text.endswith(suffix):
            raise UnsupportedTemplateQuery('unrepresented listed-record scope')
        body = text[len(prefix):-len(suffix)]
        pattern = re.compile(r'(?P<sample>.+?) \((?P<conditions>.+?); paper [“"](?P<title>[^”"]+)[”"]\)(?:; |$)')
        entries, cursor = [], 0
        for match in pattern.finditer(body):
            if match.start() != cursor:
                raise UnsupportedTemplateQuery('unparsed listed-record fragment')
            entries.append({'sample': norm(match['sample']), 'paper_title': match['title'].lower(),
                            'condition': parse_conditions(match['conditions'])})
            cursor = match.end()
        if cursor != len(body) or len(entries) != 3:
            raise UnsupportedTemplateQuery('listed records not all fully parsed')
        return 'listed_record_lookup', {'property': 'specific_capacity', 'entries': entries}
    before, sep, tail = text.partition('?')
    recognized = re.match(r'^(?:In\s+[“"]|In\s+the paper titled|Which publication reports|Using evidence available)', text, re.I)
    if not recognized:
        return None
    if not sep:
        raise UnsupportedTemplateQuery('question terminator missing')
    tail = tail.strip()
    source = SOURCE.fullmatch(before)
    if source:
        title, request = source['title'].lower(), source['request']
        comparison = COMPARISON.fullmatch(request)
        if comparison:
            sample = comparison['sample']
            clauses = [parse_conditions(comparison['one']), parse_conditions(comparison['two'])]
            name = 'source_record_lookup'
            if tail == 'Compare the two reported measurements; do not infer a causal effect.' or not tail:
                pass
            else:
                returning = re.fullmatch(rf'Use the point after returning to ({NUM})C for the first measurement\.', tail)
                if returning is None or clauses[0]['c_rate'] != finite(returning[1], True):
                    raise UnsupportedTemplateQuery('unrepresented comparison scope')
                name = 'source_record_comparison'
                for condition in clauses:
                    condition['returning_rate'] = None
                    condition['returning_pattern'] = None
                clauses[0]['returning_rate'] = finite(returning[1], True)
                literal = re.escape(returning[1])
                clauses[0]['returning_pattern'] = rf'(?is).*\breturn(?:s|ed|ing)?\b.{{0,50}}\bto\s*{literal}\s*C\b.*'
            prop = PROPERTIES[comparison['property'].lower()][0]
        else:
            single = SINGLE.fullmatch(request)
            if single is None:
                raise UnsupportedTemplateQuery('source request requires mechanism or unsupported operation')
            if tail:
                raise UnsupportedTemplateQuery('unrepresented source request suffix')
            sample, conditions = split_sample_conditions(single['body'])
            clauses = [parse_conditions(conditions)]
            name, prop = 'source_record_lookup', PROPERTIES[single['property'].lower()][0]
        if re.search(r'\b(?:except|excluding|without|under|above|at|for|between|after)\b', sample, re.I):
            raise UnsupportedTemplateQuery('unparsed material qualifier')
        return name, {'property': prop, 'sample': norm(sample), 'paper_title': title, 'conditions': clauses}
    reverse = REVERSE.fullmatch(before)
    if reverse:
        if tail not in {'', 'Give the publication and cite the supporting evidence.'}:
            raise UnsupportedTemplateQuery('unrepresented publication request suffix')
        body = reverse['body']
        # The last outer parentheses delimit conditions; formula/binder parentheses stay material text.
        start = body.rfind(' (')
        if start < 0 or not body.endswith(')'):
            raise UnsupportedTemplateQuery('publication conditions must be explicitly delimited')
        sample = body[:start]
        if re.search(r'\band\b', sample, re.I):
            raise UnsupportedTemplateQuery('multiple materials require a separate publication contract')
        prop, unit = PROPERTIES[reverse['property'].lower()]
        if reverse['unit'] != unit:
            raise UnsupportedTemplateQuery('publication value unit differs from property')
        return 'publication_by_measurement', {
            'property': prop, 'sample': norm(sample), 'conditions': [parse_conditions(body[start + 2:-1])],
            'value': finite(reverse['value']), 'unit': unit, 'value_tolerance': VALUE_TOLERANCE,
        }
    corpus = CORPUS.fullmatch(before)
    if corpus:
        if tail or not FORMULA.fullmatch(corpus['sample']):
            raise UnsupportedTemplateQuery('corpus lookup requires one literal chemical formula')
        return 'corpus_record_lookup', {
            'property': PROPERTIES[corpus['property'].lower()][0], 'sample': norm(corpus['sample']),
            'conditions': [parse_conditions(corpus['conditions'])]}
    raise UnsupportedTemplateQuery('exact lookup grammar does not cover the requested operation')


def validate_alias_candidates(candidates, *, reverse=False):
    groups = defaultdict(set)
    for row in candidates:
        if not isinstance(row.get('paper_id'), str) or not isinstance(row.get('material_id'), str):
            raise UnsupportedTemplateQuery('invalid material alias resolution')
        groups[row['paper_id']].add(row['material_id'])
    if reverse and len({row['material_id'] for row in candidates}) > 1:
        raise UnsupportedTemplateQuery('ambiguous reverse material across publications')
    if any(len(ids) > 1 for ids in groups.values()):
        raise UnsupportedTemplateQuery('ambiguous material alias within one publication')
    return [{'paper_id': pid, 'material_id': next(iter(ids))} for pid, ids in sorted(groups.items())]


class MaterialAliasIndex:
    """Read-only paper-local mirror of the Neo4j alias query, useful for offline regression."""
    def __init__(self, nodes, edges):
        nodes = {n['id']: n for n in nodes}
        self.titles = {n['_key']: norm(n.get('title', '')) for n in nodes.values() if n['_label'] == 'Publication'}
        self.aliases = defaultdict(lambda: defaultdict(set))
        parents, papers, local_quotes = {}, defaultdict(set), defaultdict(str)
        for edge in edges:
            if edge['relation'] == 'HAS_MEASUREMENT':
                m, x = nodes[edge['source']], nodes[edge['target']]
                parents[edge['target']] = edge['source']
                papers[edge['source']].add(x.get('paper_id'))
        for edge in edges:
            if edge['relation'] != 'SUPPORTED_BY' or edge['source'] not in parents:
                continue
            x, evidence = nodes[edge['source']], nodes[edge['target']]
            local_quotes[parents[edge['source']], x.get('paper_id')] += (
                ' ' + norm(edge.get('quote', '')) + ' '
                + ' '.join(norm(q) for q in evidence.get('quotes', [])))
        for measurement, parent in parents.items():
            m, x = nodes[parent], nodes[measurement]
            pid = x.get('paper_id')
            direct = [m.get('label'), m.get('formula')]
            for alias in [*direct, *m.get('mentions', [])]:
                if not isinstance(alias, str) or not alias.strip():
                    continue
                if (alias in direct or len(papers[parent]) == 1
                        or norm(alias) in local_quotes[parent, pid]):
                    self.aliases[pid][norm(alias)].add(m['_key'])

    def resolve(self, sample, title=None, *, reverse=False):
        candidates = []
        for pid, aliases in self.aliases.items():
            if title is not None and self.titles.get(pid) != norm(title):
                continue
            candidates += [{'paper_id': pid, 'material_id': mid} for mid in aliases.get(norm(sample), [])]
        return validate_alias_candidates(candidates, reverse=reverse)
