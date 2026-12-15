from __future__ import annotations

import importlib

import pytest

from backend.infrastructure.ingestion.llm_extraction.router import route_paper


def _candidate():
    return importlib.import_module("backend.infrastructure.ingestion.llm_extraction.section_routing")


@pytest.mark.parametrize("heading", ["Acknowledgements", "Acknowledgments", "Conflict of interest", "Conflicts of Interest"])
def test_front_administrative_section_does_not_hide_abstract_or_results(heading):
    markdown = f"""# Study

## {heading}

Funding note mentions a synthetic 999 mAh/g and must not become evidence.

## Abstract

The NVP sample delivers 118 mAh/g at 1C.

## Results

After 100 cycles, capacity retention is 90%.

## References

Excluded citation with 777 mAh/g.
"""
    assert route_paper("P1", markdown).chunks == []  # preserve frozen legacy semantics
    result = _candidate().route_paper_v2("P1", markdown)
    text = "\n".join(chunk.text for chunk in result.chunks)
    assert "118 mAh/g" in text and "100 cycles" in text
    assert "999" not in text and "777" not in text
    assert "118 mAh/g" in result.context.abstract


def test_deeper_abstract_heading_resumes_after_front_acknowledgements():
    text = "# Acknowledgements\n\nFunding.\n\n## Abstract\n\nNVP delivers 118 mAh/g."
    assert "118" in _candidate().route_paper_v2("P1", text).chunks[0].text


def test_nested_admin_subsection_stays_excluded_until_next_body_section():
    text = """# Study

## Acknowledgements

Funding.

### Grant details

This fake grant figure is 999 mAh/g.

## Results

NVP delivers 118 mAh/g.
"""
    result = _candidate().route_paper_v2("P1", text)
    assert [chunk.text for chunk in result.chunks] == ["NVP delivers 118 mAh/g."]


@pytest.mark.parametrize("reference", ["References", "7. References", "Bibliography", "References and notes"])
def test_terminal_references_are_not_selected_even_with_performance_numbers(reference):
    text = f"# Results\n\nNVP delivers 118 mAh/g.\n\n## {reference}\n\nCited work reports 777 mAh/g.\n\n# Appendix\n\n999 mAh/g."
    result = _candidate().route_paper_v2("P1", text)
    assert [chunk.text for chunk in result.chunks] == ["NVP delivers 118 mAh/g."]


def test_midpaper_acknowledgements_remove_only_their_section():
    text = "# Results\n\nNVP delivers 118 mAh/g.\n\n## Acknowledgements\n\nGrant 999 mAh/g.\n\n## Discussion\n\nRetention reaches 90% after 100 cycles."
    result = _candidate().route_paper_v2("P1", text)
    assert len(result.chunks) == 2
    assert all("999" not in chunk.text for chunk in result.chunks)


def test_reference_word_in_body_or_different_heading_is_preserved():
    text = "## References to prior mechanisms\n\nUsing a reference electrode, NVP delivers 118 mAh/g."
    assert "118" in _candidate().route_paper_v2("P1", text).chunks[0].text


def test_terminal_admin_is_excluded_and_unrelated_body_matches_legacy():
    text = "# Results\n\nNVP delivers 118 mAh/g.\n\n## Acknowledgements\n\nGrant details."
    old, new = route_paper("P1", text), _candidate().route_paper_v2("P1", text)
    assert old == new


def test_filter_records_exact_half_open_source_ranges():
    text = "# Acknowledgments\n\nGrant.\n\n# Results\n\n118 mAh/g.\n\n# References\n\nRef."
    result = _candidate().filter_sections(text)
    pieces = []
    start = 0
    for item in result.exclusions:
        assert 0 <= item.start < item.end <= len(text)
        pieces.append(text[start:item.start])
        start = item.end
    pieces.append(text[start:])
    assert result.text == "".join(pieces)
    assert result.policy_version == "section_aware_v2"
    assert [item.reason for item in result.exclusions] == ["administrative_section", "terminal_references"]


def test_whitespace_empty_and_unheaded_text_remain_supported():
    module = _candidate()
    for text in ("", "\n\n", "NVP delivers 118 mAh/g."):
        assert module.route_paper_v2("P1", text) == route_paper("P1", text)


@pytest.mark.parametrize("section", ["Declaration of competing interest", "References", "6. References"])
def test_detached_figure_and_table_after_back_matter_remain_evidence(section):
    text = f"""# Results

NVP delivers 118 mAh/g.

## {section}

Excluded prose or bibliographic citation with 999 mAh/g.

![panel](image.png)
Fig. 6. Cycling retains 90% after 100 cycles.

Table 2. NVP rate performance.

<table><tr><td>Rate</td><td>Capacity</td></tr>

<tr><td>1C</td><td>118 mAh/g</td></tr></table>

More excluded prose with 777 mAh/g.
"""
    result = _candidate().route_paper_v2("P1", text)
    texts = "\n".join(chunk.text for chunk in result.chunks)
    assert "Cycling retains 90%" in texts
    assert "| 1C | 118 mAh/g |" in texts
    assert "999" not in texts and "777" not in texts
    filtered = _candidate().filter_sections(text)
    assert filtered.preserved_floats
    for item in filtered.preserved_floats:
        assert text[item.start:item.end].strip()


@pytest.mark.parametrize("panel", ["(f)", "h"])
def test_panel_label_and_image_do_not_hide_detached_caption(panel):
    text = f"# Results\n\n118 mAh/g.\n\n## Declaration of competing interest\n\nNone.\n\n{panel}  \n![](panel.png)  \nFig. 8. Retains 90% after 100 cycles.\n\n## References\n\nCitation."
    before = route_paper("P1", text)
    after = _candidate().route_paper_v2("P1", text)
    assert any(chunk.text == "Fig. 8. Retains 90% after 100 cycles." for chunk in before.chunks)
    assert any(chunk.text == "Fig. 8. Retains 90% after 100 cycles." for chunk in after.chunks)
