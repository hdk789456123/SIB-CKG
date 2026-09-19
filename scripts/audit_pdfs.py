from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.infrastructure.ingestion.pdf_audit import (  # noqa: E402
    audit_pdf_directory,
    load_pdf_audit_rules,
    summarize_records,
    write_csv_report,
    write_html_report,
    write_jsonl_report,
)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audit local PDF files before MinerU parsing.")
    parser.add_argument("--source-dir", default=str(PROJECT_ROOT / "data" / "raw"))
    parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "data" / "processed"))
    parser.add_argument("--rules", default=str(PROJECT_ROOT / "config" / "pdf_audit_rules.json"))
    parser.add_argument("--html", default=None)
    parser.add_argument("--csv", default=None)
    parser.add_argument("--jsonl", default=None)
    parser.add_argument("--max-files", type=int, default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    source_dir = Path(args.source_dir).resolve()
    output_dir = Path(args.output_dir).resolve()
    html_path = Path(args.html).resolve() if args.html else output_dir / "pdf_audit_report.html"
    csv_path = Path(args.csv).resolve() if args.csv else output_dir / "pdf_audit_report.csv"
    jsonl_path = Path(args.jsonl).resolve() if args.jsonl else output_dir / "pdf_audit_report.jsonl"
    rules = load_pdf_audit_rules(Path(args.rules).resolve())

    records = audit_pdf_directory(source_dir, rules, max_files=args.max_files)
    summary = summarize_records(records, mineru_batch_size=100)
    write_jsonl_report(records, jsonl_path)
    write_csv_report(records, csv_path)
    write_html_report(records, summary, html_path, source_dir=source_dir, rules=rules)

    print(f"PDF audit complete: {len(records)} files")
    print(f"HTML report: {html_path}")
    print(f"CSV report : {csv_path}")
    print(f"JSONL report: {jsonl_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
