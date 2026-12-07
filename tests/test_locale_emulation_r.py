"""Real-R regression: a locale emulation run where every test skips must not pass (issue #162).

Skips are not passes: with no passing test the emulated collation was never exercised, so the
result is incomplete (a warn), never ok. Needs Rscript with testthat and pkgload; skips with a
reason otherwise. Runs in the real-r-tests CI job.
"""
import shutil
import subprocess
from pathlib import Path

import pytest

from lib import _locale


def _skip_reason():
    if not shutil.which("Rscript"):
        return "Rscript not available"
    probe = subprocess.run(
        ["Rscript", "--vanilla", "-e",
         'quit(status = !all(vapply(c("testthat", "pkgload", "jsonlite"), '
         "requireNamespace, logical(1), quietly = TRUE)))"],
        capture_output=True, text=True)
    return None if probe.returncode == 0 else "testthat, pkgload or jsonlite not installed"


pytestmark = pytest.mark.skipif(_skip_reason() is not None, reason=_skip_reason() or "")


def _package(root: Path, body: str) -> Path:
    (root / "DESCRIPTION").write_text(
        "Package: skipfixture\nVersion: 0.0.1\nTitle: Skip Fixture\n"
        "Description: Regression fixture.\nLicense: MIT\nEncoding: UTF-8\n"
        "Suggests: testthat\nConfig/testthat/edition: 3\n", encoding="utf-8")
    (root / "NAMESPACE").write_text("", encoding="utf-8")
    (root / "R").mkdir()
    (root / "R" / "dummy.R").write_text("dummy <- function() 1\n", encoding="utf-8")
    tests = root / "tests" / "testthat"
    tests.mkdir(parents=True)
    (tests / "test-skip.R").write_text(body, encoding="utf-8")
    return root


def test_every_test_skipped_is_incomplete_not_pass(tmp_path):
    pkg = _package(tmp_path, 'test_that("only", {\n  skip("nothing runs")\n  expect_true(TRUE)\n})\n')
    env = _locale.emulate(pkg, timeout=300)
    assert env["outcome"] == "incomplete", env
    assert env["status"] == "warn"
    assert env["counts"]["passed"] == 0 and env["counts"]["skipped"] == 1
    assert any("every test skipped" in m for m in env["messages"])


def test_one_passing_test_still_passes(tmp_path):
    pkg = _package(tmp_path, 'test_that("skips", {\n  skip("no")\n})\n'
                             'test_that("runs", {\n  expect_true(TRUE)\n})\n')
    env = _locale.emulate(pkg, timeout=300)
    assert env["outcome"] == "pass", env
    assert env["counts"]["passed"] == 1 and env["counts"]["skipped"] == 1
