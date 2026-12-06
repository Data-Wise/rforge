"""
Baseline diff and exit rules for ``/rforge:r:cran-status`` (issue #160).

Internal module (no reference page): pure functions over plain dicts, stdlib
only, no network, no imports from the other cran-status modules. The caller
parses CRAN's pages, assigns each row its ``state`` and hands this module two
snapshots.

Input contract (plain dicts):

  Row       ``{"flavor": str, "version": str, "status": str, ...,
              "state": "failing" | "warning" | "ok" | "not-rechecked"}``;
            ``state`` is already set by the caller.
  Snapshot  ``{"package", "fetched_at", "current_version",
              "rows": [Row], "flavors": [flavor names]}``.

``diff(baseline, current, current_flavors)`` classifies every flavor (spec
rules 6 and 8). Ranks are ``ok=0``, ``warning=1``, ``failing=2``. For each
flavor in the current rows:

  ``new-failing``      current is failing; the baseline row is absent or not
                       failing.
  ``worsened``         the rank rose and the new state is not failing
                       (ok -> warning).
  ``recovered``        the rank fell.
  ``version-changed``  same rank, different version.
  ``unchanged``        otherwise.

Edge rules, chosen so a missing signal never reads as a change:

* A current ``not-rechecked`` row carries no signal: it inherits the baseline
  rank, so it is ``version-changed`` when the version differs, else
  ``unchanged``. With no baseline row it is ``unchanged``. It is never
  ``new-failing`` (criterion 2).
* A flavor with no baseline row that is ``ok`` or ``warning`` is ``unchanged``;
  only a failing one is ``new-failing``.
* A baseline row that is ``not-rechecked`` has no rank. A failing current row
  is ``new-failing``; anything else is ``version-changed`` or ``unchanged``.
  Ranks are never compared against an unknown.

Every baseline flavor absent from the current rows is also classified, so no
flavor drops out of the map: ``retired`` when it is absent from
``current_flavors`` too (CRAN dropped it; listed, no effect on exit), otherwise
``missing``. Any ``missing`` flavor sets ``incomplete`` (exit ``2``). A missing
flavor is never ``recovered``. Both kinds appear in ``outcomes`` and in the
sorted ``missing`` / ``retired`` lists.

``exit_code`` encodes spec rules 7-9: ``3`` not on CRAN, then ``2`` incomplete,
then, with a baseline, ``1`` only for a regression (``new-failing`` or
``worsened``), regardless of ``fail_on``; without a baseline, ``1`` when the
caller's ``failing`` count (current version only, not-rechecked excluded) is
positive and ``fail_on == "error"``. ``fail_on == "none"`` gives ``0`` on that
path. An unknown ``fail_on`` raises ``ValueError`` on every path.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

__all__ = [
    "OUTCOMES",
    "FAIL_ON_CHOICES",
    "diff",
    "is_regression",
    "exit_code",
]

OUTCOMES = (
    "new-failing",
    "worsened",
    "recovered",
    "version-changed",
    "unchanged",
    "missing",
    "retired",
)

FAIL_ON_CHOICES = ("error", "none")

_RANK = {"ok": 0, "warning": 1, "failing": 2}
_REGRESSIONS = frozenset({"new-failing", "worsened"})


def _rows_by_flavor(snapshot: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {row["flavor"]: row for row in snapshot.get("rows") or []}


def _classify(base: Mapping[str, Any] | None, cur: Mapping[str, Any]) -> str:
    cur_state = cur.get("state")
    version_changed = base is not None and base.get("version") != cur.get("version")

    if base is None:
        return "new-failing" if cur_state == "failing" else "unchanged"

    base_rank = _RANK.get(base.get("state"))

    if cur_state == "not-rechecked":
        return "version-changed" if version_changed else "unchanged"

    if cur_state == "failing" and base.get("state") != "failing":
        return "new-failing"

    cur_rank = _RANK.get(cur_state)
    if base_rank is None or cur_rank is None:
        return "version-changed" if version_changed else "unchanged"
    if cur_rank > base_rank:
        return "worsened"
    if cur_rank < base_rank:
        return "recovered"
    return "version-changed" if version_changed else "unchanged"


def diff(
    baseline: Mapping[str, Any],
    current: Mapping[str, Any],
    current_flavors: Iterable[str],
) -> dict[str, Any]:
    """Classify every flavor of ``baseline`` and ``current``.

    Returns ``{"outcomes": {flavor: outcome}, "missing": [...],
    "retired": [...], "incomplete": bool}``; see the module docstring.
    """
    listed = set(current_flavors)
    base_rows = _rows_by_flavor(baseline)
    cur_rows = _rows_by_flavor(current)

    outcomes: dict[str, str] = {}
    for flavor, cur in cur_rows.items():
        outcomes[flavor] = _classify(base_rows.get(flavor), cur)

    missing: list[str] = []
    retired: list[str] = []
    for flavor in base_rows:
        if flavor in cur_rows:
            continue
        if flavor in listed:
            missing.append(flavor)
            outcomes[flavor] = "missing"
        else:
            retired.append(flavor)
            outcomes[flavor] = "retired"

    return {
        "outcomes": outcomes,
        "missing": sorted(missing),
        "retired": sorted(retired),
        "incomplete": bool(missing),
    }


def is_regression(diff_result: Mapping[str, Any]) -> bool:
    """True when any outcome is ``new-failing`` or ``worsened``."""
    return any(o in _REGRESSIONS for o in (diff_result.get("outcomes") or {}).values())


def exit_code(
    *,
    incomplete: bool,
    not_on_cran: bool,
    failing: int,
    regression: bool,
    baseline_given: bool,
    fail_on: str,
) -> int:
    """Exit status by precedence: not on CRAN (3), incomplete (2), then the rest."""
    if fail_on not in FAIL_ON_CHOICES:
        raise ValueError(f"fail_on must be one of {FAIL_ON_CHOICES}, got {fail_on!r}")
    if not_on_cran:
        return 3
    if incomplete:
        return 2
    if baseline_given:
        return 1 if regression else 0
    if fail_on == "error" and failing > 0:
        return 1
    return 0
