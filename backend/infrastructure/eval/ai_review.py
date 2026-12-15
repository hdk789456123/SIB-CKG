"""Disclosed, source-bound AI review declarations for controlled QA experiments."""

from __future__ import annotations

import json
from pathlib import Path

from backend.infrastructure.ingestion.retrieval_corpus import file_sha

REQUIRED_CHECKS = (
    "source_support",
    "question_answer_alignment",
    "conditions_and_scope",
    "no_answer_leakage",
)


def check_ai_review(review: dict, benchmark: Path) -> dict:
    """Validate the declared review's provenance and coverage, not its semantic truth.

    AI review must remain distinguishable from a human signature. The benchmark and
    item audit are immutable run inputs; the central review register is an evolving
    locator, so its contents are not part of the experiment's frozen input binding.
    """
    if (
        review.get("review_method") != "ai_assisted"
        or review.get("human_review_completed") is not False
        or not isinstance(review.get("review_models"), list)
        or not review["review_models"]
        or any(not isinstance(x, str) or not x.strip() for x in review["review_models"])
    ):
        raise ValueError("AI review requires disclosed models and cannot claim human completion")
    register = review.get("review_register", {})
    register_path = Path(register.get("path", ""))
    entry = register.get("entry_id")
    if (
        not register_path.is_absolute()
        or not register_path.is_file()
        or not isinstance(entry, str)
        or not entry.strip()
        or entry not in register_path.read_text(encoding="utf-8")
    ):
        raise ValueError("AI review must be listed in the central review register")
    binding = review.get("audit", {})
    audit_path = Path(binding.get("path", ""))
    if (
        not audit_path.is_absolute()
        or not audit_path.is_file()
        or file_sha(audit_path) != binding.get("sha256")
    ):
        raise ValueError("AI review audit binding is missing or changed")
    audit = json.loads(audit_path.read_text())
    if (
        audit.get("schema") != "qa_benchmark_ai_assisted_audit_v1"
        or audit.get("review_method") != "ai_assisted"
        or audit.get("benchmark_sha256") != file_sha(benchmark)
        or not isinstance(audit.get("items"), list)
    ):
        raise ValueError("AI review audit does not match the benchmark")
    benchmark_rows = [json.loads(line) for line in benchmark.read_text().splitlines() if line.strip()]
    expected_ids = [row.get("id") for row in benchmark_rows]
    actual_ids = [row.get("id") for row in audit["items"] if isinstance(row, dict)]
    if (
        not expected_ids
        or any(not isinstance(x, str) or not x.strip() for x in expected_ids)
        or len(set(expected_ids)) != len(expected_ids)
        or len(actual_ids) != len(expected_ids)
        or len(set(actual_ids)) != len(actual_ids)
        or set(actual_ids) != set(expected_ids)
    ):
        raise ValueError("AI review must cover every benchmark item exactly once")
    files = {str(audit_path): binding["sha256"]}
    for item in audit["items"]:
        if (
            item.get("decision") != "approved"
            or not isinstance(item.get("rationale"), str)
            or not item["rationale"].strip()
            or not isinstance(item.get("checks"), dict)
            or any(item["checks"].get(check) is not True for check in REQUIRED_CHECKS)
            or not isinstance(item.get("sources"), list)
            or not item["sources"]
        ):
            raise ValueError("AI review contains unresolved items or incomplete review checks")
        for source in item["sources"]:
            if not isinstance(source, dict):
                raise ValueError("AI review source binding must be an object")
            path = Path(source.get("path", ""))
            if (
                not path.is_absolute()
                or not path.is_file()
                or not isinstance(source.get("locator"), str)
                or not source["locator"].strip()
                or source.get("sha256") != (files.get(str(path)) or file_sha(path))
            ):
                raise ValueError("AI review source binding is missing or changed")
            files[str(path)] = source["sha256"]
    return {
        "review_method": "ai_assisted",
        "human_review_declaration_supplied": False,
        "human_identity_independently_verified": False,
        "ai_review_declaration_supplied": True,
        "review_models": review["review_models"],
        "reviewed_items": len(actual_ids),
        "review_register": {"path": str(register_path), "entry_id": entry},
        "bound_review_files_sha256": files,
        "review_semantics_independently_certified": False,
    }
