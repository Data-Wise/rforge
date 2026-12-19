"""Wiring of the CRAN-mode test report (issue #163) into lib/rcmd.py.

Hermetic: lib._crantests.run is replaced by result-line fixtures interpreted
through the real lib._crantests.interpret; no R is started.
"""
import importlib.util
import io
import json
import sys
import textwrap
from contextlib import redirect_stdout
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lib import _crantests, rcmd  # noqa: E402

RESULTS = Path(__file__).parent / "fixtures" / "cran_tests" / "results"


def _interpreted(name):
    text = (RESULTS / f"{name}.txt").read_text(encoding="utf-8")
    result, problem = _crantests.parse_line(text)
    assert result is not None, problem
    return _crantests.interpret(result)


def _write_desc(tmp_path, name="foo", version="0.2.0"):
    (tmp_path / "DESCRIPTION").write_text(
        textwrap.dedent(f"Package: {name}\nVersion: {version}\nTitle: Test\n"))
    return tmp_path


def _clean_run(kind, path, **kw):
    base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
    if kind == "check":
        base["check"] = {"errors": [], "warnings": [], "notes": [], "notes_classified": []}
    if kind == "revdep":
        base["revdep"] = {"broken": [], "new_problems": []}
    return base


@pytest.fixture
def prep(tmp_path, monkeypatch):
    """_run_cran_prep with every R engine faked clean and cran-tests recorded."""
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _clean_run)
    calls = []

    def go(cran_tests_env, **kw):
        def fake(path, **k):
            calls.append((path, k))
            return cran_tests_env
        monkeypatch.setattr(rcmd._crantests, "run", fake)
        # A draft from an earlier run holds TODO values and would block this one on purpose.
        (tmp_path / "cran-comments.md").unlink(missing_ok=True)
        return rcmd._run_cran_prep(str(tmp_path), **kw)
    go.calls = calls
    go.path = tmp_path
    return go


def _stage(env, kind="cran-tests"):
    rows = [s for s in env["stages"] if s["kind"] == kind]
    assert len(rows) == 1, [s["kind"] for s in env["stages"]]
    return rows[0]


# --- the stage in cran-prep -------------------------------------------------

def test_stage_appears_with_counts_and_messages(prep):
    env = prep(_interpreted("measured_filtered"))
    row = _stage(env)
    assert row["status"] == "warn" and row["outcome"] == "measured"
    assert row["counts"]["files_run"] == 12 and row["counts"]["files_filtered"] == 48
    assert row["counts"]["tests_skipped"] == 12 and row["counts"]["elapsed_seconds"] == 8.3
    assert any(m.startswith("[cran-tests] CRAN-mode tests: 12 of 60 files ran")
               for m in env["messages"])
    assert any("[cran-tests]" in m and "filtered out by tests/testthat.R" in m
               and "test-f001.R" in m for m in env["messages"])


def test_stage_runs_by_default_once_on_the_package_path(prep):
    prep(_interpreted("measured_all_ran"))
    assert prep.calls == [(str(prep.path), {})]


def test_stage_sits_between_locale_rows_and_revdep(prep):
    env = prep(_interpreted("measured_all_ran"))
    kinds = [s["kind"] for s in env["stages"]]
    assert kinds.index("locale-emul") < kinds.index("cran-tests") < kinds.index("revdep")


@pytest.mark.parametrize("name", [
    "measured_all_ran", "measured_filtered", "all_skipped", "none_ran",
    "no_test_check", "not_applicable", "incomplete", "engine_missing",
    "many_filtered", "failed_tests"])
def test_ready_verdict_is_unchanged_by_every_cran_tests_outcome(prep, name):
    env = prep(_interpreted(name))
    assert env["status"] == "ready"
    assert env["blockers"] == []
    assert env["handoff"] == "ready for /rforge:release ecosystem sequencing"


def test_findings_never_reach_blockers_or_the_verdict(prep, monkeypatch):
    clean = prep(_interpreted("measured_all_ran"))
    noisy = prep(_interpreted("measured_filtered"))
    assert noisy["status"] == clean["status"] == "ready"
    assert noisy["blockers"] == clean["blockers"] == []
    assert _stage(noisy)["status"] == "warn" and _stage(clean)["status"] == "ok"


def test_a_real_blocker_elsewhere_still_blocks_with_the_stage_present(prep, monkeypatch):
    def fake_run(kind, path, **kw):
        base = _clean_run(kind, path, **kw)
        if kind == "revdep":
            base["status"] = "error"
            base["revdep"] = {"broken": ["pkgA"], "new_problems": []}
        return base
    monkeypatch.setattr(rcmd, "run", fake_run)
    env = prep(_interpreted("measured_filtered"))
    assert env["status"] == "blocked" and env["blockers"] == ["reverse dependencies broken"]


def test_no_cran_tests_skips_the_stage_and_says_so(prep):
    env = prep(_interpreted("measured_filtered"), no_cran_tests=True)
    assert prep.calls == []                          # the tests were not run
    row = _stage(env)
    assert row["status"] == "skipped" and row["outcome"] == "skipped"
    assert "--no-cran-tests" in row["messages"][0]
    assert any(m.startswith("[cran-tests]") and "skipped" in m for m in env["messages"])
    assert env["status"] == "ready" and env["blockers"] == []


def test_default_keyword_is_off():
    import inspect
    assert inspect.signature(rcmd._run_cran_prep).parameters["no_cran_tests"].default is False


# --- the engine kind and the CLI ----------------------------------------------

def _cli(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = rcmd.main(argv)
    return code, json.loads(buf.getvalue())


def test_cli_kind_cran_tests_prints_the_envelope(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    seen = []
    env_in = _interpreted("measured_filtered")
    monkeypatch.setattr(rcmd._crantests, "run",
                        lambda path, **k: seen.append(path) or env_in)
    code, out = _cli(["--kind", "cran-tests", "--path", str(tmp_path)])
    assert code == 0 and seen == [str(tmp_path)]
    assert out["kind"] == "cran-tests" and out["status"] == "warn"
    assert out["counts"]["files_run"] == 12 and out["text"].startswith("CRAN-mode tests:")


def test_cli_kind_exits_zero_even_when_the_stage_cannot_measure(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd._crantests, "run",
                        lambda path, **k: _interpreted("incomplete"))
    code, out = _cli(["--kind", "cran-tests", "--path", str(tmp_path)])
    assert code == 0 and out["status"] == "warn" and out["outcome"] == "incomplete"


def test_run_dispatches_the_kind(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd._crantests, "run",
                        lambda path, **k: _interpreted("all_skipped"))
    env = rcmd.run("cran-tests", str(tmp_path))
    assert env["kind"] == "cran-tests" and env["status"] == "warn"


def test_run_kind_without_description_is_the_usual_error(tmp_path):
    env = rcmd.run("cran-tests", str(tmp_path))
    assert env["status"] == "error" and "DESCRIPTION" in env["messages"][0]


def test_cli_cran_prep_passes_no_cran_tests_through(tmp_path, monkeypatch):
    captured = {}

    def fake(path, **kw):
        captured.update(kw)
        return {"kind": "cran-prep", "status": "ready", "stages": [], "blockers": []}
    monkeypatch.setattr(rcmd, "_run_cran_prep", fake)
    _cli(["--kind", "cran-prep", "--path", str(tmp_path), "--no-cran-tests"])
    assert captured["no_cran_tests"] is True
    captured.clear()
    _cli(["--kind", "cran-prep", "--path", str(tmp_path)])
    assert captured["no_cran_tests"] is False


def test_help_lists_the_kind_and_the_flag(capsys):
    with pytest.raises(SystemExit):
        rcmd.main(["--help"])
    out = capsys.readouterr().out
    assert "cran-tests" in out and "--no-cran-tests" in out


# --- the agent guard -------------------------------------------------------------

def _guard():
    spec = importlib.util.spec_from_file_location(
        "_check_agent_engines", str(ROOT / "tests" / "_check_agent_engines.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_cran_tests_is_not_safe_to_auto_run():
    cae = _guard()
    assert "cran-tests" not in cae.SAFE_AUTORUN
    assert "cran-tests" in cae.rcmd_kinds()        # a real --kind choice


def test_orchestrator_auto_run_recipe_for_cran_tests_is_rejected():
    cae = _guard()
    recipe = "Run `python3 -m lib.rcmd --kind cran-tests --path <pkg>` first."
    assert cae.unsafe_kinds(recipe) == {"cran-tests"}
    # Named on a recommend-only line it is not read as an auto-run recipe.
    assert cae.unsafe_kinds(
        "Never auto-run `--kind cran-tests`; recommend it instead.") == set()
    assert cae.unsafe_kinds("`python3 -m lib.rcmd --kind check --path .`") == set()


def test_agent_guard_rejects_orchestrator_with_cran_tests_auto_run(tmp_path, monkeypatch):
    """Positive control: plant the recipe in a copy of the orchestrator."""
    cae = _guard()
    planted = tmp_path / "orchestrator.md"
    planted.write_text(cae.AGENT.read_text(encoding="utf-8")
                       + "\n| CRAN_TESTS | `python3 -m lib.rcmd --kind cran-tests --path <pkg>` |\n",
                       encoding="utf-8")
    monkeypatch.setattr(cae, "AGENT", planted)
    assert cae.main() == 1


def test_agent_guard_passes_on_the_real_orchestrator():
    cae = _guard()
    assert cae.main() == 0
