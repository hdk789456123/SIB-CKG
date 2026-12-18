"""Commit authorized pending changes locally, only after the clean gate and guard pass."""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs/eval/r6-20261218"
ENV = dict(os.environ, GIT_OPTIONAL_LOCKS="0")

def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, env=ENV, capture_output=True, check=True).stdout

def dump(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")

def candidates():
    status = git("status", "--porcelain=v1", "-z", "--untracked-files=all").decode().split("\0")
    names = {record[3:] for record in status if record}
    for base in ["outputs/eval", "outputs/kg_quality/v2.0", "outputs/kg_quality/v2.1-condition-backfill"]:
        names.update(str(path.relative_to(ROOT)) for path in (ROOT / base).rglob("*")
                     if path.is_file() and "__pycache__" not in path.parts and path.name != ".DS_Store")
    names = {name for name in names if (ROOT / name).is_file()}
    assert not any(name.startswith("outputs/audit/") for name in names)
    assert ".env" not in names
    return sorted(names)

def secret_scan(names):
    secrets = []
    for line in (ROOT / ".env").read_text().splitlines():
        if line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip(chr(34)).strip(chr(39))
        if (
            re.search(r"SECRET|TOKEN|PASSWORD|API_KEY|ACCESS_KEY|PRIVATE_KEY", key, re.I)
            and len(value) >= 8
            and not any(token in value.lower() for token in ["your_", "your-", "changeme", "example", "placeholder"])
        ):
            secrets.append(value.encode())
    findings = []
    total = 0
    for name in names:
        path = ROOT / name
        data = path.read_bytes()
        total += len(data)
        if path.name == ".env" or path.suffix in {".pem", ".key"}:
            findings.append({"path": name, "kind": "credential_file"})
        if any(value in data for value in secrets):
            findings.append({"path": name, "kind": "private_env_secret_match"})
        if re.search(rb"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----", data):
            findings.append({"path": name, "kind": "private_key"})
        if re.search(rb"\bsk-[A-Za-z0-9_-]{24,}", data):
            findings.append({"path": name, "kind": "api_key_pattern"})
    result = {"review_entry": "AI-R6-003", "checked_files": len(names), "candidate_bytes": total,
              "findings": findings, "env_tracked": bool(git("ls-files", "--", ".env").strip()),
              "secret_values_printed": False, "status": "pass" if not findings else "fail"}
    dump("secret_scan_step3.json", result)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    assert not findings and not result["env_tracked"], "credential findings; no commit"
    return result

def stage(names):
    with tempfile.NamedTemporaryFile(prefix="sib-r6-step3-paths-", delete=False) as stream:
        path = stream.name
        stream.write(b"\0".join((":(literal)" + name).encode() for name in names) + b"\0")
    try:
        subprocess.run(["git", "add", "-f", "--pathspec-from-file=" + path, "--pathspec-file-nul"], cwd=ROOT, check=True)
    finally:
        Path(path).unlink()
    assert not git("diff", "--cached", "--name-only", "--diff-filter=D", "-z"), "unexpected deletion"
    assert not git("ls-files", "--", ".env").strip()
    assert not any(name.startswith("outputs/audit/") for name in git("diff", "--cached", "--name-only", "-z").decode().split("\0") if name)

def main():
    guard = json.loads((OUT / "step3_guard.json").read_text())
    checks = json.loads((OUT / "clean_env_status_step3.json").read_text())
    pre = json.loads((OUT / "verification_precommit_step3.json").read_text())
    assert checks["clean_environment_acceptance"] == pre["clean_environment_acceptance"] == "pass"
    assert pre["protected_changes"] == pre["old_r6_changes"] == pre["old_environment_changes"] == 0
    assert git("rev-parse", "HEAD").decode().strip() == guard["head_before"]
    assert git("branch", "--show-current").decode().strip() == "codex/night-reinforcement-20261212"
    assert not (OUT / "local_commit_status_step3.json").exists()
    names = candidates()
    dump("commit_plan_step3.json", {"review_entry": "AI-R6-003", "candidate_files": names,
         "policy": "all original pending tracked/untracked changes plus offline eval evidence and reviewed KG samples; no audit, caches, raw corpus, model weights, or reproduce graphs",
         "prior_pending_omissions": [], "push": "not_run",
         "receipt_policy": "implementation commit followed by a local evidence-only receipt commit; no push"})
    names = candidates()
    scan = secret_scan(names)
    names = candidates()
    original = json.loads((OUT / "pending_changes_before_step3.json").read_text())["files"]
    assert all(row["path"] in names for row in original), "original pending change omitted"
    stage(names)
    shortstat = git("diff", "--cached", "--shortstat").decode().strip()
    count = len([name for name in git("diff", "--cached", "--name-only", "-z").split(b"\0") if name])
    body = ("AI-assisted dependency declarations: pyproject.toml +1 line; requirements.txt +1 line. Review AI-R6-003.\n"
            "Includes earlier uncommitted changes and immutable offline evidence registered under AI-R5/R2/R3B/R4/R6 entries.\n"
            "Clean Python 3.11: install/lint rc=0; 3143 passed, 6 skipped. Prior isolated reproduce rc=0 (9/9), not rerun.\n"
            "No new model calls, GPU training, push, remote CI or thesis tag.")
    with (OUT / "local_commit_step3.log").open("x") as stream:
        result = subprocess.run(["git", "commit", "-m", "fix: declare lxml and accept clean environment (AI-R6-003)", "-m", body], cwd=ROOT, stdout=stream, stderr=subprocess.STDOUT)
    print("LOCAL_COMMIT_RETURN_CODE=" + str(result.returncode), flush=True)
    if result.returncode:
        print((OUT / "local_commit_step3.log").read_text()[-4000:], flush=True)
        raise SystemExit(result.returncode)
    commit = git("rev-parse", "HEAD").decode().strip()
    pending = git("log", "--format=%H %s", "HEAD", "--not", "--remotes").decode().splitlines()
    receipt = {"review_entry": "AI-R6-003", "branch": guard["branch"], "head_before": guard["head_before"],
               "local_commit_status": "committed",
               "implementation_commit": {"hash": commit, "file_count": count, "shortstat": shortstat},
               "receipt_commit": {"policy": "local evidence-only commit after final verifier",
                    "hash_resolution_command": "git log --diff-filter=A --format=%H -- outputs/eval/r6-20261218/local_commit_status_step3.json"},
               "local_commits_not_in_cached_remote_refs": pending,
               "remote_tracking_limitation": "cached local refs only; no fetch or push; add the receipt commit resolved above to this list",
               "push": "not_run", "remote_CI": "not_run", "tag": "not_created",
               "env_tracked": False, "credential_findings": scan["findings"],
               "prior_pending_file_count": len(original), "prior_pending_omissions": []}
    dump("local_commit_status_step3.json", receipt)
    quality = json.loads((OUT / "quality_gates_step3.json").read_text())
    quality["gates"]["local_commit"] = {"status": "pass", "implementation_commit": commit,
         "evidence": "local_commit_status_step3.json; receipt-only commit follows final verifier"}
    dump("quality_gates_step3.json", quality)
    print("IMPLEMENTATION_COMMIT=" + commit, flush=True)
    print(shortstat, flush=True)
    print("CACHED_UNPUSHED_IMPLEMENTATION_AND_PRIOR_COMMITS=" + str(len(pending)), flush=True)

if __name__ == "__main__":
    main()
