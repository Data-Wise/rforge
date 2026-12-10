"""Round 5 review fixes (Codex code review of PR A): regression tests, one group per finding."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import build

ROOT = Path(__file__).resolve().parent.parent


# ---- finding 1: the CI hardcoded-path grep ----


def test_ci_hardcoded_path_grep_is_clean():
    """Mirror `.github/workflows/ci.yml`: no `/Users/` or `/home/` under commands, agents, lib."""
    needles = ("/" + "Users" + "/", "/" + "home" + "/")
    hits = []
    for top in ("commands", "agents", "lib"):
        for path in sorted((ROOT / top).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if "CLAUDE_PLUGIN_ROOT" in line:
                    continue
                if any(needle in line for needle in needles):
                    hits.append(f"{path.relative_to(ROOT)}:{n}")
    assert hits == []


def test_home_detector_still_matches_home_paths():
    mac, linux = "/" + "Users" + "/bob/x", "/" + "home" + "/bob/x"
    for text in (mac, linux, "~/x", "C:\\" + "Users\\bob"):
        assert harness._HOME_RE.search(text), text


# ---- finding 4: strict CLI ----


def test_cli_misspelled_flag_exits_2(tmp_path):
    (tmp_path / "DESCRIPTION").write_text("Package: p\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, "-m", "lib.harness", "review", str(tmp_path), "--fail-onn", "error"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2 and "unrecognized" in proc.stderr


def test_cli_fail_on_none_still_works(tmp_path):
    build(tmp_path)
    assert harness.main(["review", str(tmp_path), "--fail-on", "none"]) == 0
    with pytest.raises(SystemExit) as exc:
        harness.main(["review", str(tmp_path), "--fail-onn", "error"])
    assert exc.value.code == 2


# ---- finding 7: the snapshot must be fully tracked (a global gitignore can hide AGENTS.md) ----


def test_snapshot_files_listed_in_source_md_are_tracked():
    snap = "tests/fixtures/harness/medfit-snapshot"
    tracked = set(subprocess.run(["git", "ls-files", snap], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.split("\n"))
    if len(tracked) <= 1:
        pytest.skip("not a git checkout")
    assert f"{snap}/AGENTS.md" in tracked
    source = (ROOT / snap / "SOURCE.md").read_text(encoding="utf-8")
    assert "`AGENTS.md`" in source
    on_disk = {str(p.relative_to(ROOT)) for p in (ROOT / snap).rglob("*") if p.is_file()}
    assert on_disk - tracked == set(), sorted(on_disk - tracked)
