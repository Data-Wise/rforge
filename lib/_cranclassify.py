"""
CRAN check-results failure classification and slow-builder flag (internal).

One of the five internal engine modules behind ``/rforge:r:cran-status``
(issue #160). Pure functions over plain dicts; stdlib only; imports no other
cran module. The coordinator wires these into ``lib/cranstatus.py``.

Row schema (dict, shared across the cran modules): ``flavor``, ``version``,
``status`` (``OK|NOTE|WARN|ERROR|FAIL``), ``flags``, ``t_install``,
``t_check``, ``t_total`` (float or None), ``log_url``; optional ``os_type``
(``Linux``/``Windows``/``macOS``), ``os_info``, ``cpu_info``, ``lc_ctype``;
optional ``state``, ``checks`` (list of ``{check, result, output}``) and
``class``.

Contract:

``classify(check_name, output="")``
    Maps one check-details entry to ``tests | install | examples |
    vignettes | other | unclassified``. An empty, None or non-string check
    name is ``unclassified``. Never returns ``ok`` and never raises.

``classify_row(row)``
    Returns a deep copy of ``row`` (the input is never mutated). A row
    whose ``status`` is ERROR or FAIL gets ``class`` from its worst failing
    ``checks`` entry (FAIL before ERROR, then first occurrence; entries
    whose check name cannot be classified are passed over); with no usable
    failing entry it gets ``unclassified``. A row whose ``status`` is OK,
    NOTE or WARN gets no ``class`` key (a stale one is removed). A row whose
    ``status`` is missing or unrecognized, or a non-dict row, gets
    ``unclassified``: the module fails closed and never silently reports
    ``ok``.

``slow_flags(rows)``
    Returns the set of flavor names whose ``t_check`` is at least
    ``SLOW_FACTOR`` times the lowest ``t_check`` among rows of the same
    ``os_type``. Rows without a usable positive ``t_check``, ``os_type`` or
    ``flavor``, and rows whose ``state`` is ``not-rechecked`` (their timing
    is from an older version), are skipped; a lone row of its ``os_type``
    is never flagged. Info only, never a failure.
"""

from __future__ import annotations

import copy
import math
from typing import Any, Iterable

__all__ = [
    "CLASSES",
    "SLOW_FACTOR",
    "classify",
    "classify_row",
    "slow_flags",
]

#: Every value ``classify`` can return.
CLASSES = ("tests", "install", "examples", "vignettes", "other", "unclassified")

#: A row is a slow builder at this multiple of its OS type's fastest ``t_check``.
SLOW_FACTOR = 4.0

_FAILING = ("FAIL", "ERROR")  # worst first
_NOT_FAILING = frozenset({"OK", "NOTE", "WARN"})
_EXAMPLE_PREFIXES = ("examples", "running examples")
_VIGNETTE_PREFIXES = ("re-building of vignette outputs", "running r code from vignettes",
                      "package vignettes")
_STALE_STATE = "not-rechecked"


def _normalize_check(name: str) -> str:
    # Collapse all whitespace (including &nbsp; left over from the HTML).
    text = " ".join(name.split()).lower()
    if text.startswith("checking "):
        text = text[len("checking "):]
    return text.rstrip(". ").rstrip()


def _starts(name: str, prefixes: tuple[str, ...]) -> bool:
    return any(name == p or name.startswith(p + " ") for p in prefixes)


def classify(check_name: Any, output: Any = "") -> str:
    """Return the failure class of one check-details entry (see module docstring)."""
    if not isinstance(check_name, str):
        return "unclassified"
    name = _normalize_check(check_name)
    if not name:
        return "unclassified"
    out = output.lstrip() if isinstance(output, str) else ""
    if "can be installed" in name or out.startswith("Installation failed."):
        return "install"
    if name == "tests" or name.startswith("running tests"):
        return "tests"
    if _starts(name, _EXAMPLE_PREFIXES):
        return "examples"
    if _starts(name, _VIGNETTE_PREFIXES):
        return "vignettes"
    return "other"


def _norm_status(value: Any) -> str:
    return value.strip().upper() if isinstance(value, str) else ""


def classify_row(row: dict) -> dict:
    """Return a copy of ``row`` with ``class`` set per the module contract."""
    if not isinstance(row, dict):
        return {"class": "unclassified"}
    out = copy.deepcopy(row)
    status = _norm_status(row.get("status"))
    if status in _NOT_FAILING:
        out.pop("class", None)
        return out
    if status not in _FAILING:
        out["class"] = "unclassified"
        return out
    checks = row.get("checks")
    entries = [c for c in checks if isinstance(c, dict)] if isinstance(checks, list) else []
    for severity in _FAILING:
        for entry in entries:
            if _norm_status(entry.get("result")) != severity:
                continue
            cls = classify(entry.get("check"), entry.get("output") or "")
            if cls != "unclassified":
                out["class"] = cls
                return out
    out["class"] = "unclassified"
    return out


def _usable_time(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) and value > 0 else None


def slow_flags(rows: Iterable[dict]) -> set[str]:
    """Return flavor names flagged as slow builders (see module docstring)."""
    groups: dict[str, list[tuple[str, float]]] = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("state") == _STALE_STATE:
            continue
        flavor, os_type = row.get("flavor"), row.get("os_type")
        t_check = _usable_time(row.get("t_check"))
        if not isinstance(flavor, str) or not flavor or not isinstance(os_type, str) or not os_type:
            continue
        if t_check is None:
            continue
        groups.setdefault(os_type, []).append((flavor, t_check))
    flagged: set[str] = set()
    for members in groups.values():
        if len(members) < 2:
            continue
        lowest = min(t for _, t in members)
        if lowest <= 0:
            continue
        flagged.update(f for f, t in members if t >= SLOW_FACTOR * lowest)
    return flagged
