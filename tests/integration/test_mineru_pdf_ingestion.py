from __future__ import annotations

from pathlib import Path

from backend.config.settings import AppSettings
from scripts import build_index


def test_collect_index_source_paths_skips_mineru_when_disabled(monkeypatch, tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    md = raw_dir / "paper.md"
    pdf = raw_dir / "paper.pdf"
    md.write_text("# Paper\n", encoding="utf-8")
    pdf.write_bytes(b"pdf")

    called = False

    def fake_convert(*args: object, **kwargs: object) -> list[Path]:
        nonlocal called
        called = True
        return []

    monkeypatch.setattr(build_index, "convert_pdfs_with_mineru", fake_convert)
    settings = AppSettings(_env_file=None, project_root=tmp_path, mineru_enabled=False)

    paths = build_index.collect_index_source_paths(
        settings,
        source_dir=raw_dir,
        skip_mineru=False,
        force_mineru=False,
        strict_mineru=False,
    )

    assert paths == [md]
    assert called is False


def test_collect_index_source_paths_adds_converted_markdown_when_enabled(monkeypatch, tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    converted_dir = tmp_path / "processed" / "mineru" / "paper"
    raw_dir.mkdir(parents=True)
    converted_dir.mkdir(parents=True)
    md = raw_dir / "paper.md"
    converted = converted_dir / "full.md"
    md.write_text("# Existing\n", encoding="utf-8")
    converted.write_text("# Converted\n", encoding="utf-8")

    calls: dict[str, object] = {}

    def fake_convert(settings: AppSettings, *, source_dir: Path, force: bool, strict: bool) -> list[Path]:
        calls["source_dir"] = source_dir
        calls["force"] = force
        calls["strict"] = strict
        return [converted]

    monkeypatch.setattr(build_index, "convert_pdfs_with_mineru", fake_convert)
    settings = AppSettings(_env_file=None, project_root=tmp_path, mineru_enabled=True)

    paths = build_index.collect_index_source_paths(
        settings,
        source_dir=raw_dir,
        skip_mineru=False,
        force_mineru=True,
        strict_mineru=True,
    )

    assert paths == [md, converted]
    assert calls == {"source_dir": raw_dir, "force": True, "strict": True}


def test_collect_index_source_paths_honors_skip_mineru(monkeypatch, tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    raw_dir.mkdir()
    md = raw_dir / "paper.md"
    md.write_text("# Paper\n", encoding="utf-8")

    def fail_convert(*args: object, **kwargs: object) -> list[Path]:
        raise AssertionError("MinerU converter must not run with --skip-mineru")

    monkeypatch.setattr(build_index, "convert_pdfs_with_mineru", fail_convert)
    settings = AppSettings(_env_file=None, project_root=tmp_path, mineru_enabled=True)

    paths = build_index.collect_index_source_paths(
        settings,
        source_dir=raw_dir,
        skip_mineru=True,
        force_mineru=False,
        strict_mineru=False,
    )

    assert paths == [md]


def test_build_index_script_keeps_mineru_optional_by_config() -> None:
    source = Path("scripts/build_index.py").read_text(encoding="utf-8")

    assert "settings.mineru_enabled" in source
    assert "not skip_mineru" in source
    assert "convert_pdfs_with_mineru" in source
    assert "source_paths=all_paths" in source


def test_build_index_script_cleans_stale_chunk_ids_before_no_change_return() -> None:
    source = Path("scripts/build_index.py").read_text(encoding="utf-8")

    stale_pos = source.index("if not changed_files and stale_chunk_ids:")
    no_change_pos = source.index("if not changed_files:")
    assert stale_pos < no_change_pos
    assert "delete_document_ids(stale_chunk_ids, runtime)" in source


def test_build_index_script_defers_changed_chunk_cleanup_until_after_parse() -> None:
    source = Path("scripts/build_index.py").read_text(encoding="utf-8")

    parse_pos = source.index("corpus_result = prepare_corpus_with_failures(")
    cleanup_pos = source.index("cleanup_paths = [")
    index_pos = source.index("index_documents(chunks, runtime)")
    assert parse_pos < cleanup_pos < index_pos
    assert "successful_changed_files" in source


def test_full_mode_registry_preserves_failed_current_sources_to_keep_old_chunks_trackable(tmp_path: Path) -> None:
    from backend.infrastructure.ingestion.indexing import SourceRegistryEntry
    from scripts.build_index import build_full_registry_preserving_failed_sources

    ok = tmp_path / "ok.md"
    failed = tmp_path / "failed.md"
    deleted = tmp_path / "deleted.md"
    ok.write_text("# OK\n\nNaFePO4", encoding="utf-8")
    failed.write_text("# Failed\n", encoding="utf-8")
    previous = {
        str(failed.resolve()): SourceRegistryEntry(file_hash="old-failed", chunk_ids=["failed-old"]),
        str(deleted.resolve()): SourceRegistryEntry(file_hash="old-deleted", chunk_ids=["deleted-old"]),
    }

    registry = build_full_registry_preserving_failed_sources(
        previous=previous,
        all_paths=[ok, failed],
        successful_paths=[ok],
        chunk_ids_by_source={str(ok.resolve()): ["ok-new"]},
    )

    assert str(ok.resolve()) in registry
    assert registry[str(ok.resolve())].chunk_ids == ["ok-new"]
    assert registry[str(failed.resolve())].chunk_ids == ["failed-old"]
    assert str(deleted.resolve()) not in registry
