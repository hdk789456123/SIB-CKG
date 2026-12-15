from __future__ import annotations

import importlib.util
import random
from collections import Counter
from pathlib import Path

import pytest
from PIL import Image

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def sampler():
    spec = importlib.util.spec_from_file_location("prepare_figure_type_sample", PROJECT_ROOT / "scripts/prepare_figure_type_sample.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _paper(root: Path, pid: str, family: str, seed: int) -> dict:
    directory = root / "mineru" / pid
    directory.mkdir(parents=True)
    markdown = "# Sodium-ion battery cathode material\n\n"
    for index in range(3):
        raw = random.Random(seed + index).randbytes(120 * 120 * 3)
        Image.frombytes("RGB", (120, 120), raw).save(directory / f"{index}.jpg", quality=90)
        markdown += f"![]({index}.jpg)\n\nFig. {index + 1}. Experimental data for sodium-ion battery cathodes.\n\n"
    (directory / "full.md").write_text(markdown)
    return {"paper_id": pid, "screen_label": "cathode_research", "screen_family": family,
            "title": "Sodium-ion battery cathode study", "parse_status": "done", "md_path": str(directory / "full.md")}


def test_seeded_sample_meets_quotas_and_preserves_unlabelled_human_fields(sampler, tmp_path):
    entries = [_paper(tmp_path, f"P{family_index}{paper_index}", family, 1000 * family_index + 20 * paper_index)
               for family_index, family in enumerate(sampler.FAMILY_QUOTAS) for paper_index in range(3)]
    quotas = {"layered_oxide": 4, "polyanion": 3, "pba": 3}
    a, stats = sampler.sample_figures(tmp_path, entries, seed=7, quotas=quotas)
    b, _ = sampler.sample_figures(tmp_path, entries, seed=7, quotas=quotas)
    assert a == b
    assert len(a) == len({r["image_sha256"] for r in a}) == 10
    assert Counter(r["family"] for r in a) == quotas
    assert max(Counter(r["paper_id"] for r in a).values()) <= 2
    assert all(not r["human_type"] and not r["annotator"] and r["caption"] for r in a)
    assert all(sampler.caption_in_source(r["caption"], Path(r["md_path"]).read_text()) for r in a)
    assert all(Path(r["image_path"]).is_file() and sampler.sha256(Path(r["image_path"])) == r["image_sha256"] for r in a)
    assert stats["papers_inspected_by_family"]


def test_metadata_suspects_excluded_without_adjudicating_or_mutating_registry(sampler, tmp_path):
    entry = _paper(tmp_path, "Pbad", "pba", 0)
    entry["title"] = "Caged circular siRNAs for photomodulation of gene"
    original = entry.copy()
    assert sampler.title_suspects([entry])[0]["paper_id"] == "Pbad"
    with pytest.raises(ValueError, match="not enough"):
        sampler.sample_figures(tmp_path, [entry], seed=0, quotas={"pba": 1})
    assert entry == original


def test_existing_human_annotation_is_never_overwritten(sampler, tmp_path):
    sheet = tmp_path / "figure_types.csv"
    original = b"human_type,annotator\nxrd,human\n"
    sheet.write_bytes(original)
    assert sampler.main(["--out", str(sheet), "--audit-dir", str(tmp_path / "audit")]) == 1
    assert sheet.read_bytes() == original and not (tmp_path / "audit").exists()
