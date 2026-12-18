from types import SimpleNamespace

import pytest

from backend.infrastructure.tools.graph_tool import GraphQueryTool, template_fallback
from backend.infrastructure.tools.query_templates import TEMPLATES


@pytest.mark.parametrize(
    'question,sample,conditions',
    [
        ('In the paper titled “Source study”, what specific capacity is reported for the sample γ=1 at 1C, between 2.75 and 4.2 V?',
         'γ=1', [{'c_rate': 1, 'voltage_low_V': 2.75, 'voltage_high_V': 4.2}]),
        ('In “Source study”, what is the absolute difference in reported specific capacity for Sample-X between the measurement at 0.1C, between 2 and 4 V, at 30 °C and the measurement at 20C, between 2 and 4 V, at 30 °C? Compare the two reported measurements; do not infer a causal effect.',
         'sample-x', [{'c_rate': 0.1, 'voltage_low_V': 2, 'voltage_high_V': 4, 'temperature_C': 30},
                      {'c_rate': 20, 'voltage_low_V': 2, 'voltage_high_V': 4, 'temperature_C': 30}]),
        ('In “Source study”, what specific capacity is reported for sample S2 at 1C, between 2.75 and 3.8 V, after 100 cycles?',
         's2', [{'c_rate': 1, 'voltage_low_V': 2.75, 'voltage_high_V': 3.8, 'cycle_number': 100}]),
    ],
)
def test_source_record_template_preserves_every_requested_condition(question, sample, conditions):
    name, parameters = template_fallback(question)
    assert name == 'source_record_lookup'
    assert parameters['sample'] == sample
    assert parameters['paper_title'] == 'source study'
    assert parameters['property'] == 'specific_capacity'
    assert len(parameters['conditions']) == len(conditions)
    for actual, wanted in zip(parameters['conditions'], conditions, strict=True):
        assert {k: v for k, v in actual.items() if v is not None} == wanted
    predicate = TEMPLATES[name].cypher.split('OPTIONAL MATCH', 1)[0]
    assert 'x.material_mention' not in predicate
    assert 'm.mentions' in predicate
    assert '(m:Material)-[:HAS_MEASUREMENT]->(x:Measurement' in predicate
    assert 'x.temperature_C = condition.temperature_C' in TEMPLATES[name].cypher


def test_precise_lookup_precedes_llm_and_never_relabels_an_empty_result():
    def model_must_not_run(_):
        raise AssertionError('a supported precise lookup must use its parameterized contract')

    reader = SimpleNamespace(read=lambda cypher, *a, **k:
                             [{'paper_id': 'P1', 'material_id': 'M1'}]
                             if 'RETURN DISTINCT' in cypher else [])
    model = SimpleNamespace(run=model_must_not_run)
    result = GraphQueryTool(model, reader).query(
        'In “Source study”, what capacity is reported for sample S2 at 1C?'
    )
    assert result.status == 'empty' and not result.rows
    assert result.method == 'template:source_record_lookup'


@pytest.mark.parametrize('suffix', [
    'at high temperature', 'under 3 bar', 'after at least 50 cycles',
    'between 1C and 5C', 'at 1c', 'at 100 A/g',
    'after returning to 0.1C', 'except sample S3',
])
def test_record_lookup_refuses_unrepresented_constraints(suffix):
    reader = SimpleNamespace(read=lambda *a, **k: pytest.fail('must not broaden lookup'))
    result = GraphQueryTool(None, reader).query(
        f'In “Source study”, what capacity is reported for sample S2 {suffix}?'
    )
    assert result.status == 'unsupported'
