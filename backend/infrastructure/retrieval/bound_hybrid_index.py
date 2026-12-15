"""Source-bound, resumable CPU dense/sparse encoding for the frozen RAG corpus.

Shards are immutable and committed atomically. Encoding completion is distinct from
materializing/querying an index; a partial build can never be passed off as complete.
Existing corpus files, default vector stores and production settings are untouched.
"""
from __future__ import annotations

import fcntl
import hashlib
import importlib.metadata
import json
import math
import os
import shutil
import tempfile
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from backend.infrastructure.ingestion.retrieval_corpus import SCHEMA as CORPUS_SCHEMA
from backend.infrastructure.ingestion.retrieval_corpus import file_sha

SCHEMA = "bound_hybrid_encoding_v1"


def json_sha(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)


def model_files(path: Path) -> dict[str, str]:
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("an existing absolute local model directory is required")
    required = ("config.json", "tokenizer_config.json", "sparse_linear.pt")
    if not all((path / name).is_file() for name in required) or not any(
        (path / name).is_file() for name in ("pytorch_model.bin", "model.safetensors")
    ):
        raise ValueError("local BGE-M3 weights, tokenizer and sparse head must all be present")
    return {str(p.relative_to(path)): file_sha(p) for p in sorted(path.rglob("*")) if p.is_file()}


def file_stats(directory: Path) -> tuple:
    return tuple((str(p.relative_to(directory)), p.stat().st_size, p.stat().st_mtime_ns)
                 for p in sorted(directory.rglob("*")) if p.is_file())


def iter_rows(path: Path) -> Iterator[dict]:
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                raise ValueError(f"blank corpus row at line {line_number}")
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("metadata"), dict):
                raise ValueError(f"invalid corpus row at line {line_number}")
            metadata = row["metadata"]
            text, identity = row.get("page_content"), metadata.get("chunk_id")
            if not isinstance(text, str) or not text or not isinstance(identity, str) or not identity:
                raise ValueError(f"missing corpus content/identity at line {line_number}")
            if hashlib.sha256(text.encode()).hexdigest() != metadata.get("chunk_text_sha256"):
                raise ValueError(f"corpus text SHA mismatch at line {line_number}")
            if metadata.get("retrieval_snapshot_schema") != CORPUS_SCHEMA:
                raise ValueError("unbound legacy corpus is not accepted")
            yield row


def validate_corpus(directory: Path) -> tuple[dict, Path]:
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    if manifest.get("schema") != CORPUS_SCHEMA or type(manifest.get("chunks")) is not int or manifest["chunks"] <= 0:
        raise ValueError("a nonempty registry retrieval snapshot is required")
    artifacts = manifest.get("artifacts_sha256")
    if not isinstance(artifacts, dict) or "chunk_preview.jsonl" not in artifacts:
        raise ValueError("missing corpus artifact bindings")
    for name, expected in artifacts.items():
        path = directory / name
        if not path.resolve().is_relative_to(directory.resolve()) or file_sha(path) != expected:
            raise ValueError("corpus artifact SHA mismatch")
    sources = manifest.get("inputs_sha256")
    if not isinstance(sources, dict) or not sources:
        raise ValueError("missing original corpus source bindings")
    for name, expected in sources.items():
        if file_sha(Path(name)) != expected:
            raise ValueError("original corpus source SHA mismatch")
    chunks = directory / "chunk_preview.jsonl"
    ids = set()
    for row in iter_rows(chunks):
        identity = row["metadata"]["chunk_id"]
        if identity in ids:
            raise ValueError("duplicate corpus chunk identity")
        ids.add(identity)
    if len(ids) != manifest["chunks"]:
        raise ValueError("corpus row count differs from bound manifest")
    return manifest, chunks


class LocalBGEM3Encoder:
    """BGE-M3 CLS dense + ReLU linear sparse heads, without training/runtime downloads.

    This is the same inference math as FlagEmbedding's encoder-only M3 implementation:
    normalized CLS, per-token ReLU(linear(hidden)), max weight for each repeated token,
    excluding CLS/EOS/PAD/UNK. Compared against the installed reference on real text.
    """
    def __init__(self, model_dir: Path, *, max_length: int, threads: int) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self._torch = torch
        torch.set_num_threads(threads)
        self.tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True, trust_remote_code=False)
        self.model = AutoModel.from_pretrained(str(model_dir), local_files_only=True, trust_remote_code=False, dtype=torch.float32)
        self.model.to("cpu").eval()
        self.sparse_head = torch.nn.Linear(self.model.config.hidden_size, 1)
        self.sparse_head.load_state_dict(torch.load(model_dir / "sparse_linear.pt", map_location="cpu", weights_only=True))
        self.sparse_head.to("cpu").eval()
        self.max_length = max_length
        self.ignored_tokens = {self.tokenizer.convert_tokens_to_ids(self.tokenizer.special_tokens_map[name])
                               for name in ("cls_token", "eos_token", "pad_token", "unk_token")
                               if name in self.tokenizer.special_tokens_map}

    def encode(self, texts: list[str]) -> dict:
        torch = self._torch
        # Refuse overlong inputs rather than silently dropping part of a source chunk.
        tokens = self.tokenizer(texts, padding=True, truncation=False, return_tensors="pt")
        lengths = tokens["attention_mask"].sum(dim=1).tolist()
        if max(lengths) > self.max_length:
            raise ValueError("source chunk exceeds encoder limit; explicit windowing is required")
        with torch.inference_mode():
            hidden = self.model(**tokens).last_hidden_state
            dense = torch.nn.functional.normalize(hidden[:, 0], p=2, dim=-1).cpu().numpy()
            weights = torch.relu(self.sparse_head(hidden)).squeeze(-1).cpu().numpy()
        sparse = []
        for ids, mask, values in zip(tokens["input_ids"].tolist(), tokens["attention_mask"].tolist(), weights, strict=True):
            vector = {}
            for token, active, weight in zip(ids, mask, values, strict=True):
                if active and token not in self.ignored_tokens and weight > 0:
                    key = str(token)
                    vector[key] = max(vector.get(key, 0.0), float(weight))
            sparse.append(vector)
        return {"dense": dense, "sparse": sparse, "token_lengths": lengths}


def validate_vectors(output: dict, count: int, dimension: int, vocab_size: int, max_length: int) -> None:
    import numpy as np

    dense = np.asarray(output["dense"])
    if dense.shape != (count, dimension) or dense.dtype != np.float32 or not np.isfinite(dense).all():
        raise ValueError("invalid dense encoding shape, dtype or finite values")
    if not np.allclose(np.linalg.norm(dense, axis=1), 1, atol=1e-4):
        raise ValueError("dense encodings must be normalized")
    sparse, lengths = output["sparse"], output["token_lengths"]
    if len(sparse) != count or len(lengths) != count:
        raise ValueError("encoder output row count mismatch")
    if any(type(n) is not int or not 0 < n <= max_length for n in lengths):
        raise ValueError("invalid or truncated source token lengths")
    for vector in sparse:
        if not isinstance(vector, dict):
            raise ValueError("invalid sparse encoding")
        for token, weight in vector.items():
            if (not isinstance(token, str) or not token.isdecimal() or str(int(token)) != token
                    or not 0 <= int(token) < vocab_size or type(weight) not in (float, int)
                    or not math.isfinite(weight) or weight <= 0):
                raise ValueError("sparse encodings must contain valid token IDs and finite positive weights")


def verify_shard(path: Path, expected_start: int, contract_sha: str) -> dict:
    import numpy as np

    manifest = json.loads((path / "manifest.json").read_text())
    if manifest["start"] != expected_start or manifest["stop"] <= expected_start or manifest["contract_sha256"] != contract_sha:
        raise ValueError("shard range or build contract mismatch")
    names = {"documents.jsonl", "dense.npy", "sparse.jsonl", "token_lengths.json"}
    if set(manifest["artifacts_sha256"]) != names:
        raise ValueError("shard artifact set is incomplete")
    for name, expected in manifest["artifacts_sha256"].items():
        if file_sha(path / name) != expected:
            raise ValueError("shard artifact SHA mismatch")
    rows = list(iter_rows(path / "documents.jsonl"))
    output = {"dense": np.load(path / "dense.npy", allow_pickle=False),
              "sparse": [json.loads(line) for line in (path / "sparse.jsonl").read_text().splitlines()],
              "token_lengths": json.loads((path / "token_lengths.json").read_text())}
    count = manifest["stop"] - expected_start
    if len(rows) != count or json_sha(rows) != manifest["source_rows_sha256"]:
        raise ValueError("shard source row binding mismatch")
    validate_vectors(output, count, manifest["dimension"], manifest["vocab_size"], manifest["max_length"])
    return manifest


def _versions() -> dict:
    return {name: importlib.metadata.version(name) for name in ("numpy", "torch", "transformers", "tokenizers")}


def build_encoding(
    corpus_dir: Path, model_dir: Path, out_dir: Path, *, resume: bool = False,
    batch_size: int = 8, shard_size: int = 256, threads: int = 4, max_length: int = 1024,
    max_new_shards: int = 0, encoder_factory: Callable = LocalBGEM3Encoder,
) -> dict:
    """Encode the entire bound corpus, stopping only at an explicit bound/STOP or failure."""
    import numpy as np

    for value in (batch_size, shard_size, threads, max_length):
        if type(value) is not int or value <= 0:
            raise ValueError("batch/shard sizes, threads and token limit must be positive integers")
    if type(max_new_shards) is not int or max_new_shards < 0:
        raise ValueError("max_new_shards must be nonnegative")
    if shard_size % batch_size:
        raise ValueError("shard_size must be a multiple of batch_size")
    corpus_dir, model_dir, out_dir = corpus_dir.resolve(), model_dir.resolve(), out_dir.resolve()
    if out_dir in (corpus_dir, model_dir) or out_dir.is_relative_to(corpus_dir) or out_dir.is_relative_to(model_dir):
        raise ValueError("encoding output must be separate from corpus and model inputs")
    if out_dir.exists() and not resume:
        raise FileExistsError("encoding requires a new output directory or explicit --resume")
    if resume and not (out_dir / "contract.json").is_file():
        raise ValueError("resume requires an existing bound encoding contract")
    out_dir.mkdir(parents=True, exist_ok=resume)
    with (out_dir / "writer.lock").open("a+") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise RuntimeError("another process is writing this encoding") from error
        corpus, chunks = validate_corpus(corpus_dir)
        signature = model_files(model_dir)
        config = json.loads((model_dir / "config.json").read_text())
        dimension, vocab_size = config["hidden_size"], config["vocab_size"]
        contract = {"schema": SCHEMA, "corpus_manifest_path": str(corpus_dir / "manifest.json"),
                    "corpus_manifest_sha256": file_sha(corpus_dir / "manifest.json"),
                    "chunk_path": str(chunks), "chunk_file_sha256": file_sha(chunks),
                    "total_chunks": corpus["chunks"], "model_dir": str(model_dir),
                    "model_files_sha256": signature, "model_content_sha256": json_sha(signature),
                    "batch_size": batch_size, "shard_size": shard_size, "threads": threads,
                    "max_length": max_length, "dimension": dimension, "vocab_size": vocab_size,
                    "device": "cpu", "dtype": "float32", "pooling": "normalized_cls",
                    "sparse": "relu_linear_max_per_token_excluding_cls_eos_pad_unk",
                    "implementation_sha256": file_sha(Path(__file__)), "package_versions": _versions(),
                    "encoder": f"{encoder_factory.__module__}.{encoder_factory.__qualname__}",
                    "quality_certified": False, "training_authorized": False}
        contract_path = out_dir / "contract.json"
        if resume:
            if json.loads(contract_path.read_text()) != contract:
                raise ValueError("resume inputs, model, implementation or encoding parameters changed")
        else:
            write_json(contract_path, contract)
        contract_sha = json_sha(contract)
        shards_dir = out_dir / "shards"
        shards_dir.mkdir(exist_ok=True)
        completed = []
        offset = 0
        for path in sorted(shards_dir.iterdir()):
            if not path.is_dir() or path.name != f"{offset:09d}":
                raise ValueError("nonconsecutive or unknown shard")
            manifest = verify_shard(path, offset, contract_sha)
            if manifest["stop"] > corpus["chunks"] or manifest["dimension"] != dimension or manifest["vocab_size"] != vocab_size or manifest["max_length"] != max_length:
                raise ValueError("shard geometry differs from the corpus/model contract")
            completed.append({"path": str(path.relative_to(out_dir)), "manifest_sha256": file_sha(path / "manifest.json")})
            offset = manifest["stop"]
        if offset and offset != corpus["chunks"] and offset % shard_size:
            raise ValueError("a nonfinal shard does not follow the bound shard size")
        started = time.monotonic()
        start_offset, new_shards, encoder = offset, 0, None
        stats = file_stats(model_dir)
        chunk_stat = (chunks.stat().st_size, chunks.stat().st_mtime_ns)
        def progress(status: str, **extra) -> dict:
            value = {"schema": SCHEMA, "status": status, "pid": os.getpid(), "updated_unix": time.time(),
                     "encoded_chunks": offset, "total_chunks": corpus["chunks"],
                     "new_chunks_this_session": offset - start_offset, "elapsed_seconds": time.monotonic() - started,
                     "encoding_complete": offset == corpus["chunks"], "index_materialized": False,
                     "quality_certified": False, "model_api_calls": 0, "training": False, **extra}
            write_json(out_dir / "progress.json", value)
            print(json.dumps(value, ensure_ascii=False), flush=True)
            return value
        progress("encoding")
        try:
            rows_iter = iter_rows(chunks)
            # Verify committed documents against the exact original prefix on resume.
            for committed in completed:
                for saved in iter_rows(out_dir / committed["path"] / "documents.jsonl"):
                    if next(rows_iter) != saved:
                        raise ValueError("committed shard differs from the original corpus row")
            while offset < corpus["chunks"]:
                if (out_dir / "STOP").exists() or (max_new_shards and new_shards >= max_new_shards):
                    return progress("stopped", reason="STOP" if (out_dir / "STOP").exists() else "session_shard_bound")
                if file_stats(model_dir) != stats or (chunks.stat().st_size, chunks.stat().st_mtime_ns) != chunk_stat:
                    raise ValueError("model or corpus changed during encoding")
                rows = []
                for _ in range(min(shard_size, corpus["chunks"] - offset)):
                    rows.append(next(rows_iter))
                if encoder is None:
                    encoder = encoder_factory(model_dir, max_length=max_length, threads=threads)
                dense_parts, sparse_rows, lengths = [], [], []
                for start in range(0, len(rows), batch_size):
                    batch = rows[start:start + batch_size]
                    encoded = encoder.encode([row["page_content"] for row in batch])
                    validate_vectors(encoded, len(batch), dimension, vocab_size, max_length)
                    dense_parts.append(encoded["dense"])
                    sparse_rows.extend(encoded["sparse"])
                    lengths.extend(encoded["token_lengths"])
                if file_stats(model_dir) != stats or (chunks.stat().st_size, chunks.stat().st_mtime_ns) != chunk_stat:
                    raise ValueError("model or corpus changed while a shard was being encoded")
                staging_root = out_dir / "staging"
                staging_root.mkdir(exist_ok=True)
                staging = Path(tempfile.mkdtemp(prefix=f"{offset:09d}-", dir=staging_root))
                try:
                    for name, records in (("documents.jsonl", rows), ("sparse.jsonl", sparse_rows)):
                        with (staging / name).open("w", encoding="utf-8") as handle:
                            for row in records:
                                handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")
                    np.save(staging / "dense.npy", np.concatenate(dense_parts), allow_pickle=False)
                    write_json(staging / "token_lengths.json", lengths)
                    manifest = {"start": offset, "stop": offset + len(rows), "contract_sha256": contract_sha,
                                "source_rows_sha256": json_sha(rows), "dimension": dimension, "vocab_size": vocab_size,
                                "max_length": max_length, "token_length_max": max(lengths),
                                "sparse_nnz": sum(map(len, sparse_rows)),
                                "artifacts_sha256": {name: file_sha(staging / name) for name in
                                    ("documents.jsonl", "sparse.jsonl", "dense.npy", "token_lengths.json")}}
                    write_json(staging / "manifest.json", manifest)
                    verify_shard(staging, offset, contract_sha)
                    target = shards_dir / f"{offset:09d}"
                    staging.rename(target)
                except BaseException:
                    shutil.rmtree(staging)
                    raise
                completed.append({"path": str(target.relative_to(out_dir)), "manifest_sha256": file_sha(target / "manifest.json")})
                offset += len(rows)
                new_shards += 1
                progress("encoding")
            if next(rows_iter, None) is not None:
                raise ValueError("corpus grew beyond the bound count")
            # Full source/model SHA check again before marking even encoding complete.
            validate_corpus(corpus_dir)
            if model_files(model_dir) != signature:
                raise ValueError("model contents changed during encoding")
            write_json(out_dir / "encoding_manifest.json", {"schema": SCHEMA, "contract_sha256": contract_sha,
                       "total_chunks": offset, "shards": completed, "encoding_complete": True,
                       "index_materialized": False, "quality_certified": False})
            return progress("encoded_pending_materialization")
        except BaseException as error:
            progress("failed", error_type=type(error).__name__)
            raise
