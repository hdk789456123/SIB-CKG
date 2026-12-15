"""Run real old-code BM25 and GraphRAG on prepared inputs in a separate local process."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from backend.infrastructure.eval.historical_baseline import verify_baseline
from backend.infrastructure.eval.historical_inputs import validate_historical_inputs
from backend.infrastructure.ingestion.retrieval_corpus import file_sha

CHILD_SOURCE = r"""
import hashlib
import importlib.metadata
import json
import logging
import sys
from collections import Counter
from pathlib import Path
from types import SimpleNamespace

source, inputs_dir, output = map(Path, sys.argv[1:])
sys.path.insert(0, str(source))
sys.dont_write_bytecode = True
network_attempts, model_attempts, warnings = [], [], []
def guard(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo', 'socket.sendto'}:
        network_attempts.append(event)
        raise RuntimeError('native historical input probe forbids network')
sys.addaudithook(guard)
def forbidden_model(*args, **kwargs):
    model_attempts.append('model_constructor')
    raise RuntimeError('native historical input probe forbids model construction')
class WarningRecorder(logging.Handler):
    def emit(self, record):
        if record.levelno >= logging.WARNING and record.name.startswith('backend.'):
            warnings.append({'logger': record.name, 'level': record.levelname})
logging.getLogger().addHandler(WarningRecorder())
import langchain.chat_models
import sentence_transformers
import transformers
langchain.chat_models.init_chat_model = forbidden_model
sentence_transformers.SentenceTransformer.__init__ = forbidden_model
sentence_transformers.CrossEncoder.__init__ = forbidden_model
transformers.AutoModel.from_pretrained = forbidden_model

from backend.infrastructure.retrieval.loader import load_chunk_documents
from backend.infrastructure.retrieval.bm25 import search_bm25_candidates
from backend.infrastructure.retrieval import text_index
from backend.infrastructure.graph.loader import load_records
from backend.infrastructure.graph.retrieval import graph_rag_retrieve, _load_graph_and_communities

docs = load_chunk_documents(inputs_dir / 'chunk_preview.jsonl')
records = load_records(inputs_dir / 'extraction_preview.jsonl')
manifest = json.loads((inputs_dir/'manifest.json').read_text())
assert len(docs) == manifest['chunks']
assert len(records) == manifest['projection']['source_measurements']
queries = ['Na3V2(PO4)3 capacity', 'layered oxide capacity retention', 'Prussian blue cathode']
runtime = SimpleNamespace(processed_dir=inputs_dir, bm25_k1=1.5, bm25_b=0.75, top_k=8)
retrievals = []
for query in queries:
    matches = search_bm25_candidates(query, runtime, top_k=3)
    assert matches, 'native BM25 did not find any evidence for a broad source query'
    retrievals.append({'query': query, 'documents': [
        {'chunk_id': d.metadata['chunk_id'], 'paper_id': d.metadata['paper_id'],
         'text_sha256': hashlib.sha256(d.page_content.encode()).hexdigest(),
         'stored_text_sha256': d.metadata['chunk_text_sha256']}
        for d in matches
    ]})
    assert all(row['text_sha256'] == row['stored_text_sha256'] for row in retrievals[-1]['documents'])
    graph_docs, entities, summaries = graph_rag_retrieve(query,
        extraction_path=inputs_dir/'extraction_preview.jsonl', community_algorithm='louvain', top_k=5)
    retrievals[-1]['graph'] = {'documents': len(graph_docs), 'entities': entities,
        'community_summaries': len(summaries), 'context_sha256': [
            hashlib.sha256(d.page_content.encode()).hexdigest() for d in graph_docs]}
graph, communities, summaries = _load_graph_and_communities(str(inputs_dir/'extraction_preview.jsonl'),
    (inputs_dir/'extraction_preview.jsonl').stat().st_mtime_ns, 'louvain')
assert any(row['graph']['documents'] for row in retrievals) and communities and summaries
assert not network_attempts and not model_attempts and not warnings
origins = {}
for name, module in list(sys.modules.items()):
    filename = getattr(module, '__file__', None)
    if (name == 'backend' or name.startswith('backend.')) and filename:
        path = Path(filename).resolve()
        assert path.is_relative_to(source), 'current backend leaked into historical input probe'
        origins[name] = {'relative_path': str(path.relative_to(source)),
                         'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
result = {'schema': 'historical_native_input_probe_v1', 'status': 'verified',
    'scope': 'native old-code full-corpus BM25 and full legacy-graph construction/Louvain/retrieval only',
    'chunks_read': len(docs), 'records_read': len(records), 'retrievals': retrievals,
    'legacy_graph': {'nodes': graph.number_of_nodes(), 'edges': graph.number_of_edges(),
        'node_types': dict(sorted(Counter(v.get('type') for _,v in graph.nodes(data=True)).items())),
        'property_fields': dict(sorted(Counter(v['field'] for _,_,v in graph.edges(data=True) if 'field' in v).items())),
        'communities': len(communities), 'community_summaries': len(summaries)},
    'bm25_implementation': 'unmodified_original_v0.5_text_index',
    'hash_seed': 0, 'louvain_seed_in_original_code': 42,
    'backend_module_origins': origins, 'network_attempts': network_attempts,
    'model_constructor_attempts': model_attempts, 'native_warning_events': warnings,
    'model_api_calls': 0, 'dense_retrieval_verified': False, 'full_workflow_qa_evaluated': False,
    'historical_private_configuration_recovered': False, 'quality_certified': False,
    'dependency_versions': {name: importlib.metadata.version(name) for name in ('networkx','langchain','pydantic')},
    'python_version': sys.version, 'training': False}
output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
print(json.dumps({'status':'verified', 'chunks':len(docs), 'records':len(records),
    'graph_nodes':graph.number_of_nodes(), 'graph_edges':graph.number_of_edges()}))
"""


def probe_historical_inputs(directory: Path, out_dir: Path, *, timeout_seconds: int = 600) -> dict:
    directory, out_dir = directory.resolve(), out_dir.resolve()
    manifest = validate_historical_inputs(directory)
    snapshot = Path(manifest["snapshot_dir"])
    source = verify_baseline(snapshot)
    if out_dir.exists() or out_dir.is_relative_to(directory) or out_dir.is_relative_to(snapshot):
        raise FileExistsError(
            "native input probe requires a new directory outside source/input packages"
        )
    out_dir.mkdir(parents=True, exist_ok=False)
    before = file_sha(directory / "manifest.json")
    driver = out_dir / "probe_driver.py"
    driver.write_text(CHILD_SOURCE, encoding="utf-8")
    temporary = out_dir / "tmp"
    temporary.mkdir()
    environment = {key: os.environ[key] for key in ("PATH", "HOME", "LANG") if key in os.environ}
    environment.update(
        TMPDIR=str(temporary),
        PYTHONDONTWRITEBYTECODE="1",
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        TOKENIZERS_PARALLELISM="false",
        CUDA_VISIBLE_DEVICES="",
        PYTHONHASHSEED="0",
        PYTHONNOUSERSITE="1",
        PYTHONSAFEPATH="1",
    )
    # -P/-s and a fully whitelisted environment retain an explicit PYTHONHASHSEED.
    # -I would ignore that seed, changing native set-order-dependent graph summaries.
    try:
        with (out_dir / "probe.log").open("w") as log:
            process = subprocess.run(
                [
                    sys.executable,
                    "-P",
                    "-s",
                    "-B",
                    str(driver),
                    str(snapshot / "source"),
                    str(directory),
                    str(out_dir / "probe.json"),
                ],
                cwd=temporary,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout_seconds,
            )
    finally:
        if file_sha(directory / "manifest.json") != before:
            raise ValueError("historical input manifest changed during probe")
        validate_historical_inputs(directory)
    if process.returncode != 0:
        raise RuntimeError(
            f"native historical input probe failed with code {process.returncode}; inspect probe.log"
        )
    report = json.loads((out_dir / "probe.json").read_text())
    expected = {row["path"]: row["sha256"] for row in source["files"]}
    if (
        report.get("status") != "verified"
        or not report.get("backend_module_origins")
        or report.get("network_attempts") != []
        or report.get("model_constructor_attempts") != []
        or report.get("native_warning_events") != []
        or report.get("chunks_read") != manifest["chunks"]
        or report.get("records_read") != manifest["projection"]["source_measurements"]
        or report.get("model_api_calls") != 0
        or report.get("dense_retrieval_verified") is not False
        or report.get("full_workflow_qa_evaluated") is not False
        or any(
            expected.get(row["relative_path"]) != row["sha256"]
            for row in report["backend_module_origins"].values()
        )
    ):
        raise ValueError("native historical input probe has invalid source origins")
    return report
