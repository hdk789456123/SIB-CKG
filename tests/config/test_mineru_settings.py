from __future__ import annotations

from pathlib import Path

from backend.config.settings import AppSettings


def test_mineru_settings_default_to_disabled() -> None:
    settings = AppSettings(_env_file=None)

    assert settings.mineru_enabled is False
    assert settings.mineru_api_base_url == "https://mineru.net"
    assert settings.mineru_api_token == ""
    assert settings.mineru_model_version == "vlm"
    assert settings.mineru_output_dir == Path("data/processed/mineru")
    assert settings.mineru_batch_size == 100
    assert settings.mineru_poll_interval_seconds == 10
    assert settings.mineru_timeout_seconds == 1800
    assert settings.mineru_force_reconvert is False
    assert settings.mineru_strict is False
    assert settings.mineru_enable_formula is True
    assert settings.mineru_enable_table is True
    assert settings.mineru_language == "ch"
    assert settings.mineru_is_ocr is False


def test_mineru_settings_accept_env_aliases(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "MINERU_ENABLED=true",
                "MINERU_API_BASE_URL=https://example.test",
                "MINERU_API_TOKEN=secret-token",
                "MINERU_MODEL_VERSION=ocr",
                f"MINERU_OUTPUT_DIR={tmp_path / 'mineru-out'}",
                "MINERU_BATCH_SIZE=20",
                "MINERU_POLL_INTERVAL_SECONDS=2",
                "MINERU_TIMEOUT_SECONDS=30",
                "MINERU_FORCE_RECONVERT=true",
                "MINERU_STRICT=true",
                "MINERU_ENABLE_FORMULA=false",
                "MINERU_ENABLE_TABLE=false",
                "MINERU_LANGUAGE=en",
                "MINERU_IS_OCR=true",
            ]
        ),
        encoding="utf-8",
    )

    settings = AppSettings(_env_file=env_file)

    assert settings.mineru_enabled is True
    assert settings.mineru_api_base_url == "https://example.test"
    assert settings.mineru_api_token == "secret-token"
    assert settings.mineru_model_version == "ocr"
    assert settings.mineru_output_dir == tmp_path / "mineru-out"
    assert settings.mineru_batch_size == 20
    assert settings.mineru_poll_interval_seconds == 2
    assert settings.mineru_timeout_seconds == 30
    assert settings.mineru_force_reconvert is True
    assert settings.mineru_strict is True
    assert settings.mineru_enable_formula is False
    assert settings.mineru_enable_table is False
    assert settings.mineru_language == "en"
    assert settings.mineru_is_ocr is True


def test_resolve_mineru_output_dir_anchors_relative_path_to_project_root(tmp_path: Path) -> None:
    settings = AppSettings(
        _env_file=None,
        project_root=tmp_path,
        mineru_output_dir=Path("processed/mineru"),
    )

    assert settings.resolve_mineru_output_dir() == tmp_path / "processed/mineru"
