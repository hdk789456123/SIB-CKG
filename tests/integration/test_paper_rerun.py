
import pytest


def test_project_settings_ignore_inherited_model_endpoint_and_key(monkeypatch, tmp_path):
    from scripts.run_paper_rerun import load_project_settings
    env = tmp_path / '.env'
    env.write_text('OPENAI_BASE_URL=https://project.example/v1\nOPENAI_API_KEY=project-test-key\nCHAT_PRIMARY_PROVIDER=openai\nCHAT_PRIMARY_MODEL=test-model\n')
    monkeypatch.setenv('OPENAI_BASE_URL', 'https://wrong.example/codex')
    monkeypatch.setenv('OPENAI_API_KEY', 'wrong-test-key')
    settings = load_project_settings(env, tmp_path)
    assert settings.openai_base_url == 'https://project.example/v1'
    assert settings.openai_api_key == 'project-test-key'
    assert settings.chat_primary_model == 'test-model'


def test_project_settings_do_not_fall_back_to_inherited_credentials(monkeypatch, tmp_path):
    from scripts.run_paper_rerun import load_project_settings
    env = tmp_path / '.env'
    env.write_text('CHAT_PRIMARY_PROVIDER=openai\nCHAT_PRIMARY_MODEL=test-model\n')
    monkeypatch.setenv('OPENAI_API_KEY', 'wrong-test-key')
    with pytest.raises(ValueError, match='project'):
        load_project_settings(env, tmp_path)


def test_cli_can_print_failed_rows_with_null_metrics(capsys):
    from scripts.run_ragas_eval import _print_summary
    _print_summary(dict(faithfulness=0, answer_relevancy=0, context_precision=0,
                        context_recall=0, total_questions=1, successful_questions=0,
                        failed_questions=1, llm_used=False, mode='bm25', elapsed_total_s=1,
                        rows=[dict(question='q', status='error', error_type='RuntimeError',
                                   faithfulness=None, answer_relevancy=None,
                                   context_precision=None, context_recall=None, elapsed_s=1)]))
    assert 'RuntimeError' in capsys.readouterr().out


@pytest.mark.parametrize('length', [None, 8192])
def test_index_metadata_must_match_embedding_sequence_length(monkeypatch, tmp_path, length):
    from types import SimpleNamespace

    import chromadb

    from scripts.run_paper_rerun import validate_index
    (tmp_path / 'chroma.sqlite3').touch()
    (tmp_path / 'segment').mkdir()
    (tmp_path / 'segment' / 'data_level0.bin').touch()
    collection = SimpleNamespace(metadata={'revision_model': 'BAAI/bge-m3',
                                           'revision_max_sequence_length': length})
    monkeypatch.setattr(chromadb, 'PersistentClient', lambda **kwargs:
                        SimpleNamespace(get_collection=lambda name: collection))
    settings = SimpleNamespace(chroma_dir=tmp_path, collection_name='test',
                               embedding_text_model='BAAI/bge-m3', embedding_max_seq_length=1024)
    with pytest.raises(ValueError, match='sequence length'):
        validate_index(settings)


def test_paper_rerun_defaults_to_the_archived_80_question_benchmark():
    from backend.infrastructure.eval.loader import load_benchmark_records
    from scripts.run_paper_rerun import PAPER_BENCHMARK
    assert PAPER_BENCHMARK.name == 'qa_benchmark_paper.jsonl'
    assert len(load_benchmark_records(PAPER_BENCHMARK)) == 80
