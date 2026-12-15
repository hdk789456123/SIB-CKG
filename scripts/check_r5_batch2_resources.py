"""Run actual R5 local resource gates without generation or audit-directory writes."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", TOKENIZERS_PARALLELISM="false", OMP_NUM_THREADS="4", MKL_NUM_THREADS="4")

from backend.infrastructure.ai.chat_models import ChatModelRegistry  # noqa: E402
from scripts.run_controlled_qa import main as workflow  # noqa: E402
from scripts.run_historical_qa import main as historical  # noqa: E402
from scripts.run_simple_baselines import main as simple  # noqa: E402


def main():
    def no_generation(*args, **kwargs):
        raise AssertionError("generation forbidden in resource checks")

    ChatModelRegistry.get = no_generation
    auth = dict(line.split("=", 1) for line in (ROOT / "outputs/audit/20261215-neo4j-live/local-auth.env").read_text().splitlines())
    user, password = auth["NEO4J_AUTH"].split("/", 1)
    os.environ.update(NEO4J_USER=user, NEO4J_PASSWORD=password, NEO4J_URI="bolt://127.0.0.1:7687")
    out = ROOT / "outputs/eval/r5/batch2-20261215"
    checks = []
    tasks = [
        ("s0_plan", simple, ["--system", "s0_plan"], "simple", 7687),
        ("s0_common", simple, ["--system", "s0_common"], "simple", 7687),
        ("s1", simple, ["--system", "s1"], "simple", 7687),
        ("s2", historical, [], "s2", 7687),
        *[(recipe, workflow, ["--recipe", recipe], "common", 7687) for recipe in ["s3", "s4", "no_judge", "no_rerank", "no_sparse", "no_rewrite", "hyde_on"]],
        ("regex_data", workflow, ["--recipe", "regex_data"], "regex", 17687),
        ("no_entity_linking", workflow, ["--recipe", "no_entity_linking"], "unlinked", 27687),
    ]
    for name, runner, extra, protocol, port in tasks:
        dest = out / "preflight" / name
        if dest.exists():
            result = json.loads((dest / "run_manifest.json").read_text())
            print(f"existing_resource_check={name}; status={result['status']}", flush=True)
            checks.append({"system": name, "status": result["status"], "reused_existing_check": True})
            continue
        os.environ["NEO4J_URI"] = f"bolt://127.0.0.1:{port}"
        code = runner(["--protocol", str(out / f"protocols/{protocol}.json"), "--out-dir", str(dest), *extra])
        result = json.loads((dest / "run_manifest.json").read_text())
        checks.append({"system": name, "exit_code": code, "status": result["status"], "failure_code": result.get("failure_code")})
        (out / "resource_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2) + "\n")
        print(f"resource_check={name}; exit_code={code}; status={result['status']}", flush=True)
    print(f"resource_checks={len(checks)}; model_calls=0", flush=True)


if __name__ == "__main__":
    main()
