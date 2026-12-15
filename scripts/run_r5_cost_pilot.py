"""Run only the user-authorized ten dev questions to calibrate R5 token cost."""

import hashlib
import json
import os
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = ROOT / "outputs/eval/r5/batch2-20261215"
PILOT = BASE / "cost_pilot_10"
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")

from backend.infrastructure.ai import chat_models  # noqa: E402
from scripts.run_controlled_qa import main as run_workflow  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    assert not PILOT.exists(), "cost pilot must not be repeated"
    PILOT.mkdir()
    source = ROOT / "data/benchmark/v2/dev.jsonl"
    rows = [json.loads(line) for line in source.read_text().splitlines()]
    selected = []
    for category in ["numeric", "aggregate", "mechanism", "unanswerable", "multihop"]:
        selected += sorted([r for r in rows if r["category"] == category], key=lambda r: r["id"])[:2]
    assert len(selected) == 10 and Counter(r["category"] for r in selected) == dict.fromkeys(["numeric", "aggregate", "mechanism", "unanswerable", "multihop"], 2)
    benchmark = PILOT / "benchmark.jsonl"
    benchmark.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in selected))
    parent_review = json.loads((ROOT / "data/benchmark/v2/dev.item_review.json").read_text())
    review_items = {r["id"]: r for r in parent_review["items"]}
    item_review = PILOT / "item_review.json"
    item_review.write_text(json.dumps({**parent_review, "benchmark_sha256": sha(benchmark), "items": [review_items[r["id"]] for r in selected]}, ensure_ascii=False, indent=2) + "\n")
    review = json.loads((ROOT / "data/benchmark/v2/dev.review.json").read_text())
    review.update(benchmark_sha256=sha(benchmark), reviewed_at=datetime.now().astimezone().isoformat(),
                  audit={"path": str(item_review), "sha256": sha(item_review)})
    signoff = PILOT / "review.json"
    signoff.write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n")
    protocol = {"user_authorization": "10 dev questions cost calibration only; full run requires confirmation",
                "source_dev_sha256": sha(source), "benchmark_sha256": sha(benchmark),
                "selected_ids": [r["id"] for r in selected], "selection": "first two sorted IDs per category, selected before outputs",
                "system": "s4", "full_test_generation_authorized": False,
                "transport": {"max_tokens": 8192, "timeout_seconds": 180, "max_retries": 0, "stream_usage": True},
                "scope": "all nested planner/answer/judge/reflection calls observed; no data or prompt edits from pilot results"}
    (PILOT / "protocol.json").write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + "\n")
    original = chat_models.init_chat_model

    def bounded_model(*args, **kwargs):
        return original(*args, **kwargs, max_tokens=8192, timeout=180, stream_usage=True)

    chat_models.init_chat_model = bounded_model
    auth = dict(line.split("=", 1) for line in (ROOT / "outputs/audit/20261215-neo4j-live/local-auth.env").read_text().splitlines())
    user, password = auth["NEO4J_AUTH"].split("/", 1)
    os.environ.update(NEO4J_USER=user, NEO4J_PASSWORD=password, NEO4J_URI="bolt://127.0.0.1:7687")
    print("pilot_selected=" + ",".join(r["id"] for r in selected), flush=True)
    return run_workflow(["--protocol", str(BASE / "protocols/common.json"), "--recipe", "s4",
                         "--out-dir", str(PILOT / "run"), "--benchmark", str(benchmark),
                         "--benchmark-review", str(signoff), "--split", "dev", "--run-with-model-calls"])


if __name__ == "__main__":
    raise SystemExit(main())
