"""Reproduce the frozen v2.1 voltage decisions before exporting any new snapshot.

Default is read-only self-check: 838 decisions, in order and byte-for-byte, 3 adopted.
An explicit --out may export a new directory only after this gate succeeds.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.graph.condition_backfill import backfill_graph  # noqa: E402
from backend.infrastructure.graph.kg_builder import GraphData  # noqa: E402
from backend.infrastructure.graph.kg_store import (  # noqa: E402
    graph_statistics,
    write_graph_files,
)
from backend.infrastructure.ingestion.retrieval_corpus import source_fields  # noqa: E402
from backend.infrastructure.ingestion.text_normalization import (
    normalize_scientific_text,  # noqa: E402
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def normalized(text):
    return ''.join(normalize_scientific_text(text).split())


class FrozenSourceLocator:
    def __init__(self, path):
        self.records = {r['paper_id']: r for r in map(json.loads, path.read_text().splitlines())}
        self.cache = {}

    def __call__(self, paper_id, quote):
        if paper_id not in self.records:
            return None
        if paper_id not in self.cache:
            record = self.records[paper_id]
            path = Path(record['content_list_path'])
            if sha(path) != record['content_list_sha256']:
                raise ValueError('frozen source hash drift')
            fields = []
            for index, item in enumerate(json.loads(path.read_text())):
                for pointer, text in source_fields(item):
                    fields.append((index, pointer, item.get('page_idx'), text, normalized(text)))
            self.cache[paper_id] = fields
        needle = normalized(quote)
        for index, pointer, page, text, norm in self.cache[paper_id]:
            start = norm.find(needle)
            if len(needle) >= 20 and start >= 0:
                record = self.records[paper_id]
                return {'file': record['content_list_path'], 'file_sha256': record['content_list_sha256'],
                        'pointer': f'/{index}{pointer}', 'physical_page': page + 1 if isinstance(page, int) else None,
                        'normalized_start': start, 'normalized_end': start + len(needle),
                        'normalized_quote': needle, 'source_fragment': text}
        return None


def coverage(nodes):
    groups = defaultdict(lambda: {'n': 0, 'window_n': 0, 'rate_n': 0, 'joint_n': 0})
    for node in nodes.values():
        if node['_label'] != 'Measurement':
            continue
        group = groups[node['property']]
        window = all(node.get(f) is not None for f in ('voltage_low_V', 'voltage_high_V'))
        rate = any(node.get(f) is not None for f in ('c_rate', 'current_density_mA_g'))
        for field, value in [('n', 1), ('window_n', window), ('rate_n', rate), ('joint_n', window and rate)]:
            group[field] += int(value)
    return {prop: {**group, **{field.replace('_n', '_coverage'): group[field] / group['n']
                               for field in ('window_n', 'rate_n', 'joint_n')}} for prop, group in groups.items()}


def decision_bytes(log):
    return ''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in log).encode()


def check_reference(log, reference):
    """Reject any line/content/order drift, not merely a matching summary count."""
    actual = decision_bytes(log)
    expected = reference.read_bytes()
    adopted = sum(r['disposition'] == '采纳' for r in log)
    if len(log) != 838 or adopted != 3 or actual != expected:
        before = expected.splitlines()
        after = actual.splitlines()
        mismatch = next((i for i, (a, b) in enumerate(zip(before, after, strict=False), 1) if a != b), None)
        raise ValueError(f'reproduction_mismatch: rows={len(log)} adopted={adopted} first_differing_line={mismatch}')
    return {'decisions': len(log), 'adopted': adopted, 'line_equal': len(log),
            'sha256': hashlib.sha256(actual).hexdigest()}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=ROOT / 'data/kg/v2.0')
    parser.add_argument('--reference', type=Path, default=ROOT / 'data/kg/v2.1-condition-backfill/backfill_decisions.jsonl')
    parser.add_argument('--out', type=Path, help='new export only; default makes no writes')
    parser.add_argument('--decisions-out', type=Path, help='optional new decision file after exact reproduction gate')
    parser.add_argument('--check-reference', action='store_true', help='explicit read-only self-check (also always done before export)')
    args = parser.parse_args(argv)
    if args.out and args.out.exists():
        raise FileExistsError('new version already exists; refusing to overwrite')
    if args.decisions_out and args.decisions_out.exists():
        raise FileExistsError('decision output already exists; refusing to overwrite')
    hashes = {p.name: sha(p) for p in args.source.iterdir() if p.is_file()}
    nodes = {n['id']: n for n in map(json.loads, (args.source / 'nodes.jsonl').read_text().splitlines())}
    edges = list(map(json.loads, (args.source / 'edges.jsonl').read_text().splitlines()))
    locator = FrozenSourceLocator(ROOT / 'outputs/audit/20261214-retrieval-corpus/snapshot_v1/sources.jsonl')
    patched, log = backfill_graph(nodes, edges, locator)
    result = check_reference(log, args.reference)
    print(f"decisions={result['decisions']} adopted={result['adopted']} line_equal={result['line_equal']} byte_equal=True sha256={result['sha256']}")
    if args.decisions_out:
        args.decisions_out.parent.mkdir(parents=True, exist_ok=True)
        args.decisions_out.write_bytes(decision_bytes(log))
    if args.out:
        graph = GraphData(nodes={k: {f: v for f, v in n.items() if f != 'id'} for k, n in patched.items()},
                          edges={(e['source'], e['relation'], e['target']):
                                 {k: v for k, v in e.items() if k not in {'source', 'relation', 'target'}} for e in edges})
        assert len(graph.edges) == len(edges)
        write_graph_files(graph, args.out)
        shutil.copyfile(args.source / 'edges.jsonl', args.out / 'edges.jsonl')
        before, after = coverage(nodes), coverage(patched)
        applied = [r for r in log if r['changed_fields']]
        conflicts = [r for r in log if r['conflict']]
        sampled = random.Random(20261215).sample(applied, min(50, len(applied)))
        if len(sampled) < 50:
            pool = [r for r in log if not r['changed_fields'] and not r['conflict'] and r['sources'][0]['location']]
            sampled += random.Random(20261215).sample(pool, min(50 - len(sampled), len(pool)))
        for name, rows in [('backfill_decisions.jsonl', log), ('conflicts.jsonl', conflicts), ('sample_50.jsonl', sampled)]:
            (args.out / name).write_bytes(decision_bytes(rows))
        with (args.out / 'coverage.csv').open('w', newline='') as handle:
            rows = [{'property': prop, **{f'before_{k}': v for k, v in before[prop].items()},
                     **{f'after_{k}': v for k, v in after[prop].items()}} for prop in sorted(before)]
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        report = {'version': args.out.name, 'parent': str(args.source), 'parent_sha256': hashes,
                  'model_calls': 0, 'new_measurements': 0, 'nodes_added': 0, 'edges_changed': 0,
                  'allowed_fields': ['voltage_low_V', 'voltage_high_V'], 'nodes_patched': len(applied),
                  'fields_patched': sum(len(r['changed_fields']) for r in applied), 'candidate_records': len(log),
                  'conflicts': len(conflicts), 'conflict_denominator': len(log),
                  'conflict_rate': len(conflicts) / len(log), 'coverage_before': before, 'coverage_after': after,
                  'random_seed': 20261215, 'random_sample_n': len(sampled),
                  'sample_backfilled_n': sum(bool(r['changed_fields']) for r in sampled),
                  'review_method': 'AI辅助审核', 'review_entry': 'AI-R5-005',
                  'specific_capacity_joint_gate': after['specific_capacity']['joint_coverage'] >= .6,
                  'graph_version_properties': 'Parent provenance retained; derived version bound by manifest hashes.',
                  'output_sha256': {name: sha(args.out / name) for name in ['nodes.jsonl', 'edges.jsonl', 'graph.graphml']},
                  'reproduction_self_check': result}
        (args.out / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        (args.out / 'kg_stats.json').write_text(json.dumps(graph_statistics(graph), ensure_ascii=False, indent=2) + '\n')
    assert hashes == {p.name: sha(p) for p in args.source.iterdir() if p.is_file()}
    print(f"api_calls=0; source_unchanged=True; export_written={bool(args.out)}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
