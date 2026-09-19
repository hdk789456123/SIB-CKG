from __future__ import annotations

import json
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_pytest_default_import_mode_avoids_duplicate_test_module_names() -> None:
    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))

    addopts = pyproject["tool"]["pytest"]["ini_options"].get("addopts", [])

    assert "--import-mode=importlib" in addopts


def test_python_environment_installs_setuptools_for_pymilvus_runtime() -> None:
    environment = (PROJECT_ROOT / "environment.yml").read_text(encoding="utf-8")
    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirements = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")

    assert "setuptools>=72,<82" in environment
    assert "setuptools>=72,<82" in pyproject["project"]["dependencies"]
    assert "setuptools>=72,<82" in requirements


def test_frontend_lint_script_runs_a_real_check() -> None:
    package_json = json.loads((PROJECT_ROOT / "frontend/package.json").read_text(encoding="utf-8"))

    lint_script = package_json["scripts"]["lint"]

    assert "echo" not in lint_script
    assert "typecheck" in lint_script


def test_legacy_frontend_api_and_storage_shims_are_removed() -> None:
    assert not (PROJECT_ROOT / "frontend/lib/api.ts").exists()
    assert not (PROJECT_ROOT / "frontend/lib/storage.ts").exists()


def test_env_example_documents_security_settings() -> None:
    env_example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")

    for name in (
        "APP_ENV=",
        "API_AUTH_ENABLED=",
        "API_AUTH_TOKEN=",
        "EXPOSE_ERROR_DETAILS=",
        "IMAGE_UPLOAD_MAX_BYTES=",
        "IMAGE_UPLOAD_ALLOWED_TYPES=",
    ):
        assert name in env_example


def test_ragas_stack_is_installed_by_default_for_full_eval_feature() -> None:
    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    runtime_deps = "\n".join(pyproject["project"]["dependencies"])
    requirement_lines = [
        line.strip()
        for line in (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    for package in ("ragas", "datasets", "pandas"):
        assert package in runtime_deps
        assert any(line.startswith(f"{package}>=") for line in requirement_lines)


def test_docs_describe_mineru_cloud_api_configuration() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    architecture = (PROJECT_ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")
    env_example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")

    for text in (readme, architecture, env_example):
        assert "MINERU_ENABLED" in text
        assert "MINERU_API_TOKEN" in text
        assert "MINERU_BATCH_SIZE" in text

    assert "PDF" in readme
    assert "云端" in readme or "cloud" in readme.lower()
    assert "Markdown loader" in architecture or "Markdown" in architecture


def test_scripts_directory_is_package_for_mypy_module_identity() -> None:
    assert (PROJECT_ROOT / "scripts" / "__init__.py").exists()


def test_pdf_audit_config_and_dependencies_are_documented() -> None:
    pyproject = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    runtime_deps = "\n".join(pyproject["project"]["dependencies"])
    requirements = (PROJECT_ROOT / "requirements.txt").read_text(encoding="utf-8")
    rules_path = PROJECT_ROOT / "config" / "pdf_audit_rules.json"

    assert "pypdf" in runtime_deps
    assert "pdfplumber" in runtime_deps
    assert "pypdf>=" in requirements
    assert "pdfplumber>=" in requirements
    assert rules_path.exists()

    rules = json.loads(rules_path.read_text(encoding="utf-8"))
    assert rules["max_size_mb"] == 200
    assert rules["max_pages"] == 600
    assert rules["sample_first_pages"] == 3
    assert rules["sample_last_pages"] == 2
    assert "sodium-ion" in rules["battery_keywords"]


def test_docs_describe_pdf_audit_html_report_workflow() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    architecture = (PROJECT_ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")

    for text in (readme, architecture):
        assert "scripts/audit_pdfs.py" in text
        assert "pdf_audit_report.html" in text
        assert "pdfplumber" in text
        assert "pypdf" in text
        assert "不移动" in text or "does not move" in text


def test_root_docs_and_docker_files_match_pdf_audit_and_mineru_runtime() -> None:
    dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
    learning = (PROJECT_ROOT / "LEARNING_GUIDE.md").read_text(encoding="utf-8")
    env_example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")

    assert "COPY config/ ./config/" in dockerfile
    assert "scripts/audit_pdfs.py" in learning
    assert "backend/infrastructure/ingestion/pdf_audit.py" in learning
    assert "MINERU_MAX_ZIP_DOWNLOAD_BYTES" in env_example
    assert "BACKEND_API_AUTH_TOKEN" in compose
    assert "MINERU_API_TOKEN" in compose


def test_root_docs_describe_no_evidence_mcp_fallback_policy() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text(encoding="utf-8")
    architecture = (PROJECT_ROOT / "ARCHITECTURE.md").read_text(encoding="utf-8")
    learning = (PROJECT_ROOT / "LEARNING_GUIDE.md").read_text(encoding="utf-8")
    env_example = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    mcp_config = (PROJECT_ROOT / "mcp_servers.json").read_text(encoding="utf-8")

    for text in (readme, architecture, learning):
        assert "evidence_gate" in text
        assert "MCP" in text
        assert "untrusted quoted evidence" in text
        assert "trust_report" in text

    for text in (readme, architecture, env_example):
        assert "NO_EVIDENCE_POLICY" in text
        assert "ALLOW_UNGROUNDED_ANSWER" in text
        assert "MCP_PRE_ANSWER_ENABLED" in text
        assert "MIN_LOCAL_EVIDENCE_DOCS" in text
        assert "MIN_EXTERNAL_EVIDENCE_ITEMS" in text
        assert ">=1" in text

    assert "Evidence policy" in compose
    assert "external_fallback" in mcp_config
