"""queue_mineru.select: screen-label / family filters and the family ordering."""

from __future__ import annotations

from backend.infrastructure.ingestion.corpus.registry import RegistryEntry
from scripts.queue_mineru import select


def _entry(paper_id: str, *, family: str, label: str = "cathode_research", status: str = "", primary: bool = True):
    return RegistryEntry(
        paper_id=paper_id,
        sha256=f"sha-{paper_id}",
        file_name=f"{paper_id}.pdf",
        paths=[f"data/raw/papers/{paper_id}.pdf"],
        screen_label=label,
        screen_family=family,
        parse_status=status,
        duplicate_of=None if primary else "P0001",
    )


def _entries() -> dict[str, RegistryEntry]:
    rows = [
        _entry("P0001", family="layered_oxide"),
        _entry("P0002", family="layered_oxide", status="done"),
        _entry("P0003", family="polyanion"),
        _entry("P0004", family="pba"),
        _entry("P0005", family="layered_oxide", label="review"),
        _entry("P0006", family="layered_oxide", primary=False),
        _entry("P0007", family="unknown"),
    ]
    return {row.paper_id: row for row in rows}


def test_select_without_family_keeps_every_eligible_entry() -> None:
    picked = select(_entries(), {"cathode_research"}, 0)
    assert [e.paper_id for e in picked] == ["P0004", "P0003", "P0001", "P0007"]


def test_select_family_filter_keeps_only_requested_family() -> None:
    picked = select(_entries(), {"cathode_research"}, 0, {"layered_oxide"})
    assert [e.paper_id for e in picked] == ["P0001"]


def test_select_family_filter_accepts_several_families() -> None:
    picked = select(_entries(), {"cathode_research"}, 0, {"polyanion", "pba"})
    assert [e.paper_id for e in picked] == ["P0004", "P0003"]


def test_select_family_filter_still_excludes_done_review_and_duplicates() -> None:
    picked = select(_entries(), {"cathode_research"}, 0, {"layered_oxide"})
    assert "P0002" not in {e.paper_id for e in picked}  # already parsed
    assert "P0005" not in {e.paper_id for e in picked}  # review
    assert "P0006" not in {e.paper_id for e in picked}  # duplicate copy


def test_select_empty_family_set_is_treated_as_no_filter() -> None:
    assert select(_entries(), {"cathode_research"}, 0, set()) == select(_entries(), {"cathode_research"}, 0)


def test_select_limit_applies_after_family_filter() -> None:
    entries = {**_entries(), "P0008": _entry("P0008", family="layered_oxide")}
    picked = select(entries, {"cathode_research"}, 1, {"layered_oxide"})
    assert [e.paper_id for e in picked] == ["P0001"]
