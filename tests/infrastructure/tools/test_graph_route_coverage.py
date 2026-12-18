"""Route grammar must bind every constraint, without a model or benchmark answers."""
from types import SimpleNamespace

import pytest

from backend.infrastructure.tools.graph_tool import (
    GraphQueryTool,
    UnsupportedTemplateQuery,
    source_record_fallback,
    template_fallback,
)
from backend.infrastructure.tools.query_templates import TEMPLATES


def test_comparison_with_temperature_returns_source_rows_not_a_difference():
    q = ('In “Carbon coating study”, what is the absolute difference in reported specific capacity '
         'for Coated-X between the measurement at 0.1C, between 2 and 4 V, at 30 °C '
         'and the measurement at 20C, between 2 and 4 V, at 30 °C? '
         'Compare the two reported measurements; do not infer a causal effect.')
    name, params = source_record_fallback(q)
    assert params['sample'] == 'coated-x'
    assert [c['temperature_C'] for c in params['conditions']] == [30., 30.]
    assert [c['c_rate'] for c in params['conditions']] == [.1, 20.]
    rows = [{'measurement_id': 'one', 'value': 148.8}, {'measurement_id': 'two', 'value': 90.1}]
    reader = SimpleNamespace(read=lambda cypher, *a, **k:
                             [{'paper_id': 'P1', 'material_id': 'M1'}]
                             if 'RETURN DISTINCT' in cypher else rows)
    result = GraphQueryTool(None, reader).query(q)
    assert result.rows == rows
    assert result.method == f'template:{name}'
    assert 'abs(' not in TEMPLATES[name].cypher.lower()
    assert 'difference' not in TEMPLATES[name].cypher.lower()


def test_reverse_publication_lookup_binds_value_unit_and_conditions():
    name, params = template_fallback(
        'Which publication reports a capacity retention of 82 % for γ=1 '
        '(at 1C, between 2.75 and 3.8 V, after 100 cycles)? '
        'Give the publication and cite the supporting evidence.')
    assert name == 'publication_by_measurement'
    assert params['value'] == 82 and params['unit'] == '%'
    assert params['conditions'][0]['c_rate'] == 1
    assert params['conditions'][0]['cycle_number'] == 100
    assert params['value_tolerance'] <= .000001
    assert 'publication_id' in TEMPLATES[name].cypher


def test_missing_rate_and_partially_parsed_condition_are_not_routed():
    for condition in ['between 2 and 4 V', 'at 1C, between 2 and 4 V, at high temperature',
                      'at 1C under 3 bar', 'at 1C after at least 50 cycles']:
        assert source_record_fallback(
            f'In “Source study”, what specific capacity is reported for sample S2 {condition}?') is None


def test_title_and_material_modification_words_do_not_act_as_solver_filters():
    name, params = template_fallback(
        'In “Doped and Coated Materials: A comparison study”, '
        'what energy density is reported for the sample Ti-doped coated NFM '
        'at 1C, between 2 and 4 V, at 25 °C?')
    assert name == 'source_record_lookup'
    assert params['sample'] == 'ti-dopedcoatednfm'
    assert params['conditions'][0]['temperature_C'] == 25
    with pytest.raises(UnsupportedTemplateQuery):
        template_fallback('Which Ti-doped cathodes exceed 150 mAh/g at 1C?')


def test_material_alias_resolution_is_scoped_to_paper_and_rejects_multiple_candidates():
    from backend.infrastructure.tools.record_lookup import MaterialAliasIndex

    nodes = [
        {'id': 'p1', '_label': 'Publication', '_key': 'P1', 'title': 'One study'},
        {'id': 'p2', '_label': 'Publication', '_key': 'P2', 'title': 'Other study'},
        {'id': 'm1', '_label': 'Material', '_key': 'M1', 'label': 'Alpha', 'mentions': ['ABC']},
        {'id': 'm2', '_label': 'Material', '_key': 'M2', 'label': 'Beta', 'mentions': ['ABC']},
        {'id': 'x1', '_label': 'Measurement', 'paper_id': 'P1'},
        {'id': 'x2', '_label': 'Measurement', 'paper_id': 'P2'},
    ]
    edges = [{'source': 'm1', 'relation': 'HAS_MEASUREMENT', 'target': 'x1'},
             {'source': 'm2', 'relation': 'HAS_MEASUREMENT', 'target': 'x2'}]
    index = MaterialAliasIndex(nodes, edges)
    assert index.resolve('abc', 'one study') == [{'paper_id': 'P1', 'material_id': 'M1'}]
    assert index.resolve('missing', 'one study') == []
    nodes[-1]['paper_id'] = 'P1'
    index = MaterialAliasIndex(nodes, edges)
    with pytest.raises(UnsupportedTemplateQuery, match='ambiguous'):
        index.resolve('abc', 'one study')


def test_corpus_formula_lookup_binds_literal_not_abbreviation_expansion():
    name, params = template_fallback(
        'Using evidence available in the parsed literature corpus, what specific capacity '
        'does Na3Xe2(PO4)3 deliver at 0.1C between 1.5 and 4.5 V?')
    assert name == 'corpus_record_lookup'
    assert params['sample'] == 'na3xe2(po4)3'
    assert params['conditions'][0]['voltage_high_V'] == 4.5
    assert 'm.mentions' not in TEMPLATES[name].cypher.split('OPTIONAL MATCH', 1)[0]


def test_cycle_only_and_full_cell_material_are_not_swallowed_by_condition_parser():
    name, params = template_fallback(
        'In “Source study”, what capacity retention is reported for the sample X||HC full cell after 200 cycles?')
    assert name == 'source_record_lookup'
    assert params['sample'] == 'x||hcfullcell'
    assert params['conditions'][0]['cycle_number'] == 200


def test_returning_point_is_bound_to_evidence_quote_not_silently_dropped():
    name, params = template_fallback(
        'In “Source study”, what is the absolute difference in reported specific capacity '
        'for X between the measurement at 0.1C, at 30 °C and the measurement at 20C, at 30 °C? '
        'Use the point after returning to 0.1C for the first measurement.')
    assert name == 'source_record_comparison'
    assert params['conditions'][0]['returning_rate'] == .1
    assert params['conditions'][1]['returning_rate'] is None
    assert 'support.quote' in TEMPLATES[name].cypher


def test_title_whitespace_and_case_do_not_change_material_scope():
    from backend.infrastructure.tools.record_lookup import MaterialAliasIndex

    index = MaterialAliasIndex([
        {'id': 'p', '_label': 'Publication', '_key': 'P1', 'title': 'Coating of an\u00a0iron cathode'},
        {'id': 'm', '_label': 'Material', '_key': 'M1', 'label': 'NFM'},
        {'id': 'x', '_label': 'Measurement', 'paper_id': 'P1'},
    ], [{'source': 'm', 'relation': 'HAS_MEASUREMENT', 'target': 'x'}])
    assert index.resolve('NFM', 'coating of an iron cathode') == [{'paper_id': 'P1', 'material_id': 'M1'}]


def test_multiline_unrecognized_conditions_must_not_disappear():
    # Only the evaluator's known output contract may follow a question; free-text
    # experimental restrictions on another line remain part of the request.
    question = 'In “Study”, what capacity is reported for sample S2 at 1C?\nOnly use measurements at 70 °C.'
    assert source_record_fallback(question) is None


def test_one_missing_comparison_clause_does_not_count_as_exact(tmp_path):
    import importlib.util
    import sys
    from pathlib import Path

    from backend.infrastructure.tools.record_lookup import MaterialAliasIndex

    path = Path(__file__).resolve().parents[3] / 'scripts/check_r5_graph_lookup.py'
    spec = importlib.util.spec_from_file_location('route_condition_check', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    index = MaterialAliasIndex([
        {'id': 'p', '_label': 'Publication', '_key': 'P1', 'title': 'Study'},
        {'id': 'm', '_label': 'Material', '_key': 'M1', 'label': 'S2'},
        {'id': 'x', '_label': 'Measurement', 'paper_id': 'P1'},
    ], [{'source': 'm', 'relation': 'HAS_MEASUREMENT', 'target': 'x'}])
    q = ('In “Study”, what is the absolute difference in reported specific capacity for S2 '
         'between the measurement at 0.1C, at 30 °C and the measurement at 20C, at 30 °C?')
    first = {'measurement_id': 'one', 'material_id': 'M1', 'paper_id': 'P1', 'paper_title': 'Study',
             'property': 'specific_capacity', 'c_rate': .1, 'temperature_C': 30}
    assert module.conditions_stated_match(q, [first], index) is False
    assert module.conditions_stated_match(q, [first, {**first, 'measurement_id': 'two', 'c_rate': 20}], index)
    assert module.conditions_stated_match(q, [first, {**first, 'measurement_id': 'two', 'c_rate': 20, 'temperature_C': None}], index) is False


def test_stated_conditions_match_is_not_answer_value_match(tmp_path):
    import importlib.util
    import sys
    from pathlib import Path

    from backend.infrastructure.tools.record_lookup import MaterialAliasIndex

    path = Path(__file__).resolve().parents[3] / 'scripts/check_r5_graph_lookup.py'
    spec = importlib.util.spec_from_file_location('route_value_check', path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    index = MaterialAliasIndex([
        {'id': 'p', '_label': 'Publication', '_key': 'P1', 'title': 'Study'},
        {'id': 'm', '_label': 'Material', '_key': 'M1', 'label': 'S2'},
        {'id': 'x', '_label': 'Measurement', 'paper_id': 'P1'},
    ], [{'source': 'm', 'relation': 'HAS_MEASUREMENT', 'target': 'x'}])
    q = 'In “Study”, what capacity is reported for sample S2 at 1C between 2 and 4 V?'
    row = {'measurement_id': 'm50', 'material_id': 'M1', 'paper_id': 'P1', 'paper_title': 'Study',
           'property': 'specific_capacity', 'value': 45, 'unit': 'mAh/g', 'c_rate': 1,
           'voltage_low_V': 2, 'voltage_high_V': 4, 'cycle_number': 50}
    assert module.conditions_stated_match(q, [row], index)
    assert module.answer_value_match([row], 90, 'mAh/g', .02) is False
    assert module.answer_value_match([{'value': 91.8, 'unit': 'mAh/g'}], 90, 'mAh/g', .02)
    assert module.answer_value_match([{'value': 91.8001, 'unit': 'mAh/g'}], 90, 'mAh/g', .02) is False
    assert module.answer_value_match([{'value': 90, 'unit': '%'}], 90, 'mAh/g', .02) is False
    assert module.answer_value_match([], None, None, .02) is None


def test_only_exact_evaluator_format_suffix_is_ignored():
    from backend.infrastructure.eval.qa_runner import _question_for_system

    q = 'In “Study”, what capacity is reported for sample S2 at 1C?'
    formatted = _question_for_system(SimpleNamespace(question=q, answer_format='numeric_record'))
    assert source_record_fallback(formatted)[1]['conditions'][0]['c_rate'] == 1
    assert source_record_fallback(formatted + ' Only use 70 °C measurements.') is None


def test_reverse_publication_tolerance_is_an_exact_value_filter():
    name, params = template_fallback(
        'Which publication reports a specific capacity of 130.2 mAh/g for MnHCF '
        '(at 1C, at 30 °C)?')
    assert params['value'] == 130.2
    assert params['conditions'][0]['temperature_C'] == 30
    assert 'abs(x.value - $value) <= $value_tolerance' in TEMPLATES[name].cypher
    with pytest.raises(UnsupportedTemplateQuery):
        template_fallback(
            'Which publication reports a specific capacity of 130.2 Wh/kg for MnHCF (at 1C)?')


def test_merged_material_mentions_cannot_leak_from_another_paper():
    from backend.infrastructure.tools.record_lookup import MaterialAliasIndex

    nodes = [
        {'id': 'p1', '_label': 'Publication', '_key': 'P1', 'title': 'Study One'},
        {'id': 'p2', '_label': 'Publication', '_key': 'P2', 'title': 'Study Two'},
        {'id': 'm', '_label': 'Material', '_key': 'M', 'label': 'NaMnO2',
         'mentions': ['Local-One', 'Local-Two']},
        {'id': 'x1', '_label': 'Measurement', 'paper_id': 'P1'},
        {'id': 'x2', '_label': 'Measurement', 'paper_id': 'P2'},
        {'id': 'e1', '_label': 'Evidence', 'quotes': ['Local-One delivers 100 mAh/g']},
        {'id': 'e2', '_label': 'Evidence', 'quotes': ['Local-Two delivers 90 mAh/g']},
    ]
    edges = [{'source': 'm', 'relation': 'HAS_MEASUREMENT', 'target': f'x{i}'} for i in [1, 2]]
    edges += [{'source': f'x{i}', 'relation': 'SUPPORTED_BY', 'target': f'e{i}'} for i in [1, 2]]
    index = MaterialAliasIndex(nodes, edges)
    assert index.resolve('Local-One', 'Study One') == [{'paper_id': 'P1', 'material_id': 'M'}]
    assert index.resolve('Local-One', 'Study Two') == []


def test_reverse_lookup_does_not_choose_between_different_materials_in_different_papers():
    from backend.infrastructure.tools.record_lookup import validate_alias_candidates

    with pytest.raises(UnsupportedTemplateQuery, match='ambiguous'):
        validate_alias_candidates([
            {'paper_id': 'P1', 'material_id': 'M1'},
            {'paper_id': 'P2', 'material_id': 'M2'},
        ], reverse=True)


def test_explicit_list_routes_each_title_material_condition_without_computing_ranks():
    from backend.infrastructure.tools.record_lookup import parse_lookup

    question = (
        'Rank these three explicitly listed reported specific-capacity measurements from highest to lowest: '
        'X (at 0.2C, between 1.5 and 4.4 V; paper “First coated study”); '
        'Y (at 0.1C, between 2 and 4.2 V, after 1 cycle; paper “Second study”); '
        'Z (at 0.1C, between 2 and 4.5 V, at 25 °C; paper “Third study”). '
        'Rank only these entries, without claiming they are the best in the entire corpus.')
    name, params = parse_lookup(question)
    assert name == 'listed_record_lookup'
    assert len(params['entries']) == 3
    assert params['entries'][0]['paper_title'] == 'first coated study'
    assert params['entries'][2]['condition']['temperature_C'] == 25
    assert 'ORDER BY value' not in TEMPLATES[name].cypher
    assert 'RETURN' in TEMPLATES[name].cypher
