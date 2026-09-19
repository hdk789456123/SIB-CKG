from __future__ import annotations

from backend.config.settings import AppSettings


def test_default_identifiers_use_sib_ckg_brand() -> None:
    settings = AppSettings(_env_file=None)

    assert settings.app_name == "SIB-CKG Backend"
    assert settings.collection_name == "sib_ckg_cathode_kg"
    assert settings.langsmith_project == "sib-ckg"
    assert settings.mysql_db == "sib_ckg_experiments"
