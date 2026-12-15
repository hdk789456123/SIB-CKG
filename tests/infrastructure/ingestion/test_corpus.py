from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from backend.infrastructure.ingestion.corpus import registry as registry_module
from backend.infrastructure.ingestion.corpus.bibliography import (
    load_bibliography,
    parse_ris,
    parse_scopus_csv,
    parse_wos_plaintext,
    parse_wos_tabdelimited,
)
from backend.infrastructure.ingestion.corpus.identifiers import (
    extract_dois,
    is_plausible_doi,
    normalize_doi,
    title_similarity,
)
from backend.infrastructure.ingestion.corpus.registry import (
    RegistryEntry,
    assign_paper_ids,
    load_registry,
    mark_duplicates,
    register_pdfs,
    save_registry,
)
from backend.infrastructure.ingestion.corpus.screening import (
    apply_llm_payload,
    rule_screen,
    screen_entries,
)

# ── identifiers ───────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("https://doi.org/10.1016/j.ensm.2021.01.001", "10.1016/j.ensm.2021.01.001"),
        ("doi: 10.1002/AENM.202003456.", "10.1002/aenm.202003456"),
        ("10.1149/1945-7111/abf96eReceived 3 May", "10.1149/1945-7111/abf96e"),
        # truncated by a PDF line break -> rejected instead of creating false duplicates
        ("10.1016/j.isci", None),
        ("10.1149/1945-7111/", None),
        ("10.2109/jcersj2", None),
        ("no doi here", None),
    ],
)
def test_normalize_doi(raw: str, expected: str | None) -> None:
    assert normalize_doi(raw) == expected


def test_extract_dois_repairs_line_breaks() -> None:
    text = "https://doi.org/10.1149/1945-7111/\nabf96e\nother 10.1016/j.isci.\n2020.100898 end"
    assert extract_dois(text) == ["10.1149/1945-7111/abf96e", "10.1016/j.isci.2020.100898"]


def test_is_plausible_doi() -> None:
    assert is_plausible_doi("10.1039/d0ee01234a")
    assert not is_plausible_doi("10.1039/")


def test_title_similarity_ignores_case_and_punctuation() -> None:
    assert title_similarity("P2-Type Na0.67MnO2: A Study", "p2 type na0 67mno2 a study") == 1.0
    assert title_similarity("Layered oxide cathodes", "Prussian blue analogues") < 0.6


# ── bibliography ──────────────────────────────────────────────────────────────

WOS_PLAIN = """FN Clarivate Analytics Web of Science
VR 1.0
PT J
AU Wang, A
   Li, B
TI High-voltage P2-type layered oxide
   cathode for sodium-ion batteries
SO ADVANCED ENERGY MATERIALS
DT Article
PY 2023
DI 10.1002/aenm.202300001
ER

PT J
TI Prussian blue analogues: a review
DT Review
PY 2021
DI 10.1016/j.ensm.2021.000002
ER
EF
"""


def test_parse_wos_plaintext_handles_continuation_lines() -> None:
    records = parse_wos_plaintext(WOS_PLAIN)
    assert len(records) == 2
    assert records[0].title == "High-voltage P2-type layered oxide cathode for sodium-ion batteries"
    assert records[0].authors == "Wang, A; Li, B"
    assert records[0].year == 2023 and records[0].doi == "10.1002/aenm.202300001"
    assert records[1].is_review


def test_parse_other_formats() -> None:
    tab = "PT\tAU\tTI\tSO\tDT\tPY\tDI\nJ\tX\tNASICON cathode\tJ\tArticle\t2020\t10.1039/d0ta012345\n"
    assert parse_wos_tabdelimited(tab)[0].doi == "10.1039/d0ta012345"
    ris = "TY  - JOUR\nTI  - Na3V2(PO4)3 cathode\nDO  - 10.1016/j.cej.2022.123456\nPY  - 2022\nER  - \n"
    assert parse_ris(ris)[0].year == 2022
    scopus = 'Authors,Title,Year,Source title,DOI,Document Type\nX,"PBA cathode",2024,J,10.1021/acsami.4c012345,Article\n'
    assert parse_scopus_csv(scopus)[0].title == "PBA cathode"


def test_load_bibliography_detects_format(tmp_path: Path) -> None:
    path = tmp_path / "savedrecs.txt"
    path.write_text(WOS_PLAIN, encoding="utf-8")
    records = load_bibliography(path)
    assert len(records) == 2 and records[0].source_file == "savedrecs.txt"


# ── registry ──────────────────────────────────────────────────────────────────


def _entry(paper_id: str, sha: str, **kwargs: object) -> RegistryEntry:
    return RegistryEntry(paper_id=paper_id, sha256=sha, file_name=f"{sha}.pdf", **kwargs)  # type: ignore[arg-type]


def test_register_dedupes_identical_content_and_keeps_legacy_ids(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        registry_module,
        "read_pdf_identity",
        lambda path: {"title": "T " + path.stem, "title_source": "metadata", "dois": [], "first_text": "", "page_count": 5},
    )
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.pdf").write_bytes(b"%PDF same")
    (tmp_path / "a" / "copy.pdf").write_bytes(b"%PDF same")
    (tmp_path / "a" / "y.pdf").write_bytes(b"%PDF other")
    pdfs = registry_module.discover_pdfs([tmp_path / "a"])
    same_sha = registry_module.sha256_file(tmp_path / "a" / "x.pdf")
    manifest = {"files": {"k": {"sha256": same_sha, "data_id": "P007_x-abc", "status": "done", "output_md": ""}}}
    entries: dict[str, RegistryEntry] = {}
    counters = register_pdfs(entries, pdfs, root=tmp_path, manifest=manifest)
    assert counters["new"] == 2 and len(entries) == 2
    assert entries[same_sha].paper_id == "P007" and len(entries[same_sha].paths) == 2
    assert assign_paper_ids(entries) == 1
    assert {e.paper_id for e in entries.values()} == {"P007", "P0101"}
    # incremental: nothing new on a second pass
    assert register_pdfs(entries, pdfs, root=tmp_path)["new"] == 0


def test_mark_duplicates_by_doi_with_title_safety_net_and_by_title() -> None:
    entries = {
        "a": _entry("P0101", "a", doi="10.1000/abc12345", title="Sodium cathode study one", parse_status="done"),
        "b": _entry("P0102", "b", doi="10.1000/abc12345", title="Sodium cathode study one", page_count=9),
        # same (mis-extracted) DOI but a completely different paper -> not a duplicate
        "c": _entry("P0103", "c", doi="10.1000/abc12345", title="Hard carbon anode electrolyte additives"),
        "d": _entry("P0104", "d", title="Enhanced cycling stability of P2-type Na0.67Ni0.33Mn0.67O2 via Ti doping"),
        "e": _entry("P0105", "e", title="Enhanced cycling stability of P2-type Na0.67Ni0.33Mn0.67O2 via Ti-doping."),
    }
    counters = mark_duplicates(entries)
    assert entries["b"].duplicate_of == "P0101"  # parsed copy is kept
    assert entries["c"].duplicate_of is None and counters["doi_conflict"] == 1
    assert {entries["d"].duplicate_of, entries["e"].duplicate_of} == {None, "P0104"}


def test_registry_round_trip(tmp_path: Path) -> None:
    path = tmp_path / "registry.jsonl"
    save_registry({"a": _entry("P0101", "a", title="x")}, path)
    assert load_registry(path)["a"].title == "x"


# ── screening ─────────────────────────────────────────────────────────────────


def test_rule_screen_only_decides_explicit_review_titles() -> None:
    assert rule_screen(_entry("P1", "1", title="Recent advances in NASICON cathodes"))[0] == "review"  # type: ignore[index]
    # body-text review wording is left to the LLM (side-bars caused false positives)
    assert rule_screen(_entry("P1", "1", title="Core-shell FePO4 cathode", first_text="In this review")) is None
    assert rule_screen(_entry("P1", "1", title="A2CoPO4F (A = Li, Na) fluoride phosphates")) is None


def test_apply_llm_payload_validates_labels() -> None:
    entry = _entry("P1", "1")
    assert not apply_llm_payload(entry, {"label": "maybe"}, "llm")
    assert apply_llm_payload(entry, {"label": "cathode_research", "family": "weird", "confidence": 3}, "llm")
    assert entry.screen_family == "unknown" and entry.screen_confidence == 1.0


class _FakeBackend:
    def __init__(self) -> None:
        self.calls = 0

    async def complete(self, messages: list[dict[str, str]]) -> tuple[str, dict[str, int]]:
        self.calls += 1
        label = "off_topic" if "anode" in messages[-1]["content"] else "cathode_research"
        return json.dumps({"label": label, "family": "pba", "confidence": 0.9, "reason": "r"}), {"prompt_tokens": 10}


def test_screen_entries_uses_rules_then_llm() -> None:
    entries = [
        _entry("P1", "1", title="A review of PBA cathodes"),
        _entry("P2", "2", title="Hard carbon anode"),
        _entry("P3", "3", title="Low-defect PBA cathode"),
    ]
    backend = _FakeBackend()
    stats = asyncio.run(screen_entries(entries, backend, model="m"))
    assert [e.screen_label for e in entries] == ["review", "off_topic", "cathode_research"]
    assert stats.rule_review == 1 and backend.calls == 2
