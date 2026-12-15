"""Build an isolated source-row measurement graph from an explicit frozen selection.

No extraction, model, database or production-default mutation path is provided.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.graph.entity_resolution import AliasTable, EntityResolver
from backend.infrastructure.graph.kg_store import graph_statistics, write_graph_files
from backend.infrastructure.graph.source_measurements import (
    SOURCE_MEASUREMENT_IDENTITY,
    SOURCE_MEASUREMENT_ONTOLOGY,
    SourceMeasurementGraphBuilder,
    canonical_record,
)
from backend.infrastructure.ingestion.llm_extraction.schemas import MaterialRecord

_CODE_FILES = (
    "scripts/build_source_measurement_graph.py",
    "backend/infrastructure/graph/source_measurements.py",
    "backend/infrastructure/graph/kg_builder.py",
    "backend/infrastructure/graph/entity_resolution.py",
    "backend/infrastructure/graph/formula.py",
    "backend/infrastructure/graph/kg_store.py",
    "backend/infrastructure/ingestion/llm_extraction/schemas.py",
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _finite(raw):
    value = float(raw)
    if not math.isfinite(value):
        raise ValueError("nonfinite JSON number")
    return value


def _load(raw: str) -> dict:
    value = json.loads(
        raw,
        object_pairs_hook=_unique,
        parse_float=_finite,
        parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)),
    )
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def _rows(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if any(not line.strip() for line in lines):
        raise ValueError("blank JSONL lines would make source row numbering ambiguous")
    return [_load(line) for line in lines]


def build_source_graph(
    run_dir: Path,
    registry: Path,
    input_hashes: dict[str, str],
    out_dir: Path,
    *,
    graph_version: str = "v2.2-source-measurements",
    expected_papers: int = 1934,
    years_path: Path | None = None,
    aliases_path: Path | None = None,
    entity_resolution_enabled: bool = True,
) -> dict:
    if out_dir.resolve().is_relative_to(run_dir.resolve()):
        raise ValueError("output must be separate from input run")
    if out_dir.exists() or out_dir.is_symlink():
        raise FileExistsError("output graph directory already exists")
    if not graph_version.strip() or type(expected_papers) is not int or expected_papers <= 0:
        raise ValueError("graph version and positive expected paper count required")
    if not entity_resolution_enabled and not graph_version.endswith("-no-entity-resolution"):
        raise ValueError(
            "the full entity-linking ablation requires an explicit '-no-entity-resolution' graph version"
        )
    paths = {
        name: run_dir / name for name in ("manifest.json", "predictions.jsonl", "materials.jsonl")
    }
    paths["registry"] = registry
    if years_path is not None:
        paths["years"] = years_path
    if aliases_path is not None:
        paths["aliases"] = aliases_path
    if set(paths) != set(input_hashes):
        raise ValueError("SHA bindings must identify exactly all source files")
    before = {name: _sha(path) for name, path in paths.items()}
    if before != input_hashes:
        raise ValueError("source SHA mismatch")
    code_sha = {name: _sha(ROOT / name) for name in _CODE_FILES}
    manifest = _load(paths["manifest.json"].read_text())
    if not (
        manifest.get("stage") == "R3-selected-input"
        and manifest.get("corpus_complete") is True
        and manifest.get("allow_legacy_runs") is False
        and manifest.get("postprocess_version") == "r2_integrity_v1"
        and manifest.get("failed_papers") == []
        and manifest.get("failed_batches") == 0
    ):
        raise ValueError("source manifest must be a complete current, successful selected run")
    papers = manifest.get("paper_ids")
    if (
        not isinstance(papers, list)
        or len(papers) != expected_papers
        or len(set(papers)) != len(papers)
    ):
        raise ValueError("manifest paper selection is not unique or complete")
    registry_rows = _rows(registry)
    by_paper = {row["paper_id"]: row for row in registry_rows}
    if len(by_paper) != len(registry_rows):
        raise ValueError("registry paper IDs are not unique")
    for paper in papers:
        metadata = by_paper.get(paper, {})
        if (
            metadata.get("parse_status") != "done"
            or metadata.get("screen_label") != "cathode_research"
            or metadata.get("duplicate_of")
        ):
            raise ValueError("selected paper is not a parsed primary research source")
    predictions, materials = _rows(paths["predictions.jsonl"]), _rows(paths["materials.jsonl"])
    if len(predictions) != manifest.get("measurements_kept") or len(materials) != manifest.get(
        "materials"
    ):
        raise ValueError("manifest and source row counts disagree")
    if any(row.get("paper_id") not in set(papers) for row in predictions + materials):
        raise ValueError("source row paper is outside the manifest")
    years = {}
    if years_path is not None:
        for row in _rows(years_path):
            year = row.get("year")
            if year is not None and (type(year) is not int or not 1800 <= year <= 2100):
                raise ValueError("invalid source publication year")
            if row["paper_id"] in years:
                raise ValueError("duplicate publication year paper")
            years[row["paper_id"]] = year
    aliases = AliasTable.load(aliases_path) if aliases_path is not None else None
    builder = SourceMeasurementGraphBuilder(
        EntityResolver(aliases) if entity_resolution_enabled else None,
        graph_version=graph_version,
        entity_resolution_enabled=entity_resolution_enabled,
    )
    for paper in papers:
        metadata = by_paper[paper]
        builder.add_publication(
            paper,
            title=metadata.get("title", ""),
            doi=metadata.get("doi"),
            year=years.get(paper, metadata.get("year")),
        )
    if entity_resolution_enabled:
        for row in materials:
            builder.add_material_record(MaterialRecord.model_validate(row))
    source_rows = []
    for number, row in enumerate(predictions, 1):
        identifier = builder.add_source_measurement(
            row, source_input_sha256=before["predictions.jsonl"], source_line_number=number
        )
        source_rows.append(
            {
                "source_line_number": number,
                "paper_id": row["paper_id"],
                "source_record_sha256": hashlib.sha256(canonical_record(row).encode()).hexdigest(),
                "measurement_id": identifier,
                "accepted": identifier is not None,
            }
        )
    accepted = sum(row["accepted"] for row in source_rows)
    if accepted != manifest.get("measurements_grounded"):
        raise ValueError("accepted measurement count differs from frozen grounded count")
    report = {
        "graph_version": graph_version,
        "ontology": SOURCE_MEASUREMENT_ONTOLOGY,
        "measurement_identity": SOURCE_MEASUREMENT_IDENTITY,
        "entity_resolution_enabled": entity_resolution_enabled,
        "material_sidecar_records_used": entity_resolution_enabled,
        "source_papers": len(papers),
        "input_rows": len(predictions),
        "accepted_rows": accepted,
        "skipped_rows": len(predictions) - accepted,
        "stats": graph_statistics(builder.graph),
        "quality_certified": False,
        "material_condition_support": "not_assessed",
        "production_default_changed": False,
        "source_run_dir": str(run_dir.resolve()),
        "source_paths": {name: str(path.resolve()) for name, path in paths.items()},
        "input_sha256": before,
        "implementation_sha256": code_sha,
        "api_calls": 0,
        "gpu_training": False,
        "database_imported": False,
        "note": "Measurements are source rows, not deduplicated scientific facts. Material nodes may still share composition.",
    }
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        write_graph_files(builder.graph, staging)
        (staging / "source_rows.jsonl").write_text(
            "".join(canonical_record(row) + "\n" for row in source_rows)
        )
        (staging / "manifest.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        )
        if {name: _sha(path) for name, path in paths.items()} != before:
            raise ValueError("source files changed during graph build")
        if {name: _sha(ROOT / name) for name in _CODE_FILES} != code_sha:
            raise ValueError("implementation changed during graph build")
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--predictions-sha256", required=True)
    parser.add_argument("--materials-sha256", required=True)
    parser.add_argument("--registry-sha256", required=True)
    parser.add_argument("--years", type=Path)
    parser.add_argument("--years-sha256")
    parser.add_argument("--aliases", type=Path)
    parser.add_argument("--aliases-sha256")
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--version", default="v2.2-source-measurements")
    parser.add_argument(
        "--disable-entity-resolution",
        action="store_true",
        help="build a separate literal paper-scoped graph for the full entity-linking ablation",
    )
    parser.add_argument("--expected-papers", type=int, default=1934)
    args = parser.parse_args(argv)
    if bool(args.years) != bool(args.years_sha256):
        parser.error("--years and --years-sha256 must be supplied together")
    if bool(args.aliases) != bool(args.aliases_sha256):
        parser.error("--aliases and --aliases-sha256 must be supplied together")
    hashes = {
        "manifest.json": args.manifest_sha256,
        "predictions.jsonl": args.predictions_sha256,
        "materials.jsonl": args.materials_sha256,
        "registry": args.registry_sha256,
    }
    if args.years:
        hashes["years"] = args.years_sha256
    if args.aliases:
        hashes["aliases"] = args.aliases_sha256
    try:
        report = build_source_graph(
            args.run_dir,
            args.registry,
            hashes,
            args.out_dir,
            graph_version=args.version,
            expected_papers=args.expected_papers,
            years_path=args.years,
            aliases_path=args.aliases,
            entity_resolution_enabled=not args.disable_entity_resolution,
        )
    except (ValueError, OSError, TypeError, KeyError) as error:
        parser.exit(2, f"source measurement graph failed: {error}\n")
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "graph_version",
                    "source_papers",
                    "input_rows",
                    "accepted_rows",
                    "skipped_rows",
                )
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
