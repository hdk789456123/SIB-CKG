from copy import deepcopy

from backend.infrastructure.graph.condition_backfill import backfill_graph, voltage_windows


def test_only_explicit_windows_not_voltage_platforms_or_cutoff_comparisons():
    for quote, expected in [
        ('cycled in a voltage window of 2.75–4.2 V', [(2.75, 4.2)]),
        ('tested between 2 V and 4.0 V', [(2., 4.)]),
        ('voltage range of 3.8-2.75 V', [(2.75, 3.8)]),
        ('charge cut-off voltage from 4.3 to 4.5 V', []),
        ('average discharge voltages of 3.61 and 3.77 V', []),
        ('voltage plateau from 3.9 V to 3.3 V', []),
        ('the discharge midpoint voltage decreased from an initial 4 to 3.2 V after 20 charge-discharge cycles', []),
        ('average discharge voltage decreases from 3.09 to 2.74 V after 200 cycles', []),
        ('midpoint discharge voltage decreasing from 3.62 to 3.56 V after 100 cycles', []),
        ('discharge potential shows a decrease from 4.07 to 2.87 V during the first 10 cycles', []),
    ]:
        assert [(w['low'], w['high']) for w in voltage_windows(quote)] == expected


def test_only_null_fields_are_changed_and_conflict_never_fills_partner():
    nodes = {'m': {'id': 'm', '_label': 'Measurement', '_key': 'm', 'property': 'specific_capacity',
                   'voltage_low_V': 2., 'voltage_high_V': None},
             'e': {'id': 'e', '_label': 'Evidence', 'quotes': ['voltage window 2–4 V']}}
    edges = [{'source': 'm', 'relation': 'SUPPORTED_BY', 'target': 'e',
              'quote': 'voltage window 2–4 V'}]
    original = deepcopy(nodes)
    output, log = backfill_graph(nodes, edges)
    assert nodes == original
    assert output['m']['voltage_high_V'] == 4.
    assert log[0]['disposition'] == '采纳'
    nodes['m']['voltage_low_V'] = 2.5
    output, log = backfill_graph(nodes, edges)
    assert output == nodes and log[0]['conflict']
    assert log[0]['disposition'] == '保留原值并写理由'


def test_unrelated_evidence_quote_and_ambiguous_windows_are_not_inherited():
    nodes = {'m': {'id': 'm', '_label': 'Measurement', '_key': 'm', 'property': 'specific_capacity'},
             'e': {'id': 'e', '_label': 'Evidence', 'quotes': ['capacity 100 mAh/g', 'voltage window 2–4 V']}}
    edges = [{'source': 'm', 'relation': 'SUPPORTED_BY', 'target': 'e', 'quote': 'capacity 100 mAh/g'}]
    output, log = backfill_graph(nodes, edges)
    assert output == nodes and not log
    edges[0]['quote'] = 'tested between 2 and 4 V and between 2 and 4.5 V'
    output, log = backfill_graph(nodes, edges)
    assert output == nodes and log[0]['reason'] == 'multiple_windows'


def test_disagreeing_support_edges_are_one_conflict_and_order_independent():
    nodes = {'m': {'id': 'm', '_label': 'Measurement', '_key': 'm'},
             'e': {'id': 'e', '_label': 'Evidence'}, 'e2': {'id': 'e2', '_label': 'Evidence'}}
    edges = [{'source': 'm', 'relation': 'SUPPORTED_BY', 'target': e, 'quote': q} for e, q in
             [('e', 'voltage window 2–4 V'), ('e2', 'voltage window 2–4.5 V')]]
    output, log = backfill_graph(nodes, edges)
    assert output == nodes and len(log) == 1 and log[0]['conflict']
    assert backfill_graph(nodes, list(reversed(edges)))[0] == output


def test_unlocatable_quote_does_not_patch_anything():
    nodes = {'m': {'id': 'm', '_label': 'Measurement', '_key': 'm'},
             'e': {'id': 'e', '_label': 'Evidence'}}
    edges = [{'source': 'm', 'relation': 'SUPPORTED_BY', 'target': 'e',
              'quote': 'the voltage window was 2–4 V'}]
    output, log = backfill_graph(nodes, edges, locate=lambda *_: None)
    assert output == nodes and log[0]['disposition'] == '排除并写理由'


def test_reference_reproduction_checks_order_and_content_not_just_counts(tmp_path):
    from scripts.backfill_kg_conditions import check_reference, decision_bytes

    rows = [{'disposition': '采纳' if i < 3 else '保留原值并写理由', 'id': i} for i in range(838)]
    reference = tmp_path / 'backfill_decisions.jsonl'
    reference.write_bytes(decision_bytes(rows))
    assert check_reference(rows, reference)['line_equal'] == 838
    import pytest
    with pytest.raises(ValueError, match='first_differing_line=1'):
        check_reference([rows[1], rows[0], *rows[2:]], reference)
