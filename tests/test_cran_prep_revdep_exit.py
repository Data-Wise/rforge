"""A failed or incomplete reverse-dependency check blocks cran-prep and exits nonzero (#243)."""
import io
import json
import sys
import textwrap
from contextlib import redirect_stdout
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import rcmd  # noqa: E402


def _cli(path, *extra):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = rcmd.main(["--kind", "cran-prep", "--path", str(path), "--no-cran-tests", *extra])
    return code, json.loads(buf.getvalue())


@pytest.fixture
def pkg(tmp_path, monkeypatch):
    (tmp_path / "DESCRIPTION").write_text(textwrap.dedent("Package: foo\nVersion: 0.2.0\nTitle: T\n"))
    return tmp_path


def _engine(monkeypatch, revdep):
    def fake(kind, path, **kw):
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["check"] = {"errors": [], "warnings": [], "notes": [], "notes_classified": []}
        if kind == "revdep":
            base.update(revdep)
        return base
    monkeypatch.setattr(rcmd, "run", fake)


def test_broken_revdeps_block_and_exit_nonzero(pkg, monkeypatch):
    _engine(monkeypatch, {"status": "error", "revdep": {"broken": ["pkgA"], "new_problems": []}})
    code, env = _cli(pkg)
    assert code == 1 and env["status"] == "blocked"
    assert env["blockers"] == ["reverse dependencies broken"]


def test_incomplete_revdeps_block_and_exit_nonzero(pkg, monkeypatch):
    _engine(monkeypatch, {"status": "error", "revdep": {"broken": [], "new_problems": []}})
    code, env = _cli(pkg)
    assert code == 1 and env["status"] == "blocked"
    assert env["blockers"] == ["reverse-dependency check incomplete"]


def test_skipped_revdeps_stay_ready_and_exit_zero(pkg, monkeypatch):
    seen = []

    def fake(kind, path, **kw):
        seen.append(kind)
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["check"] = {"errors": [], "warnings": [], "notes": [], "notes_classified": []}
        if kind == "revdep":
            base.update({"status": "error", "revdep": {"broken": ["pkgA"], "new_problems": []}})
        return base
    monkeypatch.setattr(rcmd, "run", fake)
    code, env = _cli(pkg, "--no-revdep")
    assert "revdep" not in seen
    assert code == 0 and env["status"] == "ready" and env["blockers"] == []


def test_other_late_blockers_still_warn_and_exit_zero(pkg, monkeypatch):
    def fake(kind, path, **kw):
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["check"] = {"errors": [], "warnings": [], "notes": ["N"],
                             "notes_classified": [{"kind": "real", "text": "a NOTE", "reason": ""}]}
        if kind == "revdep":
            base["revdep"] = {"broken": [], "new_problems": []}
        return base
    monkeypatch.setattr(rcmd, "run", fake)
    code, env = _cli(pkg)
    assert code == 0 and env["status"] == "warn"
    assert any("real NOTE" in b for b in env["blockers"]) and "reverse" not in str(env["blockers"])
