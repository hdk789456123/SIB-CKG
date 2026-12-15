"""Freeze an actual Git revision for S2 without importing current v2 application code.

Source identity and historical experiment configuration are separate: the public
0.5.0 release is identifiable, but its private model/data configuration is not in Git.
No model calls, corpus changes, Git checkout/reset, or source rewriting is involved.
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import re
import subprocess
import time
import tomllib
from pathlib import Path, PurePosixPath

PUBLIC_V05_REVISION = "49c7089d737d109839f8866fa1e8cc011f38e580"
PUBLIC_V05_TREE = "9f85f71901f488e822484fa1b382b1a22752b9ec"
SCHEMA = "historical_baseline_source_v1"
EXPECTED_NODES = {"load_memory", "planner", "retrieve", "evidence_gate", "mcp", "answer", "verify", "finalize", "remember_memory"}


def _git(repository: Path, *args: str, input_data: bytes | None = None) -> bytes:
    return subprocess.run(["git", "-C", str(repository), *args], input=input_data,
                          capture_output=True, check=True).stdout


def source_tree_sha(records: list[dict]) -> str:
    tree = {}
    for record in records:
        node = tree
        parts = PurePosixPath(record["path"]).parts
        for part in parts[:-1]:
            node = node.setdefault(part, {})
            if not isinstance(node, dict):
                raise ValueError("file/directory collision in source tree")
        if parts[-1] in node:
            raise ValueError("duplicate source tree entry")
        node[parts[-1]] = (record["mode"], record["git_blob"])
    def digest(node):
        entries = []
        for name, value in node.items():
            directory = isinstance(value, dict)
            mode, oid = ("40000", digest(value)) if directory else value
            key = name.encode() + (b"/" if directory else b"")
            entries.append((key, mode.encode() + b" " + name.encode() + b"\0" + bytes.fromhex(oid)))
        payload = b"".join(value for _, value in sorted(entries))
        return hashlib.sha1(f"tree {len(payload)}\0".encode() + payload).hexdigest()
    return digest(tree)


def _sha(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n", encoding="utf-8")


def _catalog(repository: Path, revision: str) -> list[dict]:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("an explicit full 40-character Git commit ID is required")
    if _git(repository, "cat-file", "-t", revision).strip() != b"commit":
        raise ValueError("baseline revision must identify a commit")
    records = []
    for entry in _git(repository, "ls-tree", "-r", "-z", "-l", "--full-tree", revision).split(b"\0"):
        if not entry:
            continue
        header, raw_name = entry.split(b"\t", 1)
        mode, kind, blob, size = header.decode("ascii").split()
        name = raw_name.decode("utf-8")
        path = PurePosixPath(name)
        if (mode not in {"100644", "100755"} or kind != "blob" or path.is_absolute()
                or ".." in path.parts or ".git" in path.parts or "\\" in name
                or any(ord(c) < 32 for c in name)):
            raise ValueError("snapshot contains unsupported modes or unsafe file paths")
        records.append({"path": name, "mode": mode, "git_blob": blob, "size": int(size)})
    if not records or sum(row["size"] for row in records) > 100_000_000:
        raise ValueError("baseline source must be nonempty and below the explicit 100 MB source limit")
    return records


def _source_identity(source: Path) -> dict:
    version = tomllib.loads((source / "pyproject.toml").read_text())["project"]["version"]
    frontend = json.loads((source / "frontend/package.json").read_text())["version"]
    settings = ast.parse((source / "backend/config/settings.py").read_text())
    settings_classes = [n for n in settings.body if isinstance(n, ast.ClassDef) and n.name == "AppSettings"]
    app_versions = [n.value.value for c in settings_classes for n in c.body
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
        and n.target.id == "app_version" and isinstance(n.value, ast.Constant)]
    app_version = app_versions[0] if len(settings_classes) == len(app_versions) == 1 else None
    graph = ast.parse((source / "backend/workflows/research/graph.py").read_text())
    classes = [n for n in graph.body if isinstance(n, ast.ClassDef) and n.name == "ResearchWorkflow"]
    compilers = [n for c in classes for n in c.body if isinstance(n, ast.FunctionDef) and n.name == "_compile"]
    if len(compilers) != 1:
        raise ValueError("baseline workflow compiler is not uniquely identifiable")
    calls = [n for n in ast.walk(compilers[0]) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
    nodes = [n.args[0].value for n in calls if n.func.attr == "add_node" and n.args and isinstance(n.args[0], ast.Constant)]
    if version != "0.5.0" or app_version != version or frontend != version:
        raise ValueError("historical project/backend/frontend versions must all declare 0.5.0")
    if set(nodes) != EXPECTED_NODES or len(nodes) != 9 or any(n.func.attr == "add_conditional_edges" for n in calls):
        raise ValueError("snapshot does not contain the original nine-node linear workflow")
    return {"project_version": version, "backend_version": app_version, "frontend_version": frontend,
            "workflow_nodes_static": sorted(nodes), "conditional_edges_in_compiler": False}


def freeze_baseline(repository: Path, revision: str, out_dir: Path) -> dict:
    repository, out_dir = repository.resolve(), out_dir.resolve()
    if out_dir.exists():
        raise FileExistsError("a baseline snapshot requires a new directory")
    records = _catalog(repository, revision)
    data = io.BytesIO(_git(repository, "cat-file", "--batch", input_data="".join(r["git_blob"] + "\n" for r in records).encode()))
    out_dir.mkdir(parents=True, exist_ok=False)
    source = out_dir / "source"
    source.mkdir()
    for record in records:
        header = data.readline().decode("ascii").strip().split()
        if header != [record["git_blob"], "blob", str(record["size"])]:
            raise ValueError("Git batch response does not match the requested source blob")
        content = data.read(record["size"])
        if len(content) != record["size"] or data.read(1) != b"\n":
            raise ValueError("truncated Git batch response")
        git_digest = hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
        if git_digest != record["git_blob"]:
            raise ValueError("Git source blob identity mismatch")
        path = source / record["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        path.chmod(0o755 if record["mode"] == "100755" else 0o644)
        record["sha256"] = hashlib.sha256(content).hexdigest()
    if data.read():
        raise ValueError("unexpected trailing Git batch data")
    identity = _source_identity(source)
    tree = _git(repository, "rev-parse", revision + "^{tree}").decode().strip()
    timestamp = _git(repository, "show", "-s", "--format=%cI", revision).decode().strip()
    public = revision == PUBLIC_V05_REVISION
    manifest = {"schema": SCHEMA, "status": "source_frozen", "revision": revision,
                "tree": tree, "commit_timestamp": timestamp, "created_unix": time.time(),
                "source_identity": identity, "files": records, "public_v05_release_identified": public,
                "system_role": "S2_public_v0.5_code" if public else "synthetic_snapshot_not_approved_S2",
                "historical_private_configuration_recovered": False,
                "same_as_uncommitted_preplan_state_proven": False,
                "controlled_benchmark_configuration_frozen": False,
                "runtime_verified": False, "qa_evaluated": False, "quality_certified": False,
                "model_api_calls": 0, "training": False}
    _json(out_dir / "manifest.json", manifest)
    verify_baseline(out_dir)
    return manifest


def verify_baseline(directory: Path) -> dict:
    directory = directory.resolve()
    source = directory / "source"
    manifest = json.loads((directory / "manifest.json").read_text())
    if manifest.get("schema") != SCHEMA or manifest.get("status") != "source_frozen":
        raise ValueError("a frozen historical baseline source package is required")
    paths = set()
    for record in manifest["files"]:
        path = source / record["path"]
        if (record["path"] in paths or not path.resolve().is_relative_to(source) or path.is_symlink()
                or path.stat().st_size != record["size"] or _sha(path) != record["sha256"]):
            raise ValueError("baseline source file missing, changed, duplicated or outside the package")
        content = path.read_bytes()
        if hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest() != record["git_blob"]:
            raise ValueError("baseline source no longer matches the original Git blob")
        expected_executable = record["mode"] == "100755"
        if bool(path.stat().st_mode & 0o111) != expected_executable:
            raise ValueError("baseline source executable mode changed")
        paths.add(record["path"])
    actual = {str(p.relative_to(source)) for p in source.rglob("*") if p.is_file() or p.is_symlink()}
    if actual != paths or _source_identity(source) != manifest["source_identity"]:
        raise ValueError("baseline source has unbound additions or changed version/topology")
    if manifest["public_v05_release_identified"] != (manifest["revision"] == PUBLIC_V05_REVISION):
        raise ValueError("public release identity is inconsistent")
    if source_tree_sha(manifest["files"]) != manifest["tree"]:
        raise ValueError("source package no longer reproduces its declared Git tree")
    if manifest["public_v05_release_identified"] and manifest["tree"] != PUBLIC_V05_TREE:
        raise ValueError("source tree does not match the identified public v0.5 release")
    return manifest
