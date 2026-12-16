"""
CRAN check status for a package (``/rforge:r:cran-status``, issue #160).

Reads CRAN's public check pages for one package, joins each flavor to its OS and
CPU, classifies failures and, on request, diffs against a saved baseline. It is a
network *read*: it never writes to the package repo and never submits anything.
The only file it writes is the baseline snapshot, and only with
``--save-baseline``.

Pure Python, stdlib only (no R). The work is split across five internal modules
that do not import each other; this facade is the one place that wires them:

  ``_cranio``        two HTTP requests (package page, flavors page), baseline file
  ``_cranparse``     ``html.parser`` readers for both pages
  ``_cranstate``     current version, per-row state, counts
  ``_cranclassify``  failure class per row, slow-builder flag
  ``_crandiff``      diff against a baseline, exit-code rules

Contract (spec ``SPEC-cran-status-2026-12-06.md``)
--------------------------------------------------
Headline, one of ``INCOMPLETE``, ``NOT-ON-CRAN``, ``FAILING``, ``PENDING``,
``WARNINGS``, ``CLEAN`` (that precedence). A flavor still on an older version is
``not-rechecked``: shown, counted as pending, never counted as failing.

Exit status: ``0`` clean or no regression, ``1`` failing (one run) or a
regression (with a baseline), ``2`` incomplete, ``3`` not on CRAN. ``--fail-on
none`` turns exit ``1`` into ``0`` (it never hides ``2`` or ``3``). Warnings
never change the exit status.

Fail closed: a fetch error, an unparsable page or row, an unreadable baseline, or
a baseline flavor that vanished without CRAN retiring it ends the report
``INCOMPLETE`` (exit ``2``). Nothing prints ``CLEAN`` from a parse it did not
understand.

Baseline: ``--baseline [FILE]`` diffs against a saved snapshot (bare
``--baseline`` uses ``~/.rforge/cran-status/<package>.json``). ``--save-baseline``
writes the current snapshot, but never after ``INCOMPLETE``, ``NOT-ON-CRAN`` or
``PENDING`` (rank-less rows would erase the ranks a later diff needs), and never past a regression unless ``--accept`` is also given.

Usage (CLI, from an R package root or with ``--package``):
    python3 -m lib.cranstatus                          # package from ./DESCRIPTION
    python3 -m lib.cranstatus --package medfit --format json
    python3 -m lib.cranstatus --package medfit --baseline --save-baseline
"""

from __future__ import annotations

import argparse
import datetime
import json
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from . import _cranclassify as _cls
from . import _crandiff as _diff
from . import _cranio as _io
from . import _cranparse as _parse
from . import _cranstate as _state
from .discovery import read_description

__all__ = ["HEADLINES", "fetch_status", "headline_text", "render_text", "main"]

#: Headline tokens, highest precedence first.
HEADLINES = ("INCOMPLETE", "NOT-ON-CRAN", "FAILING", "PENDING", "WARNINGS", "CLEAN")

_ROW_ORDER = {"failing": 0, "warning": 1, "not-rechecked": 2, "ok": 3}
_ENRICH = ("os_type", "os_info", "cpu_info", "lc_ctype")


def _empty_report(package: str, headline: str, exit_code: int, error: Optional[str] = None) -> dict[str, Any]:
    return {
        "package": package,
        "headline": headline,
        "headline_text": headline,
        "exit_code": exit_code,
        "current_version": None,
        "counts": {"failing": 0, "warning": 0, "pending": 0, "ok": 0},
        "rows": [],
        "slow": [],
        "diff": None,
        "baseline": {"path": None, "used": False, "saved": False, "note": None},
        "notes": [],
        "error": error,
    }


def headline_text(headline: str, counts: dict[str, int]) -> str:
    """Display form of a headline token (the token itself is what callers branch on)."""
    if headline == "PENDING":
        return f"PENDING ({counts['pending']} flavors not rechecked)"
    if headline == "WARNINGS":
        return f"WARNINGS ({counts['warning']} flavors with WARN or NOTE)"
    return headline


def _headline_for(counts: dict[str, int]) -> str:
    if counts["failing"]:
        return "FAILING"
    if counts["pending"]:
        return "PENDING"
    if counts["warning"]:
        return "WARNINGS"
    return "CLEAN"


def _now_iso(now: Optional[Callable[[], datetime.datetime]]) -> str:
    moment = now() if now else datetime.datetime.now(datetime.timezone.utc)
    return moment.isoformat(timespec="seconds")


def _build_rows(parsed: dict, flavors: dict) -> tuple[str, list[dict], list[str], set[str]]:
    """Enrich, annotate and classify the parsed rows. Returns (current, rows, notes, slow)."""
    notes: list[str] = []
    rows = []
    for row in parsed["rows"]:
        row = dict(row)
        meta = flavors.get(row["flavor"])
        if meta is None:
            notes.append(f"flavor {row['flavor']} is not on CRAN's flavors page; OS unknown")
        for key in _ENRICH:
            row[key] = meta.get(key) if meta else None
        rows.append(row)
    current, rows = _state.annotate(rows)
    details = parsed["details"]
    for row in rows:
        row["checks"] = [
            {"check": d["check"], "result": d["result"], "output": d.get("output")}
            for d in details
            if d["version"] == row["version"] and row["flavor"] in d["flavors"]
        ]
    rows = [_cls.classify_row(r) for r in rows]
    slow = _cls.slow_flags(rows)
    return current, rows, notes, slow


def _public_row(row: dict, slow: set[str]) -> dict[str, Any]:
    """Row as reported: check names and results, never the long output."""
    out = {k: v for k, v in row.items() if k != "checks"}
    out["checks"] = [{"check": c["check"], "result": c["result"]} for c in row.get("checks", [])]
    out["slow"] = row["flavor"] in slow
    return out


def fetch_status(
    package: str,
    *,
    fetch: Optional[Callable] = None,
    use_baseline: bool = False,
    save: bool = False,
    accept: bool = False,
    baseline_path: Optional[Path] = None,
    fail_on: str = "error",
    now: Optional[Callable[[], datetime.datetime]] = None,
) -> dict[str, Any]:
    """Read CRAN's checks for ``package`` and return the report dict.

    Never raises on network or parse trouble (those are ``INCOMPLETE``); an unknown
    ``fail_on`` raises ``ValueError``. ``fetch`` (default: a real HTTP GET) is injectable for tests.
    """
    if fail_on not in _diff.FAIL_ON_CHOICES:
        raise ValueError(f"fail_on must be one of {_diff.FAIL_ON_CHOICES}, got {fail_on!r}")
    if not _io.valid_package_name(package):
        return _empty_report(str(package), "INCOMPLETE", 2, f"invalid package name: {package!r}")

    pages = _io.fetch_pages(package, fetch=fetch or _io.http_get)
    if pages["outcome"] == "not_on_cran":
        report = _empty_report(package, "NOT-ON-CRAN", 3)
        report["notes"].append(f"{package} has no CRAN check page (not on CRAN, or the name is mistyped)")
        return report
    if pages["outcome"] != "ok":
        return _empty_report(package, "INCOMPLETE", 2, pages["error"] or "fetch failed")

    try:
        flavors = _parse.parse_flavors(pages["flavors_html"])
    except _parse.CranParseError as exc:
        return _empty_report(package, "INCOMPLETE", 2, f"flavors page: {exc}")
    try:
        parsed = _parse.parse_package_page(pages["package_html"])
    except _parse.CranPageNotFound:
        report = _empty_report(package, "NOT-ON-CRAN", 3)
        report["notes"].append(f"{package} has no CRAN check page (not on CRAN, or the name is mistyped)")
        return report
    except _parse.CranParseError as exc:
        return _empty_report(package, "INCOMPLETE", 2, f"package page: {exc}")

    try:
        current, rows, notes, slow = _build_rows(parsed, flavors)
    except ValueError as exc:  # unknown status or version: never default to ok
        return _empty_report(package, "INCOMPLETE", 2, f"row state: {exc}")

    counts = _state.counts(rows)
    snapshot = {
        "package": package,
        "fetched_at": _now_iso(now),
        "current_version": current,
        "rows": [{k: v for k, v in r.items() if k != "checks"} for r in rows],
        "flavors": sorted(flavors),
    }

    path = baseline_path or _io.default_baseline_path(package)
    base_info = {"path": str(path) if (use_baseline or save) else None, "used": False, "saved": False, "note": None}
    diff_result: Optional[dict[str, Any]] = None
    regression = False
    incomplete_reason: Optional[str] = None

    # --save-baseline reads the existing snapshot too, so a save alone cannot
    # overwrite a clean baseline with a regression without --accept.
    if use_baseline or save:
        loaded = _io.load_baseline(path, package)
        if not loaded["ok"] and not use_baseline:
            # Save-only: an unreadable snapshot has nothing to compare, and
            # refusing here would trap the user with a corrupt file.
            base_info["note"] = f"existing baseline unreadable, replaced if the run is complete: {loaded['error']}"
        elif not loaded["ok"]:
            incomplete_reason = f"baseline {path}: {loaded['error']}"
        elif loaded["snapshot"] is None:
            base_info["note"] = "no baseline yet; this run is not a diff"
        else:
            try:
                diff_result = _diff.diff(loaded["snapshot"], snapshot, set(flavors))
            except (KeyError, TypeError, ValueError) as exc:
                incomplete_reason = f"baseline {path} is not usable: {exc}"
            else:
                base_info["used"] = True
                regression = _diff.is_regression(diff_result)
                if diff_result["incomplete"]:
                    incomplete_reason = "baseline flavors missing from CRAN's table and not retired: " + ", ".join(
                        diff_result["missing"]
                    )

    headline = "INCOMPLETE" if incomplete_reason else _headline_for(counts)
    code = _diff.exit_code(
        incomplete=bool(incomplete_reason),
        not_on_cran=False,
        failing=counts["failing"],
        regression=regression,
        baseline_given=base_info["used"],
        fail_on=fail_on,
    )
    if fail_on == "none" and code == 1:
        code = 0

    if save:
        if _io.should_save(headline, regression, accept):
            try:
                _io.save_baseline(path, snapshot)
                base_info["saved"] = True
            except OSError as exc:
                base_info["note"] = f"baseline save failed: {exc}"
                code = 2
        elif regression:
            base_info["note"] = "baseline not advanced: regression found (use --save-baseline --accept to accept it)"
        else:
            base_info["note"] = f"baseline not advanced: {headline}"

    report = _empty_report(package, headline, code, incomplete_reason)
    report["headline_text"] = headline_text(headline, counts)
    report["current_version"] = current
    report["counts"] = counts
    report["rows"] = sorted((_public_row(r, slow) for r in rows), key=lambda r: (_ROW_ORDER[r["state"]], r["flavor"]))
    report["slow"] = sorted(slow)
    report["baseline"] = base_info
    report["notes"] = notes
    if diff_result is not None:
        report["diff"] = {**diff_result, "regression": regression}
    return report


def _where(row: dict) -> str:
    bits = [b for b in (row.get("os_info"), row.get("cpu_info")) if b]
    return ", ".join(bits) if bits else "OS unknown"


def render_text(report: dict[str, Any]) -> str:
    """Human report: headline, counts, failing rows first, one line each."""
    c = report["counts"]
    lines = [f"{report['package']}: {report['headline_text']}"]
    if report.get("error"):
        lines.append(f"  {report['error']}")
    if report["current_version"]:
        lines.append(f"current version {report['current_version']}")
    lines.append(f"failing {c['failing']} / warning {c['warning']} / pending {c['pending']} / ok {c['ok']}")

    by_state: dict[str, list[dict]] = {"failing": [], "warning": [], "not-rechecked": [], "ok": []}
    for row in report["rows"]:
        by_state[row["state"]].append(row)

    def checks(row: dict) -> str:
        names = ", ".join(c_["check"] for c_ in row["checks"]) or "no details"
        return names

    if by_state["failing"]:
        lines.append("FAILING")
        for r in by_state["failing"]:
            slow = "  slow" if r["slow"] else ""
            lines.append(
                f"  {r['flavor']}  {r['version']}  {r['status']}  {r.get('class', 'unclassified')}"
                f" ({checks(r)})  {_where(r)}{slow}"
            )
    if by_state["warning"]:
        lines.append("WARNINGS")
        for r in by_state["warning"]:
            slow = "  slow" if r["slow"] else ""
            lines.append(f"  {r['flavor']}  {r['version']}  {r['status']}  ({checks(r)})  {_where(r)}{slow}")
    if by_state["not-rechecked"]:
        lines.append("NOT RECHECKED (stale status)")
        for r in by_state["not-rechecked"]:
            lines.append(f"  {r['flavor']}  {r['version']}  {r['status']}  (current {report['current_version']})")
    if by_state["ok"]:
        slow_ok = [r["flavor"] for r in by_state["ok"] if r["slow"]]
        lines.append(f"OK: {len(by_state['ok'])} flavors" + (f" (slow: {', '.join(slow_ok)})" if slow_ok else ""))

    diff = report.get("diff")
    if diff:
        interesting = {f: o for f, o in diff["outcomes"].items() if o not in ("unchanged",)}
        if interesting:
            lines.append("CHANGES SINCE BASELINE")
            by_flavor = {r["flavor"]: r for r in report["rows"]}
            for flavor, outcome in sorted(interesting.items()):
                where = f"  {_where(by_flavor[flavor])}" if flavor in by_flavor and outcome == "new-failing" else ""
                lines.append(f"  {outcome}: {flavor}{where}")
        else:
            lines.append("no change since baseline")
    base = report["baseline"]
    if base["note"]:
        lines.append(f"baseline: {base['note']}")
    if base["saved"]:
        lines.append(f"baseline saved: {base['path']}")
    for note in report["notes"]:
        lines.append(f"note: {note}")
    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lib.cranstatus", description=__doc__.split("\n\n")[0])
    ap.add_argument("--package", help="package name (default: Package: in DESCRIPTION at --path)")
    ap.add_argument("--path", default=".", help="package root holding DESCRIPTION (default: cwd)")
    ap.add_argument(
        "--baseline",
        nargs="?",
        const="",
        default=None,
        metavar="FILE",
        help="diff against a saved snapshot (bare flag: ~/.rforge/cran-status/<package>.json)",
    )
    ap.add_argument("--save-baseline", action="store_true", help="write the current snapshot (the only write)")
    ap.add_argument("--accept", action="store_true", help="with --save-baseline: advance past a regression")
    ap.add_argument("--fail-on", choices=_diff.FAIL_ON_CHOICES, default="error", help="exit 1 on failing rows (error) or never (none)")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    ap = _build_parser()
    args = ap.parse_args(argv)
    if args.accept and not args.save_baseline:
        ap.error("--accept only applies together with --save-baseline")
    package = args.package
    if not package:
        desc = read_description(Path(args.path) / "DESCRIPTION")
        if desc is None:
            print("error: no package given and no readable DESCRIPTION; pass --package NAME or --path", file=sys.stderr)
            return 2
        package = desc.package
    baseline_path = Path(args.baseline).expanduser() if args.baseline else None
    report = fetch_status(
        package,
        use_baseline=args.baseline is not None,
        save=args.save_baseline,
        accept=args.accept,
        baseline_path=baseline_path,
        fail_on=args.fail_on,
    )
    print(json.dumps(report, indent=2) if args.format == "json" else render_text(report))
    return report["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
