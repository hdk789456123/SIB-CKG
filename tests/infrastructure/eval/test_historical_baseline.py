from __future__ import annotations

import hashlib
import json
import subprocess

import pytest

from backend.infrastructure.eval import historical_baseline as baseline
from backend.infrastructure.eval.historical_probe import probe_baseline


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), '-c', 'core.hooksPath=/dev/null',
        '-c', 'user.name=fixture', '-c', 'user.email=fixture@example.invalid', *args],
        capture_output=True, check=True).stdout.decode().strip()


@pytest.fixture
def repository(tmp_path):
    repo = tmp_path/'repo'
    repo.mkdir()
    git(repo, 'init', '--template=', '--initial-branch=main')
    files = {'pyproject.toml': '[project]\nversion="0.5.0"\n',
        'frontend/package.json': '{"version":"0.5.0"}\n',
        'backend/config/settings.py': 'class AppSettings:\n    app_version: str = "0.5.0"\n',
        'backend/workflows/research/graph.py': 'class ResearchWorkflow:\n    def _compile(self):\n' +
            ''.join(f'        builder.add_node("{n}", None)\n' for n in sorted(baseline.EXPECTED_NODES)),
        'README.md': 'Synthetic source fixture only.\n', 'nested/a/file': 'directory sort case',
        'nested/a.c': 'file sort case', 'scripts/tool.sh': '#!/bin/sh\nexit 0\n'}
    for name, content in files.items():
        path = repo/name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    (repo/'scripts/tool.sh').chmod(0o755)
    git(repo, 'add', '.')
    git(repo, 'commit', '-qm', 'synthetic fixture')
    return repo, git(repo, 'rev-parse', 'HEAD')


def test_source_bytes_modes_and_reconstructed_git_tree_are_bound(repository, tmp_path):
    repo, revision = repository
    out = tmp_path/'snapshot'
    manifest = baseline.freeze_baseline(repo, revision, out)
    assert baseline.verify_baseline(out) == manifest
    assert baseline.source_tree_sha(manifest['files']) == git(repo, 'rev-parse', 'HEAD^{tree}')
    assert (out/'source/scripts/tool.sh').stat().st_mode & 0o111
    assert manifest['public_v05_release_identified'] is False
    assert manifest['controlled_benchmark_configuration_frozen'] is False
    assert manifest['historical_private_configuration_recovered'] is False


def test_dirty_working_code_is_not_mistaken_for_historical_source(repository, tmp_path):
    repo, revision = repository
    target = repo/'backend/config/settings.py'
    target.write_text('working v2 content must survive')
    before = git(repo, 'status', '--porcelain')
    baseline.freeze_baseline(repo, revision, tmp_path/'snapshot')
    assert target.read_text() == 'working v2 content must survive'
    assert git(repo, 'status', '--porcelain') == before
    assert '0.5.0' in (tmp_path/'snapshot/source/backend/config/settings.py').read_text()


@pytest.mark.parametrize('kind', ['text', 'mode', 'extra', 'symlink'])
def test_changed_or_unbound_frozen_source_is_rejected(repository, tmp_path, kind):
    repo, revision = repository
    out = tmp_path/'snapshot'
    baseline.freeze_baseline(repo, revision, out)
    source = out/'source'
    if kind == 'text':
        (source/'README.md').write_text('changed')
    elif kind == 'mode':
        (source/'README.md').chmod(0o755)
    elif kind == 'extra':
        (source/'untracked_v2.py').write_text('do not import me')
    else:
        (source/'README.md').unlink()
        (source/'README.md').symlink_to(repo/'README.md')
    with pytest.raises(ValueError):
        baseline.verify_baseline(out)


def test_refreshing_file_hashes_cannot_forge_the_original_git_tree(repository, tmp_path):
    repo, revision = repository
    out = tmp_path/'snapshot'
    manifest = baseline.freeze_baseline(repo, revision, out)
    path = out/'source/README.md'
    content = b'forged readme\n'
    path.write_bytes(content)
    row = next(r for r in manifest['files'] if r['path'] == 'README.md')
    row.update(size=len(content), sha256=hashlib.sha256(content).hexdigest(),
               git_blob=hashlib.sha1(f'blob {len(content)}\0'.encode()+content).hexdigest())
    (out/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='Git tree'):
        baseline.verify_baseline(out)


def test_arbitrary_05_snapshot_cannot_claim_public_release_identity(repository, tmp_path):
    repo, revision = repository
    out = tmp_path/'snapshot'
    manifest = baseline.freeze_baseline(repo, revision, out)
    manifest.update(revision=baseline.PUBLIC_V05_REVISION, public_v05_release_identified=True)
    (out/'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='public v0.5 release'):
        baseline.verify_baseline(out)


@pytest.mark.parametrize('revision', ['HEAD', '--all', '49c7089', '../unsafe'])
def test_revision_must_be_an_explicit_full_commit_id(repository, tmp_path, revision):
    with pytest.raises(ValueError):
        baseline.freeze_baseline(repository[0], revision, tmp_path/'snapshot')
    assert not (tmp_path/'snapshot').exists()


def test_symlinks_in_git_are_not_followed_into_unbound_content(repository, tmp_path):
    repo, _ = repository
    (repo/'link').symlink_to('/etc/hosts')
    git(repo, 'add', 'link')
    git(repo, 'commit', '-qm', 'synthetic symlink')
    with pytest.raises(ValueError, match='unsupported modes'):
        baseline.freeze_baseline(repo, git(repo,'rev-parse','HEAD'), tmp_path/'snapshot')


def test_existing_snapshot_directory_is_preserved(repository, tmp_path):
    out = tmp_path/'snapshot'
    out.mkdir()
    (out/'keep').write_text('keep')
    with pytest.raises(FileExistsError):
        baseline.freeze_baseline(*repository, out)
    assert (out/'keep').read_text() == 'keep'


def test_v2_conditional_workflow_cannot_be_relabelled_as_the_old_baseline(repository, tmp_path):
    repo, _ = repository
    path = repo/'backend/workflows/research/graph.py'
    path.write_text(path.read_text()+'        builder.add_conditional_edges("verify", None)\n')
    git(repo, 'add', '.')
    git(repo, 'commit', '-qm', 'synthetic changed topology')
    with pytest.raises(ValueError, match='nine-node linear'):
        baseline.freeze_baseline(repo, git(repo,'rev-parse','HEAD'), tmp_path/'snapshot')


def test_nonpublic_fixture_cannot_trigger_a_real_s2_probe(repository, tmp_path):
    out = tmp_path/'snapshot'
    baseline.freeze_baseline(*repository, out)
    with pytest.raises(ValueError, match='identified public'):
        probe_baseline(out, tmp_path/'probe')
    assert not (tmp_path/'probe').exists()
