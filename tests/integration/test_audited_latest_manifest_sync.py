from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_AUDIT_PATH = PROJECT_ROOT / "docs/superpowers/2026-04-24-backend-latest-audit.txt"
FRONTEND_AUDIT_PATH = PROJECT_ROOT / "docs/superpowers/2026-04-24-frontend-latest-audit.txt"
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"
FRONTEND_PACKAGE_PATH = PROJECT_ROOT / "frontend/package.json"

FRONTEND_AUDIT_ORDER = [
    "next",
    "react",
    "react-dom",
    "@radix-ui/react-dialog",
    "@radix-ui/react-scroll-area",
    "@radix-ui/react-slot",
    "@radix-ui/react-tabs",
    "typescript",
    "vitest",
    "@vitejs/plugin-react",
    "@tanstack/react-query",
    "@tanstack/react-query-devtools",
    "@testing-library/jest-dom",
    "@testing-library/react",
    "@testing-library/user-event",
    "@types/d3",
    "@types/node",
    "@types/react",
    "@types/react-dom",
    "tailwindcss",
    "@tailwindcss/postcss",
    "class-variance-authority",
    "clsx",
    "d3",
    "jsdom",
    "katex",
    "lucide-react",
    "postcss",
    "react-markdown",
    "recharts",
    "rehype-katex",
    "remark-gfm",
    "remark-math",
    "tailwind-merge",
]


def _backend_audit_versions() -> dict[str, str]:
    text = BACKEND_AUDIT_PATH.read_text(encoding="utf-8")
    versions: dict[str, str] = {}
    for package in [
        "langchain",
        "langchain-community",
        "langchain-text-splitters",
        "langchain-huggingface",
        "langchain-openai",
        "langchain-chroma",
        "langchain-milvus",
        "langgraph",
        "langsmith",
        "chromadb",
        "pymilvus",
        "easyocr",
        "Pillow",
        "pypdf",
        "pdfplumber",
        "sentence-transformers",
        "transformers",
        "torch",
        "fastapi",
        "uvicorn",
        "pydantic-settings",
        "python-multipart",
        "mcp",
        "langchain-mcp-adapters",
        "langgraph-checkpoint-mysql",
        "PyMySQL",
        "networkx",
        "ragas",
        "datasets",
        "pandas",
        "python-dotenv",
        "tqdm",
        "numpy",
        "pytest",
        "pytest-asyncio",
        "httpx",
        "ruff",
        "mypy",
    ]:
        match = re.search(rf"^{re.escape(package)} \(([^)]+)\)", text, re.MULTILINE)
        assert match is not None, f"missing backend audit entry for {package}"
        versions[package] = match.group(1)
    return versions


def _frontend_audit_versions() -> dict[str, str]:
    lines = [line.strip() for line in FRONTEND_AUDIT_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(lines) == len(FRONTEND_AUDIT_ORDER)
    return dict(zip(FRONTEND_AUDIT_ORDER, lines, strict=True))


def _pyproject_dependency_map() -> tuple[dict[str, str], dict[str, str]]:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    project_deps = {dep.split(">=")[0]: dep for dep in data["project"]["dependencies"]}
    dev_deps = {dep.split(">=")[0]: dep for dep in data["project"]["optional-dependencies"]["dev"]}
    return project_deps, dev_deps


def _lower_bound(spec: str) -> str:
    match = re.search(r">=([^,<\]]+)", spec)
    assert match is not None, f"missing lower bound in {spec}"
    return match.group(1)


def _selected_frontend_version(spec: str) -> str:
    return spec.lstrip("^~")


@pytest.mark.skipif(
    not BACKEND_AUDIT_PATH.exists(),
    reason="historical backend dependency audit snapshot was removed from the repository",
)
def test_backend_manifest_lower_bounds_match_backend_audit_snapshot() -> None:
    audit_versions = _backend_audit_versions()
    project_deps, dev_deps = _pyproject_dependency_map()

    checks = {
        **{name: project_deps[name] for name in project_deps},
        **{name: dev_deps[name] for name in dev_deps},
    }

    normalized_audit = {
        **audit_versions,
        "uvicorn[standard]": audit_versions["uvicorn"],
        "setuptools": "72",
    }

    mismatches = {
        name: {"manifest": _lower_bound(spec), "audit": normalized_audit[name]}
        for name, spec in checks.items()
        if _lower_bound(spec) != normalized_audit[name]
    }

    assert mismatches == {}


@pytest.mark.skipif(
    not FRONTEND_AUDIT_PATH.exists(),
    reason="historical frontend dependency audit snapshot was removed from the repository",
)
def test_frontend_package_versions_match_frontend_audit_snapshot() -> None:
    audit_versions = _frontend_audit_versions()
    package = json.loads(FRONTEND_PACKAGE_PATH.read_text(encoding="utf-8"))
    dependencies = package["dependencies"]
    dev_dependencies = package["devDependencies"]

    checks = {
        "next": dependencies["next"],
        "react": dependencies["react"],
        "react-dom": dependencies["react-dom"],
        "@radix-ui/react-dialog": dependencies["@radix-ui/react-dialog"],
        "@radix-ui/react-scroll-area": dependencies["@radix-ui/react-scroll-area"],
        "@radix-ui/react-slot": dependencies["@radix-ui/react-slot"],
        "@radix-ui/react-tabs": dependencies["@radix-ui/react-tabs"],
        "@tanstack/react-query": dependencies["@tanstack/react-query"],
        "@tanstack/react-query-devtools": dependencies["@tanstack/react-query-devtools"],
        "tailwindcss": dependencies["tailwindcss"],
        "@tailwindcss/postcss": dependencies["@tailwindcss/postcss"],
        "typescript": dev_dependencies["typescript"],
        "vitest": dev_dependencies["vitest"],
        "@vitejs/plugin-react": dev_dependencies["@vitejs/plugin-react"],
        "@testing-library/jest-dom": dev_dependencies["@testing-library/jest-dom"],
        "@testing-library/react": dev_dependencies["@testing-library/react"],
        "@testing-library/user-event": dev_dependencies["@testing-library/user-event"],
        "@types/d3": dev_dependencies["@types/d3"],
        "@types/node": dev_dependencies["@types/node"],
        "@types/react": dev_dependencies["@types/react"],
        "@types/react-dom": dev_dependencies["@types/react-dom"],
        "class-variance-authority": dependencies["class-variance-authority"],
        "clsx": dependencies["clsx"],
        "d3": dependencies["d3"],
        "jsdom": dev_dependencies["jsdom"],
        "katex": dependencies["katex"],
        "lucide-react": dependencies["lucide-react"],
        "postcss": dependencies["postcss"],
        "react-markdown": dependencies["react-markdown"],
        "recharts": dependencies["recharts"],
        "rehype-katex": dependencies["rehype-katex"],
        "remark-gfm": dependencies["remark-gfm"],
        "remark-math": dependencies["remark-math"],
        "tailwind-merge": dependencies["tailwind-merge"],
    }

    mismatches = {
        name: {"manifest": _selected_frontend_version(spec), "audit": audit_versions[name]}
        for name, spec in checks.items()
        if _selected_frontend_version(spec) != audit_versions[name]
    }

    assert mismatches == {}
