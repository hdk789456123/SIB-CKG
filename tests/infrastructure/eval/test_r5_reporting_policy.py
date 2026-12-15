"""Qualitative mechanism cases never enter rates or paired hypothesis tests."""
import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import SystemAnswer, compare, run_benchmark, summarize


def test_qualitative_cases_are_excluded_from_all_accuracy_denominators():
    items = [BenchmarkItem(id='A1', category='numeric', question='capacity?', expected_value=100),
             BenchmarkItem(id='C1', category='mechanism', question='why?', rubric=['phase'])]
    class Good:
        name = 'a'
        def answer(self, question): return SystemAnswer('100 mAh/g' if 'capacity' in question else 'unsupported')
    class Other:
        name = 'b'
        def answer(self, question): return SystemAnswer('0 mAh/g' if 'capacity' in question else 'phase')
    a, b = run_benchmark(items, Good()), run_benchmark(items, Other())
    summary = summarize(items, a, qualitative_categories={'mechanism'})
    assert summary['n'] == 2 and summary['quantitative_n'] == 1
    assert summary['accuracy'] == 1 and summary['scored_accuracy'] == 1
    assert summary['by_category']['mechanism'] == {'n': 1, 'reporting': 'qualitative_only'}
    comparison = compare(a, b, qualitative_categories={'mechanism'})
    assert comparison['paired_n'] == 1 and comparison['only_a'] == 1 and comparison['only_b'] == 0
    assert comparison['executed_paired_n'] == 2 and comparison['qualitative_excluded_n'] == 1
    with pytest.raises(ValueError):
        compare(a, list(reversed(b)), qualitative_categories={'mechanism'})
