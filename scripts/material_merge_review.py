"""Prepare source-bound vector merge candidates; apply only explicitly reviewed decisions."""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.infrastructure.eval.figures import _rename_new_directory
from backend.infrastructure.graph.kg_builder import GraphData
from backend.infrastructure.graph.kg_store import graph_statistics, write_graph_files
from backend.infrastructure.graph.material_merges import (
    MERGE_SCHEMA,
    apply_reviewed_merges,
    graph_fingerprint,
    propose_merges,
)
from backend.infrastructure.graph.source_measurements import (
    SOURCE_MEASUREMENT_IDENTITY,
    SOURCE_MEASUREMENT_ONTOLOGY,
)

REVIEW_FIELDS = ("candidate_id", "source_id", "target_id", "score", "required_review",
                 "decision", "same_material", "reviewer", "reviewed_at", "support_paper_id", "support_quote", "notes")
CODE_FILES = ("scripts/material_merge_review.py", "backend/infrastructure/graph/material_merges.py",
              "backend/infrastructure/graph/entity_linking.py", "backend/infrastructure/graph/kg_store.py")


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _finite(value):
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("nonfinite JSON number")
    return result


def _object(raw: str) -> dict:
    value = json.loads(raw, object_pairs_hook=_unique, parse_float=_finite,
                       parse_constant=lambda _: (_ for _ in ()).throw(ValueError("invalid JSON number")))
    if not isinstance(value, dict):
        raise ValueError("expected JSON object")
    return value


def _rows(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    if any(not line.strip() for line in lines):
        raise ValueError("blank JSONL source line")
    return [_object(line) for line in lines]


def _destination(out: Path, *inputs: Path) -> None:
    if out.exists() or out.is_symlink():
        raise FileExistsError("output directory already exists")
    if any(out.resolve().is_relative_to(path.resolve()) for path in inputs if path.is_dir()):
        raise ValueError("output must be separate from source directories")


def _check_inputs(bindings: dict[str, str]) -> None:
    for name, digest in bindings.items():
        if _sha(Path(name)) != digest:
            raise ValueError(f"input SHA binding changed: {name}")


def _load_graph(directory: Path) -> tuple[GraphData, dict, dict[str, str]]:
    manifest = _object((directory / "manifest.json").read_text())
    if (manifest.get("ontology") != SOURCE_MEASUREMENT_ONTOLOGY
            or manifest.get("measurement_identity") != SOURCE_MEASUREMENT_IDENTITY):
        raise ValueError("only the source-row measurement graph can be merged")
    graph = GraphData()
    for row in _rows(directory / "nodes.jsonl"):
        identifier = row.pop("id")
        if identifier in graph.nodes:
            raise ValueError("duplicate graph node")
        if not isinstance(identifier, str) or identifier != f'{row["_label"]}:{row["_key"]}':
            raise ValueError("graph node identity does not match its label/key")
        graph.nodes[identifier] = row
    for row in _rows(directory / "edges.jsonl"):
        key = (row.pop("source"), row.pop("relation"), row.pop("target"))
        if key in graph.edges:
            raise ValueError("duplicate graph edge")
        if key[0] not in graph.nodes or key[2] not in graph.nodes:
            raise ValueError("graph edge has missing endpoint")
        graph.edges[key] = row
    measurements = [n for n in graph.nodes.values() if n["_label"] == "Measurement"]
    if len(measurements) != manifest.get("accepted_rows"):
        raise ValueError("source-row count disagrees with graph manifest")
    for node in measurements:
        if node.get("measurement_identity") != SOURCE_MEASUREMENT_IDENTITY:
            raise ValueError("legacy measurement cannot be remapped")
    paths = [directory / name for name in ("manifest.json", "nodes.jsonl", "edges.jsonl")]
    if (directory / "source_rows.jsonl").is_file():
        paths.append(directory / "source_rows.jsonl")
    return graph, manifest, {str(path.resolve()): _sha(path) for path in paths}


def _model_bindings(path: Path) -> dict[str, str]:
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("an existing absolute local model directory is required")
    paths = sorted(p for p in path.rglob("*") if p.is_file())
    if not paths:
        raise ValueError("local model directory is empty")
    return {str(p.absolute()): _sha(p) for p in paths}


def _local_encoder(model_dir: Path, batch_size: int, info: dict):
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(model_dir), device="cpu", local_files_only=True, trust_remote_code=False)
    info.update(embedding_backend="sentence_transformers_local_cpu", device="cpu",
                local_files_only=True, trust_remote_code=False, max_seq_length=int(model.max_seq_length))

    def embed(texts):
        tokens = model.tokenizer(texts, truncation=False, add_special_tokens=True)["input_ids"]
        lengths = [len(row) for row in tokens]
        if max(lengths, default=0) > model.max_seq_length:
            raise ValueError("material description would be truncated by the local encoder")
        info["max_input_tokens"] = max(lengths, default=0)
        info["encoded_materials"] = len(texts)
        return model.encode(texts, batch_size=batch_size, device="cpu", normalize_embeddings=True,
                            show_progress_bar=False, convert_to_numpy=True).tolist()
    return embed


def _source_documents(registry: Path, graph: GraphData) -> list[dict]:
    entries = _rows(registry)
    by_paper = {row["paper_id"]: row for row in entries}
    if len(by_paper) != len(entries):
        raise ValueError("registry paper IDs are duplicated")
    result = []
    for node in graph.nodes.values():
        if node["_label"] != "Publication":
            continue
        paper = node["_key"]
        row = by_paper[paper]
        path = Path(row["md_path"])
        if not path.is_absolute():
            path = ROOT / path
        result.append({"paper_id": paper, "path": str(path.resolve()), "sha256": _sha(path),
                       "title": row.get("title", ""), "doi": row.get("doi"),
                       "registry_row_sha256": hashlib.sha256(json.dumps(row, sort_keys=True, ensure_ascii=False,
                                                               separators=(",", ":")).encode()).hexdigest()})
    return sorted(result, key=lambda row: row["paper_id"])


def _review_metadata(row: dict) -> dict[str, str]:
    return {"candidate_id": row["candidate_id"], "source_id": row["source_id"], "target_id": row["target_id"],
            "score": repr(row["score"]), "required_review": "yes" if row["required_review"] else "no"}


def _write_review_html(staging: Path, destination: Path, proposal: dict, graph: GraphData, documents: list[dict]) -> None:
    def esc(value):
        return html.escape(str(value))
    source_docs = {row["paper_id"]: row for row in documents}
    papers = {}
    measurements = {}
    for source, relation, target in graph.edges:
        if relation == "REPORTED_IN":
            papers.setdefault(source, []).append(graph.nodes[target]["_key"])
        if relation == "HAS_MEASUREMENT":
            measurements.setdefault(source, []).append(target)
    style = 'body{font:16px/1.6 system-ui;max-width:1150px;margin:auto;padding:25px;color:#193047}table{border-collapse:collapse;width:100%}td,th{padding:8px;border-bottom:1px solid #ddd;text-align:left}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f0f3f6;padding:15px}input{padding:9px;font:inherit;width:90%}.note{background:#fff2cf;padding:12px}'
    def document(title, body):
        return f'<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title)}</title><style>{style}</style></head><body>{body}</body></html>'
    (staging / "cases").mkdir()
    table = []
    for position, row in enumerate(proposal["candidates"], 1):
        text = " ".join((row["source_id"], row["target_id"], row["source_node"].get("label", ""),
                         row["target_node"].get("label", ""))).lower()
        label = esc(position)
        if row["required_review"]:
            name = f"{position:05d}.html"
            label = f'<a href="cases/{name}">{position}</a>'
            body = ('<p><a href="../index.html">返回</a> · <a href="../review.csv">空白审核表</a></p>'
                    f'<h1>实体合并候选 {position}</h1><p class="note">相似度不是化学身份。请核对原始来源中的组成、掺杂、包覆、结构和样品归属；本页不自动保存或填入人工判断。</p>'
                    f'<p>余弦分数：{row["score"]:.8f}；来源内排名：{row["rank"]}；阈值：{proposal["threshold"]}</p>')
            for role, identifier in (("未解析来源", row["source_id"]), ("已解析目标", row["target_id"])):
                body += f'<h2>{role}</h2><pre>{esc(json.dumps(graph.nodes[identifier],ensure_ascii=False,indent=2))}</pre><ul>'
                for paper in sorted(papers.get(identifier, [])):
                    doc = source_docs[paper]
                    href = quote(os.path.relpath(doc["path"], destination / "cases"), safe="/")
                    body += f'<li><a href="{esc(href)}">{esc(paper)} · {esc(doc["title"])}</a></li>'
                body += '</ul>'
            body += '<h2>来源节点关联的全部测量记录（原身份保留）</h2>'
            for identifier in measurements.get(row["source_id"], []):
                body += '<pre>' + esc(json.dumps({"id": identifier, **graph.nodes[identifier]}, ensure_ascii=False, indent=2)) + '</pre>'
            (staging / "cases" / name).write_text(document("实体合并来源复核", body))
        status = "首100待审" if row["required_review"] else ("达阈值候选" if row["meets_threshold"] else "低于阈值，仅诊断")
        table.append(f'<tr data-search="{esc(text)}"><td>{label}</td><td>{esc(row["source_id"])}</td><td>{esc(row["target_id"])}</td><td>{row["score"]:.6f}</td><td>{status}</td></tr>')
    eligible = sum(row["meets_threshold"] for row in proposal["candidates"])
    body = ('<h1>R3 构建侧实体近邻候选</h1><p class="note">所有人工字段为空；没有实际合并或组成覆盖率提升。低于阈值的近邻只能诊断，不能应用。</p>'
            f'<p>全部近邻{len(table)} · 达阈值{eligible} · 前{min(100,eligible)}项须全部人工接受或拒绝。</p>'
            '<p><a href="review.csv">空白审核表</a> · <a href="REVIEW_GUIDE.md">审核说明</a> · <a href="candidates.jsonl">完整候选记录</a></p>'
            '<input id="search" aria-label="搜索实体" placeholder="搜索原样品或目标材料"><table><thead><tr><th>顺序</th><th>来源</th><th>目标</th><th>余弦</th><th>状态</th></tr></thead><tbody>'
            + ''.join(table) + '</tbody></table><script>document.getElementById("search").addEventListener("input",e=>{const q=e.target.value.toLowerCase();document.querySelectorAll("tr[data-search]").forEach(r=>r.hidden=!r.dataset.search.includes(q));});</script>')
    (staging / "index.html").write_text(document("R3实体合并候选", body))


def prepare_merge_review(
    graph_dir: Path, registry: Path, model_dir: Path, out_dir: Path, *,
    embed=None, threshold: float = 0.90, top_k: int = 3, batch_size: int = 16,
) -> dict:
    import numpy as np

    _destination(out_dir, graph_dir, model_dir)
    if type(batch_size) is not int or batch_size <= 0:
        raise ValueError("positive batch size required")
    graph, source_manifest, inputs = _load_graph(graph_dir)
    inputs[str(registry.resolve())] = _sha(registry)
    expected_registry = source_manifest.get("input_sha256", {}).get("registry")
    if expected_registry and inputs[str(registry.resolve())] != expected_registry:
        raise ValueError("registry SHA does not match source graph")
    model_inputs = _model_bindings(model_dir)
    inputs.update(model_inputs)
    documents = _source_documents(registry, graph)
    inputs.update({row["path"]: row["sha256"] for row in documents})
    info = {"model_dir": str(model_dir.absolute()), "batch_size": batch_size, "embedding_backend": "injected"}
    encoder = embed or _local_encoder(model_dir, batch_size, info)
    proposal = propose_merges(graph, encoder, threshold=threshold, top_k=top_k)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        matrix = np.asarray(proposal["vectors"], dtype=np.float64)
        np.save(staging / "vectors.npy", matrix, allow_pickle=False)
        _jsonl(staging / "materials.jsonl", proposal["materials"])
        _jsonl(staging / "candidates.jsonl", proposal["candidates"])
        _jsonl(staging / "source_documents.jsonl", documents)
        _json(staging / "proposal.json", {k: v for k, v in proposal.items() if k not in ("vectors", "materials", "candidates")})
        eligible = [row for row in proposal["candidates"] if row["meets_threshold"]]
        with (staging / "review.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=REVIEW_FIELDS)
            writer.writeheader()
            writer.writerows({**dict.fromkeys(REVIEW_FIELDS, ""), **_review_metadata(row)} for row in eligible)
        (staging / "REVIEW_GUIDE.md").write_text('''# 实体近邻人工审核说明

本包只提出候选，不自动判断同一材料，不提高组成覆盖率。首100个达阈值候选必须全部接受或拒绝；不足100则审核全部实际候选。所有人工字段起始为空。

审核时从来源论文中核对样品、完整组成、掺杂、包覆和结构。接受填decision=accept及same_material=yes；拒绝填reject及no。两者均须填写reviewer和带时区ISO reviewed_at。接受项还须support_paper_id及该论文Markdown中逐字出现的support_quote。近邻分数、已有模型输出或文件SHA不等于化学身份认证。

先另存审核CSV，不修改本包固定元数据；HTML不会自动保存判断。应用入口需要独立显式授权。本轮人工审核未授权，因此不得自行填写决定或执行真实合并。

应用只支持来源行图的新目录副本。测量的原样品、原始公式、全部条件、数值、证据、来源SHA和节点ID逐字保留；不把目标节点的组成写回测量原始记录。原节点及重定向边保存在merge_audit.jsonl。结构/掺杂/合成等来源属性保留供审计，不静默覆盖目标属性。
''')
        _write_review_html(staging, out_dir, proposal, graph, documents)
        report = {"schema": MERGE_SCHEMA, "stage": "material_merge_review_preparation",
                  "source_graph_dir": str(graph_dir.resolve()), "graph_sha256": proposal["graph_sha256"],
                  "ontology": SOURCE_MEASUREMENT_ONTOLOGY, "measurement_identity": SOURCE_MEASUREMENT_IDENTITY,
                  "material_count": len(proposal["materials"]), "vector_dimensions": int(matrix.shape[1]),
                  "candidate_count": len(proposal["candidates"]), "eligible_count": len(eligible),
                  "required_review_count": sum(row["required_review"] for row in eligible),
                  "threshold": threshold, "top_k": top_k, **info, "inputs": inputs,
                  "implementation_sha256": {name: _sha(ROOT / name) for name in CODE_FILES},
                  "quality_certified": False, "human_review_performed": False, "applied_merges": 0,
                  "api_calls": 0, "gpu_training": False, "production_default_changed": False}
        report["artifacts_sha256"] = {str(p.relative_to(staging)): _sha(p) for p in sorted(staging.rglob("*")) if p.is_file()}
        _json(staging / "manifest.json", report)
        _check_inputs(inputs)
        if graph_fingerprint(graph) != proposal["graph_sha256"]:
            raise ValueError("source graph changed during candidate preparation")
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return report


def apply_merge_review(
    graph_dir: Path, review_dir: Path, decisions_path: Path, out_dir: Path, *, human_review_authorized: bool = False,
) -> dict:
    if human_review_authorized is not True:
        raise PermissionError("human review and actual material merging are not authorized")
    import numpy as np

    _destination(out_dir, graph_dir, review_dir)
    manifest = _object((review_dir / "manifest.json").read_text())
    if manifest.get("schema") != MERGE_SCHEMA or manifest.get("stage") != "material_merge_review_preparation":
        raise ValueError("unknown merge preparation schema")
    if Path(manifest["source_graph_dir"]).resolve() != graph_dir.resolve():
        raise ValueError("review was prepared for another graph directory")
    _check_inputs(manifest["inputs"])
    for name, digest in manifest["artifacts_sha256"].items():
        path = review_dir / name
        if not path.resolve().is_relative_to(review_dir.resolve()) or _sha(path) != digest:
            raise ValueError("review artifact SHA binding changed")
    graph, graph_manifest, graph_inputs = _load_graph(graph_dir)
    if any(manifest["inputs"].get(path) != digest for path, digest in graph_inputs.items()):
        raise ValueError("graph SHA binding mismatch")
    proposal = _object((review_dir / "proposal.json").read_text())
    proposal.update(materials=_rows(review_dir / "materials.jsonl"), candidates=_rows(review_dir / "candidates.jsonl"),
                    vectors=np.load(review_dir / "vectors.npy", allow_pickle=False))
    candidates = {row["candidate_id"]: row for row in proposal["candidates"]}
    decisions_sha = _sha(decisions_path)
    with decisions_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if tuple(reader.fieldnames or ()) != REVIEW_FIELDS:
            raise ValueError("review CSV columns differ from the prepared contract")
        reviews = list(reader)
    for row in reviews:
        original = candidates.get(row.get("candidate_id"))
        if original is None or any(row.get(key) != value for key, value in _review_metadata(original).items()):
            raise ValueError("review candidate metadata was substituted")
    documents = _rows(review_dir / "source_documents.jsonl")
    support_texts = {row["paper_id"]: Path(row["path"]).read_text() for row in documents}
    merged, audit = apply_reviewed_merges(graph, proposal, reviews, human_review_authorized=True, support_texts=support_texts)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        write_graph_files(merged, staging)
        _jsonl(staging / "merge_audit.jsonl", audit)
        _json(staging / "source_graph_manifest.json", graph_manifest)
        if (graph_dir / "source_rows.jsonl").is_file():
            shutil.copyfile(graph_dir / "source_rows.jsonl", staging / "source_rows.jsonl")
        report = {"schema": MERGE_SCHEMA, "stage": "reviewed_material_merge_overlay",
                  "ontology": SOURCE_MEASUREMENT_ONTOLOGY, "measurement_identity": SOURCE_MEASUREMENT_IDENTITY,
                  "graph_version": graph_manifest["graph_version"], "source_graph_dir": str(graph_dir.resolve()),
                  "review_package_manifest_sha256": _sha(review_dir / "manifest.json"),
                  "decisions_path": str(decisions_path.resolve()), "decisions_sha256": decisions_sha,
                  "accepted_rows": graph_manifest["accepted_rows"], "applied_merges": len(audit),
                  "human_review_performed": True, "human_review_authorized": True, "stats": graph_statistics(merged),
                  "quality_certified": False, "production_default_changed": False, "api_calls": 0, "gpu_training": False}
        report["artifacts_sha256"] = {p.name: _sha(p) for p in staging.iterdir() if p.is_file()}
        _json(staging / "manifest.json", report)
        _check_inputs(manifest["inputs"])
        if _sha(decisions_path) != decisions_sha:
            raise ValueError("review decisions changed during merge application")
        _rename_new_directory(staging, out_dir)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--graph-dir", type=Path, required=True)
    prepare.add_argument("--registry", type=Path, required=True)
    prepare.add_argument("--local-model-dir", type=Path, required=True)
    prepare.add_argument("--out-dir", type=Path, required=True)
    prepare.add_argument("--threshold", type=float, default=0.90)
    prepare.add_argument("--top-k", type=int, default=3)
    prepare.add_argument("--batch-size", type=int, default=16)
    apply = sub.add_parser("apply")
    apply.add_argument("--graph-dir", type=Path, required=True)
    apply.add_argument("--review-dir", type=Path, required=True)
    apply.add_argument("--decisions", type=Path, required=True)
    apply.add_argument("--out-dir", type=Path, required=True)
    apply.add_argument("--human-review-authorized", action="store_true")
    args = parser.parse_args(argv)
    attempts = []
    def network_guard(event, arguments):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            attempts.append(event)
            raise RuntimeError("material merge review is offline-only")
    sys.addaudithook(network_guard)
    try:
        if args.command == "prepare":
            result = prepare_merge_review(args.graph_dir, args.registry, args.local_model_dir, args.out_dir,
                threshold=args.threshold, top_k=args.top_k, batch_size=args.batch_size)
        else:
            result = apply_merge_review(args.graph_dir, args.review_dir, args.decisions, args.out_dir,
                                         human_review_authorized=args.human_review_authorized)
        if attempts:
            raise RuntimeError("network activity was attempted during the offline operation")
    except (ValueError, OSError, KeyError, TypeError, PermissionError) as error:
        parser.exit(2, f"material merge review failed: {error}\n")
    print(json.dumps({k: v for k, v in result.items() if k not in ("inputs", "artifacts_sha256", "implementation_sha256")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
