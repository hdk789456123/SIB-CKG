"""Read-only, model-free routing and value checks for all frozen 124 items.

This is a query-layer diagnostic, not a QA/judge run. Queries receive only the question;
returned raw row values are compared afterward with expected_value for a narrow value-match
metric. Both before/after query the same bound graph.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import logging
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.graph_query_binding import BoundGraphRowAttestor  # noqa: E402
from backend.infrastructure.eval.numeric_contract import _value_matches  # noqa: E402
from backend.infrastructure.graph.kg_store import Neo4jGraphStore  # noqa: E402
from backend.infrastructure.tools.cypher_guard import guard_cypher  # noqa: E402
from backend.infrastructure.tools.graph_tool import GraphQueryTool  # noqa: E402
from backend.infrastructure.tools.record_lookup import (  # noqa: E402
    MaterialAliasIndex,
    UnsupportedTemplateQuery,
    norm,
    parse_lookup,
)

logging.getLogger('neo4j.notifications').setLevel(logging.ERROR)


def load_rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def route_reason(question, index):
    try:
        route = parse_lookup(question)
        if route is None:
            raise UnsupportedTemplateQuery('operation_not_in_exact_record_grammar')
        name, parameters = route
        if name == 'listed_record_lookup':
            for entry in parameters['entries']:
                if not index.resolve(entry['sample'], entry['paper_title']):
                    raise UnsupportedTemplateQuery('listed material alias missing')
            return ''
        if name != 'corpus_record_lookup':
            bindings = index.resolve(parameters['sample'], parameters.get('paper_title'), reverse=name == 'publication_by_measurement')
            if not bindings:
                raise UnsupportedTemplateQuery('material_alias_absent_in_requested_publication')
        return ''
    except UnsupportedTemplateQuery as error:
        return str(error)


def condition_text(condition):
    phrases = []
    for key, unit in [('c_rate', 'C'), ('current_density_mA_g', 'mA/g'), ('temperature_C', '°C')]:
        if condition.get(key) is not None:
            phrases.append(f'at {condition[key]}{unit}')
    if condition.get('voltage_low_V') is not None:
        phrases.append(f'between {condition["voltage_low_V"]} and {condition["voltage_high_V"]} V')
    if condition.get('cycle_number') is not None:
        phrases.append(f'after {condition["cycle_number"]} cycles')
    return ', '.join(phrases)


def conditions_stated_match(question, rows, index):
    """Check stated constraints, same-row conjunctions and distinct comparisons.

    The parser consumes the full question independently of the executed baseline route.
    Returned rows must also retain the requested material/publication/property/value. This
    does not compare the result with a reference answer and is not an accuracy metric.
    """
    try:
        route = parse_lookup(question)
        if route is None:
            return False
        name, requested = route
        if name == 'listed_record_lookup':
            return all(conditions_stated_match(
                f'In “{entry["paper_title"]}”, what specific capacity is reported for sample '
                f'{entry["sample"]} ' + condition_text(entry["condition"]) + '?', rows, index
            ) for entry in requested['entries'])
        bindings = None
        if name != 'corpus_record_lookup':
            bindings = index.resolve(requested['sample'], requested.get('paper_title'), reverse=name == 'publication_by_measurement')
            if not bindings:
                return False
        clauses = requested['conditions']
        choices = []
        for condition in clauses:
            matching = set()
            for row in rows:
                if row.get('property') != requested['property']:
                    continue
                if bindings is not None and not any(row.get('material_id') == b['material_id']
                                                    and row.get('paper_id') == b['paper_id'] for b in bindings):
                    continue
                if requested.get('paper_title') and norm(row.get('paper_title')) != norm(requested['paper_title']):
                    continue
                if name == 'corpus_record_lookup' and requested['sample'] not in {
                    norm(row.get('material')), norm(row.get('formula')),
                }:
                    continue
                if 'value' in requested and (row.get('unit') != requested['unit']
                                            or type(row.get('value')) not in (float, int)
                                            or abs(row['value'] - requested['value']) > requested['value_tolerance']):
                    continue
                if any(row.get(key) != value for key, value in condition.items()
                       if value is not None and key not in {'returning_rate', 'returning_pattern'}):
                    continue
                if condition.get('returning_pattern') and not re.fullmatch(
                    condition['returning_pattern'], row.get('evidence') or ''
                ):
                    continue
                matching.add(row['measurement_id'])
            choices.append(matching)
        if len(choices) == 2:
            return any(a != b for a in choices[0] for b in choices[1])
        return bool(choices and all(choices))
    except UnsupportedTemplateQuery:
        return False


def answer_value_match(rows, expected_value, expected_unit, tolerance):
    """Check whether a returned raw row matches expected_value within benchmark tolerance."""
    if type(expected_value) not in (int, float) or not isinstance(expected_unit, str) or not expected_unit:
        return None
    if type(tolerance) not in (int, float):
        return None
    return any(
        row.get('unit') == expected_unit
        and type(row.get('value')) in (int, float)
        and _value_matches(row['value'], expected_value, tolerance)
        for row in rows
    )


def write_csv(path, rows):
    with path.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--graph', type=Path, default=ROOT / 'data/kg/v2.1-condition-backfill')
    parser.add_argument('--neo4j-uri', default='bolt://127.0.0.1:37687')
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--before-routes', type=Path, required=True)
    parser.add_argument('--before-templates', type=Path, required=True)
    args = parser.parse_args(argv)
    output = args.out_dir.resolve()
    for name in ['before.csv', 'after.csv', 'summary.json', 'unsupported.csv', 'rows.jsonl', 'REPORT.md']:
        if (output / name).exists():
            raise FileExistsError('refusing to overwrite an existing routing run')
    nodes = load_rows(args.graph / 'nodes.jsonl')
    edges = load_rows(args.graph / 'edges.jsonl')
    index = MaterialAliasIndex(nodes, edges)
    attestor = BoundGraphRowAttestor(args.graph / 'nodes.jsonl', args.graph / 'edges.jsonl')
    before = {r['id']: r for r in load_rows(args.before_routes)}
    spec = importlib.util.spec_from_file_location('frozen_before_templates', args.before_templates)
    old = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = old
    spec.loader.exec_module(old)
    items = []
    benchmarks = {}
    for split in ['dev', 'test']:
        path = ROOT / f'data/benchmark/v2/{split}.jsonl'
        benchmarks[split] = sha(path)
        # Query execution receives only question text; references are consulted after reads.
        items.extend({
            'id': r['id'], 'split': split, 'question': r['question'],
            'expected_value': r.get('expected_value'), 'expected_unit': r.get('expected_unit'),
            'tolerance': r.get('tolerance'),
        } for r in load_rows(path))
    assert len(items) == 124 and set(before) == {r['id'] for r in items}
    auth_path = ROOT / 'outputs/audit/20261215-neo4j-live/local-auth.env'
    auth = dict(line.split('=', 1) for line in auth_path.read_text().splitlines())
    user, password = auth['NEO4J_AUTH'].split('/', 1)
    reader = Neo4jGraphStore(args.neo4j_uri, os.getenv('NEO4J_USER', user), os.getenv('NEO4J_PASSWORD', password))
    tool = GraphQueryTool(None, reader)
    tables = {'before': [], 'after': []}
    records = []
    try:
        for item in items:
            identity, question = item['id'], item['question']
            previous = before[identity]
            if previous['routed']:
                cypher = old.TEMPLATES[previous['method']].cypher
                guarded = guard_cypher(cypher, trusted_parameters=True)
                old_rows = reader.read(guarded.cypher, previous['parameters'])
                attestor.verify(old_rows)
            else:
                old_rows = []
            tables['before'].append({
                'item_id': identity, 'routed': int(previous['routed']), 'method': previous['method'],
                'rows': len(old_rows),
                'conditions_stated_match': int(conditions_stated_match(question, old_rows, index)),
                'answer_value_match': answer_value_match(
                    old_rows, item['expected_value'], item['expected_unit'], item['tolerance'],
                ),
            })
            result = tool.query(question)
            if result.rows:
                attestor.verify(result.rows)
            routed = result.method not in {'template:unsupported', 'template:unsupported_material_missing',
                                           'template:unsupported_statistics'}
            stated_match = conditions_stated_match(question, result.rows, index)
            value_match = answer_value_match(
                result.rows, item['expected_value'], item['expected_unit'], item['tolerance'],
            )
            reason = '' if routed else route_reason(question, index)
            if not routed and not reason:
                reason = result.method.removeprefix('template:')
            tables['after'].append({
                'item_id': identity, 'routed': int(routed), 'method': result.method,
                'rows': len(result.rows), 'conditions_stated_match': int(stated_match),
                'answer_value_match': value_match,
            })
            records.append({'id': identity, 'split': item['split'], 'question': question,
                            'reason': reason, 'before_rows': old_rows, 'after_rows': result.rows,
                            'row_binding': 'all_returned_rows_bound', 'model_calls': 0})
    finally:
        reader.close()
    output.mkdir(parents=True, exist_ok=True)
    summary = {'questions': 124, 'model_calls': 0, 'paid_calls': 0,
               'graph_sha256': {name: sha(args.graph / name) for name in ['nodes.jsonl', 'edges.jsonl']},
               'benchmark_sha256': benchmarks, 'scope': 'direct query grammar diagnostic, no QA/judge run',
               'states': {}, 'splits': {},
               'conditions_stated_match_semantics': (
                   'checks whether returned rows match constraints stated in the question; '
                   'not an accuracy metric'
               ),
               'answer_value_match_semantics': (
                   'any returned raw row has expected_unit and expected_value within benchmark '
                   'relative tolerance; items without expected_value are excluded'
               )}
    items_by_id = {item['id']: item for item in items}
    for phase, table in tables.items():
        summary['states'][phase] = {
            'routed': sum(r['routed'] for r in table), 'with_rows': sum(r['rows'] > 0 for r in table),
            'conditions_stated_match': sum(r['conditions_stated_match'] for r in table),
            'answer_value_match': sum(r['answer_value_match'] is True for r in table),
            'answer_value_eligible': sum(r['answer_value_match'] is not None for r in table),
            'methods': dict(Counter(r['method'] for r in table)),
        }
        summary['splits'][phase] = {}
        for split in ('dev', 'test'):
            split_rows = [r for r in table if items_by_id[r['item_id']]['split'] == split]
            expected_total = sum(
                items_by_id[r['item_id']]['expected_value'] is not None for r in split_rows
            )
            summary['splits'][phase][split] = {
                'routed': sum(r['routed'] for r in split_rows), 'total': len(split_rows),
                'with_rows': sum(r['rows'] > 0 for r in split_rows),
                'conditions_stated_match': sum(r['conditions_stated_match'] for r in split_rows),
                'answer_value_match': sum(r['answer_value_match'] is True for r in split_rows),
                'answer_value_eligible': expected_total,
            }
        write_csv(output / f'{phase}.csv', table)
    unsupported = [{'item_id': r['id'], 'question': r['question'], 'reason': r['reason'],
                    'disposition': '保留原值并写理由'} for r in records if r['reason']]
    write_csv(output / 'unsupported.csv', unsupported)
    (output / 'rows.jsonl').write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records))
    (output / 'summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2) + '\n')
    report = [
        '# R5 图查询路由与数值匹配诊断', '',
        'conditions_stated_match 仅检查题面明确写出的约束是否与返回行匹配，不是准确率。',
        'answer_value_match 比较返回原始行与 expected_value、单位及题目容差；它也不是完整问答准确率。',
        'before 为任务A开始前的固定路由模板，after 为当前查询层。比较题仍返回原始行，此指标不计算差值。',
        '题面未指定 cycle_number 的精确记录查询仅返回 cycle_number IS NULL 的行；没有该行则不答。',
        '', '| 阶段 | split | routed | with_rows | conditions_stated_match | answer_value_match |',
        '|---|---|---:|---:|---:|---:|',
    ]
    for phase in ('before', 'after'):
        for split in ('dev', 'test'):
            counts = summary['splits'][phase][split]
            report.append(
                f"| {phase} | {split} | {counts['routed']}/{counts['total']} "
                f"| {counts['with_rows']}/{counts['total']} "
                f"| {counts['conditions_stated_match']}/{counts['total']} "
                f"| {counts['answer_value_match']}/{counts['answer_value_eligible']} |"
            )
    (output / 'REPORT.md').write_text('\n'.join(report) + '\n', encoding='utf-8')
    for phase, counts in summary['states'].items():
        print(f"{phase}: routed={counts['routed']}/124 with_rows={counts['with_rows']} "
              f"conditions_stated_match={counts['conditions_stated_match']} "
              f"answer_value_match={counts['answer_value_match']}/{counts['answer_value_eligible']}")
    for split, counts in summary['splits']['after'].items():
        print(f"{split}: routed={counts['routed']}/{counts['total']} "
              f"with_rows={counts['with_rows']}/{counts['total']} "
              f"answer_value_match={counts['answer_value_match']}/{counts['answer_value_eligible']}")
    print(f"unsupported={len(unsupported)}; model_calls=0; paid_calls=0; graph_writes=0")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
