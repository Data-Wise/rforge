"""Hermetic tests for lib/_crantests.py (the CRAN-mode test report, issue #163).

No R: result lines come from committed fixtures written from the contract in the
module docstring, and run() is exercised against a fake `Rscript` shell script
on PATH.
"""
import json
import os
import stat
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from lib import _crantests  # noqa: E402

RESULTS = Path(__file__).parent / "fixtures" / "cran_tests" / "results"


def _stdout(name):
    return (RESULTS / f"{name}.txt").read_text(encoding="utf-8")


def _env(name):
    result, problem = _crantests.parse_line(_stdout(name))
    assert result is not None, problem
    return _crantests.interpret(result)


def _kinds(env):
    return [f["kind"] for f in env["findings"]]


# --- parse_line ---------------------------------------------------------

def test_parse_line_takes_the_result_line_after_noise():
    result, problem = _crantests.parse_line(_stdout("measured_all_ran"))
    assert problem is None and result["outcome"] == "measured"


def test_parse_line_uses_the_last_result_line():
    out = ('RFORGE_CRANTESTS_RESULT {"outcome": "incomplete"}\n'
           'RFORGE_CRANTESTS_RESULT {"outcome": "not_applicable"}\n')
    assert _crantests.parse_line(out)[0] == {"outcome": "not_applicable"}


@pytest.mark.parametrize("stdout,why", [
    ("", "no result line"),
    ("nothing useful\n", "no result line"),
    ("RFORGE_CRANTESTS_RESULT [1, 2]\n", "not a JSON object"),
    ('RFORGE_CRANTESTS_RESULT "x"\n', "not a JSON object"),
])
def test_parse_line_rejects_bad_lines(stdout, why):
    result, problem = _crantests.parse_line(stdout)
    assert result is None and why in problem


def test_parse_line_malformed_json_fixture():
    result, problem = _crantests.parse_line(_stdout("malformed_json"))
    assert result is None and "not valid JSON" in problem


def test_parse_line_no_result_line_fixture():
    result, problem = _crantests.parse_line(_stdout("no_result_line"))
    assert result is None and "no result line" in problem


# --- interpret: measured -----------------------------------------------

def test_all_ran_is_ok_without_findings():
    env = _env("measured_all_ran")
    assert env["kind"] == "cran-tests"
    assert env["status"] == "ok" and env["outcome"] == "measured"
    assert env["findings"] == []
    assert env["counts"] == {
        "files_present": 3, "files_run": 3, "files_filtered": 0,
        "files_all_skipped": 0, "tests_run": 6, "tests_skipped": 0,
        "tests_failed": 0, "elapsed_seconds": 1.234}
    assert env["engine_missing"] == []


def test_filtered_files_warn_and_name_the_files_capped():
    env = _env("measured_filtered")
    assert env["status"] == "warn" and env["outcome"] == "measured"
    (finding,) = env["findings"]
    assert finding["kind"] == "files_filtered"
    assert finding["count"] == 48
    assert finding["files"] == [f"test-f{i:03d}.R" for i in range(1, 21)]
    assert len(finding["files"]) == _crantests.MAX_NAMES == 20
    assert finding["more"] == 28
    assert "test-f020.R" in finding["message"]
    assert "test-f021.R" not in finding["message"]
    assert "(and 28 more)" in finding["message"]
    assert env["counts"]["files_filtered"] == 48


def test_filtered_under_the_cap_has_no_remainder():
    env = _env("filtered_two")
    (finding,) = env["findings"]
    assert finding["files"] == ["test-d.R", "test-e.R"] and finding["more"] == 0
    assert "more)" not in finding["message"]
    assert "test-d.R, test-e.R" in finding["message"]


def test_cap_boundaries_20_and_21():
    def env_for(n):
        names = [f"test-{i:02d}.R" for i in range(n)]
        return _crantests.interpret({
            "outcome": "measured", "files_present": n, "files_run": 1,
            "files_filtered": names, "files_all_skipped": [], "tests_run": 1,
            "tests_skipped": 0, "tests_failed": 0, "elapsed_seconds": 0.1,
            "no_test_check": False, "messages": [], "engine_missing": []})
    exactly = env_for(20)["findings"][0]
    assert len(exactly["files"]) == 20 and exactly["more"] == 0
    over = env_for(21)["findings"][0]
    assert len(over["files"]) == 20 and over["more"] == 1


def test_more_than_twenty_filtered_names_capped_with_remainder():
    env = _env("many_filtered")
    (finding,) = env["findings"]
    assert finding["count"] == 25 and len(finding["files"]) == 20
    assert finding["more"] == 5 and "(and 5 more)" in finding["message"]


def test_all_skipped_files_warn():
    env = _env("all_skipped")
    assert env["status"] == "warn"
    assert _kinds(env) == ["files_all_skipped"]
    assert env["findings"][0]["files"] == ["test-c.R"]
    assert env["counts"]["files_all_skipped"] == 1


def test_none_ran_warns_when_files_present_and_nothing_ran():
    env = _env("none_ran")
    assert env["status"] == "warn"
    assert "none_ran" in _kinds(env)
    assert "files_filtered" in _kinds(env)


def test_no_files_present_is_not_none_ran():
    env = _crantests.interpret({
        "outcome": "measured", "files_present": 0, "files_run": 0,
        "files_filtered": [], "files_all_skipped": [], "tests_run": 0,
        "tests_skipped": 0, "tests_failed": 0, "elapsed_seconds": 0.0,
        "no_test_check": False, "messages": [], "engine_missing": []})
    assert env["status"] == "ok" and env["findings"] == []


def test_driver_error_warns_even_when_everything_else_is_clean():
    line = json.loads(_stdout("measured_all_ran").splitlines()[-1].split(" ", 1)[1])
    line["driver_error"] = True
    env = _crantests.interpret(line)
    assert env["status"] == "warn" and env["outcome"] == "measured"
    assert _kinds(env) == ["driver_error"]
    assert "although no test failed" in env["findings"][0]["message"]


def test_driver_error_defaults_to_false_and_must_be_a_boolean():
    line = json.loads(_stdout("measured_all_ran").splitlines()[-1].split(" ", 1)[1])
    assert "driver_error" not in line
    assert _crantests.interpret(line)["status"] == "ok"
    line["driver_error"] = "true"
    env = _crantests.interpret(line)
    assert env["status"] == "warn" and env["outcome"] == "incomplete"


def test_no_test_check_gets_its_specific_finding():
    env = _env("no_test_check")
    assert env["status"] == "warn"
    kinds = _kinds(env)
    assert "no_test_check" in kinds
    msg = next(f["message"] for f in env["findings"] if f["kind"] == "no_test_check")
    assert "testthat files exist, but nothing in tests/ runs them on CRAN" in msg


def test_no_test_check_is_not_reported_as_filtered():
    # The real script lists every present file as "filtered" when test_check()
    # is never called; the report must say "nothing runs them", not "filtered
    # out by tests/testthat.R", and must not add redundant findings.
    env = _env("no_test_check")
    assert _kinds(env) == ["no_test_check"]
    assert "filtered out" not in env["text"]
    assert "never calls test_check()" in env["text"]


def test_failed_tests_warn_even_when_nothing_else_is_wrong():
    # CRAN mode drops NOT_CRAN/CI, so a failure here can be CRAN-only: never ok.
    env = _env("failed_tests")
    assert env["status"] == "warn"
    assert _kinds(env) == ["tests_failed"]
    assert env["counts"]["tests_failed"] == 2
    assert any("CRAN-mode run" in m and "NOT_CRAN" in m for m in env["messages"])


# --- interpret: not applicable / incomplete ----------------------------

def test_not_applicable_is_ok_with_message():
    env = _env("not_applicable")
    assert env["status"] == "ok" and env["outcome"] == "not_applicable"
    assert env["findings"] == [] and env["counts"] == {}
    assert "tinytest" in env["messages"][0]
    assert "not applicable" in env["text"]


def test_incomplete_is_warn_with_the_reason():
    env = _env("incomplete")
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert any("JUnit XML" in m for m in env["messages"])
    assert "not measured" in env["text"]


def test_incomplete_without_a_message_still_says_why():
    env = _crantests.interpret({"outcome": "incomplete"})
    assert env["status"] == "warn" and env["messages"]


def test_engine_missing_is_carried_and_warns():
    env = _env("engine_missing")
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert env["engine_missing"] == ["testthat"]


# --- interpret: fail closed on malformed results -----------------------

def test_null_count_is_malformed_not_ok():
    env = _env("null_count")
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert "files_run" in env["messages"][0]


@pytest.mark.parametrize("patch", [
    {"outcome": "mystery"},
    {"outcome": None},
    {"files_present": "3"},
    {"files_present": -1},
    {"files_run": True},
    {"files_run": 1.5},
    {"tests_run": None},
    {"files_filtered": None},
    {"files_filtered": "test-a.R"},
    {"files_filtered": [1, 2]},
    {"files_all_skipped": [None]},
    {"elapsed_seconds": "1"},
    {"elapsed_seconds": -1},
    {"elapsed_seconds": float("nan")},
    {"no_test_check": "false"},
    {"messages": "x"},
    {"engine_missing": [1]},
])
def test_wrong_shapes_fail_closed(patch):
    good = json.loads(_stdout("measured_all_ran").splitlines()[-1].split(" ", 1)[1])
    good.update(patch)
    env = _crantests.interpret(good)
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert env["messages"]


@pytest.mark.parametrize("missing", [
    "files_present", "files_run", "tests_run", "tests_skipped", "tests_failed",
    "files_filtered", "files_all_skipped", "elapsed_seconds", "no_test_check"])
def test_measured_missing_a_field_fails_closed(missing):
    good = json.loads(_stdout("measured_all_ran").splitlines()[-1].split(" ", 1)[1])
    del good[missing]
    env = _crantests.interpret(good)
    assert env["status"] == "warn" and env["outcome"] == "incomplete"


@pytest.mark.parametrize("not_a_dict", [None, [], "x", 3])
def test_interpret_rejects_non_dict(not_a_dict):
    env = _crantests.interpret(not_a_dict)
    assert env["status"] == "warn" and env["outcome"] == "incomplete"


def test_whole_float_counts_from_r_are_accepted():
    env = _crantests.interpret({
        "outcome": "measured", "files_present": 3.0, "files_run": 3.0,
        "files_filtered": [], "files_all_skipped": [], "tests_run": 6.0,
        "tests_skipped": 0.0, "tests_failed": 0.0, "elapsed_seconds": 2,
        "no_test_check": False, "messages": [], "engine_missing": []})
    assert env["status"] == "ok" and env["counts"]["files_run"] == 3


# --- text line ---------------------------------------------------------

def test_text_line_format_with_filtered_files():
    text = _env("filtered_two")["text"]
    assert text.startswith(
        "CRAN-mode tests: 3 of 5 files ran (2 filtered out by tests/testthat.R), "
        "1 of 6 tests skipped, 8.3 s")


def test_text_line_without_filtered_files_drops_the_parenthetical():
    text = _env("measured_all_ran")["text"]
    assert text.startswith("CRAN-mode tests: 3 of 3 files ran, 0 of 6 tests skipped, 1.2 s")
    assert "filtered out" not in text


def test_text_labels_the_time_as_local_and_builder_speed_unreproducible():
    for name in ("measured_all_ran", "measured_filtered", "all_skipped"):
        text = _env(name)["text"]
        assert "local" in text
        assert "builder speed is not reproducible here" in text


@pytest.mark.parametrize("name", [
    "measured_all_ran", "measured_filtered", "all_skipped", "none_ran",
    "no_test_check", "not_applicable", "incomplete", "engine_missing",
    "many_filtered", "failed_tests"])
def test_no_hard_coded_medfit_figures_in_output(name):
    env = _env(name)
    blob = json.dumps(env).lower()
    for needle in ("medfit", "780", "803"):
        assert needle not in blob


def test_text_is_the_first_message_for_a_measured_run():
    env = _env("measured_filtered")
    assert env["messages"][0] == env["text"]


# --- status invariant over every fixture --------------------------------

ALL = sorted(p.stem for p in RESULTS.glob("*.txt"))


@pytest.mark.parametrize("name", ALL)
def test_status_is_ok_or_warn_and_ok_needs_a_clean_measurement(name):
    result, _problem = _crantests.parse_line(_stdout(name))
    env = _crantests.interpret(result) if result is not None else None
    if env is None:
        return  # run() turns an unparsable line into warn (tested below)
    assert env["status"] in ("ok", "warn")
    assert set(env) >= {"kind", "status", "outcome", "counts", "findings",
                        "messages", "engine_missing", "text"}
    if env["status"] == "ok":
        assert env["outcome"] in ("measured", "not_applicable")
        if env["outcome"] == "measured":
            assert env["findings"] == []
            c = env["counts"]
            assert c["files_filtered"] == 0 and c["files_all_skipped"] == 0
            assert not (c["files_present"] > 0 and c["files_run"] == 0)


# --- run(): fake Rscript on PATH ----------------------------------------

@pytest.fixture
def fake_r(tmp_path, monkeypatch):
    """A fake `Rscript` whose stdout/exit code the test controls; no real R."""
    bindir = tmp_path / "bin"
    bindir.mkdir()
    script = bindir / "Rscript"
    script.write_text(
        '#!/bin/sh\n'
        'if [ -n "$FAKE_ARGS_FILE" ]; then echo "$@" > "$FAKE_ARGS_FILE"; fi\n'
        'if [ -n "$FAKE_PIDFILE" ]; then sleep 60 & echo $! > "$FAKE_PIDFILE"; wait; fi\n'
        'if [ -n "$FAKE_STDOUT" ]; then cat "$FAKE_STDOUT"; fi\n'
        'if [ -n "$FAKE_STDERR" ]; then echo "$FAKE_STDERR" >&2; fi\n'
        'exit "${FAKE_EXIT:-0}"\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    fake_script = tmp_path / "cran-tests.R"
    fake_script.write_text("# stand-in\n")
    monkeypatch.setattr(_crantests, "_SCRIPT", fake_script)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}/usr/bin{os.pathsep}/bin")
    for var in ("FAKE_ARGS_FILE", "FAKE_PIDFILE", "FAKE_STDOUT", "FAKE_STDERR", "FAKE_EXIT"):
        monkeypatch.delenv(var, raising=False)
    pkg = tmp_path / "pkg"
    (pkg / "tests").mkdir(parents=True)
    return pkg, monkeypatch


def _feed(monkeypatch, name, exit_code=0):
    monkeypatch.setenv("FAKE_STDOUT", str(RESULTS / f"{name}.txt"))
    monkeypatch.setenv("FAKE_EXIT", str(exit_code))


def test_run_passes_vanilla_script_and_absolute_package_dir(fake_r, tmp_path):
    pkg, mp = fake_r
    args = tmp_path / "args.txt"
    mp.setenv("FAKE_ARGS_FILE", str(args))
    _feed(mp, "measured_all_ran")
    env = _crantests.run(str(pkg))
    argv = args.read_text().split()
    assert argv[0] == "--vanilla"
    assert argv[1] == str(_crantests._SCRIPT)
    assert argv[2] == str(pkg.resolve())
    assert env["status"] == "ok" and env["outcome"] == "measured"


def test_run_measured_with_filtered_files(fake_r):
    pkg, mp = fake_r
    _feed(mp, "measured_filtered")
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and _kinds(env) == ["files_filtered"]


def test_run_accepts_exit_1_for_a_measured_run_with_failing_tests(fake_r):
    pkg, mp = fake_r
    _feed(mp, "failed_tests", exit_code=1)
    env = _crantests.run(str(pkg))
    assert env["outcome"] == "measured" and env["counts"]["tests_failed"] == 2


def test_run_incomplete_fixture_with_exit_2(fake_r):
    pkg, mp = fake_r
    _feed(mp, "incomplete", exit_code=2)
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert any("JUnit XML" in m for m in env["messages"])


def test_run_not_applicable_from_the_script(fake_r):
    pkg, mp = fake_r
    _feed(mp, "not_applicable")
    env = _crantests.run(str(pkg))
    assert env["status"] == "ok" and env["outcome"] == "not_applicable"


@pytest.mark.parametrize("name", ["no_result_line", "malformed_json"])
def test_run_without_a_usable_line_is_warn_never_ok(fake_r, name):
    pkg, mp = fake_r
    _feed(mp, name, exit_code=0)
    mp.setenv("FAKE_STDERR", "Error in loadNamespace(x)")
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert "no valid result" in env["messages"][0]
    assert any("loadNamespace" in m for m in env["messages"])


def test_run_nonzero_exit_without_a_line_is_warn(fake_r):
    pkg, mp = fake_r
    mp.setenv("FAKE_EXIT", "7")
    mp.setenv("FAKE_STDERR", "boom")
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and "exit 7" in env["messages"][0]
    assert "boom" in " ".join(env["messages"])


def test_run_measured_line_with_the_could_not_measure_exit_is_warn(fake_r):
    pkg, mp = fake_r
    _feed(mp, "measured_all_ran", exit_code=2)
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert "exited 2" in env["messages"][0]


def test_run_timeout_is_warn_and_kills_the_children(fake_r, tmp_path):
    pkg, mp = fake_r
    pidfile = tmp_path / "child.pid"
    mp.setenv("FAKE_PIDFILE", str(pidfile))
    t0 = time.monotonic()
    env = _crantests.run(str(pkg), timeout=1)
    assert time.monotonic() - t0 < 30
    assert env["status"] == "warn" and env["outcome"] == "incomplete"
    assert "timed out after 1 s" in env["messages"][0]
    child = int(pidfile.read_text().strip())
    for _ in range(50):
        try:
            os.kill(child, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        os.kill(child, 9)
        pytest.fail("the timed-out run left its child process running")


def test_run_rscript_missing_is_warn_with_engine_missing(tmp_path, monkeypatch):
    pkg = tmp_path / "pkg"
    (pkg / "tests").mkdir(parents=True)
    empty = tmp_path / "empty"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and env["engine_missing"] == ["R"]


def test_run_script_file_missing_is_warn(fake_r, tmp_path):
    pkg, mp = fake_r
    mp.setattr(_crantests, "_SCRIPT", tmp_path / "nope.R")
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and "script missing" in env["messages"][0]


def test_run_oserror_is_warn(fake_r):
    pkg, mp = fake_r

    def boom(*a, **k):
        raise OSError("exec format error")
    mp.setattr(_crantests.subprocess, "Popen", boom)
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn" and "exec format error" in env["messages"][0]


def test_run_without_a_tests_directory_is_not_applicable_without_r(tmp_path, monkeypatch):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    monkeypatch.setenv("PATH", str(tmp_path))  # no Rscript at all
    env = _crantests.run(str(pkg))
    assert env["status"] == "ok" and env["outcome"] == "not_applicable"
    assert env["engine_missing"] == []


def test_run_never_raises_on_a_missing_path(tmp_path):
    env = _crantests.run(str(tmp_path / "does-not-exist"))
    assert env["status"] in ("ok", "warn")


def test_run_passes_the_callers_environment_through(fake_r, tmp_path):
    """NOT_CRAN removal is the R script's job (it owns the child env); this side
    must not rewrite the environment the script receives."""
    pkg, mp = fake_r
    mp.setenv("NOT_CRAN", "true")
    bindir = Path(os.environ["PATH"].split(os.pathsep)[0])
    (bindir / "Rscript").write_text(
        '#!/bin/sh\necho "$NOT_CRAN" > "$FAKE_ARGS_FILE"\nexit 0\n')
    out = tmp_path / "env.txt"
    mp.setenv("FAKE_ARGS_FILE", str(out))
    _crantests.run(str(pkg))
    assert out.read_text().strip() == "true"


# --- review follow-ups -------------------------------------------------------

def test_files_that_are_neither_run_nor_filtered_warn_as_unaccounted():
    env = _crantests.interpret({
        "outcome": "measured", "files_present": 10, "files_run": 7,
        "files_filtered": [], "files_all_skipped": [], "tests_run": 14,
        "tests_skipped": 0, "tests_failed": 0, "elapsed_seconds": 1.0,
        "no_test_check": False, "messages": [], "engine_missing": []})
    assert env["status"] == "warn" and _kinds(env) == ["unaccounted_files"]
    assert env["findings"][0]["count"] == 3


@pytest.mark.parametrize("name", ["measured_all_ran", "measured_filtered", "filtered_two",
                                  "all_skipped", "many_filtered"])
def test_consistent_fixtures_have_no_unaccounted_finding(name):
    assert "unaccounted_files" not in _kinds(_env(name))


def test_silent_failure_adds_no_empty_message(fake_r):
    pkg, _mp = fake_r
    env = _crantests.run(str(pkg))
    assert env["status"] == "warn"
    assert all(m.strip() for m in env["messages"])
