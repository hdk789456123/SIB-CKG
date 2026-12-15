from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from backend.config.settings import AppSettings
from backend.infrastructure.retrieval import bound_index_store as store
from backend.infrastructure.retrieval.bound_hybrid_index import CORPUS_SCHEMA, build_encoding
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings


class Encoder:
    calls = []
    def __init__(self, model_dir, max_length, threads):
        pass
    def encode(self, texts):
        self.calls.extend(texts)
        dense, sparse = [], []
        for text in texts:
            if 'alpha' in text:
                dense.append([1, 0, 0])
                sparse.append({'3': 2.0})
            elif 'beta' in text:
                dense.append([0, 1, 0])
                sparse.append({'4': 1.5})
            else:
                dense.append([2**-0.5, 2**-0.5, 0])
                sparse.append({'3': 0.5, '4': 0.5})
        return {'dense': np.asarray(dense, dtype=np.float32), 'sparse': sparse, 'token_lengths': [4]*len(texts)}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def encoding(tmp_path):
    corpus, model = tmp_path/'corpus', tmp_path/'model'
    corpus.mkdir()
    model.mkdir()
    source = tmp_path/'original.md'
    source.write_text('original')
    rows = []
    for i, text in enumerate(['alpha source', 'beta source', 'mixed source']):
        rows.append({'page_content': text, 'metadata': {'chunk_id': f'id-{i}', 'paper_id': f'P{i}',
                     'page': 1, 'source_completeness': 'synthetic_fixture_only', 'source_name': f'Synthetic source {i}',
                     'evidence_quote': 'Unmodified original quote.', 'c_rate': 1.0,
                     'chunk_text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                     'retrieval_snapshot_schema': CORPUS_SCHEMA}})
    chunks = corpus/'chunk_preview.jsonl'
    chunks.write_text(''.join(json.dumps(r)+'\n' for r in rows))
    (corpus/'manifest.json').write_text(json.dumps({'schema': CORPUS_SCHEMA, 'chunks': 3,
        'artifacts_sha256': {'chunk_preview.jsonl': sha(chunks)}, 'inputs_sha256': {str(source): sha(source)}}))
    (model/'config.json').write_text(json.dumps({'hidden_size': 3, 'vocab_size': 10}))
    for name in ('sparse_linear.pt', 'model.safetensors', 'tokenizer_config.json'):
        (model/name).write_text('synthetic model marker')
    directory = tmp_path/'encoding'
    build_encoding(corpus, model, directory, batch_size=1, shard_size=2, max_length=10,
                   threads=1, encoder_factory=Encoder)
    return directory


@pytest.fixture
def materialized(encoding, tmp_path):
    directory = tmp_path/'index'
    store.materialize_index(encoding, directory)
    return directory


def test_native_chroma_csr_and_source_catalog_replay(materialized):
    manifest = store.validate_materialized_index(materialized)
    assert manifest['rows'] == 3 and manifest['status'] == 'complete'
    assert manifest['quality_certified'] is False and manifest['model_calls'] == 0
    Encoder.calls = []
    index = store.BoundHybridIndex(materialized, encoder_factory=Encoder)
    dense = index.search('alpha query', top_k=3, channel='dense')
    assert [d.metadata['chunk_id'] for d in dense] == ['id-0', 'id-2', 'id-1']
    sparse = index.search('alpha query', top_k=3, channel='sparse')
    assert [d.metadata['chunk_id'] for d in sparse] == ['id-0', 'id-2']
    assert [d.metadata['retrieval_score'] for d in sparse] == [4.0, 1.0]
    assert Encoder.calls == ['alpha query']  # both retrieval legs share query encoding
    assert sparse[0].metadata['c_rate'] == 1.0
    assert sparse[0].metadata['evidence_quote'] == 'Unmodified original quote.'
    assert index.search('  ', top_k=2, channel='dense') == []


def test_materialization_can_resume_without_loading_an_encoder(materialized):
    manifest = json.loads((materialized/'manifest.json').read_text())
    Encoder.calls = []
    assert store.materialize_index(Path(manifest['encoding_dir']), materialized, resume=True) == manifest
    assert Encoder.calls == []


def test_partial_encoding_is_rejected_before_creating_collection(encoding, tmp_path, monkeypatch):
    manifest = json.loads((encoding/'encoding_manifest.json').read_text())
    manifest['encoding_complete'] = False
    (encoding/'encoding_manifest.json').write_text(json.dumps(manifest))
    monkeypatch.setattr(store, '_client', lambda path: pytest.fail('partial encoding must not open Chroma'))
    with pytest.raises(ValueError, match='complete bound encoding'):
        store.materialize_index(encoding, tmp_path/'index')
    assert not (tmp_path/'index').exists()


@pytest.mark.parametrize('kind', ['sparse', 'catalog', 'dense', 'extra_dense'])
def test_content_tampering_cannot_pass_replay_even_with_refreshed_artifact_sha(materialized, kind):
    manifest = json.loads((materialized/'manifest.json').read_text())
    if kind == 'sparse':
        data = np.load(materialized/'sparse_data.npy')
        data[0] += 1
        np.save(materialized/'sparse_data.npy', data)
        manifest['artifacts_sha256']['sparse_data.npy'] = sha(materialized/'sparse_data.npy')
    elif kind == 'catalog':
        with sqlite3.connect(materialized/'documents.sqlite3') as db:
            row = json.loads(db.execute('SELECT row_json FROM documents WHERE row_index=0').fetchone()[0])
            row['metadata']['evidence_quote'] = 'Fabricated quote'
            db.execute('UPDATE documents SET row_json=? WHERE row_index=0', (json.dumps(row),))
        manifest['artifacts_sha256']['documents.sqlite3'] = sha(materialized/'documents.sqlite3')
    else:
        collection = store._client(materialized/'chroma').get_collection(manifest['collection_name'], embedding_function=None)
        collection.upsert(ids=['id-0' if kind == 'dense' else 'extra'], embeddings=[[0., 0., 1.]],
                          metadatas=[{'row_index': 0, 'chunk_text_sha256': 'wrong'}])
    (materialized/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        store.validate_materialized_index(materialized)


def test_live_service_rejects_changed_query_weights_or_source_corpus(materialized):
    index = store.BoundHybridIndex(materialized, encoder_factory=Encoder)
    index.search('alpha', top_k=1, channel='dense')
    Path(index.contract['chunk_path']).write_text('changed')
    with pytest.raises(ValueError, match='BM25 corpus changed'):
        index.search('alpha', top_k=1, channel='dense')


def test_live_service_rejects_changed_local_weights(materialized):
    index = store.BoundHybridIndex(materialized, encoder_factory=Encoder)
    (Path(index.contract['model_dir'])/'sparse_linear.pt').write_text('changed')
    with pytest.raises(ValueError, match='query model changed'):
        index.search('alpha', top_k=1, channel='sparse')


def test_existing_materialization_is_not_overwritten(materialized):
    manifest = json.loads((materialized/'manifest.json').read_text())
    before = (materialized/'manifest.json').read_bytes()
    with pytest.raises(FileExistsError):
        store.materialize_index(Path(manifest['encoding_dir']), materialized)
    assert (materialized/'manifest.json').read_bytes() == before


def test_runtime_channels_use_explicit_bound_index_and_reject_drift(materialized, monkeypatch):
    from backend.infrastructure.retrieval.dense import search_dense_candidates
    from backend.infrastructure.retrieval.sparse import search_sparse_candidates
    index = store.BoundHybridIndex(materialized, encoder_factory=Encoder)
    monkeypatch.setattr(store, '_load_index', lambda *args: index)
    runtime = SimpleNamespace(bound_hybrid_index_dir=materialized, top_k=2,
        processed_dir=Path(index.contract['chunk_path']).parent, embedding_model=index.contract['model_dir'],
        bge_sparse_enabled=True, bge_sparse_model=index.contract['model_dir'])
    assert search_dense_candidates('alpha', runtime, top_k=1)[0].metadata['chunk_id'] == 'id-0'
    assert search_sparse_candidates('beta', runtime, top_k=1)[0].metadata['chunk_id'] == 'id-1'
    runtime.bge_sparse_model = 'wrong-model'
    with pytest.raises(ValueError, match='sparse model differs'):
        search_sparse_candidates('beta', runtime, top_k=1)


def test_explicit_missing_index_does_not_silently_fall_back(tmp_path):
    from backend.infrastructure.retrieval.dense import search_dense_candidates
    from backend.infrastructure.retrieval.sparse import search_sparse_candidates
    runtime = SimpleNamespace(bound_hybrid_index_dir=tmp_path/'missing', top_k=1)
    with pytest.raises(FileNotFoundError):
        search_dense_candidates('alpha', runtime, top_k=1)
    with pytest.raises(FileNotFoundError):
        search_sparse_candidates('alpha', runtime, top_k=1)


def test_opt_in_setting_is_off_by_default_and_resolves_under_project_root(tmp_path):
    settings = AppSettings(_env_file=None, project_root=tmp_path)
    assert settings.bound_hybrid_index_dir is None
    settings = AppSettings(_env_file=None, project_root=tmp_path, bound_hybrid_index_dir=Path('index'))
    assert RetrievalRuntimeSettings.from_app_settings(settings).bound_hybrid_index_dir == tmp_path/'index'


def test_functional_smoke_entry_exercises_real_native_index_and_retrieval_service(materialized, monkeypatch, tmp_path):
    from scripts import smoke_bound_hybrid_index as cli
    index = store.BoundHybridIndex(materialized, encoder_factory=Encoder)
    monkeypatch.setattr(store, '_load_index', lambda *args: index)
    # A Python audit hook cannot be removed; test the hook in the actual subprocess
    # CLI fixture and avoid installing a permanent hook into the shared pytest host.
    monkeypatch.setattr(cli.sys, 'addaudithook', lambda hook: None)
    for key in ('HF_HUB_OFFLINE', 'TRANSFORMERS_OFFLINE', 'TOKENIZERS_PARALLELISM'):
        monkeypatch.setenv(key, 'test-placeholder')
    out = tmp_path/'smoke'
    assert cli.main(['--index-dir', str(materialized), '--out-dir', str(out)]) == 0
    result = json.loads((out/'smoke.json').read_text())
    assert len(result['queries']) == 4 and result['qa_evaluated'] is False
    assert all(row['workflow_documents'] and row['citations'] > 0 for row in result['queries'])
    assert result['quality_certified'] is False
