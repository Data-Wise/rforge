"""Regression tests for #162: static scan, advisory integration, and real R."""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from lib import _locale, rcmd

FIXTURES = Path(__file__).parent / "fixtures" / "locale"


def _fixture(tmp_path, name):
    (tmp_path / "DESCRIPTION").write_text(
        "Package: localefixture\nVersion: 0.0.1\nTitle: Locale Fixture\n"
        "Description: Regression fixture.\nLicense: MIT\nEncoding: UTF-8\n"
        "Suggests: testthat\nConfig/testthat/edition: 3\n", encoding="utf-8")
    (tmp_path / "NAMESPACE").write_text("", encoding="utf-8")
    (tmp_path / "R").mkdir()
    (tmp_path / "R" / "dummy.R").write_text("dummy <- function() 1\n", encoding="utf-8")
    directory = tmp_path / "tests" / "testthat"
    directory.mkdir(parents=True)
    shutil.copyfile(FIXTURES / (name + ".R"), directory / "test-locale.R")
    return tmp_path


@pytest.mark.parametrize("name,outcome,label", [
    ("unguarded", "fail", "unguarded"),
    ("commented", "fail", "unguarded"),
    ("guarded", "pass", "guarded"),
])
def test_scan_fixture(tmp_path, name, outcome, label):
    result = _locale.scan(_fixture(tmp_path, name))
    assert result["outcome"] == outcome
    assert result["findings"][0]["classification"] == label
    assert result["status"] == ("warn" if outcome == "fail" else "ok")


@pytest.mark.parametrize("source,label,risk", [
    ('# Sys.setlocale("LC_COLLATE", "C")\nexpect_true(TRUE)', None, None),
    ('x <- "skip_if(collation_is_c())"; Sys.setlocale("LC_COLLATE", "C")',
     "unguarded", "locale-change"),
    ('x <- r"(skip_if(collation_is_c()) # fake guard)"\nwithr::local_collate("C")',
     "unguarded", "locale-change"),
    ('Sys.setlocale("LC_COLLATE", "C") # skip_if(collation_is_c())',
     "unguarded", "locale-change"),
    ('withr::local_locale(c(LC_COLLATE = "C"))', "unguarded", "locale-change"),
    ('Sys.setenv(\n"LC_COLLATE" = "C")', "unguarded", "locale-change"),
    ('expect_identical(order(c("é", "B")), c(2L, 1L))',
     "unguarded", "possible-text-sorting"),
    ('# rforge: locale-exempt: invariant across locales\nsort(c(1, 2))',
     "exempt", "possible-text-sorting"),
    ('skip_if_not(!collation_is_c()); withr::with_collate("C", foo())',
     "guarded", "locale-change"),
    ('x <- "# rforge: locale-exempt: fake"; Sys.setlocale("LC_COLLATE", "C")',
     "unguarded", "locale-change"),
    ('skip_if(collation_is_c() == FALSE); Sys.setlocale("LC_COLLATE", "C")',
     "unguarded", "locale-change"),
    ('skip_if(collation_is_c() && FALSE); Sys.setlocale("LC_COLLATE", "C")',
     "unguarded", "locale-change"),
    ('skip_if_not(!collation_is_c() || TRUE); Sys.setlocale("LC_COLLATE", "C")',
     "unguarded", "locale-change"),
])
def test_scan_lexical_controls(tmp_path, source, label, risk):
    pkg = _fixture(tmp_path, "guarded")
    (pkg / "tests/testthat/test-locale.R").write_text(source, encoding="utf-8")
    result = _locale.scan(pkg)
    if label is None:
        assert result["findings"] == []
    else:
        assert result["findings"][0]["classification"] == label
        assert result["findings"][0]["risk"] == risk


def test_no_tests_is_not_applicable(tmp_path):
    assert _locale.scan(tmp_path)["outcome"] == "not_applicable"
    assert _locale.emulate(tmp_path)["outcome"] == "not_applicable"


def test_missing_r_is_not_a_pass(tmp_path, monkeypatch):
    pkg = _fixture(tmp_path, "guarded")
    monkeypatch.setattr(_locale.shutil, "which", lambda _: None)
    result = _locale.emulate(pkg)
    assert result["status"] == "warn"
    assert result["outcome"] == "incomplete"
    assert result["engine_missing"] == ["R"]


def test_subprocess_preserves_utf8_and_reports_failure(tmp_path, monkeypatch):
    pkg = _fixture(tmp_path, "unguarded")
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.setenv("LC_CTYPE", "en_US.UTF-8")
    monkeypatch.setattr(_locale.shutil, "which", lambda _: "Rscript")

    def fake_run(args, **kwargs):
        assert "LC_ALL" not in kwargs["env"]
        assert kwargs["env"]["LC_COLLATE"] == "C"
        assert kwargs["env"]["LC_CTYPE"] == "en_US.UTF-8"
        assert kwargs["encoding"] == "utf-8"
        assert args[1] == "--vanilla"
        result = {"outcome": "fail", "messages": ["FAILED café"],
                  "findings": [{"file": "test-locale.R", "test": "café"}]}
        return subprocess.CompletedProcess(args, 1,
            stdout="progress\nRFORGE_LOCALE_RESULT " + json.dumps(result, ensure_ascii=False),
            stderr="")

    monkeypatch.setattr(_locale.subprocess, "run", fake_run)
    env = _locale.emulate(pkg)
    assert env["outcome"] == "fail"
    assert env["messages"] == ["FAILED café"]
    assert env["exit_status"] == 1


def test_incomplete_emulator_output_never_passes(tmp_path, monkeypatch):
    pkg = _fixture(tmp_path, "guarded")
    monkeypatch.setattr(_locale.shutil, "which", lambda _: "Rscript")
    monkeypatch.setattr(_locale.subprocess, "run",
                        lambda *a, **kw: subprocess.CompletedProcess(a, 0, stdout="", stderr=""))
    assert _locale.emulate(pkg)["outcome"] == "incomplete"


def test_cran_prep_locale_advisory(tmp_path, monkeypatch):
    pkg = _fixture(tmp_path, "commented")
    monkeypatch.setattr(rcmd, "run", lambda kind, *a, **kw: {
        "kind": kind, "status": "ok", "check": {"notes_classified": []}})
    monkeypatch.setattr(_locale, "emulate", lambda path: _locale._envelope(
        "locale-emul", "fail", messages=["FAILED planted defect"]))
    result = rcmd._run_cran_prep(str(pkg), no_revdep=True, strict=False)
    rows = {row["kind"]: row for row in result["stages"]}
    assert rows["locale-use"]["outcome"] == rows["locale-emul"]["outcome"] == "fail"
    assert result["status"] == "ready"
    assert result["blockers"] == []
    assert any("FAILED planted defect" in m for m in result["messages"])
    assert any("unguarded" in m for m in result["messages"])


@pytest.mark.skipif(not os.environ.get("RFORGE_E2E"),
                    reason="set RFORGE_E2E=1 to run the real-R locale regression")
@pytest.mark.parametrize("name,outcome", [
    ("unguarded", "fail"), ("commented", "fail"), ("guarded", "pass"),
])
def test_real_r_ignored_locale(tmp_path, monkeypatch, name, outcome):
    # Opt-in means missing R/engines must FAIL this test, not silently skip.
    monkeypatch.setenv("LC_ALL", "C")
    env = _locale.emulate(_fixture(tmp_path, name))
    assert env["outcome"] == outcome, env
    assert env["locale"]["collate"] == "C"
    assert env["locale"]["utf8"] is True
    if outcome == "fail":
        assert env["counts"]["failed"] == 1
        assert "planted defect" in env["findings"][0]["test"]
    else:
        assert env["counts"]["failed"] == 0
        assert env["counts"]["skipped"] == 1
        assert env["counts"]["passed"] == 1


def test_target_filter_is_forwarded(tmp_path, monkeypatch):
    pkg = _fixture(tmp_path, "guarded")
    monkeypatch.setattr(_locale.shutil, "which", lambda _: "Rscript")
    def fake_run(args, **kwargs):
        assert args[-1] == "^sem-product-token$"
        return subprocess.CompletedProcess(args, 2,
            stdout='RFORGE_LOCALE_RESULT {"outcome":"incomplete","messages":["No results"]}',
            stderr="")
    monkeypatch.setattr(_locale.subprocess, "run", fake_run)
    assert _locale.emulate(pkg, test_filter="^sem-product-token$")["outcome"] == "incomplete"


@pytest.mark.skipif(not os.environ.get("RFORGE_MEDFIT_SMOKE"),
                    reason="set RFORGE_MEDFIT_SMOKE to a directory containing the two pinned medfit sources")
@pytest.mark.parametrize("release,outcome,classification", [
    ("v0.21.3", "fail", "unguarded"), ("v0.22.2", "pass", "guarded"),
])
def test_historical_medfit_locale_regression(release, outcome, classification):
    # Use the actual historical package and original test file, not a copy of
    # the assertion or an independently written stand-in.
    path = Path(os.environ["RFORGE_MEDFIT_SMOKE"]) / release
    assert (path / "DESCRIPTION").is_file(), path
    static = _locale.scan(path)
    row = next(f for f in static["findings"] if f["file"] == "test-sem-product-token.R")
    assert row["classification"] == classification, row
    env = _locale.emulate(path, test_filter="^sem-product-token$")
    assert env["outcome"] == outcome, env
    assert env["locale"]["utf8"] is True
    assert env["counts"]["passed"] > 0, env
    if outcome == "fail":
        assert env["counts"]["failed"] == 1, env
        assert env["findings"][0]["file"] == "test-sem-product-token.R"
        assert "sorting in the session locale instead of C" in env["findings"][0]["test"]
    else:
        assert env["counts"]["failed"] == 0, env
        assert env["counts"]["skipped"] >= 1, env
