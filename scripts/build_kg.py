"""Build the v2 knowledge graph from LLM extraction runs (plan v2, R3).

Reads ``predictions.jsonl`` + ``materials.jsonl`` of one or more extraction runs, resolves
material entities, and writes GraphML / JSONL plus statistics to ``data/kg/<version>/``.
Only primary, parsed original cathode research is included. For each paper, use the
latest successful run with the current postprocessing version. Use ``--require-complete``
for a final corpus build; without it, missing papers are reported as a preview subset.
With ``--neo4j`` it also loads the graph into Neo4j (NEO4J_URI / NEO4J_USER /
NEO4J_PASSWORD from the environment; start one with ``docker compose --profile kg up -d neo4j``).

Usage:
    python scripts/build_kg.py --run-dir outputs/runs/<run_id> --version v2.0
    python scripts/build_kg.py --run-dir outputs/runs/<a> --run-dir outputs/runs/<b> --neo4j
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.graph.entity_resolution import AliasTable, EntityResolver  # noqa: E402
from backend.infrastructure.graph.kg_builder import KnowledgeGraphBuilder  # noqa: E402
from backend.infrastructure.graph.kg_store import (  # noqa: E402
    Neo4jGraphStore,
    graph_statistics,
    write_graph_files,
)
from backend.infrastructure.ingestion.corpus.registry import (  # noqa: E402
    RegistryEntry,
    load_registry,
)
from backend.infrastructure.ingestion.llm_extraction.provenance import (
    legacy_observation,  # noqa: E402
)
from backend.infrastructure.ingestion.llm_extraction.runner import POSTPROCESS_VERSION  # noqa: E402
from backend.infrastructure.ingestion.llm_extraction.schemas import (  # noqa: E402
    ControlObservationRecord,
    MaterialObservationRecord,
    MaterialRecord,
    MeasurementRecord,
)


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _publication_years(path: Path) -> dict[str, int]:
    years = {}
    for row in _jsonl(path):
        if row.get("year") is not None:
            years[str(row["paper_id"])] = int(row["year"])
    return years


def _legacy_material_observation(record: MaterialRecord) -> MaterialObservationRecord:
    return MaterialObservationRecord.model_validate(legacy_observation(record.model_dump()))


def select_paper_runs(
    run_dirs: list[Path], registry: dict[str, RegistryEntry], *, allow_legacy: bool = False,
) -> tuple[dict[str, Path], dict]:
    """Choose one successful source per eligible paper; never union partial attempts."""
    eligible = {
        pid for pid, entry in registry.items()
        if not entry.duplicate_of and entry.parse_status == "done"
        and entry.screen_label == "cathode_research"
    }
    choices: dict[str, tuple[tuple[int, float, str], Path]] = {}
    skipped_runs = []
    excluded_papers: set[str] = set()
    failed_papers: set[str] = set()
    for run_dir in sorted({path.resolve() for path in run_dirs}):
        manifest_path = run_dir / "manifest.json"
        if not (run_dir / "predictions.jsonl").exists() or not (run_dir / "materials.jsonl").exists():
            skipped_runs.append({"run": str(run_dir), "reason": "missing_output_files"})
            continue
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                skipped_runs.append({"run": str(run_dir), "reason": "invalid_manifest"})
                continue
            if not isinstance(manifest, dict):
                skipped_runs.append({"run": str(run_dir), "reason": "invalid_manifest"})
                continue
            current = manifest.get("postprocess_version") == POSTPROCESS_VERSION
            if not current and not allow_legacy:
                skipped_runs.append({"run": str(run_dir), "reason": "postprocess_version_mismatch"})
                continue
            if not manifest.get("finished_at"):
                skipped_runs.append({"run": str(run_dir), "reason": "unfinished_manifest"})
                continue
            try:
                finished = datetime.fromisoformat(manifest["finished_at"].replace("Z", "+00:00"))
                if finished.tzinfo is None:
                    finished = finished.replace(tzinfo=ZoneInfo("Asia/Shanghai"))
                finished_time = finished.timestamp()
            except (TypeError, ValueError):
                skipped_runs.append({"run": str(run_dir), "reason": "invalid_finished_at"})
                continue
            paper_ids = {str(pid) for pid in manifest.get("paper_ids", [])}
            failed = {str(row["paper_id"]) for row in manifest.get("failed_papers", []) if row.get("paper_id")}
            if not failed <= paper_ids:
                skipped_runs.append({"run": str(run_dir), "reason": "failed_papers_outside_manifest"})
                continue
            if manifest.get("failed_batches") and not failed:
                skipped_runs.append({"run": str(run_dir), "reason": "untracked_failed_batches"})
                continue
        elif allow_legacy:
            # Explicit compatibility mode for old offline fixtures/exploratory runs only.
            current = False
            finished_time = run_dir.stat().st_mtime
            paper_ids = {str(row["paper_id"]) for name in ("predictions.jsonl", "materials.jsonl")
                         for row in _jsonl(run_dir / name)}
            failed = set()
        else:
            skipped_runs.append({"run": str(run_dir), "reason": "missing_manifest"})
            continue
        excluded_papers.update(paper_ids - eligible)
        failed_papers.update(failed & eligible)
        rank = (int(current), finished_time, str(run_dir))
        for paper_id in sorted((paper_ids & eligible) - failed):
            if paper_id not in choices or rank > choices[paper_id][0]:
                choices[paper_id] = (rank, run_dir)
    selected = {pid: choice[1] for pid, choice in sorted(choices.items())}
    current_selected = {pid for pid, choice in choices.items() if choice[0][0]}
    report = {
        "postprocess_version": POSTPROCESS_VERSION,
        "allow_legacy_runs": allow_legacy,
        "eligible_research_papers": len(eligible),
        "selected_papers": len(selected),
        "legacy_selected_paper_ids": sorted(pid for pid, choice in choices.items() if not choice[0][0]),
        "selected_current_papers": len(current_selected),
        "corpus_complete": eligible <= current_selected,
        "missing_complete_paper_ids": sorted(eligible - current_selected),
        "excluded_nonresearch_or_duplicate_paper_ids": sorted(excluded_papers),
        "failed_attempt_paper_ids": sorted(failed_papers),
        "paper_sources": {pid: str(path) for pid, path in selected.items()},
        "skipped_runs": skipped_runs,
    }
    return selected, report


def export_selected_run(
    out_dir: Path, materials: list[MaterialRecord], measurements: list[MeasurementRecord],
    selection: dict,
) -> None:
    """Export the selected inputs for downstream modelling, without altering values."""
    unique_materials = {record.model_dump_json(): record for record in materials}
    unique_measurements = {record.model_dump_json(): record for record in measurements}
    grounded = [record for record in unique_measurements.values()
                if record.grounding_status in {"pass", ""} and not record.plausibility]
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, records in (
        ("materials.jsonl", unique_materials.values()),
        ("predictions.jsonl", unique_measurements.values()),
        ("predictions_grounded.jsonl", grounded),
    ):
        (out_dir / name).write_text("".join(record.model_dump_json() + "\n" for record in records), encoding="utf-8")
    manifest = {
        "run_id": out_dir.name, "stage": "R3-selected-input",
        "finished_at": datetime.now(ZoneInfo("Asia/Shanghai")).isoformat(),
        "postprocess_version": "legacy-unverified" if selection["legacy_selected_paper_ids"] else selection["postprocess_version"],
        "paper_ids": sorted(selection["paper_sources"]),
        "paper_sources": selection["paper_sources"],
        "corpus_complete": selection["corpus_complete"],
        "allow_legacy_runs": selection["allow_legacy_runs"],
        "papers": len(selection["paper_sources"]),
        "measurements_kept": len(unique_measurements),
        "measurements_grounded": len(grounded),
        "materials": len(unique_materials), "failed_batches": 0, "failed_papers": [],
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run-dir", action="append", required=True)
    parser.add_argument("--version", default="v2.0")
    parser.add_argument("--out-dir", default=None)
    parser.add_argument("--include-ungrounded", action="store_true", help="ablation: keep failed grounding")
    parser.add_argument("--neo4j", action="store_true")
    parser.add_argument("--allow-legacy-runs", action="store_true", help="explicitly allow old/missing manifests for exploratory builds")
    parser.add_argument("--require-complete", action="store_true", help="refuse a final build unless all eligible research papers have successful current outputs")
    parser.add_argument("--export-selected-run", type=Path, help="export the selected measurements/materials as one input run for downstream modelling")
    parser.add_argument(
        "--r4b-provenance", action="store_true",
        help="build separate offline v2.1 paper-scoped observation nodes; recommendation remains disabled",
    )
    parser.add_argument(
        "--observation-dir", type=Path, action="append", default=[],
        help="optional sidecar-only observation overlay; does not select or replace measurement inputs",
    )
    args = parser.parse_args(argv)
    if args.observation_dir and not args.r4b_provenance:
        parser.error("--observation-dir requires --r4b-provenance")
    if args.version == "v2.1-r4b-provenance" and not args.r4b_provenance:
        parser.error("the R4b graph version requires --r4b-provenance")
    if args.r4b_provenance and args.include_ungrounded:
        parser.error("R4b provenance graphs require grounded measurement inputs")

    version = "v2.1-r4b-provenance" if args.r4b_provenance else args.version
    if args.r4b_provenance and args.neo4j:
        parser.error("the v2.1 R4b observation ontology is offline-only; the v2.0 Neo4j schema is unchanged")

    registry = {entry.paper_id: entry for entry in load_registry(PROJECT_ROOT / "data/processed/corpus_registry.jsonl").values()}
    selected, selection = select_paper_runs(list(map(Path, args.run_dir)), registry, allow_legacy=args.allow_legacy_runs)
    if not selected:
        print("no eligible successful extraction outputs; no graph written")
        print(json.dumps(selection, ensure_ascii=False, indent=2))
        return 1
    formal_version = version == "v2.0"
    if (args.require_complete or formal_version or args.r4b_provenance) and not selection["corpus_complete"]:
        print(f"incomplete current extraction coverage: {len(selected)}/{selection['eligible_research_papers']}; no graph written")
        return 1
    if args.export_selected_run and args.export_selected_run.resolve() in {path.resolve() for path in selected.values()}:
        parser.error("--export-selected-run must not overwrite an input run")
    years = _publication_years(PROJECT_ROOT / "data/processed/publication_years.jsonl")
    resolver = EntityResolver(AliasTable.load(PROJECT_ROOT / "data/kg/aliases.csv"))
    builder = KnowledgeGraphBuilder(
        resolver,
        graph_version=version,
        include_ungrounded=args.include_ungrounded,
        include_legacy_dopant_edges=not args.r4b_provenance,
        sample_scoped_measurements=args.r4b_provenance,
    )

    by_run: dict[Path, set[str]] = defaultdict(set)
    selected_materials = []
    selected_measurements = []
    for paper_id, run_dir in selected.items():
        by_run[run_dir].add(paper_id)
    for run_dir, paper_ids in sorted(by_run.items()):
        materials = [MaterialRecord.model_validate(row) for row in _jsonl(run_dir / "materials.jsonl") if row.get("paper_id") in paper_ids]
        all_measurements = _jsonl(run_dir / "predictions.jsonl")
        manifest_path = run_dir / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if "measurements_kept" in manifest and len(all_measurements) != manifest["measurements_kept"]:
                raise ValueError(f"prediction count disagrees with manifest: {run_dir}")
        measurements = [MeasurementRecord.model_validate(row) for row in all_measurements if row.get("paper_id") in paper_ids]
        selected_materials.extend(materials)
        selected_measurements.extend(measurements)
        for paper_id in sorted(paper_ids):
            entry = registry[paper_id]
            builder.add_publication(paper_id, title=entry.title, doi=entry.doi, year=years.get(paper_id))
        for material in materials:
            builder.add_material_record(material)
        for measurement in measurements:
            builder.add_measurement(measurement)
        if args.r4b_provenance:
            # Keep all original merged rows explicitly unverified. Replayed candidates
            # are added separately and never replace the authoritative measurement run.
            for material in materials:
                builder.add_material_observation(_legacy_material_observation(material))
            for row in _jsonl(run_dir / "material_observations.jsonl"):
                if row.get("paper_id") in paper_ids:
                    builder.add_material_observation(MaterialObservationRecord.model_validate(row))
            for row in _jsonl(run_dir / "control_observations.jsonl"):
                if row.get("paper_id") in paper_ids:
                    builder.add_control_observation(ControlObservationRecord.model_validate(row))
        print(f"{run_dir.name}: {len(materials)} materials, {len(measurements)} measurements")

    for observation_dir in args.observation_dir:
        if not (observation_dir / "material_observations.jsonl").is_file():
            parser.error(f"observation overlay is missing material_observations.jsonl: {observation_dir}")
        for name, schema, add in (
            ("material_observations.jsonl", MaterialObservationRecord, builder.add_material_observation),
            ("control_observations.jsonl", ControlObservationRecord, builder.add_control_observation),
        ):
            for row in _jsonl(observation_dir / name):
                if row.get("paper_id") not in selected:
                    parser.error(f"observation paper is outside selected corpus: {row.get('paper_id')}")
                add(schema.model_validate(row))

    out_dir = Path(args.out_dir) if args.out_dir else PROJECT_ROOT / "data/kg" / version
    protected = (PROJECT_ROOT / "data/kg/v2.0").resolve()
    if args.r4b_provenance and (out_dir.resolve() == protected or protected in out_dir.resolve().parents):
        parser.error("refusing to write the R4b observation graph over data/kg/v2.0")
    if args.r4b_provenance and out_dir.exists() and any(out_dir.iterdir()):
        parser.error(f"refusing to overwrite existing R4b graph output: {out_dir}")
    files = write_graph_files(builder.graph, out_dir)
    report = {
        "version": version,
        "ontology": builder.ontology_version,
        "r4b_provenance": args.r4b_provenance,
        "recommendation_ready": False if args.r4b_provenance else None,
        "runs": args.run_dir,
        "observation_dirs": [str(path.resolve()) for path in args.observation_dir],
        "include_ungrounded": args.include_ungrounded,
        "source_selection": selection,
        "builder": dict(builder.graph.stats),
        "statistics": graph_statistics(builder.graph),
        "entity_resolution": builder.resolution_summary(),
    }
    (out_dir / "kg_stats.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report["statistics"], ensure_ascii=False, indent=2))
    print("entity resolution:", json.dumps(report["entity_resolution"], ensure_ascii=False))
    print(f"files: {', '.join(str(p) for p in files.values())}")
    if args.export_selected_run:
        export_selected_run(args.export_selected_run, selected_materials, selected_measurements, selection)
        print(f"selected input run: {args.export_selected_run}")

    if args.neo4j:
        store = Neo4jGraphStore(
            os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
            os.environ.get("NEO4J_USER", "neo4j"),
            os.environ.get("NEO4J_PASSWORD", ""),
        )
        try:
            print("neo4j load:", store.load(builder.graph))
        finally:
            store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
