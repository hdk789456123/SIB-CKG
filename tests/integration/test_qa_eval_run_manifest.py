from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.infrastructure.eval.qa_eval import BenchmarkItem
from backend.infrastructure.eval.qa_runner import SystemAnswer
from scripts import run_qa_eval as cli


def write_benchmark(tmp_path):
    path = tmp_path / "benchmark.jsonl"
    path.write_text(BenchmarkItem(id="one", category="numeric", question="Capacity?",
                                  expected_value=130).model_dump_json() + "\n")
    return path


@pytest.mark.parametrize("reply,expected", [
    (SimpleNamespace(usage_metadata={"total_tokens": 12}), 12),
    (SimpleNamespace(usage_metadata={"input_tokens": 10, "output_tokens": 5}), 15),
    (SimpleNamespace(response_metadata={"token_usage": {"prompt_tokens": 10, "completion_tokens": 5}}), 15),
    (SimpleNamespace(), None),
    (SimpleNamespace(usage_metadata={"total_tokens": True}), None),
    (SimpleNamespace(usage_metadata={"total_tokens": -1}), None),
    (SimpleNamespace(usage_metadata={"input_tokens": 4}), None),
    (SimpleNamespace(usage_metadata={"input_tokens": 4, "output_tokens": 6, "total_tokens": 9}), None),
    (SimpleNamespace(usage_metadata={"input_tokens": 4, "output_tokens": 6, "total_tokens": 10}), 10),
])
def test_direct_response_usage_is_observed_or_unknown(reply, expected):
    assert cli.response_total_tokens(reply) == expected


def test_direct_adapter_preserves_response_usage():
    adapter = cli.DirectLLM.__new__(cli.DirectLLM)
    adapter._model = SimpleNamespace(invoke=lambda question: SimpleNamespace(content="130", usage_metadata={"total_tokens": 19}))
    assert adapter.answer("Capacity?").cost_tokens == 19


def test_existing_run_directory_is_rejected_before_model_construction(tmp_path, monkeypatch):
    benchmark = write_benchmark(tmp_path)
    out = tmp_path / "existing"
    out.mkdir()
    (out / "keep").write_text("keep")
    def construct():
        pytest.fail("must validate output before model construction")
    monkeypatch.setattr(cli, "DirectLLM", construct)
    with pytest.raises((FileExistsError, SystemExit)):
        cli.main(["--benchmark", str(benchmark), "--system", "direct", "--out-dir", str(out)])
    assert (out / "keep").read_text() == "keep"


@pytest.mark.parametrize("extra", [["--limit", "-1"], ["--compare"], ["--system", "direct"], ["--tag", "../../escape"]])
def test_invalid_run_parameters_fail_before_model_construction(tmp_path, monkeypatch, extra):
    benchmark = write_benchmark(tmp_path)
    def construct():
        pytest.fail("invalid parameters must not call a model")
    monkeypatch.setattr(cli, "DirectLLM", construct)
    with pytest.raises((ValueError, SystemExit)):
        cli.main(["--benchmark", str(benchmark), "--system", "direct", *extra])


def test_fixture_run_has_complete_manifest_and_never_receives_reference(tmp_path, monkeypatch):
    benchmark = write_benchmark(tmp_path)
    out = tmp_path / "run"
    class LocalFixture:
        name = "direct"
        metadata = {"adapter":"test_fixture","model":"no-network"}
        def answer(self, question):
            assert question == "Capacity?" and "130" not in question
            return SystemAnswer("130 mAh/g", cost_tokens=3)
    monkeypatch.setattr(cli, "DirectLLM", LocalFixture)
    assert cli.main(["--benchmark", str(benchmark), "--system", "direct", "--out-dir", str(out)]) == 0
    manifest = json.loads((out / "run_manifest.json").read_text())
    assert manifest["status"] == "completed" and manifest["selected_items"] == 1
    assert manifest["systems"]["direct"]["adapter"] == "test_fixture"
    assert manifest["quality_certified"] is False
    assert set(manifest["artifacts_sha256"]) == {"direct.jsonl", "direct_summary.json"}
    result = json.loads((out / "direct.jsonl").read_text())
    assert result["cost_tokens"] == 3 and len(result["system_prompt_sha256"]) == 64


def test_empty_selected_split_is_rejected_before_model_construction(tmp_path, monkeypatch):
    benchmark = write_benchmark(tmp_path)
    def construct():
        pytest.fail("empty selected split must not call a model")
    monkeypatch.setattr(cli, "DirectLLM", construct)
    with pytest.raises((ValueError, SystemExit)):
        cli.main(["--benchmark", str(benchmark), "--system", "direct", "--split", "dev"])


def test_bm25_run_requires_explicit_corpus_before_model_construction(tmp_path, monkeypatch):
    benchmark = write_benchmark(tmp_path)
    def forbidden():
        pytest.fail("missing corpus must not construct model")
    monkeypatch.setattr(cli, "DirectLLM", forbidden)
    with pytest.raises(SystemExit):
        cli.main(["--benchmark", str(benchmark), "--system", "bm25"])


def test_bm25_adapter_is_used_and_its_retrieval_manifest_is_saved(tmp_path, monkeypatch):
    benchmark = write_benchmark(tmp_path)
    class Corpus:
        def __init__(self, directory):
            assert directory == tmp_path / "snapshot"
    class Generator:
        metadata = {"adapter": "synthetic_generator"}
        def answer(self, prompt):
            return SystemAnswer("130 mAh/g", cost_tokens=7)
    class Baseline:
        name = "bm25"
        def __init__(self, corpus, generate, top_k):
            assert isinstance(corpus, Corpus) and top_k == 6
            self.metadata = {"adapter":"bm25_rag", "retrievals":[]}
            self.generate=generate
        def answer(self, question):
            self.metadata["retrievals"].append({"query":question})
            return self.generate(question)
    monkeypatch.setattr(cli,"FrozenBM25Corpus",Corpus,raising=False)
    monkeypatch.setattr(cli,"BM25RAGSystem",Baseline,raising=False)
    monkeypatch.setattr(cli,"DirectLLM",Generator)
    output = tmp_path / "out"
    assert cli.main(["--benchmark",str(benchmark),"--system","bm25","--corpus",str(tmp_path/'snapshot'),"--out-dir",str(output)])==0
    manifest=json.loads((output/'run_manifest.json').read_text())
    assert manifest['systems']['bm25']['retrievals']==[{'query':'Capacity?'}]
    assert manifest['systems']['bm25']['generator']==Generator.metadata
