from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import httpx
import pytest

from backend.config.settings import AppSettings
from backend.infrastructure.ingestion.mineru_api import (
    MinerUApiError,
    convert_pdfs_with_mineru,
    load_mineru_manifest,
)


def _zip_bytes(files: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def _settings(tmp_path: Path, **overrides: object) -> AppSettings:
    values = {
        "project_root": tmp_path,
        "mineru_enabled": True,
        "mineru_api_token": "test-token",
        "mineru_api_base_url": "https://mineru.test",
        "mineru_output_dir": tmp_path / "processed" / "mineru",
        "mineru_batch_size": 2,
        "mineru_poll_interval_seconds": 1,
        "mineru_timeout_seconds": 5,
        "mineru_concurrency": 1,
    }
    values.update(overrides)
    return AppSettings(_env_file=None, **values)


def test_convert_pdfs_batches_uploads_downloads_and_extracts_full_md(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    pdf_a = source_dir / "a.pdf"
    pdf_b = source_dir / "b.pdf"
    pdf_c = source_dir / "c.pdf"
    pdf_a.write_bytes(b"pdf-a")
    pdf_b.write_bytes(b"pdf-b")
    pdf_c.write_bytes(b"pdf-c")

    uploaded: list[bytes] = []
    requested_batches: list[list[str]] = []
    batch_result_ids: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/api/v4/file-urls/batch":
            body = json.loads(request.content.decode("utf-8"))
            names = [item["name"] for item in body["files"]]
            requested_batches.append(names)
            assert body["model_version"] == "vlm"
            assert "Authorization" in request.headers
            file_urls = [f"https://upload.test/{name}" for name in names]
            batch_id = f"batch-{len(requested_batches)}"
            batch_result_ids[batch_id] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(
                200,
                json={"code": 0, "data": {"batch_id": batch_id, "file_urls": file_urls}},
            )
        if request.method == "PUT" and request.url.host == "upload.test":
            uploaded.append(request.content)
            return httpx.Response(200, text="ok")
        if request.method == "GET" and request.url.path.startswith("/api/v4/extract-results/batch/"):
            batch_id = request.url.path.rsplit("/", 1)[-1]
            results = [
                {"data_id": data_id, "state": "done", "full_zip_url": f"https://download.test/{data_id}.zip"}
                for data_id in batch_result_ids[batch_id]
            ]
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": results}})
        if request.method == "GET" and request.url.host == "download.test":
            stem = request.url.path.removesuffix(".zip").lstrip("/")
            return httpx.Response(200, content=_zip_bytes({"full.md": f"# {stem}\n"}))
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    converted = convert_pdfs_with_mineru(_settings(tmp_path), source_dir=source_dir)

    assert len(converted) == 3
    assert [path.name for path in converted] == ["full.md", "full.md", "full.md"]
    assert all(path.exists() for path in converted)
    assert requested_batches == [["a.pdf", "b.pdf"], ["c.pdf"]]
    assert sorted(uploaded) == [b"pdf-a", b"pdf-b", b"pdf-c"]

    manifest_text = (tmp_path / "processed" / "mineru" / "manifest.json").read_text(encoding="utf-8")
    assert "test-token" not in manifest_text
    assert "upload.test" not in manifest_text
    assert "download.test" not in manifest_text


def test_convert_pdfs_uses_manifest_cache_without_http(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    pdf = source_dir / "cached.pdf"
    pdf.write_bytes(b"same")

    settings = _settings(tmp_path)
    first_output = settings.resolve_mineru_output_dir() / "cached-existing" / "full.md"
    first_output.parent.mkdir(parents=True)
    first_output.write_text("# cached\n", encoding="utf-8")

    from backend.infrastructure.ingestion import mineru_api

    pdf_hash = mineru_api.sha256_file(pdf)
    mineru_api.save_mineru_manifest(
        {
            "version": 1,
            "files": {
                str(pdf.resolve()): {
                    "sha256": pdf_hash,
                    "status": "done",
                    "data_id": "cached",
                    "batch_id": "batch-old",
                    "output_md": str(first_output),
                    "updated_at": "2026-04-27T00:00:00+08:00",
                    "error": "",
                }
            },
        },
        settings.resolve_mineru_output_dir() / "manifest.json",
    )

    def fail_client(**_: object) -> httpx.Client:
        raise AssertionError("HTTP client should not be constructed for cached PDF")

    monkeypatch.setattr("backend.infrastructure.ingestion.mineru_api.httpx.Client", fail_client)

    converted = convert_pdfs_with_mineru(settings, source_dir=source_dir)

    assert converted == [first_output]


def test_convert_pdfs_records_failed_items_and_continues_in_non_strict_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    (source_dir / "a-ok.pdf").write_bytes(b"ok")
    (source_dir / "z-bad.pdf").write_bytes(b"bad")

    result_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            result_ids[:] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "batch_id": "batch-1",
                        "file_urls": ["https://upload.test/ok", "https://upload.test/bad"],
                    },
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.host == "mineru.test":
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "extract_result": [
                            {"data_id": result_ids[0], "state": "done", "full_zip_url": "https://download.test/ok.zip"},
                            {"data_id": result_ids[1], "state": "failed", "err_msg": "parse failed"},
                        ]
                    },
                },
            )
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(200, content=_zip_bytes({"full.md": "# ok\n"}))
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    converted = convert_pdfs_with_mineru(_settings(tmp_path, mineru_strict=False), source_dir=source_dir)

    assert len(converted) == 1
    manifest = load_mineru_manifest(tmp_path / "processed" / "mineru" / "manifest.json")
    statuses = {Path(key).name: value["status"] for key, value in manifest["files"].items()}
    assert statuses == {"a-ok.pdf": "done", "z-bad.pdf": "failed"}


def test_convert_pdfs_raises_on_failed_items_in_strict_mode(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    (source_dir / "bad.pdf").write_bytes(b"bad")

    result_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            result_ids[:] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(200, json={"code": 0, "data": {"batch_id": "batch-1", "file_urls": ["https://upload.test/bad"]}})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET":
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": [{"data_id": result_ids[0], "state": "failed", "err_msg": "parse failed"}]}})
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    with pytest.raises(MinerUApiError, match="bad.pdf"):
        convert_pdfs_with_mineru(_settings(tmp_path, mineru_strict=True), source_dir=source_dir)


def test_zip_extraction_rejects_path_traversal(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.mineru_api import safe_extract_zip

    zip_path = tmp_path / "evil.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("../evil.md", "bad")

    with pytest.raises(MinerUApiError, match="Unsafe zip member"):
        safe_extract_zip(zip_path, tmp_path / "out")


def test_download_failure_manifest_error_does_not_include_presigned_url(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    (source_dir / "secret.pdf").write_bytes(b"pdf")
    secret_url = "https://download.test/secret.zip?X-Amz-Signature=very-secret"

    result_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            result_ids[:] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(200, json={"code": 0, "data": {"batch_id": "batch-1", "file_urls": ["https://upload.test/secret"]}})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.host == "mineru.test":
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": [{"data_id": result_ids[0], "state": "done", "full_zip_url": secret_url}]}})
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(403, request=request)
        return httpx.Response(404, request=request)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    converted = convert_pdfs_with_mineru(_settings(tmp_path, mineru_strict=False), source_dir=source_dir)

    assert converted == []
    manifest_text = (tmp_path / "processed" / "mineru" / "manifest.json").read_text(encoding="utf-8")
    assert "X-Amz-Signature" not in manifest_text
    assert "download.test" not in manifest_text
    assert "HTTPStatusError" in manifest_text
    assert "status=403" in manifest_text


def test_download_and_extract_falls_back_to_curl_on_httpx_connect_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from subprocess import CompletedProcess

    from backend.infrastructure.ingestion.mineru_api import MinerUApiClient, MinerUResultItem

    class FailingStreamClient:
        def stream(self, *_args: object, **_kwargs: object) -> object:
            raise httpx.ConnectError("TLS EOF")

    item = MinerUResultItem(
        data_id="doc",
        state="done",
        full_zip_url="https://download.test/doc.zip?X-Amz-Signature=secret",
    )
    curl_commands: list[list[str]] = []

    def fake_run(command: list[str], **_kwargs: object) -> CompletedProcess[str]:
        curl_commands.append(command)
        zip_path = Path(command[command.index("-o") + 1])
        zip_path.write_bytes(_zip_bytes({"full.md": "# ok\n"}))
        return CompletedProcess(command, 0)

    monkeypatch.setattr("backend.infrastructure.ingestion.mineru_api.subprocess.run", fake_run)

    full_md = MinerUApiClient(_settings(tmp_path)).download_and_extract(
        FailingStreamClient(),  # type: ignore[arg-type]
        item,
        tmp_path / "out",
    )

    assert full_md.read_text(encoding="utf-8") == "# ok\n"
    assert curl_commands
    assert curl_commands[0][0] == "curl"


def test_zip_extraction_rejects_too_many_members(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.mineru_api import safe_extract_zip

    zip_path = tmp_path / "many.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for index in range(3):
            archive.writestr(f"file-{index}.md", "x")

    with pytest.raises(MinerUApiError, match="too many files"):
        safe_extract_zip(zip_path, tmp_path / "out", max_members=2)


def test_zip_extraction_rejects_total_uncompressed_size_limit(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.mineru_api import safe_extract_zip

    zip_path = tmp_path / "large.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        archive.writestr("full.md", "1234567890")

    with pytest.raises(MinerUApiError, match="too large"):
        safe_extract_zip(zip_path, tmp_path / "out", max_total_uncompressed_bytes=5)


def test_poll_batch_waits_until_all_expected_data_ids_are_returned(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from backend.infrastructure.ingestion.mineru_api import MinerUApiClient

    client_api = MinerUApiClient(_settings(tmp_path))
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            results = [{"data_id": "a", "state": "done", "full_zip_url": "https://download/a.zip"}]
        else:
            results = [
                {"data_id": "a", "state": "done", "full_zip_url": "https://download/a.zip"},
                {"data_id": "b", "state": "done", "full_zip_url": "https://download/b.zip"},
            ]
        return httpx.Response(200, json={"code": 0, "data": {"extract_result": results}})

    monkeypatch.setattr("backend.infrastructure.ingestion.mineru_api.time.sleep", lambda seconds: None)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = client_api.poll_batch(client, "batch-1", expected_data_ids={"a", "b"})

    assert calls == 2
    assert {item.data_id for item in items} == {"a", "b"}


def test_poll_batch_treats_waiting_file_as_pending_state(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from backend.infrastructure.ingestion.mineru_api import MinerUApiClient

    client_api = MinerUApiClient(_settings(tmp_path))
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        state = "waiting-file" if calls == 1 else "done"
        return httpx.Response(
            200,
            json={
                "code": 0,
                "data": {
                    "extract_result": [
                        {
                            "data_id": "a",
                            "state": state,
                            "full_zip_url": "https://download/a.zip" if state == "done" else "",
                        }
                    ]
                },
            },
        )

    monkeypatch.setattr("backend.infrastructure.ingestion.mineru_api.time.sleep", lambda seconds: None)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        items = client_api.poll_batch(client, "batch-1", expected_data_ids={"a"})

    assert calls == 2
    assert len(items) == 1
    assert items[0].state == "done"


def test_upload_pdf_streams_file_without_reading_all_bytes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.mineru_api import MinerUApiClient

    pdf = tmp_path / "large.pdf"
    pdf.write_bytes(b"stream-me")

    def fail_read_bytes(self: Path) -> bytes:
        raise AssertionError("upload_pdf should not call Path.read_bytes()")

    uploaded: list[bytes] = []

    def handler(request: httpx.Request) -> httpx.Response:
        uploaded.append(request.content)
        return httpx.Response(200)

    monkeypatch.setattr(Path, "read_bytes", fail_read_bytes)
    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        MinerUApiClient(_settings(tmp_path)).upload_pdf(client, "https://upload.test/large", pdf)

    assert uploaded == [b"stream-me"]


def test_strict_download_failure_error_does_not_include_presigned_url(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    (source_dir / "secret.pdf").write_bytes(b"pdf")
    secret_url = "https://download.test/secret.zip?X-Amz-Signature=very-secret"
    result_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            result_ids[:] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(200, json={"code": 0, "data": {"batch_id": "batch-1", "file_urls": ["https://upload.test/secret"]}})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.host == "mineru.test":
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": [{"data_id": result_ids[0], "state": "done", "full_zip_url": secret_url}]}})
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(403, request=request)
        return httpx.Response(404, request=request)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    with pytest.raises(MinerUApiError) as exc_info:
        convert_pdfs_with_mineru(_settings(tmp_path, mineru_strict=True), source_dir=source_dir)

    message = str(exc_info.value)
    assert "X-Amz-Signature" not in message
    assert "download.test" not in message
    assert "HTTPStatusError status=403" in message


def test_download_zip_rejects_response_larger_than_configured_limit(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    (source_dir / "large.pdf").write_bytes(b"pdf")
    result_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            result_ids[:] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(200, json={"code": 0, "data": {"batch_id": "batch-1", "file_urls": ["https://upload.test/large"]}})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.host == "mineru.test":
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": [{"data_id": result_ids[0], "state": "done", "full_zip_url": "https://download.test/large.zip"}]}})
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(200, content=b"0123456789", request=request)
        return httpx.Response(404, request=request)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    converted = convert_pdfs_with_mineru(
        _settings(tmp_path, mineru_strict=False, mineru_max_zip_download_bytes=5),
        source_dir=source_dir,
    )

    assert converted == []
    manifest_text = (tmp_path / "processed" / "mineru" / "manifest.json").read_text(encoding="utf-8")
    assert "download exceeded 5 bytes" in manifest_text


def test_timed_out_batch_is_recorded_and_remaining_batches_still_run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A batch that never finishes must not abort the batches behind it (R1, 500-paper runs)."""
    from backend.infrastructure.ingestion.mineru_api import save_failed_batches  # noqa: F401

    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    for name in ("a.pdf", "b.pdf", "c.pdf", "d.pdf"):
        (source_dir / name).write_bytes(name.encode())

    batch_counter = {"n": 0}
    result_ids: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            batch_counter["n"] += 1
            batch_id = f"batch-{batch_counter['n']}"
            body = json.loads(request.content.decode("utf-8"))
            result_ids[batch_id] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "batch_id": batch_id,
                        "file_urls": [f"https://upload.test/{batch_id}/{i}" for i in range(len(body["files"]))],
                    },
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.path.startswith("/api/v4/extract-results/batch/"):
            batch_id = request.url.path.rsplit("/", 1)[-1]
            if batch_id == "batch-1":  # first batch stays pending forever -> polling timeout
                return httpx.Response(
                    200,
                    json={"code": 0, "data": {"extract_result": [
                        {"data_id": data_id, "state": "pending"} for data_id in result_ids[batch_id]
                    ]}},
                )
            return httpx.Response(
                200,
                json={"code": 0, "data": {"extract_result": [
                    {"data_id": data_id, "state": "done", "full_zip_url": f"https://download.test/{data_id}.zip"}
                    for data_id in result_ids[batch_id]
                ]}},
            )
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(200, content=_zip_bytes({"full.md": "# ok\n"}))
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    settings = _settings(tmp_path, mineru_strict=False, mineru_batch_size=2, mineru_timeout_seconds=1)
    converted = convert_pdfs_with_mineru(settings, source_dir=source_dir)

    assert len(converted) == 2  # the second batch still ran
    manifest = load_mineru_manifest(tmp_path / "processed" / "mineru" / "manifest.json")
    statuses = sorted(value["status"] for value in manifest["files"].values())
    assert statuses == ["done", "done", "failed", "failed"]

    failed = json.loads((tmp_path / "processed" / "mineru" / "failed_batches.json").read_text(encoding="utf-8"))
    assert [item["batch_id"] for item in failed] == ["batch-1"]
    assert len(failed[0]["data_ids"]) == 2


def test_save_failed_batches_appends_without_duplicating(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.mineru_api import save_failed_batches

    path = tmp_path / "failed_batches.json"
    save_failed_batches([{"batch_id": "b1", "data_ids": ["x"], "error": "timeout", "at": "t1"}], path)
    save_failed_batches(
        [{"batch_id": "b1", "data_ids": ["x"], "error": "timeout", "at": "t2"},
         {"batch_id": "b2", "data_ids": ["y"], "error": "timeout", "at": "t3"}],
        path,
    )

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [item["batch_id"] for item in saved] == ["b1", "b2"]


def test_batches_run_concurrently(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Batches must overlap: sequential submission was the wall-clock bottleneck in R1."""
    import threading

    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    for name in ("a.pdf", "b.pdf", "c.pdf", "d.pdf"):
        (source_dir / name).write_bytes(name.encode())

    rendezvous = threading.Barrier(2, timeout=10)
    batch_counter = {"n": 0}
    counter_lock = threading.Lock()
    result_ids: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            with counter_lock:
                batch_counter["n"] += 1
                batch_id = f"batch-{batch_counter['n']}"
            body = json.loads(request.content.decode("utf-8"))
            result_ids[batch_id] = [str(item["data_id"]) for item in body["files"]]
            # Only two batches can be in flight at the same time; if submission were
            # sequential this call would never be reached by a second thread.
            rendezvous.wait()
            return httpx.Response(
                200,
                json={
                    "code": 0,
                    "data": {
                        "batch_id": batch_id,
                        "file_urls": [f"https://upload.test/{batch_id}"],
                    },
                },
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.path.startswith("/api/v4/extract-results/batch/"):
            batch_id = request.url.path.rsplit("/", 1)[-1]
            return httpx.Response(
                200,
                json={"code": 0, "data": {"extract_result": [
                    {"data_id": data_id, "state": "done", "full_zip_url": f"https://download.test/{data_id}.zip"}
                    for data_id in result_ids[batch_id]
                ]}},
            )
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(200, content=_zip_bytes({"full.md": "# ok\n"}))
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    settings = _settings(tmp_path, mineru_batch_size=1, mineru_concurrency=2,
                         mineru_poll_interval_seconds=1, mineru_timeout_seconds=20)
    converted = convert_pdfs_with_mineru(settings, source_dir=source_dir)

    assert len(converted) == 4
    manifest = load_mineru_manifest(tmp_path / "processed" / "mineru" / "manifest.json")
    assert len(manifest["files"]) == 4
    assert all(value["status"] == "done" for value in manifest["files"].values())


def test_http_error_on_batch_creation_does_not_abort_the_run(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """A rate-limited / rejected batch must be recorded, not kill every batch behind it."""
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    for name in ("a.pdf", "b.pdf", "c.pdf"):
        (source_dir / name).write_bytes(name.encode())

    rejected = {"done": False}
    result_ids: dict[str, list[str]] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            if not rejected["done"]:
                rejected["done"] = True
                return httpx.Response(400, json={"code": -1, "msg": "rate limited"})
            body = json.loads(request.content.decode("utf-8"))
            batch_id = f"batch-{len(result_ids) + 1}"
            result_ids[batch_id] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(
                200,
                json={"code": 0, "data": {"batch_id": batch_id,
                                          "file_urls": [f"https://upload.test/{batch_id}"]}},
            )
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.path.startswith("/api/v4/extract-results/batch/"):
            batch_id = request.url.path.rsplit("/", 1)[-1]
            return httpx.Response(
                200,
                json={"code": 0, "data": {"extract_result": [
                    {"data_id": data_id, "state": "done",
                     "full_zip_url": f"https://download.test/{data_id}.zip"}
                    for data_id in result_ids[batch_id]
                ]}},
            )
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(200, content=_zip_bytes({"full.md": "# ok\n"}))
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    settings = _settings(tmp_path, mineru_batch_size=1, mineru_concurrency=1,
                         mineru_poll_interval_seconds=1, mineru_timeout_seconds=20)
    converted = convert_pdfs_with_mineru(settings, source_dir=source_dir)

    assert len(converted) == 2  # the two batches after the rejected one still ran
    manifest = load_mineru_manifest(tmp_path / "processed" / "mineru" / "manifest.json")
    statuses = sorted(value["status"] for value in manifest["files"].values())
    assert statuses == ["done", "done", "failed"]
    failed = json.loads((tmp_path / "processed" / "mineru" / "failed_batches.json").read_text(encoding="utf-8"))
    assert len(failed) == 1


def test_extraction_prunes_zip_and_returned_origin_pdf(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The archive and MinerU's echo of the source PDF must not accumulate on disk."""
    source_dir = tmp_path / "raw"
    source_dir.mkdir()
    (source_dir / "a.pdf").write_bytes(b"pdf-a")

    result_ids: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            body = json.loads(request.content.decode("utf-8"))
            result_ids[:] = [str(item["data_id"]) for item in body["files"]]
            return httpx.Response(200, json={"code": 0, "data": {
                "batch_id": "batch-1", "file_urls": ["https://upload.test/a"]}})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.method == "GET" and request.url.path.startswith("/api/v4/extract-results/batch/"):
            return httpx.Response(200, json={"code": 0, "data": {"extract_result": [
                {"data_id": result_ids[0], "state": "done", "full_zip_url": "https://download.test/a.zip"}]}})
        if request.method == "GET" and request.url.host == "download.test":
            return httpx.Response(200, content=_zip_bytes({
                "full.md": "# ok\n",
                "abc_origin.pdf": "echoed-pdf",
                "abc_content_list.json": "[]",
            }))
        return httpx.Response(404)

    original_client = httpx.Client
    monkeypatch.setattr(
        "backend.infrastructure.ingestion.mineru_api.httpx.Client",
        lambda **kwargs: original_client(transport=httpx.MockTransport(handler), **kwargs),
    )

    converted = convert_pdfs_with_mineru(_settings(tmp_path), source_dir=source_dir)

    assert len(converted) == 1
    out_dir = converted[0].parent
    assert (out_dir / "full.md").exists()
    assert not list(out_dir.glob("*.zip"))
    assert not list(out_dir.glob("*_origin.pdf"))
