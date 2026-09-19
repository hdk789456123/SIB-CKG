from __future__ import annotations

import argparse
import json
import re
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYPROJECT_PATH = PROJECT_ROOT / "pyproject.toml"
REQUIREMENTS_PATH = PROJECT_ROOT / "requirements.txt"
ENVIRONMENT_PATH = PROJECT_ROOT / "environment.yml"
SETTINGS_PATH = PROJECT_ROOT / "backend/config/settings.py"
FRONTEND_PACKAGE_PATH = PROJECT_ROOT / "frontend/package.json"


def _parse_requirement_lines(lines: list[str]) -> dict[str, str]:
    output: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        name = re.split(r"[<>=!~ ]", line, maxsplit=1)[0].strip().lower()
        output[name] = line
    return output


def _pyproject_dependencies() -> dict[str, str]:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    deps = data["project"]["dependencies"]
    return _parse_requirement_lines([str(item) for item in deps])


def _requirements_dependencies() -> dict[str, str]:
    return _parse_requirement_lines(REQUIREMENTS_PATH.read_text(encoding="utf-8").splitlines())


def _project_version() -> str:
    data = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    return str(data["project"]["version"])


def _settings_app_version() -> str:
    match = re.search(r'app_version:\s*str\s*=\s*"([^"]+)"', SETTINGS_PATH.read_text(encoding="utf-8"))
    if not match:
        raise RuntimeError("Could not read app_version from backend/config/settings.py")
    return match.group(1)


def _frontend_version() -> str:
    payload = json.loads(FRONTEND_PACKAGE_PATH.read_text(encoding="utf-8"))
    return str(payload["version"])


def _environment_has_editable_dev_install() -> bool:
    text = ENVIRONMENT_PATH.read_text(encoding="utf-8")
    return re.search(r'-e\s+["\']?\.\[dev\]["\']?', text) is not None


def check_alignment() -> list[str]:
    problems: list[str] = []

    pyproject_deps = _pyproject_dependencies()
    requirements_deps = _requirements_dependencies()
    if pyproject_deps != requirements_deps:
        missing_from_requirements = sorted(set(pyproject_deps) - set(requirements_deps))
        missing_from_pyproject = sorted(set(requirements_deps) - set(pyproject_deps))
        mismatched = sorted(
            name
            for name in set(pyproject_deps).intersection(requirements_deps)
            if pyproject_deps[name] != requirements_deps[name]
        )
        if missing_from_requirements:
            problems.append(f"requirements.txt missing: {', '.join(missing_from_requirements)}")
        if missing_from_pyproject:
            problems.append(f"pyproject.toml missing: {', '.join(missing_from_pyproject)}")
        if mismatched:
            problems.append("constraint mismatch: " + ", ".join(mismatched))

    project_version = _project_version()
    settings_version = _settings_app_version()
    frontend_version = _frontend_version()
    if settings_version != project_version:
        problems.append(
            f"backend/config/settings.py app_version={settings_version} != pyproject version={project_version}"
        )
    if frontend_version != project_version:
        problems.append(
            f"frontend/package.json version={frontend_version} != pyproject version={project_version}"
        )

    if not _environment_has_editable_dev_install():
        problems.append("environment.yml no longer installs the editable .[dev] package")

    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    problems = check_alignment()
    if problems:
        for problem in problems:
            print(problem)
        return 1 if args.check else 0

    print("alignment-ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
