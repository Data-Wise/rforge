"""#160: version compare and row state for r:cran-status (lib/_cranstate.py)."""
from __future__ import annotations

import pytest

from lib import _cranstate as cs


def row(flavor="r-release-linux-x86_64", version="0.21.3", status="OK", **extra):
    return {"flavor": flavor, "version": version, "status": status, **extra}


# --- parse_version ----------------------------------------------------------

@pytest.mark.parametrize("text, expected", [
    ("0.21.3", (0, 21, 3)),
    ("0.21.3.9000", (0, 21, 3, 9000)),
    ("1.2-3", (1, 2, 3)),
    (" 0.3.2 ", (0, 3, 2)),
])
def test_parse_version_valid(text, expected):
    assert cs.parse_version(text) == expected


@pytest.mark.parametrize("bad", ["", "1.2.", "1..2", "v1.2", "1.2a", "1.2.3-rc1", "-1.2", None, 1.2])
def test_parse_version_unparsable_raises(bad):
    with pytest.raises(ValueError):
        cs.parse_version(bad)


# --- current_version --------------------------------------------------------

def test_current_version_numeric_not_string_compare():
    rows = [row(flavor="a", version="0.3.2"), row(flavor="b", version="0.21.3")]
    assert cs.current_version(rows) == "0.21.3"
    assert cs.current_version(list(reversed(rows))) == "0.21.3"


def test_current_version_dev_suffix_is_higher():
    rows = [row(flavor="a", version="0.21.3"), row(flavor="b", version="0.21.3.9000")]
    assert cs.current_version(rows) == "0.21.3.9000"


def test_current_version_dash_version_parses():
    rows = [row(flavor="a", version="1.2-3"), row(flavor="b", version="1.2-10")]
    assert cs.current_version(rows) == "1.2-10"


def test_current_version_empty_raises():
    with pytest.raises(ValueError):
        cs.current_version([])


def test_current_version_unparsable_raises():
    with pytest.raises(ValueError):
        cs.current_version([row(version="0.21.3"), row(version="unknown")])


def test_current_version_missing_version_raises():
    with pytest.raises(ValueError):
        cs.current_version([{"flavor": "a", "status": "OK"}])


# --- row_state --------------------------------------------------------------

@pytest.mark.parametrize("status, expected", [
    ("ERROR", "failing"),
    ("FAIL", "failing"),
    ("WARN", "warning"),
    ("NOTE", "warning"),
    ("OK", "ok"),
])
def test_row_state_maps_each_status(status, expected):
    assert cs.row_state(row(status=status), "0.21.3") == expected


def test_row_state_old_version_error_is_not_rechecked():
    assert cs.row_state(row(version="0.21.2", status="ERROR"), "0.21.3") == "not-rechecked"
    assert cs.row_state(row(version="0.3.2", status="OK"), "0.21.3") == "not-rechecked"


@pytest.mark.parametrize("status", ["PASS", "ok", "", None, "SKIP"])
def test_row_state_unknown_status_raises(status):
    with pytest.raises(ValueError):
        cs.row_state(row(status=status), "0.21.3")


def test_row_state_unknown_status_raises_even_when_old_version():
    with pytest.raises(ValueError):
        cs.row_state(row(version="0.1.0", status="WEIRD"), "0.21.3")


def test_row_state_unparsable_version_raises():
    with pytest.raises(ValueError):
        cs.row_state(row(version="0.21.x"), "0.21.3")


# --- annotate and counts ----------------------------------------------------

def test_annotate_sets_state_without_mutating_inputs():
    rows = [row(flavor="a", version="0.21.3", status="ERROR"),
            row(flavor="b", version="0.3.2", status="OK", os_info="macOS 13")]
    snapshot = [dict(r) for r in rows]
    current, annotated = cs.annotate(rows)
    assert current == "0.21.3"
    assert [r["state"] for r in annotated] == ["failing", "not-rechecked"]
    assert annotated[1]["os_info"] == "macOS 13"
    assert annotated[1]["status"] == "OK"  # stale status kept in the data
    assert rows == snapshot
    assert all("state" not in r for r in rows)


def test_counts_old_version_error_is_pending_not_failing():
    rows = [
        row(flavor="a", version="0.21.3", status="OK"),
        row(flavor="b", version="0.21.3", status="NOTE"),
        row(flavor="c", version="0.21.2", status="ERROR"),
        row(flavor="d", version="0.21.2", status="OK"),
    ]
    _, annotated = cs.annotate(rows)
    assert cs.counts(annotated) == {"failing": 0, "warning": 1, "pending": 2, "ok": 1}


def test_counts_each_state():
    rows = [row(flavor=f, status=s) for f, s in
            [("a", "ERROR"), ("b", "FAIL"), ("c", "WARN"), ("d", "OK")]]
    _, annotated = cs.annotate(rows)
    assert cs.counts(annotated) == {"failing": 2, "warning": 1, "pending": 0, "ok": 1}


def test_counts_empty():
    assert cs.counts([]) == {"failing": 0, "warning": 0, "pending": 0, "ok": 0}


@pytest.mark.parametrize("state", [None, "pending", "OK", "clean"])
def test_counts_unknown_state_raises(state):
    r = row()
    if state is not None:
        r["state"] = state
    with pytest.raises(ValueError):
        cs.counts([r])
