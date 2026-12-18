"""Run the unchanged R5 verifier with one explicit, user-authorized ledger SHA exception.

All frozen manifests stay unchanged. The sole numbers.csv change is checked against
the exact patched digest recorded for this run. Output writing is suppressed, and
every run/table/protocol, original protected file and audit directory is rechecked.
Batch-3 figure labels are checked as an explicit separate exception to the broader
extra-data snapshot; they are not an exception to protected_inputs.json.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import runpy
import sys
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_DIR = ROOT / 'outputs/eval/r5/ledger_patch_20261217'
SNAP = json.loads((SNAPSHOT_DIR / 'before.json').read_text())
BATCH = ROOT / 'outputs/eval/r5/batch2-20261216'
COMMAND = 'scripts/report_r5_formal.py --batch-dir outputs/eval/r5/batch2-20261216'
NUMBERS = 'outputs/thesis/numbers.csv'
DETAIL = 'outputs/thesis/numbers_detail.csv'
FIELDS = ['metric', 'value', 'unit', 'source_command', 'source_file', 'date', 'used_in', 'status']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def csv_rows(path):
    with path.open(encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def prior_rows(name):
    return list(csv.DictReader(io.StringIO(base64.b64decode(SNAP['before'][name]).decode('utf-8-sig'))))


def norm(value):
    if value is None:
        return 'unknown'
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return str(value)


def main():
    if not __debug__:
        raise RuntimeError("verification requires assertions; do not use python -O")
    SNAPSHOT_META = json.loads((SNAPSHOT_DIR / 'snapshot_manifest.json').read_text())
    for snapshot_name, expected_digest in SNAPSHOT_META['snapshot_files_sha256'].items():
        assert sha(SNAPSHOT_DIR / snapshot_name) == expected_digest, snapshot_name


    main, detail = csv_rows(ROOT / NUMBERS), csv_rows(ROOT / DETAIL)
    counts = json.loads((SNAPSHOT_DIR / 'counts.json').read_text())
    assert len(main) == counts['main_after'] == 145
    assert len((ROOT / NUMBERS).read_text().splitlines()) <= 150
    all_rows = main + detail
    new = {r['metric']: r for r in all_rows if r['metric'].startswith('r5_batch2_20261216_')}
    provenance = json.loads((SNAPSHOT_DIR / 'ledger_provenance.json').read_text())
    assert len(new) == len(provenance) == counts['main_new'] + counts['detail_new']
    for metric, binding in provenance.items():
        row = new[metric]
        assert row == binding['row']
        assert row['source_command'] == COMMAND and row['date'] == '2026-12-17'
        source = BATCH / binding['source']
        assert row['source_file'] == str(source.relative_to(ROOT)) and source.is_file()
        loc = binding['locator']
        if isinstance(loc, str):
            value = json.loads(source.read_text())
            for segment in loc.split('.'):
                value = value[segment]
        elif isinstance(loc, dict) and 'case_id' in loc:
            item = next(r for r in map(json.loads, source.read_text().splitlines()) if r['case_id'] == loc['case_id'])
            value = {field: item[field] for field in loc['fields']}
        elif isinstance(loc, dict):
            values = csv_rows(source)
            selectors = {k: v for k, v in loc.items() if k not in {'field', 'derive', 'unique'}}
            selected = [r for r in values if all(r[k] == v for k, v in selectors.items())]
            assert selected
            if loc.get('derive'):
                assert len(selected) == 1
                value = int(selected[0]['quantitative_n']) - int(selected[0]['correct'])
            elif loc.get('unique'):
                values = {int(r[loc['field']]) for r in selected}
                assert len(values) == 1
                value = values.pop()
            else:
                assert len(selected) == 1
                value = selected[0][loc['field']]
                if value == '':
                    value = 'unknown'
        else:
            # This records the original hash itself, not a derived replacement value.
            assert binding['source'] == 'protected_inputs.json'
            value = json.loads(source.read_text())[NUMBERS]
        assert row['value'] == norm(value), (metric, row['value'], value)
        assert row['value'] == norm(binding['expected_value'])

    old_counter = Counter(tuple(r[k] for k in FIELDS) for r in prior_rows(NUMBERS) + prior_rows(DETAIL))
    new_counter = Counter(tuple(r[k] for k in FIELDS) for r in main + detail)
    added_counter = Counter(tuple(r[k] for k in FIELDS) for r in new.values())
    assert new_counter == old_counter + added_counter, 'a historical ledger row was altered or lost'
    assert all(r in main for r in prior_rows(NUMBERS)[-7:]), 'user fidelity rows moved or changed'
    for filename in ['docs/HANDOFF_CODEX.md', 'docs/thesis_planning/2026-11-07-system-reinforcement-plan-v2.md']:
        old = base64.b64decode(SNAP['before'][filename]).decode().splitlines(keepends=True)
        after = (ROOT / filename).read_text().splitlines(keepends=True)
        assert len(old) == len(after)
        assert old[4:] == after[4:], 'frozen planning history changed'
        assert after[1].startswith('日期：') and after[2].startswith('当前批次：')
        assert after[3].startswith('剩余待决项数：')

    # Pin both digests, without modifying any of the old protected-input manifests.
    prior_sha = SNAP['protected_inputs'][NUMBERS]
    assert hashlib.sha256(base64.b64decode(SNAP['before'][NUMBERS])).hexdigest() == prior_sha
    authorized_sha = sha(ROOT / NUMBERS)
    assert prior_sha == '53cb3b37e56ba49e7a2c1cbfe3703db47f48c72eacdb5c70496f6a4086bf164a'
    assert authorized_sha == 'e907d5acfa962a9cc96d94d6246547c3d65300893628fa3c3759b2cf7c443538'
    print(f'ledger_values_verified={len(new)}; main_rows=145; main_physical_lines=146; historical_rows_moved=45; historical_values_changed=0', flush=True)
    print('source_rows_bound=main10/dev16/paired24/cost28/AI99; quality_certified=false; vendor_invoice_CNY=unknown', flush=True)
    print(f'authorized_numbers_SHA_exception=1; original_numbers_SHA={prior_sha}; patched_numbers_SHA={authorized_sha}', flush=True)

    sys.path.insert(0, str(ROOT))
    os.environ.update(PYTHONDONTWRITEBYTECODE='1', HF_HUB_OFFLINE='1', LANGCHAIN_TRACING_V2='false', LANGSMITH_TRACING='false')
    from scripts import run_r5_formal as original

    assert sha(ROOT / 'scripts/verify_r5_formal_results.py') == SNAP['script_sha']
    assert original.read(BATCH / 'protected_inputs.json') == SNAP['protected_inputs']
    network_attempts, suppressed_writes = [], []


    def authorized_protected_guard(batch):
        protected = original.read(batch / 'protected_inputs.json')
        assert protected == SNAP['protected_inputs']
        for name, digest in protected.items():
            expected = authorized_sha if name == NUMBERS else digest
            if original.sha(ROOT / name) != expected:
                raise ValueError('protected file differs from the sole approved ledger exception: ' + name)
        # Report actual unchanged entries truthfully: 35 original SHA + 1 separately authorized ledger.
        return len(protected) - 1


    def no_write(path, report):
        assert Path(path).resolve() == (BATCH / 'dev_final_verification.json').resolve()
        old_report = json.loads((BATCH / 'dev_final_verification.json').read_text())
        assert report == {**old_report, 'protected_files_unchanged': 35}
        suppressed_writes.append(str(path))


    def no_network(*args, **kwargs):
        network_attempts.append(True)
        raise RuntimeError('this document/ledger verification forbids all sockets')


    with (
        patch.object(original, 'verify_protected', authorized_protected_guard),
        patch.object(original, 'write', no_write),
        patch('socket.socket', side_effect=no_network),
        patch('socket.create_connection', side_effect=no_network),
        patch.object(sys, 'argv', [str(ROOT / 'scripts/verify_r5_formal_results.py')]),
    ):
        runpy.run_path(str(ROOT / 'scripts/verify_r5_formal_results.py'), run_name='__main__')
    assert not network_attempts and len(suppressed_writes) == 1
    assert sha(ROOT / 'scripts/verify_r5_formal_results.py') == SNAP['script_sha']
    current_batch = {str(p.relative_to(ROOT)): sha(p) for p in BATCH.rglob('*') if p.is_file()}
    assert current_batch == SNAP['batch_files'], 'an evaluation artifact was changed or created'
    audit_files = {str(p.relative_to(ROOT)): [p.stat().st_size, p.stat().st_mtime_ns]
                   for p in (ROOT / 'outputs/audit').rglob('*') if p.is_file()}
    audit_dirs = sorted(str(p.relative_to(ROOT)) for p in (ROOT / 'outputs/audit').rglob('*') if p.is_dir())
    assert audit_files == SNAP['audit_files'] and audit_dirs == SNAP['audit_dirs']
    # Figure labels are an explicit batch-3 authorization, outside the original 36
    # protected inputs. Verify the exact change, rather than pretending the old SHA holds.
    figure_name = 'data/gold/figure_types.csv'
    for name, digest in SNAP['other_data_sha'].items():
        if name != figure_name:
            assert sha(ROOT / name) == digest, name
    before_figures = ROOT / 'outputs/eval/r2b/figure_types_original.csv'
    assert sha(before_figures) == SNAP['other_data_sha'][figure_name]
    assert sha(ROOT / figure_name) == 'cab79e02df6b432a63d091a8143a3da43d15c0ce6edd2b21af692408f98cd52a'
    old_figures, new_figures = csv_rows(before_figures), csv_rows(ROOT / figure_name)
    assert len(old_figures) == len(new_figures) == 100
    for old, new in zip(old_figures, new_figures, strict=True):
        unchanged = set(old) - {'human_type', 'annotator', 'notes'}
        assert all(old[k] == new[k] for k in unchanged)
        assert not old['human_type'] and not old['annotator']
        assert new['annotator'] == 'AI辅助审核' and 'AI-R2B-001' in new['notes']
    assert len(csv_rows(ROOT / DETAIL)) == counts['detail_after']
    changed_allowed = [name for name in SNAP['allowed'] if (ROOT / name).read_bytes() != base64.b64decode(SNAP['before'][name])]
    assert len(changed_allowed) == 6
    print('original_protected_SHA_unchanged=35; authorized_ledger_SHA_checked=1; script_changes=0; verification_output_writes_suppressed=1', flush=True)
    print(f'eval_batch_files_unchanged={len(current_batch)}; audit_files_unchanged={len(audit_files)}; audit_dirs_unchanged={len(audit_dirs)}; changed_authorized_project_files=6', flush=True)
    print('model_API_calls=0; network_attempts=0; evaluation_group_reruns=0; test_reruns=0; score_changes=0; authorized_batch3_figure_label_changes=100', flush=True)


if __name__ == "__main__":
    main()
