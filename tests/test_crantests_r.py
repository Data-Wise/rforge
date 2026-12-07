"""Real-R tests for lib/r/cran-tests.R (issue #163).

Every test runs the script through a subprocess on a COPY of the committed fixture
package (tests/fixtures/cran_tests/pkg) in tmp_path; the committed fixture is never
edited in place and no real package is touched. The module skips cleanly, with a
reason, when Rscript or one of the engines (testthat, pkgbuild, jsonlite, xml2) is
missing.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "lib" / "r" / "cran-tests.R"
FIXTURE = REPO / "tests" / "fixtures" / "cran_tests" / "pkg"
LINE_PREFIX = "RFORGE_CRANTESTS_RESULT "
ENGINES = ("testthat", "pkgbuild", "jsonlite", "xml2")

INT_KEYS = {"files_present", "files_run", "tests_run", "tests_skipped", "tests_failed"}
LIST_KEYS = {"files_filtered", "files_all_skipped", "messages", "engine_missing"}
ALL_KEYS = INT_KEYS | LIST_KEYS | {"outcome", "elapsed_seconds", "no_test_check", "driver_error"}


def _skip_reason() -> str | None:
    rscript = shutil.which("Rscript")
    if rscript is None:
        return "Rscript not on PATH"
    expr = "cat(vapply(c(%s), requireNamespace, logical(1), quietly = TRUE))" % ", ".join(
        f'"{p}"' for p in ENGINES
    )
    try:
        out = subprocess.run(
            [rscript, "--vanilla", "-e", expr], capture_output=True, text=True, timeout=120
        ).stdout
    except (OSError, subprocess.SubprocessError) as exc:  # pragma: no cover
        return f"Rscript not runnable: {exc}"
    flags = out.split()
    missing = [p for p, ok in zip(ENGINES, flags) if ok != "TRUE"]
    if len(flags) != len(ENGINES):
        return "could not probe R engines"
    if missing:
        return "missing R engines: " + ", ".join(missing)
    return None


_REASON = _skip_reason()
pytestmark = pytest.mark.skipif(_REASON is not None, reason=_REASON or "")


def _hash_tree(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*")):
        digest.update(str(path.relative_to(root)).encode())
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def _run(pkg: Path, *, env_extra: dict[str, str] | None = None, timeout_s: int = 600):
    env = {k: v for k, v in os.environ.items() if k not in ("NOT_CRAN", "CI", "PYTEST_ADDOPTS")}
    env.update(env_extra or {})
    proc = subprocess.run(
        ["Rscript", "--vanilla", str(SCRIPT), str(pkg)],
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout_s,
    )
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert lines, f"no stdout; stderr: {proc.stderr[-500:]}"
    assert lines[-1].startswith(LINE_PREFIX), f"last line is not the result line: {lines[-1][:200]}"
    return proc, json.loads(lines[-1][len(LINE_PREFIX):])


@pytest.fixture()
def pkg(tmp_path: Path) -> Path:
    dest = tmp_path / "crantestsfix"
    shutil.copytree(FIXTURE, dest)
    return dest


def _set_filter(pkg: Path, regex: str) -> None:
    path = pkg / "tests" / "testthat.R"
    text = path.read_text()
    assert '"^(alpha|beta)"' in text
    path.write_text(text.replace('"^(alpha|beta)"', f'"{regex}"'))


def test_filter_of_two_files(pkg: Path) -> None:
    proc, res = _run(pkg)
    assert proc.returncode == 0
    assert res["outcome"] == "measured"
    assert res["files_present"] == 3
    assert res["files_run"] == 2
    assert res["files_filtered"] == ["gamma"]
    assert res["files_all_skipped"] == []
    # Two files, each with one skip_on_cran() test among two: skipped is the XML sum.
    assert res["tests_run"] == 4
    assert res["tests_skipped"] == 2
    assert res["tests_failed"] == 0
    assert res["no_test_check"] is False
    assert res["engine_missing"] == []


def test_result_line_is_last_and_typed(pkg: Path) -> None:
    proc, res = _run(pkg)
    assert proc.stdout.rstrip("\n").splitlines()[-1].startswith(LINE_PREFIX)
    assert set(res) == ALL_KEYS
    for key in INT_KEYS:
        assert isinstance(res[key], int) and not isinstance(res[key], bool), key
    for key in LIST_KEYS:
        assert isinstance(res[key], list), key
        assert all(isinstance(item, str) for item in res[key]), key
    assert isinstance(res["elapsed_seconds"], (int, float))
    assert isinstance(res["no_test_check"], bool)
    assert isinstance(res["driver_error"], bool)
    assert res["elapsed_seconds"] > 0


def test_removing_a_file_from_the_filter_lowers_files_run_by_one(pkg: Path) -> None:
    _, before = _run(pkg)
    _set_filter(pkg, "^alpha")
    _, after = _run(pkg)
    assert after["files_run"] == before["files_run"] - 1 == 1
    assert len(after["files_filtered"]) == len(before["files_filtered"]) + 1
    assert after["files_filtered"] == ["beta", "gamma"]
    assert after["files_present"] == before["files_present"] == 3


def test_not_cran_and_ci_in_the_calling_shell_do_not_change_the_result(pkg: Path) -> None:
    _, baseline = _run(pkg)
    _, shell = _run(pkg, env_extra={"NOT_CRAN": "true", "CI": "true"})
    for key in ("files_present", "files_run", "files_filtered", "tests_run", "tests_skipped"):
        assert shell[key] == baseline[key], key
    assert shell["files_run"] == 2
    assert shell["tests_skipped"] == 2


def test_rbuildignored_test_file_is_not_present(pkg: Path) -> None:
    (pkg / ".Rbuildignore").write_text("^tests/testthat/test-gamma\\.R$\n")
    _, res = _run(pkg)
    assert res["outcome"] == "measured"
    assert res["files_present"] == 2
    assert res["files_run"] == 2
    assert res["files_filtered"] == []


def test_all_skipped_file_is_listed(pkg: Path) -> None:
    (pkg / "tests" / "testthat" / "test-delta.R").write_text(
        'test_that("only local", {\n  skip_on_cran()\n  expect_true(TRUE)\n})\n'
    )
    _set_filter(pkg, "^(alpha|beta|delta)")
    _, res = _run(pkg)
    assert res["files_present"] == 4
    assert res["files_run"] == 3
    assert res["files_all_skipped"] == ["delta"]
    assert res["files_filtered"] == ["gamma"]
    assert res["tests_skipped"] == 3
    assert res["tests_run"] == 5


def test_top_level_skip_on_cran_file_is_run_and_all_skipped(pkg: Path) -> None:
    alpha = pkg / "tests" / "testthat" / "test-alpha.R"
    alpha.write_text("skip_on_cran()\n" + alpha.read_text())
    _, res = _run(pkg)
    assert res["outcome"] == "measured"
    assert res["files_run"] == 2
    assert res["files_filtered"] == ["gamma"]
    assert res["files_all_skipped"] == ["alpha"]
    # alpha: one top-level skip; beta: 2 testcases, 1 skipped. The suite attributes would
    # report 3 and 2 for beta here; counting testcases gives the true 3 and 2 in total.
    assert res["tests_run"] == 3
    assert res["tests_skipped"] == 2


def test_top_level_skip_after_another_file_is_still_found(pkg: Path) -> None:
    # testthat reports a top-level skip inside the PRECEDING file's suite (not an
    # "(unknown)" suite) when another file ran first: seen on medfit, where 10 selected
    # files were wrongly reported as filtered out.
    beta = pkg / "tests" / "testthat" / "test-beta.R"
    beta.write_text("skip_on_cran()\n" + beta.read_text())
    _, res = _run(pkg)
    assert res["outcome"] == "measured"
    assert res["files_run"] == 2
    assert res["files_filtered"] == ["gamma"]
    assert res["files_all_skipped"] == ["beta"]


def test_counts_are_testcases_not_blocks(pkg: Path) -> None:
    (pkg / "tests" / "testthat" / "test-alpha.R").write_text(
        'test_that("three expectations", {\n  expect_equal(1, 1)\n  expect_equal(2, 2)\n'
        "  expect_equal(3, 3)\n})\n"
    )
    _, res = _run(pkg)
    # alpha: 3 expectations, no skips; beta: 1 pass + 1 skip. Documented unit: testcases.
    assert res["tests_run"] == 5
    assert res["tests_skipped"] == 1
    assert res["files_all_skipped"] == []


def test_test_dir_driver_is_measured(pkg: Path) -> None:
    (pkg / "tests" / "testthat.R").write_text(
        'library(testthat)\nlibrary(crantestsfix)\n'
        'test_dir("testthat", package = "crantestsfix", load_package = "installed",\n'
        '         filter = "^(alpha|beta)")\n'
    )
    # CLAUDECODE would make testthat choose its LLM reporter; the child must drop it.
    proc, res = _run(pkg, env_extra={"CLAUDECODE": "1", "AGENT": "x"})
    assert proc.returncode == 0
    assert res["outcome"] == "measured"
    assert res["no_test_check"] is False
    assert res["files_run"] == 2
    assert res["files_filtered"] == ["gamma"]


def test_failing_tests_are_counted_not_errors(pkg: Path) -> None:
    (pkg / "tests" / "testthat" / "test-alpha.R").write_text(
        'test_that("fails", {\n  expect_equal(fixture_value(), 2)\n})\n'
    )
    proc, res = _run(pkg)
    assert proc.returncode == 0
    assert res["outcome"] == "measured"
    assert res["tests_failed"] == 1
    assert res["files_run"] == 2


def _unfiltered_driver(pkg: Path, trailer: str = "") -> None:
    (pkg / "tests" / "testthat.R").write_text(
        'library(testthat)\nlibrary(crantestsfix)\ntest_check("crantestsfix")\n' + trailer
    )


def test_driver_error_after_passing_tests_is_flagged(pkg: Path) -> None:
    _unfiltered_driver(pkg, 'stop("driver failed after the tests finished")\n')
    proc, res = _run(pkg)
    assert proc.returncode == 0
    assert res["outcome"] == "measured"
    assert res["tests_failed"] == 0
    assert res["files_run"] == 3
    assert res["driver_error"] is True
    assert any("although no test failed" in m for m in res["messages"])


def test_clean_unfiltered_driver_is_not_a_driver_error(pkg: Path) -> None:
    _unfiltered_driver(pkg)
    _, res = _run(pkg)
    assert res["driver_error"] is False


def test_failing_tests_are_not_a_driver_error(pkg: Path) -> None:
    (pkg / "tests" / "testthat" / "test-alpha.R").write_text(
        'test_that("fails", {\n  expect_equal(fixture_value(), 2)\n})\n'
    )
    _, res = _run(pkg)
    assert res["tests_failed"] == 1
    assert res["driver_error"] is False


def test_no_test_check_call_sets_no_test_check(pkg: Path) -> None:
    (pkg / "tests" / "testthat.R").write_text("library(crantestsfix)\ninvisible(fixture_value())\n")
    proc, res = _run(pkg)
    assert proc.returncode == 0
    assert res["outcome"] == "measured"
    assert res["no_test_check"] is True
    assert res["files_present"] == 3
    assert res["files_run"] == 0
    assert sorted(res["files_filtered"]) == ["alpha", "beta", "gamma"]
    assert res["messages"]


def test_missing_testthat_driver_sets_no_test_check(pkg: Path) -> None:
    (pkg / "tests" / "testthat.R").unlink()
    _, res = _run(pkg)
    assert res["outcome"] == "measured"
    assert res["no_test_check"] is True
    assert res["files_run"] == 0


def test_overridden_reporter_is_incomplete(pkg: Path) -> None:
    (pkg / "tests" / "testthat.R").write_text(
        'library(testthat)\nlibrary(crantestsfix)\n'
        'test_check("crantestsfix", reporter = "summary")\n'
    )
    proc, res = _run(pkg)
    assert proc.returncode == 2
    assert res["outcome"] == "incomplete"
    assert res["messages"]
    assert any("reporter" in m for m in res["messages"])
    assert res["files_run"] == 0
    assert res["no_test_check"] is False


def test_install_failure_is_incomplete(pkg: Path) -> None:
    (pkg / "R" / "broken.R").write_text("broken <- (\n")
    proc, res = _run(pkg)
    assert proc.returncode == 2
    assert res["outcome"] == "incomplete"
    assert any("INSTALL" in m for m in res["messages"])


def test_timeout_is_incomplete(pkg: Path) -> None:
    (pkg / "tests" / "testthat" / "test-slow.R").write_text(
        'test_that("slow", {\n  Sys.sleep(120)\n  expect_true(TRUE)\n})\n'
    )
    _set_filter(pkg, "^(alpha|beta|slow)")
    proc, res = _run(pkg, env_extra={"RFORGE_CRANTESTS_TIMEOUT": "20"}, timeout_s=200)
    assert proc.returncode == 2
    assert res["outcome"] == "incomplete"
    assert any("Timed out" in m for m in res["messages"])


def test_no_testthat_directory_is_not_applicable(pkg: Path) -> None:
    shutil.rmtree(pkg / "tests")
    proc, res = _run(pkg)
    assert proc.returncode == 0
    assert res["outcome"] == "not_applicable"
    assert res["files_present"] == 0
    assert res["messages"]


def test_testthat_2e_context_rename_fails_closed(pkg: Path) -> None:
    desc = pkg / "DESCRIPTION"
    desc.write_text(desc.read_text().replace("edition: 3", "edition: 2"))
    alpha = pkg / "tests" / "testthat" / "test-alpha.R"
    alpha.write_text('context("renamed context")\n' + alpha.read_text())
    proc, res = _run(pkg)
    assert proc.returncode == 2
    assert res["outcome"] == "incomplete"
    assert any("testsuite" in m for m in res["messages"])


def test_wrong_argument_count_still_emits_a_result_line() -> None:
    proc = subprocess.run(
        ["Rscript", "--vanilla", str(SCRIPT)], capture_output=True, text=True, timeout=120
    )
    assert proc.returncode == 2
    last = proc.stdout.strip().splitlines()[-1]
    assert last.startswith(LINE_PREFIX)
    assert json.loads(last[len(LINE_PREFIX):])["outcome"] == "incomplete"


def test_not_a_package_directory_is_incomplete(tmp_path: Path) -> None:
    proc, res = _run(tmp_path)
    assert proc.returncode == 2
    assert res["outcome"] == "incomplete"
    assert res["messages"]


def test_package_source_is_byte_identical_afterward(pkg: Path) -> None:
    before = _hash_tree(pkg)
    _run(pkg)
    _run(pkg, env_extra={"NOT_CRAN": "true"})
    assert _hash_tree(pkg) == before


def test_committed_fixture_is_untouched_by_the_tests() -> None:
    # Guard against a test editing the committed fixture in place.
    assert '"^(alpha|beta)"' in (FIXTURE / "tests" / "testthat.R").read_text()
    assert sorted(p.name for p in (FIXTURE / "tests" / "testthat").iterdir()) == [
        "test-alpha.R",
        "test-beta.R",
        "test-gamma.R",
    ]


if __name__ == "__main__":  # pragma: no cover
    sys.exit(pytest.main([__file__, "-q"]))
