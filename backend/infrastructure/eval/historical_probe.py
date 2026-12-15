"""Isolated no-network probe of frozen public S2 source and its original tests."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from backend.infrastructure.eval.historical_baseline import verify_baseline

CHILD_SOURCE = r'''
import hashlib
import importlib.metadata
import json
import sys
from pathlib import Path

source, report_path = map(Path, sys.argv[1:])
source = source.resolve()
sys.path.insert(0, str(source))
sys.dont_write_bytecode = True
network_attempts = []
model_attempts = []

def guard(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo'}:
        network_attempts.append(event)
        raise RuntimeError('historical source probe forbids network access')
sys.addaudithook(guard)

def forbid_model(*args, **kwargs):
    model_attempts.append('model_constructor')
    raise RuntimeError('historical source probe forbids model construction')

import langchain.chat_models
import sentence_transformers
import transformers
langchain.chat_models.init_chat_model = forbid_model
sentence_transformers.SentenceTransformer.__init__ = forbid_model
sentence_transformers.CrossEncoder.__init__ = forbid_model
transformers.AutoModel.from_pretrained = forbid_model

from backend.config.settings import AppSettings
from backend.config.containers import Container
class IsolatedSettings(AppSettings):
    @classmethod
    def settings_customise_sources(cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings):
        return (init_settings,)

settings = IsolatedSettings(_env_file=None, project_root=source,
    chat_primary_provider='none', chat_fast_provider='none', chat_judge_provider='none',
    memory_enabled=False, mcp_enabled=False, langsmith_tracing=False,
    retrieval_mode='hybrid', graph_retrieval_enabled=True, reranker_enabled=False, hyde_enabled=False,
    self_rag_enabled=True, crag_enabled=True, llm_judge_enabled=True)
container = Container(settings)
workflow = container.research_workflow
nodes = set(workflow._graph.get_graph().nodes)
expected = {'__start__', '__end__', 'load_memory', 'planner', 'retrieve', 'evidence_gate',
            'mcp', 'answer', 'verify', 'finalize', 'remember_memory'}
assert nodes == expected, nodes

import pytest
class Recorder:
    outcomes = {}
    def pytest_runtest_logreport(self, report):
        if report.failed:
            self.outcomes[report.nodeid] = 'failed'
        elif report.skipped:
            self.outcomes[report.nodeid] = 'skipped'
        elif report.when == 'call' and report.nodeid not in self.outcomes:
            self.outcomes[report.nodeid] = 'passed'
recorder = Recorder()
exit_code = pytest.main([str(source/'tests/workflows'), '-q', '--import-mode=importlib',
                        '-p', 'no:cacheprovider', '-p', 'pytest_asyncio.plugin',
                        '--basetemp', str(report_path.parent/'pytest_tmp')], plugins=[recorder])
origins = {}
for name, module in list(sys.modules.items()):
    filename = getattr(module, '__file__', None)
    if (name == 'backend' or name.startswith('backend.')) and filename:
        path = Path(filename).resolve()
        assert path.is_relative_to(source), f'current checkout import leaked into baseline: {name}'
        origins[name] = {'relative_path': str(path.relative_to(source)),
                         'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
assert origins and any(name.endswith('workflows.research.graph') for name in origins)
counts = {outcome: list(recorder.outcomes.values()).count(outcome) for outcome in ('passed','failed','skipped')}
valid = int(exit_code) == 0 and counts['passed'] > 0 and not network_attempts and not model_attempts
result = {'schema': 'historical_v05_offline_probe_v1', 'status': 'verified' if valid else 'failed',
          'source_dir': str(source), 'workflow_nodes': sorted(nodes), 'backend_module_origins': origins,
          'original_workflow_tests': counts, 'original_test_outcomes': recorder.outcomes,
          'pytest_exit_code': int(exit_code), 'network_attempts': network_attempts,
          'model_constructor_attempts': model_attempts, 'model_api_calls': 0,
          'controlled_probe_flags': {name: getattr(settings,name) for name in (
            'retrieval_mode','graph_retrieval_enabled','self_rag_enabled','crag_enabled',
            'llm_judge_enabled','memory_enabled','mcp_enabled','hyde_enabled','reranker_enabled')},
          'dependency_versions': {name: importlib.metadata.version(name) for name in (
            'langchain','langgraph','pydantic','pytest','torch','transformers')},
          'python_version': sys.version, 'scope': 'original source import, topology and original workflow software tests with fixture dependencies',
          'production_models_verified': False, 'historical_private_configuration_recovered': False,
          'qa_evaluated': False, 'quality_certified': False, 'training': False}
report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
sys.exit(0 if valid else 2)
'''


def probe_baseline(snapshot_dir: Path, out_dir: Path, *, timeout_seconds: int = 180) -> dict:
    snapshot_dir, out_dir = snapshot_dir.resolve(), out_dir.resolve()
    manifest = verify_baseline(snapshot_dir)
    if not manifest["public_v05_release_identified"]:
        raise ValueError("S2 offline probe requires the identified public v0.5 release")
    if out_dir.exists() or out_dir.is_relative_to(snapshot_dir):
        raise FileExistsError("probe requires a new directory outside the frozen source")
    out_dir.mkdir(parents=True, exist_ok=False)
    child = out_dir / "probe_driver.py"
    child.write_text(CHILD_SOURCE, encoding="utf-8")
    temporary = out_dir / "tmp"
    temporary.mkdir()
    environment = {key: os.environ[key] for key in ("PATH", "HOME", "LANG") if key in os.environ}
    environment.update(TMPDIR=str(temporary), PYTHONDONTWRITEBYTECODE="1", HF_HUB_OFFLINE="1",
                       TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false",
                       PYTEST_DISABLE_PLUGIN_AUTOLOAD="1", CUDA_VISIBLE_DEVICES="")
    try:
        with (out_dir / "probe.log").open("w") as log:
            process = subprocess.run([sys.executable, "-I", "-B", str(child), str(snapshot_dir / "source"),
                                      str(out_dir / "probe.json")], cwd=temporary, env=environment,
                                     stdout=log, stderr=subprocess.STDOUT, timeout=timeout_seconds)
    finally:
        verify_baseline(snapshot_dir)
    if process.returncode != 0:
        raise RuntimeError(f"historical baseline probe failed with exit code {process.returncode}; inspect probe.log")
    result = json.loads((out_dir / "probe.json").read_text())
    expected = {record["path"]: record["sha256"] for record in manifest["files"]}
    if result.get("status") != "verified" or any(expected.get(row["relative_path"]) != row["sha256"]
        for row in result["backend_module_origins"].values()):
        raise ValueError("historical runtime imports do not match the frozen Git source")
    return result
