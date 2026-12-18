"""Read-only AI-R6-003 integrity and acceptance verifier; no benchmark execution."""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs/eval/r6-20261218"
BASES = ["backend", "scripts", "tests", "data", "outputs/audit",
         "outputs/eval/r4", "outputs/eval/r5", "outputs/eval/r2b/batch5-20261218"]

def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()

def read(name):
    return json.loads((OUT / name).read_text())

def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True,
                          env=dict(os.environ, GIT_OPTIONAL_LOCKS="0")).stdout

def verify(final=False):
    guard = read("step3_guard.json")
    baseline_path = ROOT / guard["protected_baseline_file"]
    assert sha(baseline_path) == guard["protected_baseline_sha256"]
    baseline = json.loads(baseline_path.read_text())
    protected = {name: value for name, value in baseline["protected_sha256"].items()
                 if name not in guard["protected_exceptions"]}
    changes = []
    for index, (name, value) in enumerate(protected.items(), 1):
        if not (ROOT / name).is_file() or sha(ROOT / name) != value:
            changes.append(name)
        if index % 25000 == 0:
            print(f"step3_protected_checked={index}", flush=True)
    assert not changes, f"protected files changed: {changes}"
    for name, value in guard["existing_r6_sha256"].items():
        assert sha(ROOT / name) == value, f"old R6 evidence changed: {name}"
    current = {str(path.relative_to(ROOT)) for base in BASES
               for path in (ROOT / base).rglob("*")
               if path.is_file() and "__pycache__" not in path.parts}
    expected = {name for name in protected if any(name.startswith(base + "/") for base in BASES)}
    assert current == expected, f"protected inventory changed: added={current-expected}; removed={expected-current}"
    audit_dirs = sorted(str(path.relative_to(ROOT)) for path in (ROOT / "outputs/audit").rglob("*") if path.is_dir())
    assert audit_dirs == guard["audit_dirs"]
    for name, value in guard["old_environment_metadata"].items():
        assert sha(Path(name)) == value, f"old environment changed: {name}"
    old_packages = json.loads(subprocess.run(
        ["/opt/anaconda3/envs/sib-rag-py311/bin/python", "-m", "pip", "list", "--format=json"],
        capture_output=True, text=True, check=True).stdout)
    assert old_packages == guard["old_environment_packages"]
    print(f"step3_protected: files={len(protected)}; changed=0; old_r6_files={len(guard['existing_r6_sha256'])}; old_r6_changed=0; audit_added=0; old_environment_changed=0", flush=True)

    expected_project = guard["before_text"]["pyproject.toml"].replace(
        '  "networkx>=3.6.1,<4.0",\n', '  "networkx>=3.6.1,<4.0",\n  "lxml>=6.1,<7",\n', 1)
    expected_requirements = guard["before_text"]["requirements.txt"].replace(
        "networkx>=3.6.1,<4.0\n", "networkx>=3.6.1,<4.0\nlxml>=6.1,<7\n", 1)
    assert (ROOT / "pyproject.toml").read_text() == expected_project
    assert (ROOT / "requirements.txt").read_text() == expected_requirements
    changed_tracked = [name for name, value in guard["tracked_before_sha256"].items()
                       if not (ROOT / name).is_file() or sha(ROOT / name) != value]
    assert set(changed_tracked) <= set(guard["allowed_changes"]), changed_tracked
    updates = read("document_updates_step3.json")
    for name, entry in updates.items():
        before, after = guard["before_text"][name], (ROOT / name).read_text()
        if entry["kind"] == "append":
            assert after == before + entry["text"]
        else:
            before_lines, after_lines = before.splitlines(True), after.splitlines(True)
            assert before_lines[:1] == after_lines[:1] and before_lines[4:] == after_lines[4:]
            assert after_lines[1] == "日期：2026-12-18\n"
            assert after_lines[2].startswith("当前批次：6（第三步）")
            assert after_lines[3].startswith("剩余待决项数：21")
    usage = {str(path.relative_to(ROOT)) for path in (ROOT / "outputs").rglob("*")
             if path.is_file() and ("usage" in path.parts or path.name.startswith("call-"))}
    assert usage == set(guard["existing_usage_files"]), "API usage files changed"
    assert not git("ls-files", "--", ".env").strip()
    assert not git("tag", "--list", "v1.0-thesis").strip()
    assert git("branch", "--show-current").decode().strip() == guard["branch"]

    status, quality = read("clean_env_status_step3.json"), read("quality_gates_step3.json")
    for name in ["install", "lint", "test"]:
        assert status["checks"][name]["returncode"] == 0
        assert f"R6_STEP3_{name.upper()}_RETURN_CODE=0" in (OUT / f"clean_env_{name}_step3.log").read_text()
    test_log = (OUT / "clean_env_test_step3.log").read_text()
    assert re.search(r"^3143 passed, 6 skipped, .*", test_log, re.M)
    assert "All checks passed!" in (OUT / "clean_env_lint_step3.log").read_text()
    assert status["clean_environment_acceptance"] == quality["clean_environment_acceptance"] == "pass"
    assert quality["reproduce_acceptance"] == "pass"
    reproduce = read("reproduce_isolated_status.json")
    assert reproduce["returncode"] == 0 and reproduce["preview"] is False and reproduce["completed_stages"] == 9
    assert quality["gates"]["remote_CI"]["status"] == "not_run"
    assert quality["gates"]["v1.0-thesis_tag"]["lifecycle"] == "not_created"
    assert quality["gates"]["R7_data_preparation"]["lifecycle"] == "prepared_candidate_only"
    assert quality["gates"]["R7_data_preparation"]["training_authorized"] is False
    assert quality["API_calls"] == quality["GPU"] == quality["cost_CNY"] == 0
    version = re.search(r"^lxml=(.+)$", (OUT / "clean_env_versions_step3.txt").read_text(), re.M).group(1)
    assert version == quality["lxml_version"] and version.startswith("6.")
    ledger = read("ledger_provenance_step3.json")
    data = (ROOT / "outputs/thesis/numbers_detail.csv").read_bytes()
    assert hashlib.sha256(data[:guard["ledger_before_bytes"]]).hexdigest() == guard["ledger_before_sha256"]
    assert hashlib.sha256(data).hexdigest() == ledger["after_sha256"]
    assert len(list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))) - ledger["before_rows"] == ledger["added_rows"]
    for row in ledger["rows"]:
        source = ROOT / row["source_file"]
        assert sha(source) == row["source_sha256"]
        value = json.loads(source.read_text())
        for key in row["source_pointer"].strip("/").split("/"):
            value = value[int(key)] if isinstance(value, list) else value[key]
        assert str(value) == str(row["value"])

    commit_status = "not_run"
    if final:
        receipt = read("local_commit_status_step3.json")
        commit = receipt["implementation_commit"]["hash"]
        subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=ROOT, check=True)
        assert git("show", f"{commit}:pyproject.toml") == (ROOT / "pyproject.toml").read_bytes()
        assert git("show", f"{commit}:requirements.txt") == (ROOT / "requirements.txt").read_bytes()
        committed = set(git("ls-tree", "-r", "--name-only", "-z", commit).decode().split("\0"))
        before_pending = read("pending_changes_before_step3.json")["files"]
        assert all(row["path"] in committed for row in before_pending), "prior pending file omitted"
        assert receipt["push"] == receipt["remote_CI"] == "not_run"
        assert receipt["env_tracked"] is False and receipt["credential_findings"] == []
        assert quality["gates"]["local_commit"]["status"] == "pass"
        manifest = read("delivery_manifest_step3.json")
        for name, value in manifest["artifacts_sha256"].items():
            assert sha(ROOT / name) == value, f"step3 delivery changed: {name}"
        commit_status = "pass"
    else:
        assert git("rev-parse", "HEAD").decode().strip() == guard["head_before"]
        assert hashlib.sha256(git("ls-files", "--stage", "-z")).hexdigest() == guard["index_entries_before_sha256"]

    result = {"review_entry": "AI-R6-003", "phase": "final" if final else "precommit",
              "verification_status": "pass", "protected_files": len(protected), "protected_changes": 0,
              "old_r6_files": len(guard["existing_r6_sha256"]), "old_r6_changes": 0,
              "old_environment_changes": 0, "audit_added": 0, "clean_environment_acceptance": "pass",
              "reproduce_acceptance": "pass", "reproduce_rerun": False, "lxml_version": version,
              "pytest_passed": 3143, "pytest_skipped": 6, "API_calls": 0, "GPU": 0, "cost_CNY": 0,
              "ledger_added_rows": ledger["added_rows"], "remaining_open_questions": 21,
              "local_commit": commit_status, "remote_CI": "not_run", "tag": "not_created",
              "changed_files_this_step": changed_tracked}
    print(f"R6_STEP3_EVIDENCE_VALID=True; clean_environment_acceptance=pass; reproduce_acceptance=pass; local_commit={commit_status}; remote_CI=not_run; tag=not_created", flush=True)
    return result

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--precommit", action="store_true")
    arguments = parser.parse_args()
    print(json.dumps(verify(final=not arguments.precommit), ensure_ascii=False), flush=True)
