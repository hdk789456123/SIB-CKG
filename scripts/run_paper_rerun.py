"""Isolated, checkpointed paper evaluation using project-owned service settings."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PAPER_BENCHMARK = ROOT / 'data/benchmark/qa_benchmark_paper.jsonl'
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config.settings import AppSettings

CONDITIONS = {
    'bm25': ('bm25', False, False),
    'dense': ('dense', False, False),
    'hybrid': ('hybrid', False, False),
    'hybrid_graph': ('hybrid', True, False),
    'bm25_verify': ('bm25', False, True),
    'hybrid_verify': ('hybrid', False, True),
    'hybrid_graph_verify': ('hybrid', True, True),
}


def load_project_settings(env_file: Path, project_root: Path) -> AppSettings:
    class ProjectEvalSettings(AppSettings):
        @classmethod
        def settings_customise_sources(cls, settings_cls, init_settings, env_settings,
                                       dotenv_settings, file_secret_settings):
            return init_settings, dotenv_settings

    if not env_file.is_file():
        raise ValueError('Missing project dotenv file')
    settings = ProjectEvalSettings(_env_file=env_file, project_root=project_root)
    if not all((settings.openai_api_key, settings.openai_base_url, settings.chat_primary_model)):
        raise ValueError('Missing model, endpoint or credentials in project dotenv file')
    if settings.chat_primary_provider != 'openai':
        raise ValueError('This evaluation entry point requires the project OpenAI-compatible provider')
    return settings


def write_json(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str) + '\n')
    tmp.replace(path)


def validate_index(settings: AppSettings) -> dict:
    import chromadb
    target = settings.chroma_dir
    if not (target / 'chroma.sqlite3').is_file() or not list(target.glob('*/data_level0.bin')):
        raise ValueError('Selected index is incomplete; refusing to create an empty collection')
    collection = chromadb.PersistentClient(path=str(target)).get_collection(settings.collection_name)
    meta = collection.metadata or {}
    if meta.get('revision_model') != settings.embedding_text_model:
        raise ValueError('Index embedding model does not match evaluation model')
    if meta.get('revision_max_sequence_length') != settings.embedding_max_seq_length:
        raise ValueError('Index embedding sequence length does not match evaluation setting')
    if collection.count() == 0:
        raise ValueError('Selected index is empty')
    return {'count': collection.count(), 'metadata': meta}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--env-file', type=Path, default=ROOT / '.env')
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--conditions', nargs='+', choices=CONDITIONS, default=list(CONDITIONS))
    parser.add_argument('--limit', type=int, default=0, help='0 runs all benchmark questions')
    args = parser.parse_args()
    # These switches affect only this explicit CLI process, never the desktop/app environment.
    os.environ['LANGSMITH_TRACING'] = 'false'
    os.environ['LANGCHAIN_TRACING_V2'] = 'false'
    os.environ['HF_HUB_OFFLINE'] = '1'
    os.environ['TRANSFORMERS_OFFLINE'] = '1'
    os.environ['ANONYMIZED_TELEMETRY'] = 'False'

    from langchain_core.callbacks import BaseCallbackHandler
    from backend.config.containers import Container
    from backend.infrastructure.ai.chat_models import ChatRole
    from backend.infrastructure.eval.loader import load_benchmark_records
    from backend.infrastructure.eval.runner import run_ragas_benchmark
    from backend.workflows.research.graph import ResearchWorkflow

    class ModelRecorder(BaseCallbackHandler):
        def __init__(self):
            self.calls = {}

        def on_chat_model_start(self, serialized, messages, *, run_id, **kwargs):
            print('  model request started', flush=True)
            self.calls[str(run_id)] = {'started': time.time(), 'messages': [
                [{'type': m.type, 'content': m.content} for m in group] for group in messages]}

        def on_llm_end(self, response, *, run_id, **kwargs):
            item = self.calls.setdefault(str(run_id), {})
            print('  model response received', flush=True)
            item.update(elapsed_s=time.time() - item.get('started', time.time()),
                        output=response.model_dump(mode='json'))

        def on_llm_error(self, error, *, run_id, **kwargs):
            self.calls.setdefault(str(run_id), {})['error_type'] = type(error).__name__

    class CapturingWorkflow:
        def __init__(self, workflow):
            self.workflow, self.final_answer = workflow, None

        def invoke_state(self, request):
            state = self.workflow.invoke_state(request)
            self.final_answer = self.workflow.answer_from_state(state).model_dump(mode='json')
            return state

    base = load_project_settings(args.env_file, ROOT)
    base = base.model_copy(update={
        'chroma_dir': args.index.resolve(), 'embedding_text_model': 'BAAI/bge-m3',
        'embedding_model': 'BAAI/bge-m3', 'embedding_device': 'mps',
        'embedding_max_seq_length': 1024, 'vector_backend': 'chroma',
        'top_k': 6, 'reranker_enabled': False, 'hyde_enabled': False,
        'multimodal_enabled': False, 'memory_enabled': False, 'mcp_enabled': False,
        'langsmith_tracing': False,
        # Fix planning across every condition; historical main runs also used heuristic fallback.
        'chat_fast_provider': 'none',
    })
    index = validate_index(base)
    benchmark = PAPER_BENCHMARK
    records = load_benchmark_records(benchmark)
    if len(records) != 80:
        raise ValueError('Expected the 80-question paper benchmark, not the application demo set')
    if args.limit:
        records = records[:args.limit]
    if not records:
        raise ValueError('Benchmark is empty')
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    url = urlsplit(base.openai_base_url)
    manifest = {'schema_version': 1, 'benchmark_sha256': hashlib.sha256(benchmark.read_bytes()).hexdigest(),
                'questions': len(records), 'conditions': args.conditions,
                'endpoint': f'{url.scheme}://{url.netloc}{url.path}',
                'primary_model': base.chat_primary_model, 'judge_model': base.chat_judge_model or base.chat_primary_model,
                'index': str(base.chroma_dir), 'index_check': index,
                'embedding_model': base.embedding_text_model, 'embedding_max_seq_length': 1024,
                'top_k': 6, 'temperature': base.temperature, 'planner': 'deterministic_heuristic',
                'hybrid_alpha': base.hybrid_alpha, 'bm25_k1': base.bm25_k1, 'bm25_b': base.bm25_b,
                'verification_settings': {'crag_confidence_high': base.crag_confidence_high,
                    'crag_confidence_low': base.crag_confidence_low,
                    'self_rag_max_reflections': base.self_rag_max_reflections},
                'condition_settings': {c: {'retrieval_mode': CONDITIONS[c][0],
                    'graph': CONDITIONS[c][1], 'verification': CONDITIONS[c][2]} for c in args.conditions},
                'reranker': False, 'hyde': False, 'multimodal': False, 'mcp': False, 'memory': False,
                'scorer': 'keyword_proxy_not_semantic_accuracy',
                'scope': 'New corrected-implementation experiment, not exact historical replication',
                'code_sha256': {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in [Path(__file__), *sorted((ROOT/'backend').rglob('*.py'))]}}
    manifest_path = out / 'manifest.json'
    if manifest_path.exists() and json.loads(manifest_path.read_text()) != manifest:
        raise ValueError('Existing run manifest differs; choose a new output directory')
    write_json(manifest_path, manifest)
    status = {'status': 'running', 'pid': os.getpid(), 'started_unix': time.time(), 'total_expected': len(records) * len(args.conditions), 'completed': 0}
    write_json(out / 'status.json', status)
    for condition in args.conditions:
        mode, graph, verify = CONDITIONS[condition]
        directory = out / condition
        directory.mkdir(exist_ok=True)
        settings = base.model_copy(update={'retrieval_mode': mode, 'graph_retrieval_enabled': graph,
                                           'llm_judge_enabled': verify, 'self_rag_enabled': verify,
                                           'crag_enabled': verify})
        container = Container(settings)
        recorder = ModelRecorder()
        for role in (ChatRole.PRIMARY, ChatRole.JUDGE):
            model = container.chat_model_registry.get(role)
            model.request_timeout = 90
            model.max_retries = 1
            model.callbacks = [recorder]
        workflow = CapturingWorkflow(ResearchWorkflow(
            planner=container.planner_service, retriever=container.retrieval_service,
            answerer=container.answer_service, verifier=container.verification_service,
            evidence_policy_settings=container.evidence_policy_settings, checkpointer=None))
        rows = []
        for number, record in enumerate(records, 1):
            path = directory / f'{number:03d}.json'
            if path.exists():
                saved = json.loads(path.read_text())
                if saved['record'] != record or saved['row']['status'] != 'ok':
                    raise ValueError('Checkpoint differs or contains a failed attempt; preserve it and choose a new run')
            else:
                recorder.calls = {}
                workflow.final_answer = None
                summary = run_ragas_benchmark(records=[record], workflow=workflow,
                                              runtime=container.retrieval_runtime, mode=mode, use_llm=False)
                saved = {'record': record, 'row': summary.rows[0], 'final_answer': workflow.final_answer,
                         'model_calls': recorder.calls, 'condition': condition}
                write_json(path, saved)
            rows.append(saved['row'])
            status.update(completed=status['completed'] + 1, condition=condition, question=number)
            if saved['row']['status'] != 'ok':
                status['status'] = 'stopped_on_workflow_error'
                write_json(out / 'status.json', status)
                raise RuntimeError('Workflow failed; checkpoint retained. No failed question was silently retried.')
            write_json(out / 'status.json', status)
            print(f'{condition} {number}/{len(records)} chars={len(saved["row"]["answer"])} calls={len(saved["model_calls"])}', flush=True)
        metrics = ('faithfulness', 'answer_relevancy', 'context_precision', 'context_recall')
        write_json(directory / 'summary.json', {'condition': condition, 'n': len(rows), 'failed_questions': 0,
                   'scorer': 'keyword_proxy', 'means': {m: sum(r[m] for r in rows)/len(rows) for m in metrics},
                   'recorded_elapsed_s': sum(r['elapsed_s'] for r in rows)})
    status['status'] = 'completed'
    write_json(out / 'status.json', status)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        if '--output-dir' in sys.argv:
            output_arg = sys.argv.index('--output-dir') + 1
            if output_arg < len(sys.argv):
                status_path = Path(sys.argv[output_arg]) / 'status.json'
                if status_path.exists():
                    status = json.loads(status_path.read_text())
                    if status.get('pid') == os.getpid() and status.get('status') == 'running':
                        status.update(status='aborted', error_type=type(exc).__name__)
                        write_json(status_path, status)
        raise
