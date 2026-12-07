"""#160: baseline diff and exit rules for /rforge:r:cran-status (lib/_crandiff.py)."""
from __future__ import annotations

import pytest

from lib import _crandiff as cd

MAC = "r-release-macos-x86_64"
LINUX = "r-devel-linux-x86_64-debian-gcc"
WIN = "r-release-windows-x86_64"
FEDORA = "r-devel-linux-x86_64-fedora-clang"


def row(flavor, state, version="0.3.2", status=None):
    default = {"failing": "ERROR", "warning": "NOTE", "ok": "OK", "not-rechecked": "ERROR"}
    return {"flavor": flavor, "version": version, "status": status or default[state], "state": state}


def snap(*rows, version="0.3.2"):
    return {
        "package": "medfit",
        "fetched_at": "2026-12-06T00:00:00Z",
        "current_version": version,
        "rows": list(rows),
        "flavors": [r["flavor"] for r in rows],
    }


def flavors(*names):
    return set(names)


def run_exit(result, *, failing=0, baseline_given=True, fail_on="error", not_on_cran=False):
    return cd.exit_code(
        incomplete=result["incomplete"],
        not_on_cran=not_on_cran,
        failing=failing,
        regression=cd.is_regression(result),
        baseline_given=baseline_given,
        fail_on=fail_on,
    )


# --- criterion 1 -------------------------------------------------------------


def test_criterion1_new_error_is_new_failing_regression_exit_1():
    base = snap(row(MAC, "ok"), row(LINUX, "ok"), row(WIN, "ok"))
    cur = snap(row(MAC, "failing"), row(LINUX, "ok"), row(WIN, "ok"))
    result = cd.diff(base, cur, flavors(MAC, LINUX, WIN))
    assert result["outcomes"][MAC] == "new-failing"
    assert result["outcomes"][LINUX] == "unchanged"
    assert result["incomplete"] is False
    assert cd.is_regression(result) is True
    assert run_exit(result, failing=1) == 1


def test_criterion1_unchanged_table_with_errors_and_baseline_exits_0():
    base = snap(row(MAC, "failing"), row(LINUX, "ok"))
    cur = snap(row(MAC, "failing"), row(LINUX, "ok"))
    result = cd.diff(base, cur, flavors(MAC, LINUX))
    assert set(result["outcomes"].values()) == {"unchanged"}
    assert cd.is_regression(result) is False
    assert run_exit(result, failing=1) == 0


# --- criterion 2 -------------------------------------------------------------


def test_criterion2_not_rechecked_row_never_sets_exit():
    # Baseline OK; the stale row now shows an old ERROR at an older version.
    base = snap(row(MAC, "ok"), row(LINUX, "ok"))
    cur = snap(row(MAC, "not-rechecked", version="0.3.1"), row(LINUX, "ok"))
    result = cd.diff(base, cur, flavors(MAC, LINUX))
    assert result["outcomes"][MAC] == "version-changed"
    assert cd.is_regression(result) is False
    assert run_exit(result) == 0
    # No baseline: failing count excludes not-rechecked rows, so 0 failing -> exit 0.
    assert run_exit(result, failing=0, baseline_given=False) == 0


def test_not_rechecked_inherits_baseline_rank_same_version_unchanged():
    base = snap(row(MAC, "failing"))
    cur = snap(row(MAC, "not-rechecked"))
    assert cd.diff(base, cur, flavors(MAC))["outcomes"][MAC] == "unchanged"


def test_not_rechecked_without_baseline_row_is_unchanged():
    base = snap(row(LINUX, "ok"))
    cur = snap(row(LINUX, "ok"), row(MAC, "not-rechecked", version="0.3.1"))
    result = cd.diff(base, cur, flavors(MAC, LINUX))
    assert result["outcomes"][MAC] == "unchanged"
    assert cd.is_regression(result) is False


# --- rank transitions --------------------------------------------------------


def test_ok_to_warning_is_worsened_and_a_regression():
    base = snap(row(WIN, "ok"))
    cur = snap(row(WIN, "warning"))
    result = cd.diff(base, cur, flavors(WIN))
    assert result["outcomes"][WIN] == "worsened"
    assert cd.is_regression(result) is True
    assert run_exit(result) == 1


def test_warning_to_failing_is_new_failing():
    base = snap(row(WIN, "warning"))
    cur = snap(row(WIN, "failing"))
    assert cd.diff(base, cur, flavors(WIN))["outcomes"][WIN] == "new-failing"


def test_failing_to_ok_is_recovered_not_regression():
    base = snap(row(MAC, "failing"))
    cur = snap(row(MAC, "ok"))
    result = cd.diff(base, cur, flavors(MAC))
    assert result["outcomes"][MAC] == "recovered"
    assert cd.is_regression(result) is False
    assert run_exit(result) == 0


def test_version_change_with_same_rank_is_version_changed():
    base = snap(row(LINUX, "ok", version="0.3.1"), version="0.3.1")
    cur = snap(row(LINUX, "ok", version="0.3.2"))
    result = cd.diff(base, cur, flavors(LINUX))
    assert result["outcomes"][LINUX] == "version-changed"
    assert cd.is_regression(result) is False


def test_new_flavor_ok_or_warning_is_unchanged_failing_is_new_failing():
    base = snap(row(LINUX, "ok"))
    cur = snap(row(LINUX, "ok"), row(MAC, "warning"), row(WIN, "failing"))
    out = cd.diff(base, cur, flavors(LINUX, MAC, WIN))["outcomes"]
    assert out[MAC] == "unchanged"
    assert out[WIN] == "new-failing"


def test_baseline_not_rechecked_row_has_no_rank():
    base = snap(row(MAC, "not-rechecked", version="0.3.1"), row(WIN, "not-rechecked", version="0.3.1"))
    cur = snap(row(MAC, "failing"), row(WIN, "ok"))
    out = cd.diff(base, cur, flavors(MAC, WIN))["outcomes"]
    assert out[MAC] == "new-failing"
    assert out[WIN] == "version-changed"


# --- criterion 11 ------------------------------------------------------------


def test_criterion11_missing_failing_flavor_is_incomplete_never_recovered():
    base = snap(row(MAC, "failing"), row(LINUX, "ok"))
    cur = snap(row(LINUX, "ok"))
    result = cd.diff(base, cur, flavors(MAC, LINUX))
    assert result["outcomes"][MAC] == "missing"
    assert result["outcomes"][MAC] != "recovered"
    assert "recovered" not in result["outcomes"].values()
    assert result["missing"] == [MAC]
    assert result["retired"] == []
    assert result["incomplete"] is True
    assert run_exit(result) == 2


def test_criterion11_flavor_dropped_by_cran_is_retired_complete():
    base = snap(row(FEDORA, "failing"), row(LINUX, "ok"))
    cur = snap(row(LINUX, "ok"))
    result = cd.diff(base, cur, flavors(LINUX))
    assert result["outcomes"][FEDORA] == "retired"
    assert result["retired"] == [FEDORA]
    assert result["missing"] == []
    assert result["incomplete"] is False
    assert run_exit(result) == 0


def test_missing_and_retired_lists_are_sorted():
    base = snap(row(WIN, "ok"), row(MAC, "ok"), row(LINUX, "ok"), row(FEDORA, "ok"))
    cur = snap()
    result = cd.diff(base, cur, [WIN, MAC])
    assert result["missing"] == sorted([WIN, MAC])
    assert result["retired"] == sorted([LINUX, FEDORA])


# --- exit_code ---------------------------------------------------------------


def _exit(**kw):
    args = dict(incomplete=False, not_on_cran=False, failing=0, regression=False,
                baseline_given=False, fail_on="error")
    args.update(kw)
    return cd.exit_code(**args)


def test_exit_precedence_not_on_cran_over_incomplete_over_failing():
    assert _exit(not_on_cran=True, incomplete=True, failing=3, regression=True, baseline_given=True) == 3
    assert _exit(incomplete=True, failing=3, regression=True, baseline_given=True) == 2
    assert _exit(failing=3) == 1
    assert _exit(regression=True, baseline_given=True) == 1


def test_exit_one_shot_counts_failing():
    assert _exit(failing=0) == 0
    assert _exit(failing=2) == 1


def test_exit_fail_on_none_is_always_0_without_baseline():
    assert _exit(failing=5, fail_on="none") == 0


def test_exit_fail_on_none_still_reports_regression_with_baseline():
    # Rule 7: with --baseline, exit is regression-based; fail_on governs only one-shot runs.
    assert _exit(regression=True, baseline_given=True, fail_on="none") == 1


def test_exit_unknown_fail_on_raises_on_every_path():
    with pytest.raises(ValueError):
        _exit(fail_on="warn")
    with pytest.raises(ValueError):
        _exit(fail_on="warn", not_on_cran=True)
