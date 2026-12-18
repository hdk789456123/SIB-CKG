"""Formal reporting retains paired denominators, missing groups and dual sensitivity scopes."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    'r5_formal_reporting', Path(__file__).resolve().parents[3] / 'scripts/report_r5_formal.py',
)
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def test_holm_retains_prespecified_family_including_unexecuted_comparisons():
    adjusted = report.holm([.01, None, .04, .03])
    assert adjusted[0] == pytest.approx(.04)
    assert adjusted[1] is None
    assert adjusted[2] == pytest.approx(.09)
    assert adjusted[3] == pytest.approx(.09)


def test_mechanism_removed_from_quality_but_not_executed_count_in_both_scopes():
    task = {'name': 's4', 'key': 'main_s4', 'split': 'test'}
    items = [{'id': 'a', 'category': 'numeric', 'scientific_ambiguity': False},
             {'id': 'b', 'category': 'numeric', 'scientific_ambiguity': True},
             {'id': 'c', 'category': 'mechanism', 'scientific_ambiguity': False}]
    results = [SimpleNamespace(item_id=k, correct=k != 'a', error='boom' if k == 'a' else '',
                               scores={'scored': True}) for k in ('a', 'b', 'c')]
    all_rows = report.quality(task, 'all', items, results)
    clean = report.quality(task, 'exclude_ambiguity', items, results)
    assert (all_rows['executed_n'], all_rows['quantitative_n'], all_rows['correct']) == (3, 2, 1)
    assert all_rows['accuracy'] == .5 and all_rows['errors'] == 1
    assert all_rows['errors_scope'] == 'quantitative_only' and all_rows['executed_errors'] == 1
    assert (clean['executed_n'], clean['quantitative_n'], clean['correct']) == (2, 1, 0)
    assert clean['accuracy'] == 0


def test_unexecuted_group_has_unknown_accuracy_not_zero():
    task = {'name': 's4', 'key': 'main_s4', 'split': 'test'}
    items = [{'id': 'a', 'category': 'numeric', 'scientific_ambiguity': False}]
    result = report.quality(task, 'all', items, None)
    assert result['status'] == '未运行' and result['accuracy'] is None
    assert result['planned_quantitative_n'] == 1 and result['quantitative_n'] is None


def test_paired_missing_group_is_unexecuted_and_not_a_p_value_of_one():
    tasks = {'s0': {'key': 'main_s0'}, 's4': {'key': 'main_s4'}}
    result = report.paired('s0', 's4', 'all', 'main', tasks, {}, {})
    assert result['p_value'] is None and result['paired_n'] is None
    assert result['status'] == '未运行'


def test_paired_keeps_failures_and_removes_mechanism_and_ambiguity_consistently():
    tasks = {'s0': {'key': 'main_s0'}, 's4': {'key': 'main_s4'}}
    items = [{'id': key, 'category': 'mechanism' if key == 'c' else 'numeric',
              'scientific_ambiguity': key == 'b'} for key in ('a', 'b', 'c')]
    def results(values):
        return [SimpleNamespace(item_id=key, correct=value, item_content_sha256=key,
                                system_prompt_sha256=key, benchmark_contract_sha256='contract')
                for key, value in zip(('a', 'b', 'c'), values, strict=True)]
    loaded = {'main_s0': results([False, True, False]),
              'main_s4': results([True, False, True])}
    full = report.paired('s0', 's4', 'all', 'main', tasks, loaded, {'main_s0': items})
    clean = report.paired('s0', 's4', 'exclude_ambiguity', 'main', tasks, loaded, {'main_s0': items})
    assert (full['paired_n'], full['only_a'], full['only_b']) == (2, 1, 1)
    assert full['accuracy_diff_a_minus_b'] == 0 and full['failed_pairs_discarded'] == 0
    assert (clean['paired_n'], clean['only_a'], clean['only_b']) == (1, 0, 1)
    assert clean['accuracy_diff_a_minus_b'] == -1
    assert clean['diff_ci95_low'] == clean['diff_ci95_high'] == -1
    loaded['main_s4'][0].system_prompt_sha256 = 'different'
    with pytest.raises(AssertionError):
        report.paired('s0', 's4', 'all', 'main', tasks, loaded, {'main_s0': items})
