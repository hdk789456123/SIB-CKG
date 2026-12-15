from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from backend.infrastructure.retrieval.bound_hybrid_index import (
    CORPUS_SCHEMA,
    build_encoding,
    json_sha,
    model_files,
    validate_corpus,
    validate_vectors,
    verify_shard,
)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Encoder:
    calls = []
    fail_after = None
    def __init__(self, model_dir, max_length, threads):
        self.limit = max_length
    def encode(self, texts):
        if self.fail_after is not None and len(self.calls) >= self.fail_after:
            raise RuntimeError('intentional encoder failure')
        self.calls.append(texts)
        return {'dense': np.tile(np.array([[1., 0., 0.]], dtype=np.float32), (len(texts), 1)),
                'sparse': [{'3': 0.5} for _ in texts], 'token_lengths': [4 for _ in texts]}


@pytest.fixture
def inputs(tmp_path):
    Encoder.calls = []
    Encoder.fail_after = None
    corpus, model, out = (tmp_path/name for name in ('corpus', 'model', 'out'))
    corpus.mkdir()
    model.mkdir()
    source = tmp_path/'original.md'
    source.write_text('source')
    chunks = corpus/'chunk_preview.jsonl'
    rows = []
    for i in range(5):
        text = f'row {i}'
        rows.append({'page_content': text, 'metadata': {'chunk_id': f'id-{i}', 'paper_id': 'P1',
                     'chunk_text_sha256': hashlib.sha256(text.encode()).hexdigest(),
                     'retrieval_snapshot_schema': CORPUS_SCHEMA}})
    chunks.write_text(''.join(json.dumps(row)+'\n' for row in rows))
    manifest = {'schema': CORPUS_SCHEMA, 'chunks': 5, 'artifacts_sha256': {'chunk_preview.jsonl': sha(chunks)},
                'inputs_sha256': {str(source): sha(source)}}
    (corpus/'manifest.json').write_text(json.dumps(manifest))
    (model/'config.json').write_text(json.dumps({'hidden_size': 3, 'vocab_size': 10}))
    for name in ('tokenizer_config.json', 'sparse_linear.pt', 'model.safetensors'):
        (model/name).write_text('test file, never loaded')
    return corpus, model, out


def build(inputs, **kwargs):
    return build_encoding(*inputs, batch_size=1, shard_size=2, threads=1, max_length=10, encoder_factory=Encoder, **kwargs)


def test_full_encoding_keeps_exact_rows_but_does_not_claim_ready_index(inputs):
    result = build(inputs)
    assert result['encoded_chunks'] == 5 and result['encoding_complete']
    assert result['index_materialized'] is False
    out = inputs[2]
    manifest = json.loads((out/'encoding_manifest.json').read_text())
    rows = [json.loads(line) for part in manifest['shards']
            for line in (out/part['path']/'documents.jsonl').read_text().splitlines()]
    original = [json.loads(line) for line in (inputs[0]/'chunk_preview.jsonl').read_text().splitlines()]
    assert rows == original
    assert not (out/'manifest.json').exists()
    calls = len(Encoder.calls)
    build(inputs, resume=True)
    assert len(Encoder.calls) == calls


def test_resume_encodes_only_uncommitted_shards(inputs):
    result = build(inputs, max_new_shards=1)
    assert result['status'] == 'stopped' and result['encoded_chunks'] == 2
    assert not (inputs[2]/'encoding_manifest.json').exists()
    before = {str(p): sha(p) for p in (inputs[2]/'shards/000000000').iterdir() if p.is_file()}
    Encoder.calls = []
    assert build(inputs, resume=True)['encoding_complete']
    assert Encoder.calls == [['row 2'], ['row 3'], ['row 4']]
    assert all(sha(Path(path)) == digest for path, digest in before.items())


def test_failed_batch_never_commits_a_partial_shard(inputs):
    Encoder.fail_after = 3
    with pytest.raises(RuntimeError, match='intentional'):
        build(inputs)
    assert [p.name for p in (inputs[2]/'shards').iterdir()] == ['000000000']
    assert json.loads((inputs[2]/'progress.json').read_text())['encoded_chunks'] == 2
    Encoder.fail_after = None
    Encoder.calls = []
    build(inputs, resume=True)
    assert Encoder.calls[0] == ['row 2']


@pytest.mark.parametrize('target', ['model', 'source', 'corpus', 'contract', 'shard'])
def test_resume_rejects_changed_sources_contract_or_committed_outputs(inputs, target):
    build(inputs, max_new_shards=1)
    corpus, model, out = inputs
    paths = {'model': model/'sparse_linear.pt', 'source': corpus.parent/'original.md',
             'corpus': corpus/'chunk_preview.jsonl', 'contract': out/'contract.json',
             'shard': out/'shards/000000000/dense.npy'}
    paths[target].write_text('{}')
    calls = len(Encoder.calls)
    with pytest.raises((ValueError, KeyError)):
        build(inputs, resume=True)
    assert len(Encoder.calls) == calls


def test_stop_is_checked_before_loading_an_encoder(inputs):
    build(inputs, max_new_shards=1)
    (inputs[2]/'STOP').touch()
    Encoder.calls = []
    result = build(inputs, resume=True)
    assert result['reason'] == 'STOP' and Encoder.calls == []


def test_existing_output_requires_explicit_resume(inputs):
    build(inputs, max_new_shards=1)
    with pytest.raises(FileExistsError):
        build(inputs)


def test_second_writer_is_refused_before_model_loading(inputs):
    import fcntl
    build(inputs, max_new_shards=1)
    with (inputs[2]/'writer.lock').open('a+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(RuntimeError, match='another process'):
            build(inputs, resume=True)


@pytest.mark.parametrize('mutation', ['duplicate', 'count', 'text', 'blank', 'escape'])
def test_corrupt_or_ambiguous_corpus_is_rejected_before_encoding(inputs, mutation):
    corpus, _, _ = inputs
    chunks = corpus/'chunk_preview.jsonl'
    rows = [json.loads(line) for line in chunks.read_text().splitlines()]
    manifest = json.loads((corpus/'manifest.json').read_text())
    if mutation == 'duplicate':
        rows[1]['metadata']['chunk_id'] = rows[0]['metadata']['chunk_id']
    elif mutation == 'count':
        manifest['chunks'] = 6
    elif mutation == 'text':
        rows[0]['page_content'] = 'different text'
    elif mutation == 'escape':
        manifest['artifacts_sha256']['../original.md'] = sha(corpus.parent/'original.md')
    chunks.write_text(''.join(json.dumps(row)+'\n' for row in rows) + ('\n' if mutation == 'blank' else ''))
    manifest['artifacts_sha256']['chunk_preview.jsonl'] = sha(chunks)
    (corpus/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        build(inputs)
    assert not Encoder.calls


@pytest.mark.parametrize('mutation', ['nan', 'zero_norm', 'dimension', 'negative_weight', 'bad_token', 'too_long', 'missing_row'])
def test_bad_encoder_outputs_cannot_be_committed(mutation):
    output = {'dense': np.array([[1, 0, 0]], dtype=np.float32), 'sparse': [{'3': 0.5}], 'token_lengths': [4]}
    if mutation == 'nan':
        output['dense'][0, 0] = float('nan')
    elif mutation == 'zero_norm':
        output['dense'][:] = 0
    elif mutation == 'dimension':
        output['dense'] = np.ones((1, 4), dtype=np.float32)
    elif mutation == 'negative_weight':
        output['sparse'] = [{'3': -0.1}]
    elif mutation == 'bad_token':
        output['sparse'] = [{'03': 0.5}]
    elif mutation == 'too_long':
        output['token_lengths'] = [11]
    else:
        output['sparse'] = []
    with pytest.raises(ValueError):
        validate_vectors(output, 1, 3, 10, 10)


def test_valid_output_rechecks_geometry_on_resume(inputs):
    build(inputs, max_new_shards=1)
    path = inputs[2]/'shards/000000000'
    manifest = json.loads((path/'manifest.json').read_text())
    manifest['dimension'] = 4
    (path/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        verify_shard(path, 0, json_sha(json.loads((inputs[2]/'contract.json').read_text())))


def test_model_requires_sparse_head_and_does_not_accept_remote_id(inputs):
    with pytest.raises(ValueError):
        model_files(Path('BAAI/bge-m3'))
    (inputs[1]/'sparse_linear.pt').unlink()
    with pytest.raises(ValueError):
        model_files(inputs[1])


def test_source_validation_rechecks_all_bound_original_files(inputs):
    (inputs[0].parent/'original.md').unlink()
    with pytest.raises(FileNotFoundError):
        validate_corpus(inputs[0])
