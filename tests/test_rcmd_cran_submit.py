"""Wiring of the advisory submission-holds stage into lib/rcmd.py.

Hermetic: lib._cransubmit.check is replaced by a recorder; no network, no R.
"""
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lib import _crantests, _cransubmit, rcmd  # noqa: E402


def _clean_run(kind, path, **kw):
    base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
    if kind == "check":
        base["check"] = {"errors": [], "warnings": [], "notes": [], "notes_classified": []}
    if kind == "revdep":
        base["revdep"] = {"broken": [], "new_problems": []}
    return base


WARN = {"kind": "submission-holds", "status": "warn", "outcome": "measured",
        "counts": {"queued": 1, "findings": 1}, "engine_missing": [],
        "findings": [{"kind": "queued", "severity": "warn", "message": "in the queue"}],
        "messages": ["Submission holds for foo 0.2.0: queued", "in the queue"],
        "text": "Submission holds for foo 0.2.0: queued"}


@pytest.fixture
def prep(tmp_path, monkeypatch):
    (tmp_path / "DESCRIPTION").write_text(
        textwrap.dedent("Package: foo\nVersion: 0.2.0\nTitle: Test\n"))
    monkeypatch.setattr(rcmd, "run", _clean_run)
    monkeypatch.setattr(rcmd._crantests, "run",
                        lambda path, **k: {"kind": "cran-tests", "status": "ok",
                                           "outcome": "measured", "messages": [],
                                           "engine_missing": []})
    calls = []

    def fake_check(package, version, **k):
        calls.append((package, version, k))
        return WARN
    monkeypatch.setattr(rcmd._cransubmit, "check", fake_check)

    def go(**kw):
        return rcmd._run_cran_prep(str(tmp_path), **kw)
    go.calls = calls
    return go


def _kinds(env):
    return [s["kind"] for s in env["stages"]]


def test_stage_is_absent_and_nothing_is_fetched_by_default(prep):
    env = prep()
    assert "submission-holds" not in _kinds(env) and prep.calls == []


def test_opt_in_adds_one_stage_with_the_package_and_version(prep):
    env = prep(submission_holds=True)
    assert _kinds(env).count("submission-holds") == 1
    assert prep.calls == [("foo", "0.2.0", {})]
    assert any(m.startswith("[submission-holds] ") and "in the queue" in m
               for m in env["messages"])


def test_stage_sits_after_cran_tests_and_before_revdep(prep):
    kinds = _kinds(prep(submission_holds=True))
    assert kinds.index("cran-tests") < kinds.index("submission-holds") < kinds.index("revdep")


def test_a_warning_never_blocks_ready(prep):
    env = prep(submission_holds=True)
    assert env["status"] == "ready" and env["blockers"] == []
    assert env["handoff"] == "ready for /rforge:release ecosystem sequencing"


def test_an_incomplete_check_never_blocks_ready_either(prep, monkeypatch):
    monkeypatch.setattr(rcmd._cransubmit, "check",
                        lambda p, v, **k: {**WARN, "outcome": "incomplete", "findings": []})
    env = prep(submission_holds=True)
    assert env["status"] == "ready" and env["blockers"] == []


def test_cli_flag_reaches_cran_prep(monkeypatch, tmp_path, capsys):
    seen = {}
    monkeypatch.setattr(rcmd, "_run_cran_prep",
                        lambda path, **kw: seen.update(kw) or {"kind": "cran-prep", "status": "ready"})
    rcmd.main(["--kind", "cran-prep", "--path", str(tmp_path), "--submission-holds"])
    assert seen["submission_holds"] is True
    seen.clear()
    rcmd.main(["--kind", "cran-prep", "--path", str(tmp_path)])
    assert seen["submission_holds"] is False


def test_kind_is_not_safe_to_auto_run():
    sys.path.insert(0, str(ROOT / "tests"))
    import _check_agent_engines as guard
    assert "submission-holds" not in guard.SAFE_AUTORUN


def test_kind_dispatch_uses_description_values(tmp_path, monkeypatch):
    (tmp_path / "DESCRIPTION").write_text("Package: foo\nVersion: 0.2.0\nTitle: T\n")
    monkeypatch.setattr(rcmd._cransubmit, "check", lambda p, v, **k: {**WARN, "text": f"{p} {v}"})
    env = rcmd.run("submission-holds", str(tmp_path))
    assert env["text"] == "foo 0.2.0"
