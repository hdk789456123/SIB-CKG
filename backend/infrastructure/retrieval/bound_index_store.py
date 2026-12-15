"""Materialize complete dual-encoding shards into Chroma and compact sparse arrays.

Original documents live in a SHA-bound read-only SQLite catalog. Chroma supplies
dense candidate identities; sparse CSR arrays avoid loading millions of Python
dictionaries. This is an explicit optional index, never a default-store migration.
"""
from __future__ import annotations

import array
import fcntl
import importlib.metadata
import json
import math
import shutil
import sqlite3
import tempfile
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from pathlib import Path

from langchain_core.documents import Document

from backend.infrastructure.ingestion.retrieval_corpus import file_sha
from backend.infrastructure.retrieval.bound_hybrid_index import (
    SCHEMA as ENCODING_SCHEMA,
)
from backend.infrastructure.retrieval.bound_hybrid_index import (
    LocalBGEM3Encoder,
    file_stats,
    iter_rows,
    json_sha,
    model_files,
    validate_corpus,
    verify_shard,
    write_json,
)

SCHEMA = "bound_hybrid_index_v1"
ARTIFACTS = ("documents.sqlite3", "sparse_data.npy", "sparse_indices.npy", "sparse_indptr.npy")


def _read_complete_encoding(directory: Path) -> tuple[dict, dict]:
    contract = json.loads((directory / "contract.json").read_text())
    manifest = json.loads((directory / "encoding_manifest.json").read_text())
    if (contract.get("schema") != ENCODING_SCHEMA or manifest.get("schema") != ENCODING_SCHEMA
            or manifest.get("encoding_complete") is not True or manifest.get("contract_sha256") != json_sha(contract)
            or manifest.get("total_chunks") != contract["total_chunks"]):
        raise ValueError("materialization requires a complete bound encoding")
    corpus_dir = Path(contract["corpus_manifest_path"]).parent
    if (file_sha(corpus_dir / "manifest.json") != contract["corpus_manifest_sha256"]
            or file_sha(Path(contract["chunk_path"])) != contract["chunk_file_sha256"]):
        raise ValueError("encoding corpus binding changed")
    corpus, _ = validate_corpus(corpus_dir)
    if corpus["chunks"] != contract["total_chunks"] or model_files(Path(contract["model_dir"])) != contract["model_files_sha256"]:
        raise ValueError("encoding source/model contents changed")
    return contract, manifest


def _shards(directory: Path, contract: dict, manifest: dict):
    original = iter_rows(Path(contract["chunk_path"]))
    offset = 0
    expected_paths = []
    for part in manifest["shards"]:
        path = directory / part["path"]
        if path.parent != directory / "shards" or path.name != f"{offset:09d}" or path.is_symlink():
            raise ValueError("encoding shard path/range is invalid")
        if file_sha(path / "manifest.json") != part["manifest_sha256"]:
            raise ValueError("encoding shard manifest changed")
        shard = verify_shard(path, offset, json_sha(contract))
        if (shard["dimension"], shard["vocab_size"], shard["max_length"]) != (
            contract["dimension"], contract["vocab_size"], contract["max_length"]
        ):
            raise ValueError("encoding shard geometry changed")
        rows = list(iter_rows(path / "documents.jsonl"))
        if any(next(original, None) != row for row in rows):
            raise ValueError("encoding documents differ from the original corpus")
        expected_paths.append(path)
        yield path, shard, rows
        offset = shard["stop"]
    if offset != contract["total_chunks"] or next(original, None) is not None:
        raise ValueError("encoding does not cover the full bound corpus")
    if set((directory / "shards").iterdir()) != set(expected_paths):
        raise ValueError("encoding contains unbound shard directories")


def _client(path: Path):
    import chromadb
    from chromadb.config import Settings

    return chromadb.PersistentClient(path=str(path), settings=Settings(anonymized_telemetry=False, allow_reset=False))


def materialize_index(encoding_dir: Path, out_dir: Path, *, collection_name: str = "registry_bge_m3",
                      resume: bool = False) -> dict:
    """Reuse completed embeddings; resumable upserts never call an embedding model."""
    import numpy as np

    encoding_dir, out_dir = encoding_dir.resolve(), out_dir.resolve()
    if out_dir == encoding_dir or out_dir.is_relative_to(encoding_dir):
        raise ValueError("materialized index must be outside immutable encoding inputs")
    if out_dir.exists() and not resume:
        raise FileExistsError("materialization requires a new output directory or explicit resume")
    if resume and not (out_dir / "materialization_contract.json").is_file():
        raise ValueError("resume requires an existing materialization contract")
    with (encoding_dir / "writer.lock").open("a+") as source_lock:
        fcntl.flock(source_lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
        contract, encoding_manifest = _read_complete_encoding(encoding_dir)
        materialization = {"schema": SCHEMA, "encoding_dir": str(encoding_dir),
                           "encoding_manifest_sha256": file_sha(encoding_dir / "encoding_manifest.json"),
                           "encoding_contract_sha256": json_sha(contract), "collection_name": collection_name,
                           "implementation_sha256": file_sha(Path(__file__)),
                           "package_versions": {n: importlib.metadata.version(n) for n in ("chromadb", "numpy", "scipy")}}
        out_dir.mkdir(parents=True, exist_ok=resume)
        with (out_dir / "writer.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            contract_path = out_dir / "materialization_contract.json"
            if resume:
                if json.loads(contract_path.read_text()) != materialization:
                    raise ValueError("materialization inputs or implementation changed")
                if (out_dir / "manifest.json").exists():
                    return validate_materialized_index(out_dir, verify_dense=True)
            else:
                write_json(contract_path, materialization)
            client = _client(out_dir / "chroma")
            collection = client.get_or_create_collection(name=collection_name, embedding_function=None,
                metadata={"hnsw:space": "cosine", "encoding_contract_sha256": json_sha(contract)})
            if (collection.metadata or {}).get("encoding_contract_sha256") != json_sha(contract):
                raise ValueError("dense collection belongs to a different encoding")
            staging = Path(tempfile.mkdtemp(prefix="materialize-", dir=out_dir))
            started = time.monotonic()
            data, indices, indptr = array.array("f"), array.array("i"), array.array("q", [0])
            count = 0
            try:
                with sqlite3.connect(staging / "documents.sqlite3") as catalog:
                    catalog.execute("CREATE TABLE documents (row_index INTEGER PRIMARY KEY, chunk_id TEXT UNIQUE NOT NULL, row_json TEXT NOT NULL)")
                    for path, shard, rows in _shards(encoding_dir, contract, encoding_manifest):
                        dense = np.load(path / "dense.npy", allow_pickle=False)
                        ids = [row["metadata"]["chunk_id"] for row in rows]
                        collection.upsert(ids=ids, embeddings=dense,
                            metadatas=[{"row_index": shard["start"] + i,
                                        "chunk_text_sha256": row["metadata"]["chunk_text_sha256"]} for i, row in enumerate(rows)])
                        stored = collection.get(ids=ids, include=["embeddings", "metadatas"])
                        positions = {identity: i for i, identity in enumerate(stored["ids"])}
                        if set(positions) != set(ids) or stored["embeddings"] is None:
                            raise ValueError("dense collection did not store the exact shard identities")
                        for i, row in enumerate(rows):
                            pos = positions[ids[i]]
                            metadata = stored["metadatas"][pos]
                            if (metadata["row_index"] != count + i
                                    or metadata["chunk_text_sha256"] != row["metadata"]["chunk_text_sha256"]
                                    or not np.allclose(stored["embeddings"][pos], dense[i], atol=2e-6, rtol=0)):
                                raise ValueError("dense collection vector/provenance replay differs")
                        sparse_rows = [json.loads(line) for line in (path / "sparse.jsonl").read_text().splitlines()]
                        for vector in sparse_rows:
                            for token in sorted(vector, key=int):
                                indices.append(int(token))
                                data.append(vector[token])
                            indptr.append(len(data))
                        catalog.executemany("INSERT INTO documents VALUES (?, ?, ?)",
                            [(count + i, ids[i], json.dumps(row, ensure_ascii=False, allow_nan=False)) for i, row in enumerate(rows)])
                        catalog.commit()
                        count += len(rows)
                        write_json(out_dir / "progress.json", {"status": "materializing", "rows": count,
                                   "total_chunks": contract["total_chunks"], "updated_unix": time.time(),
                                   "elapsed_seconds": time.monotonic() - started, "model_calls": 0})
                if collection.count() != count:
                    raise ValueError("dense collection contains missing or additional identities")
                np.save(staging / "sparse_data.npy", np.asarray(data, dtype=np.float32), allow_pickle=False)
                np.save(staging / "sparse_indices.npy", np.asarray(indices, dtype=np.int32), allow_pickle=False)
                np.save(staging / "sparse_indptr.npy", np.asarray(indptr, dtype=np.int64), allow_pickle=False)
                if _read_complete_encoding(encoding_dir) != (contract, encoding_manifest):
                    raise ValueError("encoding changed during materialization")
                for name in ARTIFACTS:
                    (staging / name).replace(out_dir / name)
                manifest = {"schema": SCHEMA, "status": "complete", "rows": count,
                            "dimension": contract["dimension"], "vocab_size": contract["vocab_size"],
                            "sparse_nnz": len(data), "collection_name": collection_name,
                            "encoding_dir": str(encoding_dir), "encoding_contract_sha256": json_sha(contract),
                            "encoding_manifest_sha256": materialization["encoding_manifest_sha256"],
                            "materialization_contract_sha256": json_sha(materialization),
                            "artifacts_sha256": {name: file_sha(out_dir / name) for name in ARTIFACTS},
                            "dense_storage_binding": "logical vectors/identities/provenance replayed against every immutable encoding shard; mutable database files are not SHA-bound",
                            "quality_certified": False, "model_calls": 0, "training": False}
                # Last marker: no interrupted or partial materialization has this manifest.
                write_json(out_dir / "manifest.json", manifest)
                write_json(out_dir / "progress.json", {"status": "complete", "rows": count,
                           "elapsed_seconds": time.monotonic() - started, "model_calls": 0})
                return manifest
            except BaseException as error:
                write_json(out_dir / "progress.json", {"status": "failed", "rows": count,
                           "error_type": type(error).__name__, "updated_unix": time.time()})
                raise
            finally:
                shutil.rmtree(staging)


def validate_materialized_index(directory: Path, *, verify_dense: bool = True) -> dict:
    """Recheck complete source coverage, exact catalog and all dense/sparse values."""
    import numpy as np

    directory = directory.resolve()
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("schema") != SCHEMA or manifest.get("status") != "complete" or set(manifest["artifacts_sha256"]) != set(ARTIFACTS):
        raise ValueError("a complete bound hybrid index is required")
    materialization = json.loads((directory / "materialization_contract.json").read_text())
    if json_sha(materialization) != manifest["materialization_contract_sha256"]:
        raise ValueError("materialization contract changed")
    encoding_dir = Path(manifest["encoding_dir"])
    if file_sha(encoding_dir / "encoding_manifest.json") != manifest["encoding_manifest_sha256"]:
        raise ValueError("encoding manifest changed")
    contract, encoding_manifest = _read_complete_encoding(encoding_dir)
    if json_sha(contract) != manifest["encoding_contract_sha256"] or contract["total_chunks"] != manifest["rows"]:
        raise ValueError("index and encoding coverage differ")
    if (manifest["dimension"], manifest["vocab_size"]) != (contract["dimension"], contract["vocab_size"]):
        raise ValueError("materialized geometry changed")
    for name, expected in manifest["artifacts_sha256"].items():
        if file_sha(directory / name) != expected:
            raise ValueError("materialized artifact SHA mismatch")
    data = np.load(directory / "sparse_data.npy", mmap_mode="r", allow_pickle=False)
    indices = np.load(directory / "sparse_indices.npy", mmap_mode="r", allow_pickle=False)
    indptr = np.load(directory / "sparse_indptr.npy", mmap_mode="r", allow_pickle=False)
    if (data.dtype != np.float32 or indices.dtype != np.int32 or indptr.dtype != np.int64
            or data.shape != (manifest["sparse_nnz"],) or indices.shape != data.shape
            or indptr.shape != (manifest["rows"] + 1,) or indptr[0] != 0 or indptr[-1] != len(data)
            or np.any(np.diff(indptr) < 0) or not np.isfinite(data).all() or np.any(data <= 0)
            or np.any(indices < 0) or np.any(indices >= manifest["vocab_size"])):
        raise ValueError("invalid compact sparse index geometry or weights")
    collection = None
    if verify_dense:
        collection = _client(directory / "chroma").get_collection(manifest["collection_name"], embedding_function=None)
        if collection.count() != manifest["rows"] or (collection.metadata or {}).get("encoding_contract_sha256") != json_sha(contract):
            raise ValueError("dense collection identity/count changed")
    with sqlite3.connect((directory / "documents.sqlite3").as_uri() + "?mode=ro", uri=True) as catalog:
        if catalog.execute("SELECT COUNT(*) FROM documents").fetchone()[0] != manifest["rows"]:
            raise ValueError("document catalog count mismatch")
        for path, shard, rows in _shards(encoding_dir, contract, encoding_manifest):
            stored = catalog.execute("SELECT row_index, chunk_id, row_json FROM documents WHERE row_index >= ? AND row_index < ? ORDER BY row_index",
                                     (shard["start"], shard["stop"])).fetchall()
            if len(stored) != len(rows) or any((i != shard["start"] + j or identity != rows[j]["metadata"]["chunk_id"] or json.loads(value) != rows[j])
                                             for j, (i, identity, value) in enumerate(stored)):
                raise ValueError("document catalog source replay mismatch")
            sparse_rows = [json.loads(line) for line in (path / "sparse.jsonl").read_text().splitlines()]
            for i, vector in enumerate(sparse_rows, shard["start"]):
                start, stop = indptr[i], indptr[i + 1]
                tokens = sorted(vector, key=int)
                if not np.array_equal(indices[start:stop], [int(t) for t in tokens]) or not np.array_equal(data[start:stop], np.asarray([vector[t] for t in tokens], dtype=np.float32)):
                    raise ValueError("compact sparse values differ from the immutable encoding")
            if collection is not None:
                ids = [r["metadata"]["chunk_id"] for r in rows]
                result = collection.get(ids=ids, include=["embeddings", "metadatas"])
                positions = {identity: i for i, identity in enumerate(result["ids"])}
                expected = np.load(path / "dense.npy", allow_pickle=False)
                if set(positions) != set(ids) or result["embeddings"] is None:
                    raise ValueError("dense collection identities changed")
                for i, identity in enumerate(ids):
                    position = positions[identity]
                    if (not np.allclose(result["embeddings"][position], expected[i], atol=2e-6, rtol=0)
                            or result["metadatas"][position] != {"row_index": shard["start"] + i,
                                "chunk_text_sha256": rows[i]["metadata"]["chunk_text_sha256"]}):
                        raise ValueError("dense collection vector/provenance replay differs")
    return manifest


class BoundHybridIndex:
    def __init__(self, directory: Path, *, encoder_factory=LocalBGEM3Encoder) -> None:
        import numpy as np
        from scipy.sparse import csr_matrix

        self.directory = directory.resolve()
        self.manifest = validate_materialized_index(self.directory)
        self.contract = json.loads((Path(self.manifest["encoding_dir"]) / "contract.json").read_text())
        self._encoder_factory, self._encoder = encoder_factory, None
        self._query_lock = threading.RLock()
        self._query_cache = OrderedDict()
        self._model_stats = file_stats(Path(self.contract["model_dir"]))
        self._artifact_stats = {name: (self.directory / name).stat() for name in (*ARTIFACTS, "manifest.json")}
        self._corpus_stats = {Path(self.contract[name]): Path(self.contract[name]).stat()
                              for name in ("chunk_path", "corpus_manifest_path")}
        self._collection = _client(self.directory / "chroma").get_collection(self.manifest["collection_name"], embedding_function=None)
        self._catalog = sqlite3.connect((self.directory / "documents.sqlite3").as_uri() + "?mode=ro", uri=True, check_same_thread=False)
        arrays = [np.load(self.directory / f"sparse_{name}.npy", mmap_mode="r", allow_pickle=False) for name in ("data", "indices", "indptr")]
        self._sparse = csr_matrix(tuple(arrays), shape=(self.manifest["rows"], self.manifest["vocab_size"]), copy=False)

    def _check_inputs(self) -> None:
        if file_stats(Path(self.contract["model_dir"])) != self._model_stats:
            raise ValueError("bound query model changed")
        for name, stat in self._artifact_stats.items():
            current = (self.directory / name).stat()
            if (current.st_size, current.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
                raise ValueError("immutable index artifact changed during query service")
        for path, stat in self._corpus_stats.items():
            current = path.stat()
            if (current.st_size, current.st_mtime_ns) != (stat.st_size, stat.st_mtime_ns):
                raise ValueError("bound BM25 corpus changed during query service")

    def _encode(self, query: str) -> dict:
        if query in self._query_cache:
            self._query_cache.move_to_end(query)
            return self._query_cache[query]
        if self._encoder is None:
            self._encoder = self._encoder_factory(Path(self.contract["model_dir"]), max_length=self.contract["max_length"], threads=self.contract["threads"])
        from backend.infrastructure.retrieval.bound_hybrid_index import validate_vectors
        output = self._encoder.encode([query])
        validate_vectors(output, 1, self.contract["dimension"], self.contract["vocab_size"], self.contract["max_length"])
        self._query_cache[query] = output
        if len(self._query_cache) > 16:
            self._query_cache.popitem(last=False)
        return output

    def _document(self, index: int, channel: str, score: float) -> Document:
        if not math.isfinite(score):
            raise ValueError("nonfinite retrieval score")
        stored = self._catalog.execute("SELECT row_json FROM documents WHERE row_index = ?", (index,)).fetchone()
        if stored is None:
            raise ValueError("query points to a missing document")
        row = json.loads(stored[0])
        return Document(page_content=row["page_content"], metadata={**row["metadata"], "retrieval_channel": channel, "retrieval_score": score})

    def search(self, query: str, *, top_k: int, channel: str) -> list[Document]:
        import numpy as np

        if type(top_k) is not int or top_k <= 0 or channel not in {"dense", "sparse"}:
            raise ValueError("positive top_k and dense/sparse channel required")
        self._check_inputs()
        if not query.strip():
            return []
        with self._query_lock:
            output = self._encode(query)
        if channel == "dense":
            result = self._collection.query(query_embeddings=output["dense"], n_results=min(top_k, self.manifest["rows"]), include=["metadatas", "distances"])
            documents = []
            for identity, metadata, distance in zip(result["ids"][0], result["metadatas"][0], result["distances"][0], strict=True):
                document = self._document(metadata["row_index"], "dense", 1 - float(distance))
                if identity != document.metadata["chunk_id"] or metadata["chunk_text_sha256"] != document.metadata["chunk_text_sha256"]:
                    raise ValueError("dense result source identity mismatch")
                documents.append(document)
            return documents
        query_weights = np.zeros(self.manifest["vocab_size"], dtype=np.float32)
        for token, weight in output["sparse"][0].items():
            query_weights[int(token)] = weight
        if not np.isfinite(query_weights).all():
            raise ValueError("sparse query weights exceed float32 range")
        scores = np.asarray(self._sparse @ query_weights)
        if not np.isfinite(scores).all():
            raise ValueError("sparse scores exceed float32 range")
        positive = np.flatnonzero(scores > 0)
        ranking = positive[np.lexsort((positive, -scores[positive]))][:top_k]
        return [self._document(int(i), "m3sparse", float(scores[i])) for i in ranking]


@lru_cache(maxsize=1)
def _load_index(directory: str, manifest_sha: str) -> BoundHybridIndex:
    return BoundHybridIndex(Path(directory))


def runtime_index(runtime) -> BoundHybridIndex:
    directory = runtime.bound_hybrid_index_dir.resolve()
    index = _load_index(str(directory), file_sha(directory / "manifest.json"))
    chunk_path = (runtime.processed_dir / "chunk_preview.jsonl").resolve()
    if chunk_path != Path(index.contract["chunk_path"]):
        raise ValueError("runtime BM25 corpus is not the bound dense/sparse corpus")
    if Path(runtime.embedding_model).resolve() != Path(index.contract["model_dir"]):
        raise ValueError("runtime dense model differs from the bound index")
    if runtime.bge_sparse_enabled and Path(runtime.bge_sparse_model).resolve() != Path(index.contract["model_dir"]):
        raise ValueError("runtime sparse model differs from the bound index")
    return index
