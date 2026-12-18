"""Run the three authorized AI-R6-003 clean-environment checks once."""
import json
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs/eval/r6-20261218"
PY = "/opt/anaconda3/envs/sib-rag-clean-20261218/bin/python"

def main():
    assert (OUT / "step3_guard.json").is_file()
    status_path = OUT / "clean_env_status_step3.json"
    assert not status_path.exists(), "Do not repeat the registered execution"
    status = {"review_entry": "AI-R6-003", "checks": {}, "API_calls": 0, "GPU": 0, "cost_CNY": 0}
    commands = [
        ("install", [PY, "-m", "pip", "install", "-e", ".[dev,research]"]),
        ("lint", ["make", "lint", f"PY={PY}"]),
        ("test", [PY, "-m", "pytest", "-q"]),
    ]
    for name, command in commands:
        log = OUT / f"clean_env_{name}_step3.log"
        start = time.monotonic()
        print(f"STEP3_{name.upper()}_START", flush=True)
        with log.open("x") as stream:
            stream.write("COMMAND: " + json.dumps(command) + "\n")
            stream.flush()
            result = subprocess.run(command, cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
            stream.write(f"\nR6_STEP3_{name.upper()}_RETURN_CODE={result.returncode}\n")
        status["checks"][name] = {"command": command, "returncode": result.returncode, "elapsed_seconds": round(time.monotonic()-start, 3), "log": str(log.relative_to(ROOT))}
        status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
        print(f"STEP3_{name.upper()}_RETURN_CODE={result.returncode}; elapsed_seconds={status['checks'][name]['elapsed_seconds']}", flush=True)
        if name == "install" and result.returncode == 0:
            version_command = [PY, "-c", "import sys,importlib.metadata as m;print('python='+sys.version.replace('\\n',' '));print('executable='+sys.executable);[print(n+'='+m.version(n)) for n in ['pip','setuptools','pytest','pytest-asyncio','ruff','networkx','lxml','neo4j','shap']];print('--- pip freeze ---')"]
            version = subprocess.run(version_command, capture_output=True, text=True, check=True)
            freeze = subprocess.run([PY, "-m", "pip", "freeze"], capture_output=True, text=True, check=True)
            (OUT / "clean_env_versions_step3.txt").write_text(version.stdout + freeze.stdout)
            print("\n".join(version.stdout.splitlines()[:11]), flush=True)
        elif name in {"lint", "test"}:
            lines = log.read_text(errors="replace").splitlines()
            print("\n".join(lines[-5:]), flush=True)
        if result.returncode:
            status["stop_reason"] = f"{name}_failed"
            break
    status["clean_environment_acceptance"] = "pass" if len(status["checks"]) == 3 and all(c["returncode"] == 0 for c in status["checks"].values()) else "fail"
    status_path.write_text(json.dumps(status, ensure_ascii=False, indent=2) + "\n")
    print("R6_STEP3_CLEAN_ENVIRONMENT_ACCEPTANCE=" + status["clean_environment_acceptance"], flush=True)

if __name__ == "__main__":
    main()
