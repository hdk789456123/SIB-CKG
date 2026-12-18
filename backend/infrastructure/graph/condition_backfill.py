"""Conservative voltage-window patches from a measurement's own evidence only.

No API, cross-paper inheritance, guessed conditions, new measurements or overwrite.
The derivation is kept outside the graph so only the two allowed null fields change.
"""
from __future__ import annotations

import copy
import re
from collections import defaultdict

from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text

_NUMBER = r'(?:\d+(?:\.\d+)?)'
_RANGE = re.compile(
    rf'(?<![\d.])(?P<a>{_NUMBER})\s*(?:V\s*)?'
    rf'(?P<sep>[-–−—~～]|\bto\b|\band\b)\s*'
    rf'(?P<b>{_NUMBER})\s*V\b', re.I,
)
_WINDOW = re.compile(r'voltage\s*(?:range|window|interval)|potential\s*(?:range|window)|'
                     r'(?:between|within)\s*$', re.I)
_FALSE_WINDOW = re.compile(r'(?:cut[ -]?off|upper[ -]?cut|lower[ -]?cut|plateau|platform|'
                           r'average\s+(?:discharge\s+)?voltage|peak|redox\s+potential)', re.I)


def voltage_windows(quote: str) -> list[dict]:
    """Return explicit ranges with a window/cycling cue; reject voltage comparisons.

    Offsets address the saved normalized quote, not the raw PDF. Reverse ranges in
    explicitly labelled windows are sorted; average/plateau/cutoff changes are rejected.
    """
    text = normalize_scientific_text(quote, case_sensitive_units=True)
    result = []
    for match in _RANGE.finditer(text):
        left = text[max(0, match.start() - 100):match.start()]
        if not _WINDOW.search(left) or _FALSE_WINDOW.search(left[-80:]):
            continue
        if match['sep'].lower() == 'and' and not re.search(r'between\s*$', left, re.I):
            continue
        low, high = sorted((float(match['a']), float(match['b'])))
        if not 0 <= low < high <= 6:
            continue
        result.append({'low': low, 'high': high, 'normalized_quote': text,
                       'normalized_start': match.start(), 'normalized_end': match.end(),
                       'matched_fragment': match.group()})
    return result


def backfill_graph(nodes: dict, edges: list[dict], locate=None) -> tuple[dict, list[dict]]:
    """Plan all supports first, then patch nulls atomically per measurement.

    A conflict in an existing endpoint or between two support ranges blocks the whole
    record. Evidence.quotes is usable only when it has one quote; no unrelated quotes
    from the aggregate Evidence node are borrowed.
    """
    candidates = defaultdict(list)
    for edge in edges:
        if edge['relation'] != 'SUPPORTED_BY':
            continue
        measurement, evidence = nodes[edge['source']], nodes[edge['target']]
        quote = edge.get('quote')
        if not isinstance(quote, str) or not quote.strip():
            quotes = evidence.get('quotes')
            quote = quotes[0] if isinstance(quotes, list) and len(quotes) == 1 else ''
        if not isinstance(quote, str) or not quote.strip():
            continue
        windows = voltage_windows(quote)
        if windows:
            location = locate(measurement.get('paper_id'), quote) if locate else {
                'evidence_id': evidence.get('_key', edge['target']), 'quote': quote}
            candidates[edge['source']].append({
                'evidence_id': evidence.get('_key', edge['target']),
                'chunk_id': evidence.get('chunk_id'), 'quote': quote,
                'windows': windows, 'location': location})
    output, log = copy.deepcopy(nodes), []
    for identity, sources in candidates.items():
        original = nodes[identity]
        ranges = {(w['low'], w['high']) for source in sources for w in source['windows']}
        record = {'measurement_id': original['_key'], 'node_id': identity,
                  'paper_id': original.get('paper_id'), 'property': original.get('property'),
                  'value': original.get('value'), 'c_rate': original.get('c_rate'),
                  'sources': sources, 'changed_fields': [], 'conflict': False,
                  'old': {field: original.get(field) for field in ('voltage_low_V', 'voltage_high_V')},
                  'review_method': 'AI辅助审核', 'review_entry': 'AI-R5-005'}
        if len(ranges) != 1:
            record.update(disposition='保留原值并写理由', reason='multiple_windows', conflict=True)
        elif any(not source['location'] for source in sources):
            record.update(disposition='排除并写理由', reason='quote_not_located_in_frozen_source')
        else:
            low, high = next(iter(ranges))
            proposal = {'voltage_low_V': low, 'voltage_high_V': high}
            if any(original.get(field) is not None and original[field] != value
                   for field, value in proposal.items()):
                record.update(disposition='保留原值并写理由', reason='existing_endpoint_disagrees', conflict=True)
            else:
                for field, value in proposal.items():
                    if original.get(field) is None:
                        output[identity][field] = value
                        record['changed_fields'].append(field)
                record.update(disposition='采纳' if record['changed_fields'] else '保留原值并写理由',
                              reason='explicit_located_window' if record['changed_fields'] else 'existing_window_agrees')
        record['new'] = {field: output[identity].get(field) for field in ('voltage_low_V', 'voltage_high_V')}
        log.append(record)
    return output, log
