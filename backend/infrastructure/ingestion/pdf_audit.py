from __future__ import annotations

import csv
import hashlib
import html
import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

MAX_SAMPLE_PAGES = 50

DEFAULT_BATTERY_KEYWORDS = [
    "sodium-ion",
    "na-ion",
    "sodium ion battery",
    "sodium-ion battery",
    "cathode",
    "anode",
    "electrolyte",
    "layered oxide",
    "polyanion",
    "prussian blue",
    "NaFePO4",
    "Na3V2(PO4)3",
]


@dataclass(frozen=True, slots=True)
class PdfAuditRules:
    max_size_mb: int = 200
    max_pages: int = 600
    low_text_chars_per_page: int = 100
    scanned_chars_per_page: int = 20
    min_total_text_chars: int = 100
    sample_first_pages: int = 3
    sample_last_pages: int = 2
    battery_keywords: list[str] = field(default_factory=lambda: list(DEFAULT_BATTERY_KEYWORDS))


@dataclass(frozen=True, slots=True)
class PdfAuditRecord:
    path: str
    file_name: str
    size_mb: float
    sha256: str
    page_count: int
    is_encrypted: bool
    is_corrupt: bool
    metadata_title: str
    text_chars_sampled: int
    text_chars_per_page: float
    table_count_sampled: int
    image_count_sampled: int
    has_doi: bool
    has_abstract: bool
    has_references: bool
    battery_keyword_hits: int
    status: str
    recommendation: str
    reasons: list[str]


@dataclass(frozen=True, slots=True)
class PdfExtractionResult:
    page_count: int
    is_encrypted: bool
    is_corrupt: bool
    metadata_title: str
    sampled_text: str
    table_count_sampled: int
    image_count_sampled: int
    error: str = ""


def _require_int_range(data: dict[str, Any], key: str, *, min_value: int, max_value: int) -> None:
    if key not in data:
        return
    value = data[key]
    if not isinstance(value, int) or isinstance(value, bool) or not min_value <= value <= max_value:
        raise ValueError(f"Invalid PDF audit rule {key}: expected integer {min_value}..{max_value}")


def _validate_pdf_audit_rules_data(data: dict[str, Any]) -> None:
    _require_int_range(data, "max_size_mb", min_value=0, max_value=100_000)
    _require_int_range(data, "max_pages", min_value=1, max_value=100_000)
    _require_int_range(data, "low_text_chars_per_page", min_value=0, max_value=1_000_000)
    _require_int_range(data, "scanned_chars_per_page", min_value=0, max_value=1_000_000)
    _require_int_range(data, "min_total_text_chars", min_value=0, max_value=100_000_000)
    _require_int_range(data, "sample_first_pages", min_value=0, max_value=MAX_SAMPLE_PAGES)
    _require_int_range(data, "sample_last_pages", min_value=0, max_value=MAX_SAMPLE_PAGES)
    if "battery_keywords" in data:
        keywords = data["battery_keywords"]
        if (
            not isinstance(keywords, list)
            or not keywords
            or not all(isinstance(item, str) and item.strip() for item in keywords)
        ):
            raise ValueError("Invalid PDF audit rule battery_keywords: expected non-empty list[str]")


def load_pdf_audit_rules(path: Path | None) -> PdfAuditRules:
    if path is None or not path.exists():
        return PdfAuditRules()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Invalid PDF audit rules: expected JSON object")
    _validate_pdf_audit_rules_data(data)
    defaults = asdict(PdfAuditRules())
    defaults.update({key: value for key, value in data.items() if key in defaults})
    return PdfAuditRules(**defaults)


def evaluate_record(record: PdfAuditRecord, rules: PdfAuditRules) -> PdfAuditRecord:
    reasons: list[str] = []
    status = "ok"
    recommendation = "parse"

    if record.is_corrupt:
        return replace(
            record,
            status="corrupt",
            recommendation="skip_error",
            reasons=["PDF cannot be opened or parsed"],
        )
    if record.is_encrypted:
        return replace(record, status="encrypted", recommendation="skip_error", reasons=["PDF is encrypted"])
    if record.page_count <= 0:
        return replace(
            record,
            status="empty",
            recommendation="skip_error",
            reasons=["PDF has no readable pages"],
        )
    if record.size_mb > rules.max_size_mb:
        return replace(
            record,
            status="too_large",
            recommendation="skip_too_large",
            reasons=[f"size exceeds {rules.max_size_mb} MB"],
        )
    if record.page_count > rules.max_pages:
        return replace(
            record,
            status="too_many_pages",
            recommendation="skip_too_many_pages",
            reasons=[f"pages exceed {rules.max_pages}"],
        )
    if (
        record.text_chars_sampled < rules.min_total_text_chars
        and record.text_chars_per_page < rules.scanned_chars_per_page
    ):
        return replace(
            record,
            status="likely_scanned",
            recommendation="ocr",
            reasons=["very low extractable text density"],
        )
    if record.text_chars_per_page < rules.low_text_chars_per_page:
        status = "low_text"
        recommendation = "review"
        reasons.append("low extractable text density")
    if not (record.has_doi or record.has_abstract or record.has_references):
        status = "maybe_not_paper" if status == "ok" else status
        recommendation = "review"
        reasons.append("DOI, Abstract and References were not detected")
    if record.battery_keyword_hits <= 0:
        status = "off_topic" if status == "ok" else status
        recommendation = "review"
        reasons.append("battery keywords were not detected")
    return replace(record, status=status, recommendation=recommendation, reasons=reasons)


def detect_duplicates(records: list[PdfAuditRecord]) -> list[PdfAuditRecord]:
    by_hash: dict[str, list[PdfAuditRecord]] = defaultdict(list)
    by_name: dict[str, list[PdfAuditRecord]] = defaultdict(list)
    for record in records:
        if record.sha256:
            by_hash[record.sha256].append(record)
        by_name[record.file_name.lower()].append(record)

    duplicate_hashes = {value for value, grouped in by_hash.items() if len(grouped) > 1}
    duplicate_names = {value for value, grouped in by_name.items() if len(grouped) > 1}

    updated: list[PdfAuditRecord] = []
    for record in records:
        if record.sha256 in duplicate_hashes:
            updated.append(
                replace(
                    record,
                    status="duplicate",
                    recommendation="skip_duplicate",
                    reasons=[*record.reasons, "same SHA256 as another PDF"],
                )
            )
        elif record.file_name.lower() in duplicate_names:
            updated.append(
                replace(
                    record,
                    status="same_name",
                    recommendation="review",
                    reasons=[*record.reasons, "same file name as another PDF"],
                )
            )
        else:
            updated.append(record)
    return updated


def summarize_records(records: list[PdfAuditRecord], *, mineru_batch_size: int = 100) -> dict[str, Any]:
    status_counts = Counter(record.status for record in records)
    recommendation_counts = Counter(record.recommendation for record in records)
    parse_count = recommendation_counts.get("parse", 0)
    return {
        "generated_at": datetime.now(UTC).astimezone().isoformat(timespec="seconds"),
        "total": len(records),
        "status_counts": dict(status_counts),
        "recommendation_counts": dict(recommendation_counts),
        "estimated_mineru_batches": math.ceil(parse_count / max(mineru_batch_size, 1)),
        "total_size_mb": round(sum(record.size_mb for record in records), 2),
        "total_pages": sum(record.page_count for record in records),
    }


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def discover_pdf_files(source_dir: Path, *, max_files: int | None = None) -> list[Path]:
    files = sorted(path for path in source_dir.rglob("*.pdf") if path.is_file())
    return files[:max_files] if max_files is not None else files


def _sample_page_indexes(page_count: int, rules: PdfAuditRules) -> list[int]:
    first = list(range(min(rules.sample_first_pages, page_count)))
    start_last = max(0, page_count - rules.sample_last_pages)
    last = list(range(start_last, page_count))
    return sorted(set(first + last))


def extract_pdf_features(path: Path, rules: PdfAuditRules) -> PdfExtractionResult:
    try:
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        is_encrypted = bool(reader.is_encrypted)
        if is_encrypted:
            return PdfExtractionResult(
                page_count=0,
                is_encrypted=True,
                is_corrupt=False,
                metadata_title="",
                sampled_text="",
                table_count_sampled=0,
                image_count_sampled=0,
                error="encrypted",
            )
        page_count = len(reader.pages)
        metadata_title = ""
        if reader.metadata and reader.metadata.title:
            metadata_title = str(reader.metadata.title)
    except Exception as exc:
        return PdfExtractionResult(
            page_count=0,
            is_encrypted=False,
            is_corrupt=True,
            metadata_title="",
            sampled_text="",
            table_count_sampled=0,
            image_count_sampled=0,
            error=f"{exc.__class__.__name__}: {str(exc)[:200]}",
        )

    sampled_text_parts: list[str] = []
    table_count = 0
    image_count = 0
    try:
        import pdfplumber

        with pdfplumber.open(str(path)) as pdf:
            for index in _sample_page_indexes(page_count, rules):
                page = pdf.pages[index]
                sampled_text_parts.append(page.extract_text() or "")
                try:
                    table_count += len(page.extract_tables() or [])
                except Exception:
                    table_count += 0
                image_count += len(page.images or [])
    except Exception as exc:
        sampled_text_parts.append("")
        error = f"pdfplumber {exc.__class__.__name__}: {str(exc)[:200]}"
    else:
        error = ""

    return PdfExtractionResult(
        page_count=page_count,
        is_encrypted=False,
        is_corrupt=False,
        metadata_title=metadata_title,
        sampled_text="\n".join(sampled_text_parts),
        table_count_sampled=table_count,
        image_count_sampled=image_count,
        error=error,
    )


_DOI_PATTERN = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)


def _contains_word(text: str, word: str) -> bool:
    return re.search(rf"\b{re.escape(word)}\b", text, re.IGNORECASE) is not None


def _battery_keyword_hits(text: str, rules: PdfAuditRules) -> int:
    lowered = text.lower()
    return sum(lowered.count(keyword.lower()) for keyword in rules.battery_keywords)


def audit_pdf_file(path: Path, *, source_dir: Path, rules: PdfAuditRules) -> PdfAuditRecord:
    size_bytes = path.stat().st_size
    size_mb = round(size_bytes / (1024 * 1024), 3)
    if size_bytes > rules.max_size_mb * 1024 * 1024:
        return PdfAuditRecord(
            path=str(path.relative_to(source_dir)),
            file_name=path.name,
            size_mb=size_mb,
            sha256="",
            page_count=0,
            is_encrypted=False,
            is_corrupt=False,
            metadata_title="",
            text_chars_sampled=0,
            text_chars_per_page=0.0,
            table_count_sampled=0,
            image_count_sampled=0,
            has_doi=False,
            has_abstract=False,
            has_references=False,
            battery_keyword_hits=0,
            status="too_large",
            recommendation="skip_too_large",
            reasons=[f"size exceeds {rules.max_size_mb} MB"],
        )

    file_hash = sha256_file(path)
    extracted = extract_pdf_features(path, rules)
    sampled_text = extracted.sampled_text or ""
    sampled_page_count = max(len(_sample_page_indexes(extracted.page_count, rules)), 1)
    base = PdfAuditRecord(
        path=str(path.relative_to(source_dir)),
        file_name=path.name,
        size_mb=size_mb,
        sha256=file_hash,
        page_count=extracted.page_count,
        is_encrypted=extracted.is_encrypted,
        is_corrupt=extracted.is_corrupt,
        metadata_title=extracted.metadata_title,
        text_chars_sampled=len(sampled_text),
        text_chars_per_page=round(len(sampled_text) / sampled_page_count, 2),
        table_count_sampled=extracted.table_count_sampled,
        image_count_sampled=extracted.image_count_sampled,
        has_doi=bool(_DOI_PATTERN.search(sampled_text)),
        has_abstract=_contains_word(sampled_text, "abstract"),
        has_references=_contains_word(sampled_text, "references"),
        battery_keyword_hits=_battery_keyword_hits(sampled_text, rules),
        status="ok",
        recommendation="parse",
        reasons=[] if not extracted.error else [extracted.error],
    )
    return evaluate_record(base, rules)


def audit_pdf_directory(
    source_dir: Path, rules: PdfAuditRules, *, max_files: int | None = None
) -> list[PdfAuditRecord]:
    records = [
        audit_pdf_file(path, source_dir=source_dir, rules=rules)
        for path in discover_pdf_files(source_dir, max_files=max_files)
    ]
    return detect_duplicates(records)


REPORT_FIELDS = [
    "path",
    "file_name",
    "size_mb",
    "sha256",
    "page_count",
    "is_encrypted",
    "is_corrupt",
    "metadata_title",
    "text_chars_sampled",
    "text_chars_per_page",
    "table_count_sampled",
    "image_count_sampled",
    "has_doi",
    "has_abstract",
    "has_references",
    "battery_keyword_hits",
    "status",
    "recommendation",
    "reasons",
]


def record_to_dict(record: PdfAuditRecord) -> dict[str, Any]:
    return asdict(record)


def _escape_csv_formula(value: object) -> object:
    if not isinstance(value, str):
        return value
    if value.startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def write_jsonl_report(records: list[PdfAuditRecord], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record_to_dict(record), ensure_ascii=False) + "\n")


def write_csv_report(records: list[PdfAuditRecord], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REPORT_FIELDS)
        writer.writeheader()
        for record in records:
            row = {key: _escape_csv_formula(value) for key, value in record_to_dict(record).items()}
            row["reasons"] = _escape_csv_formula("; ".join(record.reasons))
            writer.writerow(row)


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


def _badge_class(value: str) -> str:
    if value in {"parse", "ok"}:
        return "good"
    if value in {
        "review",
        "ocr",
        "low_text",
        "maybe_not_paper",
        "off_topic",
        "same_name",
        "likely_scanned",
    }:
        return "warn"
    return "bad"


def _count_items(counts: dict[str, int]) -> str:
    if not counts:
        return "<p class='muted'>No data</p>"
    max_count = max(counts.values()) or 1
    rows = []
    for name, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        width = round((count / max_count) * 100, 1)
        rows.append(
            "<div class='bar-row'>"
            f"<span>{_e(name)}</span><div class='bar'><i style='width:{width}%'></i></div>"
            f"<b>{count}</b></div>"
        )
    return "\n".join(rows)


def write_html_report(
    records: list[PdfAuditRecord],
    summary: dict[str, Any],
    output_path: Path,
    *,
    source_dir: Path,
    rules: PdfAuditRules,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    table_rows = []
    for record in records:
        table_rows.append(
            "<tr>"
            f"<td><span class='badge {_badge_class(record.status)}'>{_e(record.status)}</span></td>"
            f"<td><span class='badge {_badge_class(record.recommendation)}'>{_e(record.recommendation)}</span></td>"
            f"<td class='file'>{_e(record.path)}</td>"
            f"<td data-sort='{record.size_mb}'>{record.size_mb}</td>"
            f"<td data-sort='{record.page_count}'>{record.page_count}</td>"
            f"<td data-sort='{record.text_chars_sampled}'>{record.text_chars_sampled}</td>"
            f"<td data-sort='{record.text_chars_per_page}'>{record.text_chars_per_page}</td>"
            f"<td data-sort='{record.battery_keyword_hits}'>{record.battery_keyword_hits}</td>"
            f"<td>{_e(record.metadata_title)}</td>"
            f"<td>{_e('; '.join(record.reasons))}</td>"
            "</tr>"
        )

    css = """
    :root { color-scheme: light; --bg:#f5f7fb; --card:#ffffff; --text:#152033; --muted:#64748b; --line:#e2e8f0; --blue:#2563eb; --green:#16a34a; --yellow:#d97706; --red:#dc2626; }
    body { margin:0; font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif; background:linear-gradient(135deg,#eef2ff,#f8fafc); color:var(--text); }
    header { padding:32px 40px; background:linear-gradient(135deg,#172554,#1d4ed8); color:white; }
    header h1 { margin:0 0 8px; font-size:32px; }
    header p { margin:0; opacity:.88; }
    main { padding:28px 40px 48px; }
    .grid { display:grid; gap:16px; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); }
    .card { background:rgba(255,255,255,.92); border:1px solid var(--line); border-radius:18px; box-shadow:0 12px 30px rgba(15,23,42,.08); padding:18px; }
    .kpi b { display:block; font-size:30px; margin-top:8px; }
    .muted { color:var(--muted); }
    .charts { margin-top:18px; display:grid; gap:16px; grid-template-columns:repeat(auto-fit,minmax(320px,1fr)); }
    .bar-row { display:grid; grid-template-columns:120px 1fr 42px; gap:10px; align-items:center; margin:10px 0; }
    .bar { height:10px; background:#e2e8f0; border-radius:999px; overflow:hidden; }
    .bar i { display:block; height:100%; background:linear-gradient(90deg,#60a5fa,#2563eb); }
    .controls { margin:22px 0 12px; display:flex; gap:10px; flex-wrap:wrap; }
    input, select { border:1px solid var(--line); border-radius:12px; padding:10px 12px; background:white; }
    .table-wrap { max-height:650px; overflow:auto; border-radius:18px; border:1px solid var(--line); background:white; }
    table { width:100%; border-collapse:collapse; font-size:14px; }
    th, td { padding:10px 12px; border-bottom:1px solid var(--line); text-align:left; vertical-align:top; }
    th { position:sticky; top:0; background:#f8fafc; cursor:pointer; z-index:1; }
    .file { font-weight:600; min-width:240px; }
    .badge { display:inline-block; border-radius:999px; padding:4px 9px; font-weight:700; font-size:12px; }
    .badge.good { background:#dcfce7; color:#166534; }
    .badge.warn { background:#fef3c7; color:#92400e; }
    .badge.bad { background:#fee2e2; color:#991b1b; }
    """
    js = """
    function applyFilters(){
      const q=document.getElementById('searchBox').value.toLowerCase();
      const status=document.getElementById('filterStatus').value;
      const rec=document.getElementById('filterRecommendation').value;
      document.querySelectorAll('#pdfTable tbody tr').forEach(row=>{
        const cells=row.querySelectorAll('td');
        const okText=row.innerText.toLowerCase().includes(q);
        const okStatus=!status || cells[0].innerText.trim()===status;
        const okRec=!rec || cells[1].innerText.trim()===rec;
        row.style.display=(okText&&okStatus&&okRec)?'':'none';
      });
    }
    function sortTable(index){
      const tbody=document.querySelector('#pdfTable tbody');
      const rows=Array.from(tbody.querySelectorAll('tr'));
      const asc=tbody.getAttribute('data-sort')!==String(index);
      rows.sort((a,b)=>{
        const av=a.children[index].dataset.sort ?? a.children[index].innerText;
        const bv=b.children[index].dataset.sort ?? b.children[index].innerText;
        const an=Number(av), bn=Number(bv);
        const result=Number.isFinite(an)&&Number.isFinite(bn) ? an-bn : av.localeCompare(bv);
        return asc?result:-result;
      });
      tbody.setAttribute('data-sort', asc?String(index):'');
      rows.forEach(row=>tbody.appendChild(row));
    }
    """
    statuses = sorted({record.status for record in records})
    recommendations = sorted({record.recommendation for record in records})
    status_options = "".join(f"<option value='{_e(item)}'>{_e(item)}</option>" for item in statuses)
    rec_options = "".join(f"<option value='{_e(item)}'>{_e(item)}</option>" for item in recommendations)
    html_text = f"""<!doctype html>
<html lang='zh-CN'>
<head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>PDF Audit Report</title><style>{css}</style></head>
<body>
<header><h1>PDF Audit Report</h1><p>Source: {_e(source_dir)} · Generated: {_e(summary.get('generated_at',''))} · Rules: max {rules.max_size_mb} MB / {rules.max_pages} pages</p></header>
<main>
<section class='grid'>
  <div class='card kpi'><span class='muted'>PDF 总数</span><b>{summary.get('total',0)}</b></div>
  <div class='card kpi'><span class='muted'>推荐解析</span><b>{summary.get('recommendation_counts',{}).get('parse',0)}</b></div>
  <div class='card kpi'><span class='muted'>需要 OCR</span><b>{summary.get('recommendation_counts',{}).get('ocr',0)}</b></div>
  <div class='card kpi'><span class='muted'>预计 MinerU 批次</span><b>{summary.get('estimated_mineru_batches',0)}</b></div>
</section>
<section class='charts'>
  <div class='card'><h2>Status 分布</h2>{_count_items(summary.get('status_counts',{}))}</div>
  <div class='card'><h2>Recommendation 分布</h2>{_count_items(summary.get('recommendation_counts',{}))}</div>
</section>
<section class='card' style='margin-top:18px'>
  <h2>PDF 明细</h2>
  <div class='controls'>
    <input id='searchBox' oninput='applyFilters()' placeholder='搜索文件名 / 原因 / 标题'>
    <select id='filterStatus' onchange='applyFilters()'><option value=''>全部 status</option>{status_options}</select>
    <select id='filterRecommendation' onchange='applyFilters()'><option value=''>全部 recommendation</option>{rec_options}</select>
  </div>
  <div class='table-wrap'><table id='pdfTable'><thead><tr>
    <th onclick='sortTable(0)'>Status</th><th onclick='sortTable(1)'>Recommendation</th><th onclick='sortTable(2)'>File</th><th onclick='sortTable(3)'>Size MB</th><th onclick='sortTable(4)'>Pages</th><th onclick='sortTable(5)'>Text chars</th><th onclick='sortTable(6)'>Chars/page</th><th onclick='sortTable(7)'>Keyword hits</th><th onclick='sortTable(8)'>Title</th><th onclick='sortTable(9)'>Reasons</th>
  </tr></thead><tbody>{''.join(table_rows)}</tbody></table></div>
</section>
</main><script>{js}</script></body></html>"""
    output_path.write_text(html_text, encoding="utf-8")
