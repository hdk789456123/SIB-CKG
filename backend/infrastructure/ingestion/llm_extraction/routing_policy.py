"""Explicit offline routing versions; legacy extraction defaults are unchanged."""

from __future__ import annotations

from dataclasses import dataclass

from backend.infrastructure.ingestion.llm_extraction.router import (
    RoutingResult,
    _route_body,
    strip_back_matter,
)
from backend.infrastructure.ingestion.llm_extraction.section_routing import (
    FilteredPaper,
    filter_sections,
)
from backend.infrastructure.ingestion.llm_extraction.unit_markup import (
    UnitReplacement,
    rewrite_html_units,
)

ROUTING_POLICIES = ("legacy_v1", "section_aware_v2", "section_units_v3")


@dataclass(frozen=True)
class PreparedRoutingInput:
    text: str
    policy: str
    sections: FilteredPaper | None = None
    unit_replacements: tuple[UnitReplacement, ...] = ()

    def route(self, paper_id: str, *, title: str = "") -> RoutingResult:
        return _route_body(paper_id, self.text, title=title)


def prepare_routing_input(markdown: str, *, policy: str) -> PreparedRoutingInput:
    if policy == "legacy_v1":
        return PreparedRoutingInput(strip_back_matter(markdown), policy)
    if policy not in ROUTING_POLICIES:
        raise ValueError(f"unknown routing policy: {policy}")
    sections = filter_sections(markdown)
    if policy == "section_aware_v2":
        return PreparedRoutingInput(sections.text, policy, sections)
    units = rewrite_html_units(sections.text)
    return PreparedRoutingInput(units.text, policy, sections, units.replacements)


def route_with_policy(paper_id: str, markdown: str, *, policy: str, title: str = "") -> RoutingResult:
    return prepare_routing_input(markdown, policy=policy).route(paper_id, title=title)
