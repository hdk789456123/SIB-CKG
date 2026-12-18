"""Frozen ten-query CLIP / existing-description retrieval, offline and AI disclosed.

This script never imports an API model. Missing route rankings receive zero macro
Recall@5; references are AI-assisted, so no human_reviewed scope is claimed.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/eval/r2b/batch5-20261218"
INDEX = ROOT / "outputs/audit/20261214-r2b-figure-index/index_dense_v6_final"


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def score_retrieval(queries, ranking, candidates):
    """Macro mean includes every frozen query; reject duplicates/outside identities."""
    ids = {q["query_id"] for q in queries}
    if len(ids) != len(queries) or set(ranking) - ids:
        raise ValueError("duplicate or unknown query")
    cases = []
    for q in queries:
        relevant = set(q["relevant_ids"])
        top = ranking.get(q["query_id"], [])
        if not relevant or len(relevant) != len(q["relevant_ids"]) or not relevant <= candidates:
            raise ValueError("invalid qrels")
        if len(top) > 5 or len(top) != len(set(top)) or not set(top) <= candidates:
            raise ValueError("invalid ranking")
        hits = sorted(relevant.intersection(top))
        cases.append({"query_id": q["query_id"], "relevant": len(relevant),
                      "hits": len(hits), "hit_ids": hits, "recall_at_5": len(hits) / len(relevant),
                      "top5": top})
    if not cases:
        raise ValueError("empty query set")
    return {"queries": len(cases), "macro_recall_at_5": sum(c["recall_at_5"] for c in cases) / len(cases),
            "ranked_queries": sum(bool(c["top5"]) for c in cases), "cases": cases}


def rank_scores(scores, identities):
    return [[{"sample_id": identities[i], "score": float(row[i])} for i in
             sorted(range(len(identities)), key=lambda j: (-float(row[j]), identities[j]))[:5]]
            for row in scores]


def clip_rank(labels, queries):
    import numpy as np
    import torch
    from PIL import Image
    from transformers import ChineseCLIPModel, ChineseCLIPProcessor

    cache = Path.home() / ".cache/huggingface/hub/models--OFA-Sys--chinese-clip-vit-base-patch16"
    # One existing snapshot contains config, vocab, processor and original .bin weights.
    # The other weight-only snapshot is not completed by downloading missing files.
    snapshot = cache / "snapshots/36e679e65c2a2fead755ae21162091293ad37834"
    required = ["config.json", "vocab.txt", "pytorch_model.bin", "preprocessor_config.json"]
    signatures = {name: sha(snapshot / name) for name in required}
    torch.set_num_threads(2)
    model = ChineseCLIPModel.from_pretrained(snapshot, local_files_only=True).to("cpu").eval()
    processor = ChineseCLIPProcessor.from_pretrained(snapshot, local_files_only=True)

    def features(value):
        if hasattr(value, "pooler_output"):
            value = value.pooler_output
        return value / value.norm(dim=-1, keepdim=True)

    vectors = []
    with torch.inference_mode():
        for start in range(0, len(labels), 8):
            images = []
            for row in labels[start:start + 8]:
                with Image.open(row["image_path"]) as image:
                    images.append(image.convert("RGB"))
            inputs = processor(images=images, return_tensors="pt")
            vectors.append(features(model.get_image_features(**inputs)).cpu().numpy())
        inputs = processor(text=[q["query"] for q in queries], padding=True,
                           truncation=True, return_tensors="pt")
        text = features(model.get_text_features(**inputs)).cpu().numpy()
    scores = text @ np.concatenate(vectors).T
    return rank_scores(scores, [r["sample_id"] for r in labels]), {
        "requested_model": "OFA-Sys/chinese-clip-vit-base-patch16", "snapshot": str(snapshot),
        "files_sha256": signatures, "device": "cpu", "image_vectors": len(labels),
        "query_vectors": len(queries), "similarity": "L2-normalized cosine"}


def description_rank(labels, queries):
    import numpy as np
    from sentence_transformers import SentenceTransformer

    manifest = json.loads((INDEX / "manifest.json").read_text())
    for name, digest in manifest["artifacts_sha256"].items():
        if sha(INDEX / name) != digest:
            raise ValueError("bound figure index changed: " + name)
    bound = manifest["model"]
    for name, digest in bound["files_sha256"].items():
        if sha(Path(bound["path"]) / name) != digest:
            raise ValueError("bound query encoder changed: " + name)
    docs = [json.loads(line) for line in (INDEX / "documents.jsonl").read_text().splitlines()]
    identity_by_sha = {r["image_sha256"]: r["sample_id"] for r in labels}
    identities = [identity_by_sha[d["metadata"]["image_sha256"]] for d in docs]
    if len(set(identities)) != 99 or set(identity_by_sha.values()) - set(identities) != {"F017"}:
        raise ValueError("description candidate identity contract changed")
    model = SentenceTransformer(bound["path"], device="cpu", local_files_only=True,
                                trust_remote_code=False)
    encoded = model.encode([q["query"] for q in queries], normalize_embeddings=True,
                           show_progress_bar=False, convert_to_numpy=True)
    vectors = json.loads((INDEX / "vectors.json").read_text())
    matrix = np.asarray(vectors["vectors"], dtype=np.float64)
    matrix /= np.linalg.norm(matrix, axis=1, keepdims=True)
    window_scores = encoded @ matrix.T
    scores = np.full((len(queries), len(docs)), -np.inf)
    for i, document in enumerate(vectors["document_indices"]):
        scores[:, document] = np.maximum(scores[:, document], window_scores[:, i])
    return rank_scores(scores, identities), {
        "index": str(INDEX.relative_to(ROOT)), "manifest_sha256": sha(INDEX / "manifest.json"),
        "encoder": bound, "description_documents": len(docs), "windows": len(matrix),
        "missing_description_ids": ["F017"],
        "text_scope": "existing index combines parser caption, VLM description and publication context",
        "similarity": "cosine, max over bound description windows"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", type=Path, default=OUT)
    args = parser.parse_args(argv)
    out = args.out_dir
    if (out / "retrieval_comparison.json").exists():
        raise FileExistsError("frozen retrieval result already exists")
    freeze = json.loads((out / "retrieval_freeze.json").read_text())
    for name, key in [("retrieval_qrels.json", "qrels_sha256"),
                      ("retrieval_candidates.json", "candidate_corpus_sha256")]:
        if sha(out / name) != freeze[key]:
            raise ValueError("frozen retrieval input changed")
    labels_path = ROOT / "data/gold/figure_types.csv"
    if sha(labels_path) != freeze["source_csv_sha256"]:
        raise ValueError("figure source changed")
    with labels_path.open(encoding="utf-8-sig", newline="") as stream:
        labels = list(csv.DictReader(stream))
    candidates = json.loads((out / "retrieval_candidates.json").read_text())["figures"]
    if len(labels) != 100 or [r["sample_id"] for r in labels] != [r["sample_id"] for r in candidates]:
        raise ValueError("fixed candidate set changed")
    for row, candidate in zip(labels, candidates, strict=True):
        if sha(row["image_path"]) != candidate["image_sha256"]:
            raise ValueError("original image identity mismatch")
    queries = json.loads((out / "retrieval_qrels.json").read_text())["queries"]
    if len(queries) != 10:
        raise ValueError("exactly ten frozen queries required")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1",
                      TOKENIZERS_PARALLELISM="false", HF_HUB_DISABLE_XET="1")
    blocked = []
    original_connect, original_connect_ex = socket.socket.connect, socket.socket.connect_ex

    def deny(_socket, address):
        blocked.append(str(address))
        raise OSError("offline retrieval forbids network")

    socket.socket.connect = socket.socket.connect_ex = deny
    results = {}
    try:
        for name, function in [("clip", clip_rank), ("vlm_description", description_rank)]:
            start = time.perf_counter()
            try:
                rows, metadata = function(labels, queries)
                payload = {"status": "ok", "metadata": metadata, "rankings": {
                    q["query_id"]: ranking for q, ranking in zip(queries, rows, strict=True)}}
            except Exception as error:
                payload = {"status": "error", "error": f"{type(error).__name__}: {error}", "rankings": {}}
            payload["elapsed_seconds"] = time.perf_counter() - start
            write(out / f"{name}_top5.json", payload)
            rankings = {q: [r["sample_id"] for r in ranking] for q, ranking in payload["rankings"].items()}
            results[name] = {"status": payload["status"], **score_retrieval(
                queries, rankings, {r["sample_id"] for r in labels})}
            print(f"{name}: status={payload['status']}; macro_Recall@5={results[name]['macro_recall_at_5']:.6f}; "
                  f"ranked_queries={results[name]['ranked_queries']}/10", flush=True)
    finally:
        socket.socket.connect, socket.socket.connect_ex = original_connect, original_connect_ex
    report = {"review_method": "AI辅助审核", "review_entry": "AI-R2B-002",
              "quality_certified": False, "plan_acceptance_claimed": False,
              "candidate_images": 100, "description_images": 99, "missing_description_ids": ["F017"],
              "qrels_sha256": freeze["qrels_sha256"], "frozen_question_changes": 0,
              "external_model_API_calls": 0, "blocked_network_attempts": blocked,
              "methods": results,
              "limitations": ["AI辅助qrels，非人工盲审；沿用此前看图标签，参考不独立。",
                              "十题为图类型检索，不代表数值读图或任意科学问答。",
                              "同一英文问题无改写；中文CLIP对英文的适配影响可比性。",
                              "VLM侧为既有描述索引（含原图注和来源上下文），非纯描述文本消融。",
                              "F017保留为相关图，但VLM缺描述；Recall@5分母保留全部相关图。"]}
    write(out / "retrieval_comparison.json", report)
    lines = ["# 10题离线图检索对比（AI-R2B-002）", "",
             "AI辅助审核；quality_certified=false；plan_acceptance_claimed=false。",
             f"冻结qrels SHA256: `{freeze['qrels_sha256']}`。排名前冻结，不按排名补相关图。",
             "100图固定语料；VLM仅99描述，F017缺失且不重试。Recall@5按每题命中/全部相关图后对10题宏平均，缺排名记0。", "",
             "|query|CLIP Recall@5|VLM描述 Recall@5|", "|---|---:|---:|"]
    for i, query in enumerate(queries):
        lines.append(f"|{query['query_id']}|{results['clip']['cases'][i]['recall_at_5']:.6f}|"
                     f"{results['vlm_description']['cases'][i]['recall_at_5']:.6f}|")
    lines += ["", *(f"{name}: macro Recall@5={result['macro_recall_at_5']:.6f}; status={result['status']}。"
                      for name, result in results.items()), "", *report["limitations"], "",
              f"外部模型API=0；blocked_network_attempts={len(blocked)}。", ""]
    (out / "retrieval_comparison.md").write_text("\n".join(lines))
    print(f"candidate_images=100; description_images=99; queries=10; API_calls=0; blocked_network_attempts={len(blocked)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
