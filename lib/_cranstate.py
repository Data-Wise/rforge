"""
CRAN check-results version compare and row state (internal, ``r:cran-status``).

Pure functions over plain-dict rows, as produced by the check-page parser. A row
carries at least ``version`` (the package version that flavor last checked) and
``status`` (``OK``, ``NOTE``, ``WARN``, ``ERROR`` or ``FAIL``).

Contract (SPEC-cran-status-2026-12-06.md rules 1, 2 and 9):

- The **current version** is the numerically highest ``version`` among rows,
  compared component-wise as integer tuples split on ``.`` and ``-``. A string
  compare would rank ``0.3.2`` above ``0.21.3``, which is wrong.
- A row's **state** is ``not-rechecked`` when its version is below the current
  version (it keeps its stale status in the data); otherwise ``failing`` for
  ``ERROR``/``FAIL``, ``warning`` for ``WARN``/``NOTE`` and ``ok`` for ``OK``.
- **Counts** are ``failing``, ``warning``, ``pending`` and ``ok``; a
  not-rechecked row counts only as ``pending``, never as failing or ok.
- **Fail closed:** an unparsable version, an unknown status or an unknown state
  raises ``ValueError``. Nothing silently defaults to ``ok``.

Stdlib only; no imports from the other cran-status modules. Inputs are never
mutated: ``annotate`` returns copies.
"""

from __future__ import annotations

import re

__all__ = [
    "STATES",
    "annotate",
    "counts",
    "current_version",
    "parse_version",
    "row_state",
]

_VERSION_RE = re.compile(r"[0-9]+(?:[.-][0-9]+)*")

_STATUS_STATE = {
    "ERROR": "failing",
    "FAIL": "failing",
    "WARN": "warning",
    "NOTE": "warning",
    "OK": "ok",
}

# State name -> counts key. ``not-rechecked`` rows are reported as pending.
STATES = {
    "failing": "failing",
    "warning": "warning",
    "not-rechecked": "pending",
    "ok": "ok",
}


def parse_version(s: str) -> tuple[int, ...]:
    """Parse an R package version (``0.21.3``, ``0.21.3.9000``, ``1.2-3``) to an int tuple.

    Raises ``ValueError`` for anything that is not digits separated by ``.`` or ``-``.
    """
    if not isinstance(s, str):
        raise ValueError(f"version must be a string, got {type(s).__name__}: {s!r}")
    text = s.strip()
    if not _VERSION_RE.fullmatch(text):
        raise ValueError(f"unparsable version: {s!r}")
    return tuple(int(part) for part in re.split(r"[.-]", text))


def _row_version(row: dict) -> str:
    if "version" not in row:
        raise ValueError(f"row has no version: {row.get('flavor', row)!r}")
    return row["version"]


def current_version(rows: list[dict]) -> str:
    """Return the numerically highest ``version`` among rows (first seen on ties)."""
    if not rows:
        raise ValueError("no rows: cannot determine the current version")
    best = None
    best_key: tuple[int, ...] | None = None
    for row in rows:
        version = _row_version(row)
        key = parse_version(version)
        if best_key is None or key > best_key:
            best, best_key = version, key
    return best


def row_state(row: dict, current: str) -> str:
    """Return ``failing``, ``warning``, ``ok`` or ``not-rechecked`` for one row."""
    status = row.get("status")
    if status not in _STATUS_STATE:
        raise ValueError(f"unknown status {status!r} for flavor {row.get('flavor')!r}")
    if parse_version(_row_version(row)) < parse_version(current):
        return "not-rechecked"
    return _STATUS_STATE[status]


def annotate(rows: list[dict]) -> tuple[str, list[dict]]:
    """Return ``(current, rows_with_state)``; each output row is a copy with ``state`` set."""
    current = current_version(rows)
    return current, [{**row, "state": row_state(row, current)} for row in rows]


def counts(rows_with_state: list[dict]) -> dict[str, int]:
    """Count rows by state as ``{"failing", "warning", "pending", "ok"}``."""
    out = {"failing": 0, "warning": 0, "pending": 0, "ok": 0}
    for row in rows_with_state:
        state = row.get("state")
        if state not in STATES:
            raise ValueError(f"unknown state {state!r} for flavor {row.get('flavor')!r}")
        out[STATES[state]] += 1
    return out
