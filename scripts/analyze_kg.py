"""Chapter-4 materials-science analyses over the built knowledge graph (plan v2, R3).

Reads ``data/kg/<version>/nodes.jsonl`` + ``edges.jsonl`` (from ``build_kg.py``) and
``data/processed/publication_years.jsonl``, then writes one PNG per analysis plus a
summary JSON. With ``--update-ledger``, it also appends rows in
``outputs/thesis/numbers.csv``. All figures land in
``outputs/figures/kg/<version>/``.

Analyses (plan v2 §R3, chapter 4):
1. Specific capacity vs average voltage per family (Ashby-style), coloured by year.
2. Dopant element vs capacity retention, controlled for cycle count and current density.
3. P2 vs O3 layered-oxide capacity distributions.
4. Upper cut-off voltage vs capacity / retention trade-off.
5. Synthesis method vs capacity; annual research trend.
6. Reported-value dispersion for the most-reported materials (the case for "conditional"
   measurements): one figure per top-k material canonical form.

Ledger updates require explicit ``--update-ledger``; the default leaves the thesis ledger
unchanged. No LLM calls; deterministic given the graph snapshot.

Usage:
    python scripts/analyze_kg.py --version v2.0
    python scripts/analyze_kg.py --version v2.0 --top-materials 4 --min-points 3
    python scripts/analyze_kg.py --version v2.0 --update-ledger
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.eval.ledger import append_numbers

KG_DIR = PROJECT_ROOT / "data/kg"
YEARS_PATH = PROJECT_ROOT / "data/processed/publication_years.jsonl"
FIG_BASE = PROJECT_ROOT / "outputs/figures/kg"
NUMBERS_CSV = PROJECT_ROOT / "outputs/thesis/numbers.csv"

FAMILY_STYLE = {
    "layered_oxide": {"color": "#1f77b4", "label": "layered oxide"},
    "polyanion": {"color": "#d62728", "label": "polyanion"},
    "pba": {"color": "#2ca02c", "label": "Prussian blue analogue"},
    "other": {"color": "#7f7f7f", "label": "other"},
    "other_oxide": {"color": "#9467bd", "label": "other oxide"},
    "unknown": {"color": "#c7c7c7", "label": "unknown"},
}


def _style(family: str) -> dict:
    return FAMILY_STYLE.get(family or "unknown", FAMILY_STYLE["unknown"])


def _load_graph(version: str) -> tuple[dict[str, dict], list[dict]]:
    kg = KG_DIR / version
    nodes: dict[str, dict] = {}
    for line in (kg / "nodes.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            node = json.loads(line)
            nodes[node["id"]] = node
    edges = [json.loads(line) for line in (kg / "edges.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    return nodes, edges


def _load_years() -> dict[str, int]:
    if not YEARS_PATH.exists():
        return {}
    out: dict[str, int] = {}
    for line in YEARS_PATH.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("year"):
            out[row["paper_id"]] = int(row["year"])
    return out


def _load_aliases() -> dict[str, str]:
    path = PROJECT_ROOT / "data/kg/aliases.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8-sig") as handle:
        return {row.get("alias", "").strip().lower(): (row.get("canonical") or "").strip()
                for row in csv.DictReader(handle)}


def measurement_frame(nodes: dict[str, dict], edges: list[dict]) -> object:
    """Join Measurement nodes to their Material / Evidence context as one pandas frame."""
    import pandas as pd

    material_of: dict[str, str] = {}
    modality_of: dict[str, str] = {}
    for edge in edges:
        if edge["relation"] == "HAS_MEASUREMENT":
            material_of[edge["target"]] = edge["source"]
        elif edge["relation"] == "SUPPORTED_BY":
            modality_of[edge["source"]] = str((nodes.get(edge["target"]) or {}).get("modality") or "")
    doped: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if edge["relation"] == "DOPED_WITH":
            doped[edge["source"]].add(edge["target"].split(":", 1)[-1])

    rows = []
    for node in nodes.values():
        if node.get("_label") != "Measurement":
            continue
        mat_id = material_of.get(node["id"], "")
        mat = nodes.get(mat_id, {})
        rows.append({
            "measurement_id": node["_key"],
            "paper_id": node.get("paper_id", ""),
            "material_id": mat_id,
            "material_label": mat.get("label", ""),
            "formula": mat.get("formula", ""),
            "canonical": mat.get("canonical", ""),
            "family": mat.get("family", "unknown"),
            "structure_type": mat.get("structure_type") or "",
            "mentions": " | ".join(mat.get("mentions") or []) if isinstance(mat.get("mentions"), list) else str(mat.get("mentions") or ""),
            "dopants": sorted(doped.get(mat_id, set())),
            "property": node.get("property", ""),
            "value": node.get("value"),
            "unit": node.get("unit", ""),
            "c_rate": node.get("c_rate"),
            "current_density_mA_g": node.get("current_density_mA_g"),
            "cycle_number": node.get("cycle_number"),
            "voltage_low_V": node.get("voltage_low_V"),
            "voltage_high_V": node.get("voltage_high_V"),
            "modality": modality_of.get(node["id"], ""),
        })
    return pd.DataFrame(rows)


def _record_numbers(key_rows: list[tuple[str, str]], source: str) -> None:
    append_numbers(
        NUMBERS_CSV,
        [{"metric": key, "value": value, "unit": "summary" if "n=" in value else "count"}
         for key, value in key_rows],
        source_command=f"scripts/analyze_kg.py --version {source.rsplit('/', 1)[-1]} --update-ledger",
        source_file=str(FIG_BASE / source.rsplit("/", 1)[-1] / "analysis_summary.json"),
        used_in="4 构效分析",
    )


def doping_summary(ret):
    """Compare dopants only within jointly observed cycle and current strata.

    C-rates stay in their own units: a universal conversion to mA/g would assume the
    same reference capacity for every material and silently mix different conditions.
    """
    grouped_columns = ["dopants", "cycle_band", "current_band", "median", "count"]
    if ret.empty:
        import pandas as pd

        return pd.DataFrame(columns=grouped_columns)
    frame = ret.copy()
    frame["cycle_band"] = frame["cycle_number"].map(
        lambda c: _band(c, [(0, 50), (50, 200), (200, 10**9)])
    )
    frame["current_band"] = [_current_band(row) for _, row in frame.iterrows()]
    frame = frame.dropna(subset=["cycle_band", "current_band"])
    frame = frame.explode("dopants").dropna(subset=["dopants"])
    return (frame.groupby(["dopants", "cycle_band", "current_band"])["value"]
            .agg(["median", "count"]).reset_index())


def _current_band(row) -> str | None:
    density = _numeric(row.get("current_density_mA_g"))
    if density is not None:
        band = _band(density, [(0, 20), (20, 100), (100, 1000), (1000, 10**9)])
        return f"mA/g:{band}" if band else None
    c_rate = _numeric(row.get("c_rate"))
    band = _band(c_rate, [(0, 0.2), (0.2, 1), (1, 5), (5, 10**9)])
    return f"C:{band}" if band else None


def _setup_matplotlib():
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def _safe_axis(frame, column):
    series = frame[column]
    numeric = series[series.notna()] if hasattr(series, "notna") else series
    try:
        return numeric.astype(float)
    except (ValueError, TypeError):
        return numeric


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", default="v2.0")
    parser.add_argument("--top-materials", type=int, default=3)
    parser.add_argument("--min-points", type=int, default=3, help="minimum reports for a material dispersion figure")
    parser.add_argument(
        "--update-ledger", action="store_true",
        help="append analysis counts to the thesis number ledger (default: leave it unchanged)",
    )
    args = parser.parse_args(argv)

    kg_dir = KG_DIR / args.version
    if not (kg_dir / "nodes.jsonl").exists():
        print(f"graph not built yet: {kg_dir}\nRun: python scripts/build_kg.py --version {args.version}")
        return 1
    nodes, edges = _load_graph(args.version)
    years = _load_years()
    _ = _load_aliases()  # reserved for future alias-based normalisation

    frame = measurement_frame(nodes, edges)
    if frame.empty:
        print("graph has no measurements; nothing to analyse")
        return 1
    frame["year"] = frame["paper_id"].map(years).astype("Int64")
    frame["family_label"] = frame["family"].map(lambda f: _style(f)["label"])

    out_dir = FIG_BASE / args.version
    out_dir.mkdir(parents=True, exist_ok=True)
    numbers: list[tuple[str, str]] = []
    summary: dict[str, object] = {"version": args.version, "figures": [], "figure_target": 8}
    plt = _setup_matplotlib()
    cap = frame[frame["property"] == "specific_capacity"]
    volt = frame[frame["property"] == "average_voltage"]
    ret = frame[frame["property"] == "capacity_retention"]

    # 1. capacity vs voltage coloured by year, marker shape by family (Ashby-style).
    volt_by_material = volt.groupby("material_id")["value"].median()
    cap_plot = cap.copy()
    cap_plot["avg_voltage"] = cap_plot["material_id"].map(volt_by_material)
    cap_plot = cap_plot[cap_plot["avg_voltage"].notna()]
    if not cap_plot.empty:
        figure, axis = plt.subplots(figsize=(7.6, 5.4))
        import matplotlib as _mpl
        cmap = _mpl.colormaps.get_cmap("plasma_r")
        year_vals = cap_plot["year"].dropna().astype(int)
        year_min = int(year_vals.min()) if len(year_vals) else 2020
        year_max = int(year_vals.max()) if len(year_vals) and year_vals.max() > year_min else year_min + 1
        markers = {"layered_oxide": "o", "polyanion": "s", "pba": "^", "other": "D", "unknown": "x"}
        for family, group in cap_plot.groupby("family"):
            style = _style(family)
            group_years = group["year"].fillna(year_min).astype(int)
            colors = cmap((group_years - year_min) / max(year_max - year_min, 1))
            axis.scatter(
                group["avg_voltage"].astype(float), group["value"].astype(float),
                s=28, alpha=0.80, c=colors, marker=markers.get(family, "o"),
                edgecolors="none", label=style["label"],
            )
        sm = _mpl.cm.ScalarMappable(cmap=cmap, norm=_mpl.colors.Normalize(year_min, year_max))
        sm.set_array([])
        figure.colorbar(sm, ax=axis, label="publication year")
        axis.set_xlabel("average voltage (V)")
        axis.set_ylabel("specific capacity (mAh/g)")
        axis.set_title("Capacity–voltage distribution by cathode family")
        axis.legend(frameon=False, fontsize=9)
        figure.tight_layout()
        path = out_dir / "fig1_capacity_vs_voltage.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        numbers.append((f"r3_fig1_points_{args.version}", str(len(cap_plot))))

    # 2. dopant vs retention, controlled for cycle band and current-density band.
    grouped = doping_summary(ret)
    if not grouped.empty:
        grouped.to_csv(out_dir / "doping_retention_strata.csv", index=False)
        cycle_order = [band for band in ("0-50", "50-200", ">200") if band in set(grouped["cycle_band"])]
        current_order = sorted(grouped["current_band"].unique())
        figure, axes = plt.subplots(len(cycle_order), 1, figsize=(11.0, 3.0 * len(cycle_order)),
                                    sharex=True, sharey=True, squeeze=False)
        order = sorted(grouped["dopants"].unique())
        colors = plt.get_cmap("tab10")
        handles = {}
        for panel, cycle_band in zip(axes[:, 0], cycle_order, strict=True):
            cycle_rows = grouped[grouped["cycle_band"] == cycle_band]
            for current_band, group in cycle_rows.groupby("current_band"):
                stats = group.set_index("dopants").reindex(order)
                index = current_order.index(current_band)
                offset = 0.5 * ((index + 0.5) / len(current_order) - 0.5)
                points = panel.scatter([i + offset for i in range(len(order))], stats["median"],
                                       s=10 + 6 * (stats["count"].fillna(0) ** 0.5), alpha=0.8,
                                       color=colors(index % 10), label=current_band)
                handles[current_band] = points
            panel.set_title(f"cycles {cycle_band}", loc="left", fontsize=10)
            panel.set_ylabel("retention (%)")
            panel.grid(axis="y", alpha=0.15)
        axes[-1, 0].set_xticks(range(len(order)), order, rotation=45, ha="right", fontsize=8)
        axes[-1, 0].set_xlabel("dopant element")
        figure.suptitle("Doping vs retention (cycle and current strata)")
        figure.legend([handles[name] for name in current_order], current_order,
                      title="reported current", loc="center left", bbox_to_anchor=(0.83, 0.5),
                      frameon=False, fontsize=9)
        figure.tight_layout(rect=(0, 0, 0.83, 0.97))
        path = out_dir / "fig2_doping_vs_retention.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        numbers.append((f"r3_fig2_dopant_rows_{args.version}", str(int(grouped["count"].sum()))))
        for _, row in grouped.iterrows():
            numbers.append((
                f"r3_retention_median_{row['dopants']}_cycles{row['cycle_band']}_current{row['current_band']}_{args.version}",
                f"{row['median']:.2f} (n={int(row['count'])})",
            ))

    # 3. P2 vs O3 layered oxide comparison.
    layered = cap[frame.loc[cap.index, "family"] == "layered_oxide"].copy()
    layered["structure"] = layered["structure_type"].map(_structure_bucket)
    layered = layered[layered["structure"].isin(["P2", "O3"])]
    if not layered.empty:
        figure, axis = plt.subplots(figsize=(6.4, 5.0))
        data = [layered[layered["structure"] == s]["value"].astype(float) for s in ("P2", "O3")]
        axis.boxplot(data, tick_labels=["P2", "O3"], showfliers=True)
        for i, values in enumerate(data, 1):
            axis.scatter([i] * len(values), values, s=14, alpha=0.4, color="#1f77b4", zorder=3)
        axis.set_ylabel("specific capacity (mAh/g)")
        axis.set_title("P2 vs O3 layered-oxide capacity")
        figure.tight_layout()
        path = out_dir / "fig3_p2_vs_o3.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        for structure in ("P2", "O3"):
            values = layered[layered["structure"] == structure]["value"].astype(float)
            if len(values):
                numbers.append((f"r3_{structure.lower()}_capacity_median_{args.version}", f"{values.median():.2f} (n={len(values)})"))

    # 4. upper cut-off voltage trade-off.
    trade = cap[cap["voltage_high_V"].notna()].copy()
    trade["voltage_high_V"] = trade["voltage_high_V"].astype(float)
    ret_trade = ret[ret["voltage_high_V"].notna()].copy()
    ret_trade["voltage_high_V"] = ret_trade["voltage_high_V"].astype(float)
    if not trade.empty or not ret_trade.empty:
        figure, axes = plt.subplots(1, 2, figsize=(10.4, 4.8))
        for family, group in trade.groupby("family"):
            axes[0].scatter(group["voltage_high_V"], group["value"].astype(float), s=22, alpha=0.7,
                            color=_style(family)["color"], label=_style(family)["label"])
        axes[0].set_xlabel("upper cut-off voltage (V)")
        axes[0].set_ylabel("specific capacity (mAh/g)")
        axes[0].set_title("capacity vs cut-off")
        for family, group in ret_trade.groupby("family"):
            axes[1].scatter(group["voltage_high_V"], group["value"].astype(float), s=22, alpha=0.7,
                            color=_style(family)["color"], label=_style(family)["label"])
        axes[1].set_xlabel("upper cut-off voltage (V)")
        axes[1].set_ylabel("capacity retention (%)")
        axes[1].set_title("retention vs cut-off")
        figure.tight_layout()
        path = out_dir / "fig4_voltage_tradeoff.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        numbers.append((f"r3_fig4_capacity_points_{args.version}", str(len(trade))))
        numbers.append((f"r3_fig4_retention_points_{args.version}", str(len(ret_trade))))

    # 5a. synthesis method vs capacity: method names live in material records' mentions
    # neighbourhood; the graph stores them as Method nodes reached by SYNTHESIZED_BY.
    method_of: dict[str, str] = {}
    for edge in edges:
        if edge["relation"] == "SYNTHESIZED_BY":
            method_of[edge["source"]] = str((nodes.get(edge["target"]) or {}).get("name") or "")
    cap_methods = cap.copy()
    cap_methods["method"] = cap_methods["material_id"].map(method_of)
    cap_methods = cap_methods[cap_methods["method"].notna() & (cap_methods["method"] != "")]
    if not cap_methods.empty:
        top_methods = cap_methods["method"].value_counts().head(8).index.tolist()
        subset = cap_methods[cap_methods["method"].isin(top_methods)]
        figure, axis = plt.subplots(figsize=(8.6, 5.2))
        data = [subset[subset["method"] == m]["value"].astype(float) for m in top_methods]
        axis.boxplot(data, tick_labels=[m[:22] for m in top_methods])
        axis.set_ylabel("specific capacity (mAh/g)")
        axis.set_title("capacity by synthesis method")
        axis.tick_params(axis="x", rotation=30)
        figure.tight_layout()
        path = out_dir / "fig5_method_capacity.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        numbers.append((f"r3_fig5_method_rows_{args.version}", str(len(cap_methods))))

    # 5b. annual trend of reports (papers with measurements per year).
    trend = frame.dropna(subset=["year"]).groupby(["year", "family"]).size().unstack(fill_value=0)
    if not trend.empty:
        figure, axis = plt.subplots(figsize=(7.6, 4.8))
        for family in trend.columns:
            axis.plot(trend.index.astype(int), trend[family], marker="o", ms=4,
                      color=_style(family)["color"], label=_style(family)["label"])
        axis.set_xlabel("publication year")
        axis.set_ylabel("measurement reports")
        axis.set_title("annual research activity by family")
        axis.legend(frameon=False, fontsize=9)
        figure.tight_layout()
        path = out_dir / "fig6_year_trend.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        for year in sorted(set(frame["year"].dropna())):
            numbers.append((f"r3_reports_{int(year)}_{args.version}", str(int((frame["year"] == year).sum()))))

    # 6. dispersion of reported values for the most-reported materials.
    alias_to_material = {}
    for mat_id, node in nodes.items():
        if node.get("_label") != "Material":
            continue
        for mention in node.get("mentions") or []:
            alias_to_material.setdefault(str(mention).strip().lower(), mat_id)
    canonical_of = {mat_id: str(node.get("canonical") or node.get("formula") or node.get("label") or mat_id)
                    for mat_id, node in nodes.items() if node.get("_label") == "Material"}
    cap_by_material = cap.groupby("material_id").agg(n=("value", "size"), spread=("value", lambda s: float(s.astype(float).max() - s.astype(float).min())))
    top_materials = cap_by_material.sort_values("n", ascending=False).head(args.top_materials)
    figure_index = 7
    for mat_id, info in top_materials.iterrows():
        if int(info["n"]) < args.min_points:
            continue
        group = cap[cap["material_id"] == mat_id]
        canonical = canonical_of.get(mat_id, mat_id)
        figure, axis = plt.subplots(figsize=(8.2, 4.8))
        xs = range(len(group))
        axis.scatter(list(xs), group["value"].astype(float), s=30, color="#1f77b4")
        labels = []
        for _, row in group.iterrows():
            bits = [str(row["paper_id"])]
            if row["c_rate"] is not None and not (isinstance(row["c_rate"], float) and math.isnan(row["c_rate"])):
                bits.append(f"{row['c_rate']}C")
            cycle_number = _numeric(row["cycle_number"])
            if cycle_number is not None:
                bits.append(f"{int(cycle_number)}cyc")
            labels.append(" ".join(bits))
        ticks = _sparse_tick_positions(len(group))
        axis.set_xticks(ticks, [labels[index] for index in ticks], rotation=55, ha="right", fontsize=7)
        axis.set_xlabel(f"measurement sequence (all {len(group)} points; labels sampled)")
        group.assign(measurement_sequence=list(xs), display_label=labels).to_csv(
            out_dir / f"fig{figure_index}_dispersion_points.csv", index=False,
        )
        axis.set_ylabel("specific capacity (mAh/g)")
        axis.set_title(f"reported-value dispersion: {canonical}")
        figure.tight_layout()
        path = out_dir / f"fig{figure_index}_dispersion.png"
        figure.savefig(path, dpi=200)
        plt.close(figure)
        summary["figures"].append(str(path))
        numbers.append((f"r3_dispersion_{canonical}_{args.version}", f"n={int(info['n'])}, spread={info['spread']:.1f} mAh/g"))
        figure_index += 1

    summary["measurements"] = int(len(frame))
    summary["materials"] = int(frame["material_id"].nunique())
    summary["papers"] = int(frame["paper_id"].nunique())
    summary["by_property"] = {str(k): int(v) for k, v in frame["property"].value_counts().items()}
    summary["by_family"] = {str(k): int(v) for k, v in frame["family"].value_counts().items()}
    summary["modality"] = {str(k): int(v) for k, v in frame["modality"].value_counts().items()}
    summary["figure_count"] = len(summary["figures"])
    summary["figure_target_met"] = summary["figure_count"] >= summary["figure_target"]
    (out_dir / "analysis_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    numbers.extend([
        (f"r3_kg_measurements_{args.version}", str(len(frame))),
        (f"r3_kg_materials_{args.version}", str(frame["material_id"].nunique())),
        (f"r3_kg_papers_with_measurements_{args.version}", str(frame["paper_id"].nunique())),
        (f"r3_kg_figures_{args.version}", str(len(summary["figures"]))),
    ])
    if args.update_ledger:
        _record_numbers(numbers, f"analyze_kg/{args.version}")
    print(f"figures written: {len(summary['figures'])}")
    if not summary["figure_target_met"]:
        print(f"figure target not met: {summary['figure_count']}/{summary['figure_target']}; more supported data are needed")
    for path in summary["figures"]:
        print(f"  {path}")
    print(f"summary: {out_dir / 'analysis_summary.json'}")
    return 0


def _band(value, bands):
    if value is None:
        return None
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    for low, high in bands:
        if low <= value < high:
            return f"{low}-{high}" if high < 10 ** 9 else f">{low}"
    return None


def _sparse_tick_positions(count: int, max_labels: int = 12) -> list[int]:
    """Keep all plotted records; only reduce axis-label density, including endpoints."""
    if count <= max_labels:
        return list(range(count))
    return sorted({round(index * (count - 1) / (max_labels - 1)) for index in range(max_labels)})


def _numeric(value) -> float | None:
    """Return float or None; silently swallows non-numeric and NaN."""
    if value is None:
        return None
    try:
        f = float(value)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _structure_bucket(value):
    text = str(value or "")
    if "P2" in text and "O3" not in text:
        return "P2"
    if "O3" in text and "P2" not in text:
        return "O3"
    return "mixed/other"


if __name__ == "__main__":
    raise SystemExit(main())
