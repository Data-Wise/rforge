"""`review --eco` (T10): bounded, containment-aware discovery and the summary (rows V19, V20, V22-V26)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import IMPL, build, edit

ROOT = Path(__file__).resolve().parents[1]
needs_non_root = pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0,
                                    reason="running as root: chmod 000 does not make a file or directory unreadable")


def two_packages(tmp_path):
    build(tmp_path / "a")
    build(tmp_path / "b")
    return tmp_path


def names(report):
    return [r["package"] for r in report["packages"]]


def plant_error(pkg: Path) -> None:
    edit(pkg, IMPL, "Do not push", "{{rforge:pkg}} Do not push")  # unsubstituted placeholder: error


@pytest.fixture()
def restore():
    """Registers paths whose permissions the test lowers; restores them at teardown."""
    saved: list[tuple[Path, int]] = []

    def lower(path: Path) -> None:
        saved.append((path, path.stat().st_mode & 0o777))
        path.chmod(0)

    yield lower
    for path, mode in reversed(saved):
        path.chmod(mode)


def test_clean_two_package_summary_is_complete_and_exits_zero(tmp_path):
    report = harness.review_eco(two_packages(tmp_path), fail_on="error")
    assert names(report) == ["a", "b"] and report["audited"] and not report["incomplete"]
    assert report["diagnostics"] == [] and report["status"] == "warn"  # only slot-unfilled warnings
    assert harness.exit_code(report) == 0


def test_v19_one_package_with_an_error_lists_both_and_exits_nonzero(tmp_path):
    two_packages(tmp_path)
    plant_error(tmp_path / "b")
    report = harness.review_eco(tmp_path, fail_on="error")
    rows = {r["package"]: r for r in report["packages"]}
    assert set(rows) == {"a", "b"} and rows["a"]["errors"] == 0 and rows["b"]["errors"] == 1
    assert report["status"] == "error" and report["max_severity"] == "error" and not report["incomplete"]
    assert harness.exit_code(report) == 1
    result = subprocess.run([sys.executable, "-m", "lib.harness", "review", str(tmp_path), "--eco", "--fail-on", "error"],
                            capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 1
    assert "package" in result.stdout and "a " in result.stdout and "b " in result.stdout
    assert "INCOMPLETE" not in result.stdout and "NOT AUDITED" not in result.stdout


@needs_non_root
def test_v20_one_unreadable_package_is_incomplete_and_the_other_is_reported(tmp_path, restore):
    two_packages(tmp_path)
    restore(tmp_path / "b" / "DESCRIPTION")
    report = harness.review_eco(tmp_path, fail_on="warn")
    assert names(report) == ["a", "b"]
    assert report["status"] == "incomplete" and report["incomplete"]
    rows = {r["package"]: r for r in report["packages"]}
    assert rows["a"]["status"] == "warn" and not rows["a"]["report"]["incomplete"]
    assert any(str(Path("b") / "DESCRIPTION") in d for d in report["diagnostics"])
    assert harness.exit_code(report) == 2


@needs_non_root
def test_v22_nested_unreadable_description_is_incomplete_exit_two(tmp_path, restore):
    two_packages(tmp_path)
    nested = tmp_path / "group" / "inner"
    build(nested)
    assert harness.exit_code(harness.review_eco(tmp_path, fail_on="warn")) == 1  # clean baseline: warnings, complete
    restore(nested / "DESCRIPTION")
    report = harness.review_eco(tmp_path, fail_on="warn")
    assert report["status"] == "incomplete"
    assert any(str(Path("group") / "inner" / "DESCRIPTION") in d for d in report["diagnostics"])
    assert harness.exit_code(report) == 2 and harness.exit_code(report, "error") == 2
    assert harness.exit_code(report, "none") == 0


@needs_non_root
def test_v22_unreadable_directory_is_a_diagnostic(tmp_path, restore):
    two_packages(tmp_path)
    (tmp_path / "locked").mkdir()
    restore(tmp_path / "locked")
    report = harness.review_eco(tmp_path, fail_on="error")
    assert report["incomplete"] and any(d.startswith("locked: directory not readable") for d in report["diagnostics"])
    assert names(report) == ["a", "b"] and harness.exit_code(report) == 2


def test_v23_directory_symlink_is_not_followed_and_marks_incomplete(tmp_path):
    outside = tmp_path / "outside"
    build(outside / "ext")
    root = tmp_path / "root"
    build(root / "a")
    os.symlink(outside, root / "linked", target_is_directory=True)
    report = harness.review_eco(root, fail_on="warn")
    assert names(report) == ["a"]  # the package behind the link is never reviewed
    assert report["status"] == "incomplete" and report["diagnostics"] == ["linked: directory symlink not followed"]
    assert harness.exit_code(report) == 2
    os.unlink(root / "linked")  # clean pair: without the link the discovery is complete
    clean = harness.review_eco(root, fail_on="error")
    assert not clean["incomplete"] and clean["diagnostics"] == []


def test_v24_empty_discovery_is_not_audited_never_none(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.txt").write_text("x\n", encoding="utf-8")
    report = harness.review_eco(tmp_path, fail_on="warn")
    assert report["status"] == "not_audited" and report["audited"] is False and report["packages"] == []
    assert harness.exit_code(report) == 2 and harness.exit_code(report, "none") == 0
    assert "NOT AUDITED" in harness.format_eco_text(report)
    assert "no harness found" not in harness.format_eco_text(report)


def test_v24_missing_root_is_not_audited(tmp_path):
    report = harness.review_eco(tmp_path / "absent", fail_on="error")
    assert report["status"] == "not_audited" and harness.exit_code(report) == 2
    assert report["diagnostics"] and "not a readable directory" in report["diagnostics"][0]


@needs_non_root
def test_v24_unreadable_root_is_not_audited(tmp_path, restore):
    root = tmp_path / "root"
    build(root / "a")
    restore(root)
    report = harness.review_eco(root, fail_on="warn")
    assert report["status"] == "not_audited" and harness.exit_code(report) == 2
    assert report["packages"] == []


def test_v25_directory_cap_with_unvisited_directories_is_incomplete(tmp_path):
    build(tmp_path / "a-pkg")  # a clean package found early
    for i in range(600):
        (tmp_path / f"d{i:03d}").mkdir()
    report = harness.review_eco(tmp_path, fail_on="warn")
    assert names(report) == ["a-pkg"] and report["status"] == "incomplete"
    assert len(report["diagnostics"]) == 1 and "directory cap (500)" in report["diagnostics"][0]
    assert harness.exit_code(report) == 2


def test_v25_exactly_at_the_cap_is_complete(tmp_path):
    build(tmp_path / "a-pkg")
    for i in range(498):  # root + a-pkg + 498 = 500 visited, none left over
        (tmp_path / f"d{i:03d}").mkdir()
    report = harness.review_eco(tmp_path, fail_on="error")
    assert report["diagnostics"] == [] and not report["incomplete"] and harness.exit_code(report) == 0


def test_v26_package_below_depth_four_is_incomplete(tmp_path):
    build(tmp_path / "a")
    build(tmp_path / "x" / "y" / "z" / "w" / "deep")  # depth 5: never visited
    report = harness.review_eco(tmp_path, fail_on="warn")
    assert names(report) == ["a"] and report["status"] == "incomplete"
    assert len(report["diagnostics"]) == 1 and "depth cap (4)" in report["diagnostics"][0]
    assert harness.exit_code(report) == 2


def test_v26_package_at_depth_four_is_found(tmp_path):
    build(tmp_path / "x" / "y" / "z" / "w")  # depth 4
    report = harness.review_eco(tmp_path, fail_on="error")
    assert names(report) == [str(Path("x") / "y" / "z" / "w")] and report["diagnostics"] == []
    assert not report["incomplete"]


def test_only_deep_package_is_not_audited_with_depth_diagnostic(tmp_path):
    build(tmp_path / "x" / "y" / "z" / "w" / "deep")
    report = harness.review_eco(tmp_path, fail_on="warn")
    assert report["status"] == "not_audited" and "depth cap (4)" in report["diagnostics"][0]
    assert harness.exit_code(report) == 2


def test_package_without_harness_under_eco_is_none_and_expect_makes_it_an_error(tmp_path):
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "DESCRIPTION").write_text("Package: p\n", encoding="utf-8")
    report = harness.review_eco(tmp_path)
    assert report["status"] == "none" and harness.exit_code(report) == 0
    expected = harness.review_eco(tmp_path, expect="core")
    assert expected["status"] == "error" and harness.exit_code(expected) == 1


def test_json_format_and_bad_arguments(tmp_path):
    two_packages(tmp_path)
    result = subprocess.run([sys.executable, "-m", "lib.harness", "review", str(tmp_path), "--eco", "--format", "json"],
                            capture_output=True, text=True, cwd=ROOT)
    data = json.loads(result.stdout)
    assert result.returncode == 0 and data["kind"] == "harness-eco" and len(data["packages"]) == 2
    with pytest.raises(ValueError):
        harness.review_eco(tmp_path, fail_on="loud")
