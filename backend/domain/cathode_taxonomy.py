from __future__ import annotations

CATHODE_FAMILY_ALIASES = {
    "layered oxide": ("layered oxide", "layered oxides", "p2-type", "o3-type", "层状氧化物"),
    "polyanionic compound": (
        "polyanion",
        "polyanionic",
        "nasicon",
        "phosphate",
        "pyrophosphate",
        "olivine",
        "聚阴离子",
    ),
    "prussian blue analog": ("prussian blue", "pba", "hexacyanoferrate", "普鲁士蓝"),
}

SHARED_VISUAL_TRACEABILITY_HINTS = ("figure", "图")
VISUAL_QUERY_HINTS = ("曲线", "充放电", "dQ/dV", "CV", "峰位")
TRACEABILITY_HINTS = ("证据", "出处", "来源", "页", "page", "table", "表")
