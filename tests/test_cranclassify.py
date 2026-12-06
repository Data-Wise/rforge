"""#160: failure classification and slow-builder flag for /rforge:r:cran-status (lib/_cranclassify.py)."""
from __future__ import annotations

import copy

import pytest

from lib import _cranclassify as cc


def _row(flavor, status="OK", *, os_type="Linux", t_check=100.0, checks=None, **extra):
    row = {"flavor": flavor, "version": "0.2.0", "status": status, "flags": "",
           "t_install": 10.0, "t_check": t_check, "t_total": None, "log_url": "",
           "os_type": os_type}
    if checks is not None:
        row["checks"] = checks
    row.update(extra)
    return row


# --- classify -------------------------------------------------------------

@pytest.mark.parametrize("name, output, expected", [
    ("tests", "Running 'testthat.R'\n", "tests"),
    ("running tests for arch 'x64' ...", "", "tests"),
    ("whether package can be installed", "Installation failed.\nSee log.", "install"),
    ("checking whether package 'medfit' can be installed ...", "", "install"),
    ("examples", "Running examples in 'medfit-Ex.R' failed", "examples"),
    ("running examples ...", "", "examples"),
    ("re-building of vignette outputs", "Error(s) in re-building vignettes", "vignettes"),
    ("running R code from vignettes", "", "vignettes"),
])
def test_classify_maps_known_check_names(name, output, expected):
    assert cc.classify(name, output) == expected


@pytest.mark.parametrize("name, expected", [
    ("examples with --run-donttest", "examples"),
    ("package vignettes in 'inst/doc'", "vignettes"),
    ("checking\xa0tests ...", "tests"),
    ("for unstated dependencies in examples", "other"),
])
def test_classify_prefix_and_whitespace_edges(name, expected):
    assert cc.classify(name) == expected


def test_classify_install_from_output_when_name_differs():
    assert cc.classify("package dependencies", "Installation failed.\n") == "install"


def test_classify_unknown_name_is_other():
    assert cc.classify("Rd cross-references") == "other"
    assert cc.classify("for unstated dependencies in 'tests'") == "other"


@pytest.mark.parametrize("name", ["", "   ", None, 42])
def test_classify_empty_or_none_is_unclassified(name):
    assert cc.classify(name) == "unclassified"
    assert cc.classify(name, "Installation failed.") == "unclassified"


def test_classify_never_returns_ok():
    for name in ("tests", "whatever", "", None):
        assert cc.classify(name) in cc.CLASSES
        assert cc.classify(name) != "ok"


# --- classify_row ---------------------------------------------------------

def test_classify_row_failing_tests_row():
    row = _row("r-release-macos-x86_64", "ERROR", os_type="macOS", checks=[
        {"check": "tests", "result": "ERROR", "output": "Running 'testthat.R' [12s/15s]"}])
    assert cc.classify_row(row)["class"] == "tests"


def test_classify_row_install_failure_row():
    row = _row("r-devel-linux-x86_64-debian-gcc", "ERROR", checks=[
        {"check": "whether package can be installed", "result": "ERROR",
         "output": "Installation failed.\nSee '/home/hornik/...' for details."}])
    assert cc.classify_row(row)["class"] == "install"


def test_classify_row_picks_worst_failing_entry():
    row = _row("r-devel-windows-x86_64", "FAIL", checks=[
        {"check": "Rd files", "result": "NOTE", "output": ""},
        {"check": "examples", "result": "ERROR", "output": ""},
        {"check": "tests", "result": "FAIL", "output": ""}])
    assert cc.classify_row(row)["class"] == "tests"


def test_classify_row_first_failing_entry_breaks_ties():
    row = _row("r-devel-windows-x86_64", "ERROR", checks=[
        {"check": "examples", "result": "ERROR", "output": ""},
        {"check": "tests", "result": "ERROR", "output": ""}])
    assert cc.classify_row(row)["class"] == "examples"


def test_classify_row_passes_over_unnamed_failing_entry():
    row = _row("r-devel-windows-x86_64", "ERROR", checks=[
        {"check": "", "result": "FAIL", "output": ""},
        {"check": "tests", "result": "ERROR", "output": ""}])
    assert cc.classify_row(row)["class"] == "tests"


def test_classify_row_non_dict_row_fails_closed():
    assert cc.classify_row(None) == {"class": "unclassified"}


@pytest.mark.parametrize("checks", [None, [], "garbage", [None, "x"],
                                    [{"check": "Rd files", "result": "NOTE", "output": ""}],
                                    [{"check": "", "result": "ERROR", "output": ""}]])
def test_classify_row_failing_without_parsable_checks_is_unclassified(checks):
    row = _row("r-release-macos-arm64", "ERROR", os_type="macOS", checks=checks)
    if checks is None:
        row.pop("checks", None)
    classified = cc.classify_row(row)
    assert classified["class"] == "unclassified"
    assert classified["class"] != "ok"


@pytest.mark.parametrize("status", ["OK", "NOTE", "WARN"])
def test_classify_row_non_failing_row_has_no_class(status):
    row = _row("r-release-linux-x86_64", status, checks=[
        {"check": "Rd files", "result": "NOTE", "output": ""}], **{"class": "tests"})
    assert "class" not in cc.classify_row(row)


@pytest.mark.parametrize("status", [None, "", "BROKEN"])
def test_classify_row_unknown_status_fails_closed(status):
    row = _row("r-oldrel-windows-x86_64", status)
    assert cc.classify_row(row)["class"] == "unclassified"


def test_classify_row_does_not_mutate_input():
    row = _row("r-release-macos-x86_64", "ERROR", os_type="macOS", checks=[
        {"check": "tests", "result": "ERROR", "output": ""}])
    before = copy.deepcopy(row)
    out = cc.classify_row(row)
    assert row == before
    assert out is not row
    out["checks"].append({"check": "examples", "result": "ERROR", "output": ""})
    out["checks"][0]["class"] = "tests"
    assert row == before


# --- slow_flags -----------------------------------------------------------

def test_slow_flags_medfit_shape():
    rows = [
        _row("r-release-macos-x86_64", os_type="macOS", t_check=877.0),
        _row("r-oldrel-macos-x86_64", os_type="macOS", t_check=852.0),
        _row("r-release-macos-arm64", os_type="macOS", t_check=93.0),
        _row("r-oldrel-macos-arm64", os_type="macOS", t_check=102.0),
        _row("r-devel-linux-x86_64-debian-clang", os_type="Linux", t_check=453.0),
        _row("r-devel-linux-x86_64-debian-gcc", os_type="Linux", t_check=292.0),
        _row("r-devel-linux-x86_64-fedora-clang", os_type="Linux", t_check=426.0),
        _row("r-devel-linux-x86_64-fedora-gcc", os_type="Linux", t_check=428.0),
    ]
    assert cc.slow_flags(rows) == {"r-release-macos-x86_64", "r-oldrel-macos-x86_64"}


def test_slow_flags_linux_spread_flags_none():
    rows = [_row(f"linux-{t}", os_type="Linux", t_check=t) for t in (453.0, 292.0, 426.0, 428.0)]
    assert cc.slow_flags(rows) == set()


def test_slow_flags_skips_rows_without_t_check():
    rows = [
        _row("mac-a", os_type="macOS", t_check=None),
        _row("mac-b", os_type="macOS", t_check=400.0),
        _row("mac-c", os_type="macOS", t_check=100.0),
        _row("mac-d", os_type="macOS", t_check="n/a"),
        _row("mac-e", os_type="macOS", t_check=True),
        _row("mac-f", os_type="macOS", t_check=float("nan")),
    ]
    assert cc.slow_flags(rows) == {"mac-b"}


def test_slow_flags_lone_row_never_flagged():
    rows = [_row("win-only", os_type="Windows", t_check=5000.0),
            _row("linux-a", os_type="Linux", t_check=10.0),
            _row("linux-b", os_type="Linux", t_check=None)]
    assert cc.slow_flags(rows) == set()


def test_slow_flags_zero_minimum_never_divides():
    rows = [_row("lin-a", t_check=0.0), _row("lin-b", t_check=500.0)]
    assert cc.slow_flags(rows) == set()


def test_slow_flags_nonpositive_time_does_not_hide_group():
    rows = [_row("mac-zero", os_type="macOS", t_check=0.0),
            _row("mac-neg", os_type="macOS", t_check=-1.0),
            _row("mac-arm", os_type="macOS", t_check=93.0),
            _row("mac-x86", os_type="macOS", t_check=877.0)]
    assert cc.slow_flags(rows) == {"mac-x86"}


def test_slow_flags_skips_not_rechecked_rows():
    rows = [_row("win-stale", os_type="Windows", t_check=50.0, state="not-rechecked"),
            _row("win-a", os_type="Windows", t_check=220.0),
            _row("win-b", os_type="Windows", t_check=230.0)]
    assert cc.slow_flags(rows) == set()


def test_slow_flags_skips_rows_without_os_type():
    rows = [_row("x", os_type=None, t_check=10.0), _row("y", os_type=None, t_check=900.0)]
    assert cc.slow_flags(rows) == set()


def test_slow_factor_constant():
    assert cc.SLOW_FACTOR == 4.0
    rows = [_row("a", t_check=100.0), _row("b", t_check=400.0), _row("c", t_check=399.9)]
    assert cc.slow_flags(rows) == {"b"}
