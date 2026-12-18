"""Synchronous graph-query tool: Text2Cypher first, parameterized template as fallback
(plan v2, R4). Implements ``GraphQueryPort`` for the research workflow."""

from __future__ import annotations

import asyncio
import math
import re
import threading
from contextvars import copy_context
from decimal import Decimal, InvalidOperation
from typing import Any

from backend.domain.query_intent import requests_graph_statistics
from backend.infrastructure.diagnostics import report_degradation
from backend.infrastructure.ingestion.text_normalization import normalize_scientific_text
from backend.infrastructure.tools.cypher_guard import guard_cypher
from backend.infrastructure.tools.graph_statistics import attest_fixed_query_statistics
from backend.infrastructure.tools.query_templates import TEMPLATES, render_parameters
from backend.infrastructure.tools.text2cypher import GraphReader, Text2Cypher
from backend.workflows.research.nodes.graph_query import GraphQueryResult

_PROPERTY_HINTS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("capacity_retention", re.compile(r"retention|保持率|衰减", re.IGNORECASE)),
    ("initial_coulombic_efficiency", re.compile(r"coulombic|库仑|ICE\b", re.IGNORECASE)),
    ("energy_density", re.compile(r"energy density|能量密度", re.IGNORECASE)),
    ("diffusion_coefficient", re.compile(r"diffusion|扩散", re.IGNORECASE)),
    ("specific_capacity", re.compile(r"capacit(?:y|ies)|容量|mAh", re.IGNORECASE)),
    ("average_voltage", re.compile(r"average voltage|平均电压|voltage|电压", re.IGNORECASE)),
)
_FAMILY_HINTS = (
    ("layered_oxide", re.compile(r"layered|层状|\bP2\b|\bO3\b", re.IGNORECASE)),
    ("polyanion", re.compile(r"polyanion|聚阴离子|NASICON|phosphate|磷酸", re.IGNORECASE)),
    ("pba", re.compile(r"prussian|普鲁士|\bPBA", re.IGNORECASE)),
)
_NUM = r"[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
_NUMBER = re.compile(rf"(?<![A-Za-z0-9.+-]){_NUM}")
_RATE = re.compile(rf"(?<![A-Za-z0-9.+-])({_NUM})\s*(C)(?![A-Za-z0-9_/])", re.IGNORECASE)
_DENSITY = re.compile(rf"(?<![A-Za-z0-9.+-])({_NUM})\s*(mA/g)(?![A-Za-z0-9_/])", re.IGNORECASE)
_WINDOW = re.compile(
    rf"(?<![A-Za-z0-9.+-])({_NUM})\s*(V)?\s*(?:-|~|～|to|and|至|到)\s*({_NUM})\s*(V)\b",
    re.IGNORECASE,
)
_CYCLES = re.compile(r"(?<![A-Za-z0-9.+-])([-+]?\d+)\s*(?:cycles?\b|次(?:循环)?)", re.IGNORECASE)
_STRUCTURE = re.compile(r"(?<![A-Za-z0-9])(O3|P2)(?![A-Za-z0-9])", re.IGNORECASE)
_THRESHOLD = re.compile(
    rf"(?P<operator>>=|≥|>|at\s+least|not\s+less\s+than|more\s+than|greater\s+than|"
    rf"above|over|exceeds?|不低于|至少|超过|高于|大于)\s*(?P<value>{_NUM})"
    r"\s*(?:(?P<unit>mAh/g|Wh/kg|cm2/s|%|V)(?![A-Za-z0-9_/]))?",
    re.IGNORECASE,
)
_UNIT_BY_PROPERTY = {
    "specific_capacity": "mAh/g",
    "capacity_retention": "%",
    "initial_coulombic_efficiency": "%",
    "average_voltage": "V",
    "energy_density": "Wh/kg",
    "diffusion_coefficient": "cm2/s",
}
_UNSUPPORTED = re.compile(
    r"temperature|°|温度|室温|doped|doping|掺杂|coated|coating|包覆|"
    r"compare|versus|\bvs\b|difference|差值|比较|"
    r"\bnot\b(?!\s+less\s+than)|except|excluding|without|排除|不含|不是|"
    r"below|(?<!not )less\s+than|at\s+most|[<≤]|(?<!不)低于|不高于|至多",
    re.IGNORECASE,
)
_BY_FAMILY = re.compile(
    r"各(?:个)?(?:材料)?(?:家族|体系)|按(?:材料)?(?:家族|体系)|\b(?:per|by|each|all)\s+(?:material\s+)?famil(?:y|ies)\b|\bfamily\s+statistics\b",
    re.IGNORECASE,
)
_SOURCE_LOOKUP = re.compile(
    r'^In\s+(?:the paper titled\s+)?[“\"](?P<title>[^”\"]+)[”\"],\s*'
    r'(?P<request>.+?)\?$', re.IGNORECASE,
)
_SAMPLE_LOOKUP = re.compile(
    r'(?:what specific capacity|what capacity|what capacity retention|what average voltage|'
    r'what is the absolute difference in reported specific capacity)\s+'
    r'(?:is reported )?for\s+(?:the sample\s+|sample\s+)?(?P<sample>.+?)\s+'
    r'(?P<conditions>at\s+.+|between the measurement\s+.+)', re.IGNORECASE,
)
_TEMPERATURE = re.compile(rf'({_NUM})\s*°C\b')


def source_record_fallback(question: str) -> tuple[str, dict[str, object]] | None:
    """Represent one source/sample request without importing benchmark IDs or answers.

    Only the explicit numeric-condition grammar is accepted. A missing graph condition
    is not a wildcard. Comparisons return the two source measurements, not an
    unattested derived value. Sequence words (e.g. returning) remain unsupported.
    """
    # The evaluator appends an output contract after the actual question. Never parse
    # units/numbers in that contract as requested experimental conditions.
    text = normalize_scientific_text(question.split('\n', 1)[0], case_sensitive_units=True)
    # Descriptive sentences after '?' may themselves impose an unsupported scope.
    parts = text.split('?', 1)
    if len(parts) != 2:
        return None
    tail = parts[1].strip()
    if tail and tail != 'Compare the two reported measurements; do not infer a causal effect.':
        return None
    source = _SOURCE_LOOKUP.fullmatch(parts[0] + '?')
    if not source:
        return None
    request = _SAMPLE_LOOKUP.fullmatch(source['request'])
    if not request:
        return None
    sample = request['sample'].strip()
    if not sample or re.search(r'\b(?:except|excluding|without|under|above|at|for)\b', sample, re.I):
        return None
    prop = next((name for name, pattern in _PROPERTY_HINTS if pattern.search(source['request'])), None)
    if prop is None:
        return None
    condition_text = request['conditions']
    if condition_text.startswith('between the measurement '):
        clauses = condition_text[len('between the measurement '):].split(' and the measurement ')
        if len(clauses) != 2:
            return None
    else:
        clauses = [condition_text]
    parsed = []
    keys = ('c_rate', 'current_density_mA_g', 'voltage_low_V', 'voltage_high_V', 'cycle_number', 'temperature_C')
    for clause in clauses:
        parameters: dict[str, object] = dict.fromkeys(keys)
        residual = clause
        try:
            for pattern, field in ((_TEMPERATURE, 'temperature_C'), (_RATE, 'c_rate'),
                                   (_DENSITY, 'current_density_mA_g'), (_CYCLES, 'cycle_number')):
                matches = list(pattern.finditer(residual))
                if len(matches) > 1:
                    return None
                if matches:
                    match = matches[0]
                    if field in {'c_rate', 'current_density_mA_g'} and match[2] != {'c_rate': 'C', 'current_density_mA_g': 'mA/g'}[field]:
                        return None
                    value = _finite_number(match[1], nonnegative=field != 'temperature_C')
                    if field == 'cycle_number':
                        if value != int(value) or value > 2**63 - 1:
                            return None
                        value = int(value)
                    parameters[field] = value
                    residual = residual[:match.start()] + ' ' + residual[match.end():]
            windows = list(_WINDOW.finditer(residual))
            if len(windows) > 1:
                return None
            if windows:
                match = windows[0]
                if any(unit != 'V' for unit in (match[2], match[4]) if unit is not None):
                    return None
                low, high = (_finite_number(match[i], nonnegative=True) for i in (1, 3))
                if low >= high:
                    return None
                parameters.update(voltage_low_V=low, voltage_high_V=high)
                residual = residual[:match.start()] + ' ' + residual[match.end():]
        except UnsupportedTemplateQuery:
            return None
        residual = re.sub(r'\b(?:at|between|and|after)\b|[\s,()]', '', residual, flags=re.I)
        if residual or not any(v is not None for v in parameters.values()):
            return None
        parsed.append(parameters)
    title = source['title'].lower()
    return 'source_record_lookup', render_parameters(
        'source_record_lookup', property=prop, sample=sample.replace(' ', '').lower(),
        paper_title=title, conditions=parsed,
    )


def statistics_fallback(text: str) -> tuple[str, dict[str, object]]:
    if not _BY_FAMILY.search(text) or _UNSUPPORTED.search(text):
        raise UnsupportedTemplateQuery("unsupported statistics scope or condition")
    if re.search(
        r"\d|电压窗口|倍率|循环|温度|条件|掺杂|包覆|\b(?:rate|cycles?|temperature|conditions?|window|doped|coated|top)\b",
        text,
        re.IGNORECASE,
    ):
        raise UnsupportedTemplateQuery(
            "conditioned statistics require a separate supported contract"
        )
    if re.search(
        r"材料数|论文数|唯一|独立样品|\b(?:unique|distinct|papers?|publications?)\b",
        text,
        re.IGNORECASE,
    ):
        raise UnsupportedTemplateQuery("statistics count measurement records only")
    if any(pattern.search(text) for _, pattern in _FAMILY_HINTS):
        raise UnsupportedTemplateQuery("statistics do not apply a family subset filter")
    props = {name for name, pattern in _PROPERTY_HINTS if pattern.search(text)}
    if "capacity_retention" in props:
        props.discard("specific_capacity")  # capacity retention also matches capacity
    if len(props) != 1:
        raise UnsupportedTemplateQuery("statistics require exactly one recognized property")
    residual = _BY_FAMILY.sub(" ", text)
    residual = re.sub(
        r"specific\s+capacity|capacity\s+retention|initial\s+coulombic\s+efficiency|coulombic\s+efficiency|"
        r"average\s+voltage|energy\s+density|diffusion\s+coefficient|capacity|retention|voltage|"
        r"初始库仑效率|库仑效率|容量保持率|比容量|保持率|平均电压|电压|容量|能量密度|扩散系数",
        " ",
        residual,
        flags=re.IGNORECASE,
    )
    residual = re.sub(
        r"\b(?:count|mean|min|minimum|max|maximum|statistics|average|number|measurements?|records?|"
        r"are|is|of|the|and|for|in|our|graph|snapshot|what|give|show|report|compute|please|all|dataset|bound|how|many)\b"
        r"|记录总数|测量记录|记录数|记录|数量|均值|平均值|最小值|最大值|统计|汇总|图谱|请|给出|计算|的|和|与|以及|及",
        " ",
        residual,
        flags=re.IGNORECASE,
    )
    if re.sub(r"[\s,，、.。:：;；?？()（）]+", "", residual):
        raise UnsupportedTemplateQuery(
            "statistics request contains an unrepresented restriction or operation"
        )
    return "family_statistics", render_parameters("family_statistics", property=props.pop())


class UnsupportedTemplateQuery(ValueError):
    """A fallback cannot represent all requested conditions without broadening them."""


def _finite_number(raw: str, *, nonnegative: bool = False) -> float:
    """Keep an explicit sign and reject overflow/underflow instead of changing a filter."""
    try:
        exact = Decimal(raw)
        value = float(exact)
    except (InvalidOperation, ValueError, OverflowError) as error:
        raise UnsupportedTemplateQuery("invalid numeric literal") from error
    if not math.isfinite(value) or (value == 0 and exact != 0):
        raise UnsupportedTemplateQuery("numeric literal is not representable")
    if nonnegative and value < 0:
        raise UnsupportedTemplateQuery("negative measurement condition")
    return value


def run_sync(coroutine: Any) -> Any:
    """Run a coroutine from sync code, even inside an already running event loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coroutine)
    box: dict[str, Any] = {}

    def _target() -> None:
        try:
            box["value"] = asyncio.run(coroutine)
        except BaseException as error:  # noqa: BLE001 - re-raised in the caller thread
            box["error"] = error

    caller_context = copy_context()
    thread = threading.Thread(target=lambda: caller_context.run(_target))
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box["value"]


def template_fallback(question: str) -> tuple[str, dict[str, object]]:
    """Translate a bounded set of filters, refusing conditions the templates cannot express.

    Supports a property lower bound, one exact C-rate/current density, an exact voltage
    window, exact cycle count (or an explicit minimum), and O3/P2 structure. Temperature,
    doping, material-specific and comparative questions need Text2Cypher; falling back
    to a broad top-materials query for those would silently change the question.
    """
    text = normalize_scientific_text(question, case_sensitive_units=True)
    lookup = source_record_fallback(question)
    if lookup is not None:
        return lookup
    if requests_graph_statistics(text):
        return statistics_fallback(text)
    if _UNSUPPORTED.search(text) or re.search(r"(?<![A-Za-z])(?:Na|Li)[A-Za-z0-9()./·+-]*\d", text):
        raise UnsupportedTemplateQuery(
            "unsupported temperature, material, modification or comparison"
        )
    if any(word not in {"PBA", "SIB"} for word in re.findall(r"\b[A-Z]{2,}\b", text)):
        raise UnsupportedTemplateQuery("unresolved material abbreviation")
    prop = next((name for name, pattern in _PROPERTY_HINTS if pattern.search(text)), None)
    if prop is None:
        raise UnsupportedTemplateQuery("property not recognized")
    parameters: dict[str, object] = {
        "property": prop,
        "family": next((name for name, pattern in _FAMILY_HINTS if pattern.search(text)), None),
    }
    consumed: list[tuple[int, int]] = []

    def overlaps(span: tuple[int, int]) -> bool:
        return any(start < span[1] and span[0] < end for start, end in consumed)

    for pattern, key in (
        (_RATE, "c_rate"),
        (_DENSITY, "current_density_mA_g"),
        (_CYCLES, "cycle_number"),
    ):
        matches = list(pattern.finditer(text))
        if len(matches) > 1:
            raise UnsupportedTemplateQuery(f"multiple {key} conditions")
        if matches:
            match = matches[0]
            if (
                key != "cycle_number"
                and match.group(2) != {"c_rate": "C", "current_density_mA_g": "mA/g"}[key]
            ):
                raise UnsupportedTemplateQuery("condition unit must have its canonical case")
            if key == "cycle_number":
                try:
                    value = int(match.group(1))
                except ValueError as error:
                    raise UnsupportedTemplateQuery("invalid cycle count") from error
                if not 0 <= value <= 2**63 - 1:
                    raise UnsupportedTemplateQuery("cycle count outside graph integer range")
            else:
                value = _finite_number(match.group(1), nonnegative=True)
            prefix = text[: match.start()]
            minimum = re.search(r"(?:at\s+least|不低于|至少|≥|>=)\s*$", prefix, re.IGNORECASE)
            if minimum and key == "cycle_number":
                key = "min_cycles"
            elif re.search(
                r"(?:[><≥≤]|above|over|under|at\s+least|more\s+than|至少|超过|高于)\s*$",
                prefix,
                re.IGNORECASE,
            ):
                raise UnsupportedTemplateQuery("a condition inequality is not an exact condition")
            parameters[key] = value
            consumed.append(match.span())
    windows = list(_WINDOW.finditer(text))
    if len(windows) > 1:
        raise UnsupportedTemplateQuery("multiple voltage windows")
    if windows:
        window = windows[0]
        if any(unit != "V" for unit in (window.group(2), window.group(4)) if unit is not None):
            raise UnsupportedTemplateQuery("voltage unit must have its canonical case")
        low, high = (_finite_number(window.group(index), nonnegative=True) for index in (1, 3))
        if low >= high:
            raise UnsupportedTemplateQuery("voltage window is not increasing")
        parameters.update(voltage_low_V=low, voltage_high_V=high)
        consumed.append(windows[0].span())
    structures = {match.group(1).upper() for match in _STRUCTURE.finditer(text)}
    if len(structures) > 1:
        raise UnsupportedTemplateQuery("multiple structures")
    if structures:
        parameters["structure_type"] = structures.pop()
    if any(
        value.upper() not in {"O3", "P2"}
        for value in re.findall(
            r"(?<![A-Za-z0-9])([OP]\d+)(?![A-Za-z0-9])",
            text,
            re.IGNORECASE,
        )
    ):
        raise UnsupportedTemplateQuery("unsupported structure")
    bounds = [match for match in _THRESHOLD.finditer(text) if not overlaps(match.span("value"))]
    if len(bounds) > 1:
        raise UnsupportedTemplateQuery("multiple property bounds")
    if bounds:
        match = bounds[0]
        unit = match.group("unit")
        if unit and unit != _UNIT_BY_PROPERTY[prop]:
            raise UnsupportedTemplateQuery("bound unit does not match requested property")
        tail = text[match.end() :].lstrip()
        if unit and re.match(r"[/·*^]", tail):
            raise UnsupportedTemplateQuery("unsupported compound bound unit")
        next_word = re.match(r"[A-Za-zµμΩ/%][A-Za-z0-9µμΩ/%.*^_-]*", tail)
        if (
            not unit
            and next_word
            and next_word.group().lower()
            not in {
                "at",
                "after",
                "over",
                "with",
                "between",
                "under",
                "and",
                "for",
                "in",
                "from",
            }
        ):
            raise UnsupportedTemplateQuery("unrecognized explicit bound unit")
        parameters["min_value"] = _finite_number(match.group("value"))
        parameters["min_value_inclusive"] = bool(
            re.fullmatch(
                r">=|≥|at\s+least|not\s+less\s+than|不低于|至少",
                match.group("operator"),
                re.IGNORECASE,
            )
        )
        consumed.append(match.span())
    limit = re.search(r"\btop\s*(\d+)\b|前\s*(\d+)", text, re.IGNORECASE)
    if limit:
        parameters["limit"] = int(limit.group(1) or limit.group(2))
        consumed.append(limit.span())
    if any(not overlaps(match.span()) for match in _NUMBER.finditer(text)):
        raise UnsupportedTemplateQuery("unrecognized numeric condition")
    residual = "".join(
        " " if overlaps((index, index + 1)) else char for index, char in enumerate(text)
    )
    if re.search(r"\d", _STRUCTURE.sub("", residual)):
        raise UnsupportedTemplateQuery("malformed or unrecognized numeric condition")
    if prop == "average_voltage":
        residual = re.sub(
            r"average\s+voltage|voltage|平均电压|电压", "", residual, flags=re.IGNORECASE
        )
    if parameters.get("current_density_mA_g") is not None:
        residual = re.sub(r"current\s+density|电流密度", "", residual, flags=re.IGNORECASE)
    if re.search(
        r"\b(?:voltage|rates?|cycles?|current|conditions?|pressure)\b|电压|倍率|循环|条件|压力",
        residual,
        re.IGNORECASE,
    ):
        raise UnsupportedTemplateQuery("unrecognized qualitative condition")
    if bounds:
        parameters.setdefault("limit", 100)
        return "filter_by_value_and_condition", render_parameters(
            "filter_by_value_and_condition",
            **parameters,
        )
    parameters.setdefault("limit", 10)
    return "top_materials", render_parameters("top_materials", **parameters)


class GraphQueryTool:
    def __init__(self, text2cypher: Text2Cypher | None, reader: GraphReader) -> None:
        self._text2cypher = text2cypher
        self._reader = reader

    def query(self, question: str) -> GraphQueryResult:
        lookup = source_record_fallback(question)
        if lookup is not None:
            name, parameters = lookup
            guarded = guard_cypher(TEMPLATES[name].cypher, trusted_parameters=True)
            rows = self._reader.read(guarded.cypher, parameters)
            return GraphQueryResult('ok' if rows else 'empty', rows, guarded.cypher, f'template:{name}')
        statistics = requests_graph_statistics(question)
        if statistics:
            try:
                name, parameters = template_fallback(question)
            except UnsupportedTemplateQuery:
                # Do not send an unsupported aggregation request to the model: it may
                # silently drop a condition or statistic that the fixed contract lacks.
                return GraphQueryResult("unsupported", method="template:unsupported_statistics")
            if name != "family_statistics":
                return GraphQueryResult("unsupported", method="template:unsupported_statistics")
            template = TEMPLATES[name]
            guarded = guard_cypher(template.cypher, trusted_parameters=True)
            try:
                rows = self._reader.read(guarded.cypher, parameters)
                aggregates = attest_fixed_query_statistics(rows) if rows else []
                if any(item["property"] != parameters["property"] for item in aggregates):
                    raise ValueError("aggregate_property_differs_from_request")
            except Exception as error:  # noqa: BLE001 - malformed results must not enter the answer
                report_degradation("graph_statistics", "aggregate_validation_failed", error)
                return GraphQueryResult("failed", method=f"template:{name}")
            return GraphQueryResult(
                "ok" if rows else "empty",
                rows,
                guarded.cypher,
                f"template:{name}",
                aggregate_attestations=aggregates,
            )

        if self._text2cypher is not None:
            result = run_sync(self._text2cypher.run(question))
            if (
                result.status == "ok"
                and result.rows
                and (
                    not requests_graph_statistics(question)
                    or all("aggregate_schema" in row for row in result.rows)
                )
            ):
                return GraphQueryResult("ok", result.rows, result.cypher, "text2cypher")
            if result.status in {"error", "rejected"}:
                report_degradation("text2cypher", result.status)
        if not statistics:
            try:
                name, parameters = template_fallback(question)
            except UnsupportedTemplateQuery:
                return GraphQueryResult("unsupported", method="template:unsupported")
        template = TEMPLATES[name]
        guarded = guard_cypher(template.cypher, trusted_parameters=True)
        rows = self._reader.read(guarded.cypher, parameters)
        return GraphQueryResult("ok" if rows else "empty", rows, guarded.cypher, f"template:{name}")
