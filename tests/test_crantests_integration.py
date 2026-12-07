"""Real-R integration of the CRAN-mode test report through ``_run_cran_prep`` (issue #163).

Every other cran-prep engine is faked clean so the test needs only R, testthat,
pkgbuild, jsonlite and xml2; the cran-tests stage runs the real script on a copy
of the committed fixture package. Skips with a reason when an engine is missing.
"""
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lib import rcmd  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "cran_tests" / "pkg"


def _skip_reason():
    if shutil.which("Rscript") is None:
        return "Rscript is not installed"
    probe = ("for (p in c('testthat','pkgbuild','jsonlite','xml2')) "
             "if (!requireNamespace(p, quietly = TRUE)) cat(p, '')")
    out = subprocess.run(["Rscript", "-e", probe], capture_output=True, text=True).stdout.strip()
    return f"R package(s) missing: {out}" if out else None


pytestmark = pytest.mark.skipif(_skip_reason() is not None, reason=_skip_reason() or "")


def _clean_run(kind, path, **kw):
    base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
    if kind == "check":
        base["check"] = {"errors": [], "warnings": [], "notes": [], "notes_classified": []}
    if kind == "revdep":
        base["revdep"] = {"broken": [], "new_problems": []}
    return base


@pytest.fixture
def prep(tmp_path, monkeypatch):
    pkg = tmp_path / "crantestsfix"
    shutil.copytree(FIXTURE, pkg)
    monkeypatch.setattr(rcmd, "run", _clean_run)
    monkeypatch.setenv("NOT_CRAN", "true")   # a shell like the maintainer's must not matter
    monkeypatch.setenv("CI", "true")
    return pkg


def _stage(env):
    rows = [s for s in env["stages"] if s["kind"] == "cran-tests"]
    assert len(rows) == 1, [s["kind"] for s in env["stages"]]
    return rows[0]


def test_stage_reports_filtered_files_and_leaves_ready_unchanged(prep):
    base = rcmd._run_cran_prep(str(prep), no_cran_tests=True)
    env = rcmd._run_cran_prep(str(prep))
    stage = _stage(env)
    assert stage["status"] == "warn"
    assert "2 of 3 files ran" in str(stage)
    assert env["blockers"] == base["blockers"] == []
    assert env["status"] == base["status"]
