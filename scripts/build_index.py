from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.config.settings import AppSettings
from backend.infrastructure.ingestion.indexing import (
    SourceRegistryEntry,
    build_image_index,
    build_source_registry_for_paths,
    collect_chunk_ids_by_source,
    compute_source_changes,
    load_source_registry,
    merge_source_registry,
    prepare_corpus_with_failures,
    save_source_registry,
    stale_chunk_ids_for_paths,
    write_chunk_preview,
    write_jsonl,
)
from backend.infrastructure.ingestion.loaders import list_source_files
from backend.infrastructure.ingestion.mineru_api import convert_pdfs_with_mineru
from backend.infrastructure.retrieval.runtime import RetrievalRuntimeSettings
from backend.infrastructure.retrieval.vectorstores import (
    delete_document_ids,
    index_documents,
    reset_local_store,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build the sodium battery RAG index.")
    parser.add_argument("--source-dir", default=None, help="Optional override for the raw data directory.")
    parser.add_argument("--recreate", action="store_true", help="Recreate the local Chroma store.")
    parser.add_argument("--full", action="store_true", help="强制全量重建，忽略增量注册表。")
    parser.add_argument("--skip-mineru", action="store_true", help="跳过 MinerU PDF 云端解析预处理。")
    parser.add_argument("--force-mineru", action="store_true", help="忽略 MinerU manifest，强制重新解析 PDF。")
    parser.add_argument("--strict-mineru", action="store_true", help="任意 PDF 解析失败则中止索引构建。")
    return parser.parse_args()


def _progress(msg: str, current: int, total: int) -> None:
    bar_len = 30
    filled = int(bar_len * current / max(total, 1))
    bar = "█" * filled + "░" * (bar_len - filled)
    pct = 100 * current // max(total, 1)
    print(f"\r  [{bar}] {pct:3d}%  {msg:<50}", end="", flush=True)


def build_full_registry_preserving_failed_sources(
    *,
    previous: dict[str, SourceRegistryEntry],
    all_paths: list[Path],
    successful_paths: list[Path],
    chunk_ids_by_source: dict[str, list[str]],
) -> dict[str, SourceRegistryEntry]:
    registry = build_source_registry_for_paths(successful_paths, chunk_ids_by_source)
    for path in all_paths:
        key = str(path.resolve())
        if key not in registry and key in previous:
            registry[key] = previous[key]
    return registry


def collect_index_source_paths(
    settings: AppSettings,
    *,
    source_dir: Path,
    skip_mineru: bool,
    force_mineru: bool,
    strict_mineru: bool,
) -> list[Path]:
    markdown_paths = list_source_files(source_dir)
    converted_paths: list[Path] = []
    if settings.mineru_enabled and not skip_mineru:
        converted_paths = convert_pdfs_with_mineru(
            settings,
            source_dir=source_dir,
            force=force_mineru or settings.mineru_force_reconvert,
            strict=strict_mineru or settings.mineru_strict,
        )

    deduped: dict[Path, Path] = {}
    for path in [*markdown_paths, *converted_paths]:
        deduped.setdefault(path.resolve(), path)
    return list(deduped.values())


def main() -> None:
    args = parse_args()
    settings = AppSettings(_env_file=PROJECT_ROOT / ".env", project_root=PROJECT_ROOT)  # type: ignore[call-arg]
    runtime = RetrievalRuntimeSettings.from_app_settings(settings)
    source_dir = Path(args.source_dir).resolve() if args.source_dir else runtime.data_dir
    registry_path = runtime.processed_dir / 'file_registry.jsonl'

    print("=" * 60)
    print("  SIB RAG 索引构建")
    print(f"  Embedding: {runtime.embedding_model}")
    print(f"  Contextual Chunking: {'ON' if settings.contextual_chunking_enabled else 'OFF'}")
    print("=" * 60)

    if args.recreate:
        print("⚙  重置向量库…")
        reset_local_store(runtime)

    all_paths = collect_index_source_paths(
        settings,
        source_dir=source_dir,
        skip_mineru=args.skip_mineru,
        force_mineru=args.force_mineru,
        strict_mineru=args.strict_mineru,
    )
    if args.recreate:
        source_registry = {}
        changed_files = all_paths
        stale_chunk_ids: list[str] = []
        source_changes = None
        print(f"  重建模式：处理全部 {len(all_paths)} 个文件")
    elif args.full:
        source_registry = load_source_registry(registry_path)
        changed_files = all_paths
        stale_chunk_ids = [chunk_id for entry in source_registry.values() for chunk_id in entry.chunk_ids]
        source_changes = None
        print(f"  全量模式：处理全部 {len(all_paths)} 个文件，并清理旧 registry chunk")
    else:
        source_registry = load_source_registry(registry_path)
        source_changes = compute_source_changes(all_paths, source_registry)
        changed_files = source_changes.changed
        stale_chunk_ids = source_changes.stale_chunk_ids
        skipped = len(all_paths) - len(changed_files)
        if skipped:
            print(f"  增量模式：{len(changed_files)} 个文件有变化，跳过 {skipped} 个未变化文件")
        else:
            print(f"  增量模式：全部 {len(all_paths)} 个文件需处理")
        if source_changes.deleted:
            print(f"  检测到 {len(source_changes.deleted)} 个源文件已删除，将清理旧 chunk")

    if not changed_files and stale_chunk_ids:
        print(f"\n🧹 清理 {len(stale_chunk_ids)} 个旧 chunk…")
        delete_document_ids(stale_chunk_ids, runtime)

    if not changed_files:
        if not (args.full or args.recreate) and source_changes is not None:
            save_source_registry(
                merge_source_registry(
                    previous=source_registry,
                    all_paths=all_paths,
                    updated_hashes=source_changes.updated_hashes,
                    changed_paths=[],
                    chunk_ids_by_source={},
                ),
                registry_path,
            )
        print("\n✅ 无文件变化，索引已是最新状态。")
        return

    print("\n📄 步骤 1/4  语料加载与预处理…")
    corpus_result = prepare_corpus_with_failures(
        settings,
        source_dir=source_dir,
        source_paths=all_paths,
        file_filter=set(changed_files) if not (args.full or args.recreate) else None,
    )
    chunks = corpus_result.chunks
    extraction_rows = corpus_result.extraction_rows
    failed_sources = {path.resolve() for path in corpus_result.failed_files}
    successful_changed_files = [
        path for path in changed_files if path.resolve() not in failed_sources
    ]
    if args.recreate:
        cleanup_paths: list[Path] = []
    elif args.full:
        current_keys = {str(path.resolve()) for path in all_paths}
        deleted_paths = [Path(key) for key in source_registry if key not in current_keys]
        cleanup_paths = [*successful_changed_files, *deleted_paths]
    else:
        cleanup_paths = [
            *successful_changed_files,
            *(source_changes.deleted if source_changes is not None else []),
        ]
    stale_chunk_ids = stale_chunk_ids_for_paths(source_registry, cleanup_paths)
    if stale_chunk_ids:
        print(f"\n🧹 清理 {len(stale_chunk_ids)} 个旧 chunk…")
        delete_document_ids(stale_chunk_ids, runtime)
    print(f"\n  ✓ 解析完成：{len(chunks)} 个块，{len(extraction_rows)} 条结构化记录")

    print("\n🔢 步骤 2/4  嵌入并写入向量库…")
    batch = 64
    total = len(chunks)
    for start in range(0, total, batch):
        _progress(f"chunk {min(start + batch, total)}/{total}", min(start + batch, total), total)
    index_documents(chunks, runtime)
    print(f"\n  ✓ 向量库写入完成（backend={runtime.vector_backend}）")

    print("\n🖼  步骤 3/4  构建图片 CLIP 索引…")
    image_rows = build_image_index(chunks, settings)
    print(f"  ✓ 图片索引：{len(image_rows)} 张")

    print("\n💾 步骤 4/4  写出预览文件 & 更新注册表…")
    preview_path = runtime.processed_dir / 'chunk_preview.jsonl'
    write_chunk_preview(chunks, preview_path)
    write_jsonl(extraction_rows, runtime.processed_dir / 'extraction_preview.jsonl')

    chunk_ids_by_source = collect_chunk_ids_by_source(chunks)
    successful_all_paths = [path for path in all_paths if path.resolve() not in failed_sources]
    if args.recreate:
        updated_registry = build_source_registry_for_paths(successful_all_paths, chunk_ids_by_source)
    elif args.full:
        updated_registry = build_full_registry_preserving_failed_sources(
            previous=source_registry,
            all_paths=all_paths,
            successful_paths=successful_all_paths,
            chunk_ids_by_source=chunk_ids_by_source,
        )
    else:
        updated_registry = merge_source_registry(
            previous=source_registry,
            all_paths=all_paths,
            updated_hashes=source_changes.updated_hashes if source_changes is not None else {},
            changed_paths=successful_changed_files,
            chunk_ids_by_source=chunk_ids_by_source,
        )
    save_source_registry(updated_registry, registry_path)

    print(f"  ✓ chunk_preview  → {preview_path}")
    print(f"  ✓ extraction_preview → {runtime.processed_dir / 'extraction_preview.jsonl'}")
    print(f"  ✓ image_index → {settings.image_index_path}")
    print(f"  ✓ file_registry  → {registry_path}")

    print("\n" + "=" * 60)
    print(f"  处理文件     : {len(changed_files)}/{len(all_paths)}")
    print(f"  总块数       : {len(chunks)}")
    print(f"  结构化记录   : {len(extraction_rows)}")
    print(f"  图片索引     : {len(image_rows)}")
    print(f"  向量后端     : {runtime.vector_backend}")
    print(f"  Embedding    : {runtime.embedding_model}")
    print(f"  Contextual   : {'✓ 已启用' if settings.contextual_chunking_enabled else '✕ 未启用'}")
    print(f"  GraphRAG     : {'✓ 已启用' if settings.graph_retrieval_enabled else '✕ 未启用'}")
    print("=" * 60)
    print("✅ 索引构建完成！")


if __name__ == '__main__':
    main()
