"""Release-bump tooling: version_sync stamps prev_version/release_date, and the A2 manifest refresh is safe."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TRACKED = ["package.json", "mkdocs.yml", ".claude-plugin/plugin.json", "README.md", "CLAUDE.md", "AGENTS.md"]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def tree(tmp_path):
    """Tmp copy of the files version_sync touches, with the module re-pointed at it."""
    mod = _load("version_sync", ROOT / "scripts" / "version_sync.py")
    for rel in TRACKED:
        dst = tmp_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text((ROOT / rel).read_text(encoding="utf-8"), encoding="utf-8")
    mod.REPO_ROOT = tmp_path
    mod.PACKAGE_JSON = tmp_path / "package.json"
    mod.MKDOCS_YML = tmp_path / "mkdocs.yml"
    return mod, tmp_path


def _changelog(tmp_path, version):
    (tmp_path / "CHANGELOG.md").write_text(
        f"# Changelog\n\n## [Unreleased]\n\n## [{version}] - 2030-01-02\n\nx\n\n## [0.0.1] - 2029-01-01\n\ny\n",
        encoding="utf-8")


def _extra(tmp_path, key):
    import re
    m = re.search(rf'^\s*{key}:\s*"([^"]*)"', (tmp_path / "mkdocs.yml").read_text(encoding="utf-8"), re.M)
    return m.group(1)


def test_read_release_info_uses_the_next_dated_heading(tree):
    mod, tmp_path = tree
    _changelog(tmp_path, "9.9.9")
    assert mod.read_release_info("9.9.9") == ("0.0.1", "2030-01-02")


def test_read_release_info_is_none_without_a_dated_heading_or_changelog(tree):
    mod, tmp_path = tree
    assert mod.read_release_info("9.9.9") is None  # no CHANGELOG.md in the tmp tree
    _changelog(tmp_path, "1.2.3")
    assert mod.read_release_info("9.9.9") is None  # heading for a different version
    assert mod.read_release_info("0.0.1") is None  # oldest entry has nothing beneath it


def test_sync_stamps_prev_version_and_release_date(tree):
    mod, tmp_path = tree
    version = mod.read_version()
    _changelog(tmp_path, version)
    assert mod.main([]) == 0
    assert _extra(tmp_path, "prev_version") == "0.0.1"
    assert _extra(tmp_path, "release_date") == "2030-01-02"
    assert mod.main(["--check"]) == 0


def test_check_fails_on_release_date_drift(tree):
    mod, tmp_path = tree
    _changelog(tmp_path, mod.read_version())
    assert mod.main([]) == 0
    mk = tmp_path / "mkdocs.yml"
    mk.write_text(mk.read_text(encoding="utf-8").replace('release_date: "2030-01-02"', 'release_date: "1999-01-01"'),
                  encoding="utf-8")
    assert mod.main(["--check"]) == 1


def test_sync_leaves_prev_and_date_alone_when_changelog_has_no_entry(tree):
    mod, tmp_path = tree
    before = (_extra(tmp_path, "prev_version"), _extra(tmp_path, "release_date"))
    assert mod.main([]) == 0
    assert (_extra(tmp_path, "prev_version"), _extra(tmp_path, "release_date")) == before


@pytest.fixture
def refresh():
    return _load("refresh_a2_manifest", ROOT / "scripts" / "refresh_a2_manifest.py")


def test_collect_scrubs_pytest_addopts(refresh, monkeypatch):
    seen = {}

    def fake_run(cmd, **kw):
        seen["env"] = kw.get("env")
        return subprocess.CompletedProcess(cmd, 0, stdout="tests/a2/test_x.py::test_a\n", stderr="")

    monkeypatch.setenv("PYTEST_ADDOPTS", "-q")
    monkeypatch.setattr(refresh.subprocess, "run", fake_run)
    assert refresh.collect() == ["tests/a2/test_x.py::test_a"]
    assert seen["env"] is not None and "PYTEST_ADDOPTS" not in seen["env"]
    assert os.environ["PYTEST_ADDOPTS"] == "-q"  # the caller's environment is untouched


def test_collect_refuses_an_empty_collection(refresh, monkeypatch):
    monkeypatch.setattr(refresh.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, stdout="tests/a2/x.py: 3\n", stderr=""))
    with pytest.raises(SystemExit, match="no node IDs"):
        refresh.collect()


def test_rehash_updates_hashes_and_keeps_nodes(refresh):
    src = "tests/test_release_tooling.py"
    manifest = {"groups": [{"id": "A", "nodes": [f"{src}::test_x"], "test_sources": {src: "stale"}}], "collected_nodes": 1}
    out = refresh.rehash(manifest)
    assert out["groups"][0]["test_sources"][src] == hashlib.sha256((ROOT / src).read_bytes()).hexdigest()
    assert out["groups"][0]["nodes"] == [f"{src}::test_x"] and out["collected_nodes"] == 1


def test_rehash_only_cli_rewrites_the_manifest(refresh, tmp_path):
    src = "tests/test_release_tooling.py"
    path = tmp_path / "required.json"
    path.write_text(json.dumps({"groups": [{"id": "A", "nodes": [f"{src}::t"], "test_sources": {src: "stale"}}]}))
    assert refresh.main(["--rehash-only", "--manifest", str(path)]) == 0
    got = json.loads(path.read_text())
    assert got["groups"][0]["test_sources"][src] == hashlib.sha256((ROOT / src).read_bytes()).hexdigest()
