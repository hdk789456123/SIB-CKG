from __future__ import annotations

import hashlib
import json
import re
import subprocess
import time
import zipfile
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from backend.config.settings import AppSettings

DEFAULT_MAX_ZIP_MEMBERS = 20_000
DEFAULT_MAX_ZIP_MEMBER_BYTES = 500 * 1024 * 1024
DEFAULT_MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024
DEFAULT_MAX_ZIP_DOWNLOAD_BYTES = 2 * 1024 * 1024 * 1024


class MinerUApiError(RuntimeError):
    """Raised when MinerU API conversion cannot complete."""


_RETRY_STATUS = frozenset({429, 500, 502, 503, 504})


def _request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    attempts: int = 4,
    base_delay: float = 30.0,
    max_delay: float = 120.0,
    sleep_fn: Callable[[float], None] = time.sleep,
    **kwargs: Any,
) -> httpx.Response:
    """Retry transient MinerU failures (429 / 5xx / network) with exponential backoff.

    The MinerU batch endpoint rate-limits a 60-file request and the polling endpoint can
    hit a transient DNS failure; both used to abort a whole run. Non-retryable statuses are
    returned to the caller, which still calls ``raise_for_status``.
    """
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            response = client.request(method, url, **kwargs)
        except httpx.TransportError as exc:
            last_error = exc
            if attempt < attempts - 1:
                sleep_fn(min(base_delay * (2**attempt), max_delay))
            continue
        if response.status_code not in _RETRY_STATUS:
            return response
        last_error = httpx.HTTPStatusError(
            f"retryable status {response.status_code}",
            request=response.request,
            response=response,
        )
        if attempt < attempts - 1:
            retry_after = response.headers.get("Retry-After", "").strip()
            delay = float(retry_after) if retry_after.isdigit() else min(base_delay * (2**attempt), max_delay)
            sleep_fn(delay)
    assert last_error is not None
    raise last_error


@dataclass(frozen=True, slots=True)
class PendingPdf:
    path: Path
    sha256: str
    data_id: str
    output_dir: Path


@dataclass(frozen=True, slots=True)
class MinerUResultItem:
    data_id: str
    state: str
    full_zip_url: str
    error: str = ""


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(chunk_size), b""):
            digest.update(block)
    return digest.hexdigest()


def load_mineru_manifest(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"version": 1, "files": {}}
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError):
        return {"version": 1, "files": {}}
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        return {"version": 1, "files": {}}
    data.setdefault("version", 1)
    return data


def save_mineru_manifest(manifest: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")


def _safe_stem(path: Path) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", path.stem).strip(".-_")
    return stem or "document"


def _now_iso() -> str:
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


def _discover_pdfs(source_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in source_dir.rglob("*")
        if path.is_file() and path.suffix.lower() == ".pdf"
    )


def _batch(items: list[PendingPdf], batch_size: int) -> Iterable[list[PendingPdf]]:
    for start in range(0, len(items), batch_size):
        yield items[start : start + batch_size]


def _make_pending_pdf(pdf_path: Path, output_root: Path) -> PendingPdf:
    file_hash = sha256_file(pdf_path)
    safe_name = _safe_stem(pdf_path)
    data_id = f"{safe_name}-{file_hash[:12]}"
    output_dir = output_root / data_id
    return PendingPdf(path=pdf_path, sha256=file_hash, data_id=data_id, output_dir=output_dir)


def _find_full_md(output_dir: Path) -> Path | None:
    direct = output_dir / "full.md"
    if direct.exists():
        return direct
    matches = sorted(output_dir.rglob("full.md"))
    return matches[0] if matches else None


def safe_extract_zip(
    zip_path: Path,
    output_dir: Path,
    *,
    max_members: int = DEFAULT_MAX_ZIP_MEMBERS,
    max_member_uncompressed_bytes: int = DEFAULT_MAX_ZIP_MEMBER_BYTES,
    max_total_uncompressed_bytes: int = DEFAULT_MAX_ZIP_TOTAL_UNCOMPRESSED_BYTES,
) -> None:
    root = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
        if len(members) > max_members:
            raise MinerUApiError(f"MinerU zip has too many files: {len(members)} > {max_members}")

        total_size = 0
        for member in members:
            total_size += member.file_size
            if member.file_size > max_member_uncompressed_bytes:
                raise MinerUApiError(
                    f"MinerU zip member is too large: {member.filename} "
                    f"({member.file_size} > {max_member_uncompressed_bytes})"
                )
            if total_size > max_total_uncompressed_bytes:
                raise MinerUApiError(
                    f"MinerU zip is too large after decompression: "
                    f"{total_size} > {max_total_uncompressed_bytes}"
                )
            target = (output_dir / member.filename).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise MinerUApiError(f"Unsafe zip member: {member.filename}") from exc
            archive.extract(member, output_dir)


class MinerUApiClient:
    def __init__(self, settings: AppSettings) -> None:
        if not settings.mineru_api_token.strip():
            raise MinerUApiError("MINERU_API_TOKEN is required when MINERU_ENABLED=true")
        self.base_url = settings.mineru_api_base_url.rstrip("/")
        self.token = settings.mineru_api_token.strip()
        self.model_version = settings.mineru_model_version
        self.enable_formula = settings.mineru_enable_formula
        self.enable_table = settings.mineru_enable_table
        self.language = settings.mineru_language
        self.is_ocr = settings.mineru_is_ocr
        self.poll_interval = settings.mineru_poll_interval_seconds
        self.timeout_seconds = settings.mineru_timeout_seconds
        self.max_zip_download_bytes = settings.mineru_max_zip_download_bytes

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}

    def request_upload_urls(
        self,
        client: httpx.Client,
        pdfs: list[PendingPdf],
    ) -> tuple[str, list[str]]:
        payload: dict[str, Any] = {
            "files": [{"name": pdf.path.name, "data_id": pdf.data_id} for pdf in pdfs],
            "model_version": self.model_version,
            "enable_formula": self.enable_formula,
            "enable_table": self.enable_table,
            "language": self.language,
            "is_ocr": self.is_ocr,
        }
        response = _request_with_retry(
            client,
            "POST",
            f"{self.base_url}/api/v4/file-urls/batch",
            headers=self._headers(),
            json=payload,
            # Batch creation is rate-limited; with several batches in flight the account
            # burns through the short backoff window quickly, so allow more attempts.
            attempts=6,
            max_delay=300.0,
        )
        response.raise_for_status()
        body = response.json()
        if body.get("code") != 0:
            raise MinerUApiError(f"MinerU upload-url request failed: code={body.get('code')}")
        data = body.get("data") or {}
        batch_id = str(data.get("batch_id") or "")
        file_urls = data.get("file_urls") or []
        if not batch_id or len(file_urls) != len(pdfs):
            raise MinerUApiError("MinerU upload-url response is missing batch_id or file_urls")
        return batch_id, [str(url) for url in file_urls]

    def upload_pdf(self, client: httpx.Client, upload_url: str, pdf_path: Path) -> None:
        with pdf_path.open("rb") as handle:
            response = client.put(upload_url, content=handle)
        response.raise_for_status()

    def poll_batch(
        self,
        client: httpx.Client,
        batch_id: str,
        *,
        expected_data_ids: set[str] | None = None,
    ) -> list[MinerUResultItem]:
        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            response = _request_with_retry(
                client,
                "GET",
                f"{self.base_url}/api/v4/extract-results/batch/{batch_id}",
                headers=self._headers(),
            )
            response.raise_for_status()
            body = response.json()
            if body.get("code") != 0:
                raise MinerUApiError(f"MinerU extract-results request failed: code={body.get('code')}")
            items = self._parse_result_items(body.get("data") or {})
            returned_ids = {item.data_id for item in items}
            if expected_data_ids is not None and not expected_data_ids.issubset(returned_ids):
                time.sleep(self.poll_interval)
                continue
            if items and all(
                item.state.lower() not in {"running", "pending", "processing", "waiting-file"} for item in items
            ):
                return items
            time.sleep(self.poll_interval)
        raise MinerUApiError(f"MinerU batch {batch_id} timed out after {self.timeout_seconds}s")

    def _parse_result_items(self, data: dict[str, Any]) -> list[MinerUResultItem]:
        raw_items: Any = []
        for key in ("extract_result", "extract_results", "results", "files"):
            if isinstance(data.get(key), list):
                raw_items = data[key]
                break
        items: list[MinerUResultItem] = []
        for raw in raw_items:
            if not isinstance(raw, dict):
                continue
            data_id = str(raw.get("data_id") or raw.get("id") or raw.get("name") or "")
            state = str(raw.get("state") or raw.get("status") or "").lower()
            full_zip_url = str(raw.get("full_zip_url") or raw.get("zip_url") or "")
            error = str(raw.get("err_msg") or raw.get("error") or "")
            if data_id:
                items.append(
                    MinerUResultItem(
                        data_id=data_id,
                        state=state,
                        full_zip_url=full_zip_url,
                        error=error,
                    )
                )
        return items

    def download_and_extract(
        self,
        client: httpx.Client,
        item: MinerUResultItem,
        output_dir: Path,
    ) -> Path:
        if not item.full_zip_url:
            raise MinerUApiError(f"MinerU result {item.data_id} has no full_zip_url")
        output_dir.mkdir(parents=True, exist_ok=True)
        zip_path = output_dir / "full.zip"
        downloaded = 0
        try:
            with client.stream("GET", item.full_zip_url) as response:
                response.raise_for_status()
                with zip_path.open("wb") as handle:
                    for chunk in response.iter_bytes():
                        downloaded += len(chunk)
                        if downloaded > self.max_zip_download_bytes:
                            raise MinerUApiError(
                                f"MinerU zip download exceeded {self.max_zip_download_bytes} bytes "
                                f"for data_id={item.data_id}"
                            )
                        handle.write(chunk)
        except httpx.RequestError:
            if zip_path.exists():
                zip_path.unlink()
            _download_zip_with_curl(
                item.full_zip_url,
                zip_path,
                max_download_bytes=self.max_zip_download_bytes,
                timeout_seconds=self.timeout_seconds,
            )
        except Exception:
            if zip_path.exists():
                zip_path.unlink()
            raise
        safe_extract_zip(zip_path, output_dir)
        full_md = _find_full_md(output_dir)
        if full_md is None:
            raise MinerUApiError(f"MinerU result {item.data_id} did not contain full.md")
        _prune_archives(output_dir, zip_path)
        return full_md


def save_failed_batches(entries: list[dict[str, Any]], path: Path) -> None:
    """Append timed-out/failed batch ids so they can be recovered without re-uploading."""
    existing: list[dict[str, Any]] = []
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing = [item for item in loaded if isinstance(item, dict)]
        except (OSError, json.JSONDecodeError):
            existing = []
    seen = {str(item.get("batch_id")) for item in existing}
    merged = existing + [item for item in entries if str(item.get("batch_id")) not in seen]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _prune_archives(output_dir: Path, zip_path: Path) -> None:
    """Drop the download archive and MinerU's echo of the source PDF after extraction.

    Both are redundant once ``full.md`` and ``content_list`` exist, and together they cost
    about 13 MB per paper (19.9 GB across the 1.3 k papers parsed in R1).
    """
    for path in (zip_path, *output_dir.glob("*_origin.pdf")):
        try:
            path.unlink()
        except OSError:
            continue


def _record_failure(
    files_manifest: dict[str, Any],
    pdf: PendingPdf,
    batch_id: str,
    error: str,
) -> None:
    files_manifest[str(pdf.path.resolve())] = {
        "sha256": pdf.sha256,
        "status": "failed",
        "data_id": pdf.data_id,
        "batch_id": batch_id,
        "output_md": "",
        "updated_at": _now_iso(),
        "error": error[:500],
    }


def _safe_exception_message(exc: Exception) -> str:
    if isinstance(exc, httpx.HTTPStatusError):
        status_code = exc.response.status_code
        return f"HTTPStatusError status={status_code}"
    if isinstance(exc, httpx.RequestError):
        return exc.__class__.__name__
    message = str(exc)
    message = re.sub(r"https?://\\S+", "[redacted-url]", message)
    return f"{exc.__class__.__name__}: {message}"[:500]


def _download_zip_with_curl(
    url: str,
    zip_path: Path,
    *,
    max_download_bytes: int,
    timeout_seconds: int,
) -> None:
    command = [
        "curl",
        "-fL",
        "--silent",
        "--show-error",
        "--connect-timeout",
        "30",
        "--max-time",
        str(max(timeout_seconds, 1)),
        "--max-filesize",
        str(max_download_bytes),
        "-o",
        str(zip_path),
        url,
    ]
    try:
        subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            check=True,
        )
    except FileNotFoundError as exc:
        raise MinerUApiError("curl is not available for MinerU zip download fallback") from exc
    except subprocess.CalledProcessError as exc:
        stderr = re.sub(r"https?://\\S+", "[redacted-url]", (exc.stderr or "").strip())
        detail = stderr.splitlines()[-1][:160] if stderr else "no stderr"
        raise MinerUApiError(f"curl fallback download failed: exit={exc.returncode}; {detail}") from exc

    if zip_path.stat().st_size > max_download_bytes:
        zip_path.unlink(missing_ok=True)
        raise MinerUApiError(f"MinerU zip download exceeded {max_download_bytes} bytes")


def convert_pdfs_with_mineru(
    settings: AppSettings,
    *,
    source_dir: Path,
    force: bool | None = None,
    strict: bool | None = None,
) -> list[Path]:
    if not settings.mineru_enabled:
        return []

    output_root = settings.resolve_mineru_output_dir()
    output_root.mkdir(parents=True, exist_ok=True)
    manifest_path = output_root / "manifest.json"
    manifest = load_mineru_manifest(manifest_path)
    files_manifest = manifest.setdefault("files", {})
    force_reconvert = settings.mineru_force_reconvert if force is None else force
    strict_mode = settings.mineru_strict if strict is None else strict

    converted: list[Path] = []
    pending: list[PendingPdf] = []
    for pdf_path in _discover_pdfs(source_dir):
        item = _make_pending_pdf(pdf_path, output_root)
        key = str(pdf_path.resolve())
        cached = files_manifest.get(key)
        cached_md = Path(str(cached.get("output_md", ""))) if isinstance(cached, dict) else Path("")
        if (
            not force_reconvert
            and isinstance(cached, dict)
            and cached.get("sha256") == item.sha256
            and cached.get("status") == "done"
            and cached_md.exists()
        ):
            converted.append(cached_md)
            continue
        pending.append(item)

    if not pending:
        return sorted(converted)

    api_client = MinerUApiClient(settings)
    failed_batches: list[dict[str, Any]] = []
    manifest_lock = Lock()

    with httpx.Client(timeout=httpx.Timeout(settings.mineru_timeout_seconds)) as client:

        def run_batch(batch_items: list[PendingPdf]) -> None:
            batch_id = ""
            try:
                batch_id, upload_urls = api_client.request_upload_urls(client, batch_items)
                # Presigned uploads go straight to object storage, so uploading a batch in
                # parallel is safe and removes the per-file round trip from the critical path.
                with ThreadPoolExecutor(max_workers=min(8, len(batch_items))) as upload_pool:
                    for _ in upload_pool.map(
                        lambda pair: api_client.upload_pdf(client, pair[1], pair[0].path),
                        zip(batch_items, upload_urls, strict=True),
                    ):
                        pass
                expected_data_ids = {pdf.data_id for pdf in batch_items}
                results = {
                    item.data_id: item
                    for item in api_client.poll_batch(
                        client,
                        batch_id,
                        expected_data_ids=expected_data_ids,
                    )
                }
                for pdf in batch_items:
                    result = results.get(pdf.data_id)
                    if result is None:
                        _record_failure(files_manifest, pdf, batch_id, "missing result item")
                        if strict_mode:
                            raise MinerUApiError(f"MinerU missing result for {pdf.path.name}")
                        continue
                    if result.state.lower() not in {"done", "success", "completed"}:
                        _record_failure(files_manifest, pdf, batch_id, result.error or result.state)
                        if strict_mode:
                            raise MinerUApiError(
                                f"MinerU failed for {pdf.path.name}: {result.error or result.state}"
                            )
                        continue
                    try:
                        full_md = api_client.download_and_extract(client, result, pdf.output_dir)
                    except Exception as exc:
                        _record_failure(files_manifest, pdf, batch_id, _safe_exception_message(exc))
                        if strict_mode:
                            raise MinerUApiError(_safe_exception_message(exc)) from exc
                        continue
                    with manifest_lock:
                        files_manifest[str(pdf.path.resolve())] = {
                            "sha256": pdf.sha256,
                            "status": "done",
                            "data_id": pdf.data_id,
                            "batch_id": batch_id,
                            "output_md": str(full_md),
                            "updated_at": _now_iso(),
                            "error": "",
                        }
                        converted.append(full_md)
            except (MinerUApiError, httpx.HTTPError) as exc:
                # A slow or rate-limited batch must not abort the remaining batches: MinerU
                # keeps working on the server and finished items can be recovered with
                # ``scripts/recover_mineru_batch.py --batch-id <id>``.
                if strict_mode:
                    raise
                message = _safe_exception_message(exc)
                with manifest_lock:
                    failed_batches.append(
                        {
                            "batch_id": batch_id,
                            "data_ids": [pdf.data_id for pdf in batch_items],
                            "error": message,
                            "at": _now_iso(),
                        }
                    )
                    for pdf in batch_items:
                        _record_failure(files_manifest, pdf, batch_id, message)
            finally:
                with manifest_lock:
                    save_mineru_manifest(manifest, manifest_path)

        workers = max(1, min(settings.mineru_concurrency, len(pending)))
        with ThreadPoolExecutor(max_workers=workers) as batch_pool:
            futures = [batch_pool.submit(run_batch, items) for items in _batch(pending, settings.mineru_batch_size)]
            for future in futures:
                future.result()

    if failed_batches:
        save_failed_batches(failed_batches, output_root / "failed_batches.json")

    return sorted(converted)
