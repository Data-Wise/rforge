"""
Advisory CRAN submission holds and policy-change watch (plan
``PLAN-cran-submission-holds-2026-12-07.md``).

Internal module (no reference page). A network *read* of CRAN's public pages;
it never submits, never writes to the package repo and never blocks ``ready``.
The only file it can write is the policy snapshot, and only with
``policy --save``.

Holds (``check``), each a finding, ``warn`` unless marked info:

  ``queued``               the package tarball is in an incoming queue
  ``settling``             published two days ago or less (the page is date-only)
  ``too_soon``             published under 30 days ago
  ``within_guidance``      info: 30 to 59 days, inside "no more than every 1-2 months"
  ``version_not_increased``  DESCRIPTION version is not above CRAN's or the archive's

Wording follows CRAN's repository policy: the spacing rule is guidance for
established packages, not a block, and there is no minimum gap after a
rejection. The settle time and the pending hold are requests, not checks CRAN
enforces here.

Fail closed: an unreachable or unparsable page is ``outcome="incomplete"`` with
the reason, never ``ok``. A package that is not on CRAN skips the date and
version checks and says so; the queue check still runs.

Policy watch (``policy_snapshot`` / ``policy_diff``): the policy page's
``$Revision`` and a hash of its normalized text, plus anchor phrases pinned to
each rule. A changed hash with a missing anchor means the rules may have moved.

Limits (unverified): the queue listings may lag a fresh upload; reviewer-named
folders under ``/incoming/`` are not scanned; ``Published`` is a date, so the
settle test is accurate to a day. Time is injected (``now=``).

CLI:
    python3 -m lib._cransubmit holds --path . [--format json]
    python3 -m lib._cransubmit holds --package medfit --version 0.2.0
    python3 -m lib._cransubmit policy [--save]
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import html
import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from . import _cranio as _io

CRAN = "https://cran.r-project.org"
POLICY_URL = f"{CRAN}/web/packages/policies.html"
QUEUES = ("newbies", "pending", "pretest", "waiting", "inspect", "recheck", "publish")
SETTLE_DAYS = 2        # Published is date-only: <= 2 days may still be under 48 hours
TOO_SOON_DAYS = 30
GUIDANCE_DAYS = 60

# One anchor phrase per rule, matched on the normalized policy text.
ANCHORS = {
    "spacing": r"no more than every 1-2 months",
    "pending_hold": r"no further submissions of that package should be made whilst the uploaded version is pending",
    "settle_time": r"at least 48 hours",
    "api_notice": r"at least 2 weeks",
    "version_increase": r"must have an increased version",
}

_TARBALL_RE = re.compile(r'href="([A-Za-z][A-Za-z0-9.]*)_([^"/]+?)\.tar\.gz"')
_ARCHIVE_ROW_RE = re.compile(
    r'href="[A-Za-z][A-Za-z0-9.]*_([^"/]+?)\.tar\.gz"[^<]*</a></td>\s*<td[^>]*>\s*(\d{4}-\d{2}-\d{2})'
)
_PUBLISHED_RE = re.compile(r"<td>\s*Published:\s*</td>\s*<td>\s*(\d{4}-\d{2}-\d{2})\s*</td>", re.I)
_VERSION_RE = re.compile(r"<td>\s*Version:\s*</td>\s*<td>\s*([0-9][0-9.\-]*)\s*</td>", re.I)
_REVISION_RE = re.compile(r"\$Revision:\s*(\d+)")


def _envelope(status, outcome, *, findings=(), messages=(), text="", counts=None):
    return {"kind": "submission-holds", "status": status, "outcome": outcome,
            "counts": counts or {}, "findings": list(findings),
            "messages": list(messages), "engine_missing": [], "text": text}


def parse_version(value: object) -> Optional[tuple]:
    """R package version as a tuple of ints (``.`` and ``-`` both separate), else None."""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]+([.\-][0-9]+)+", value.strip()):
        return None
    return tuple(int(p) for p in re.split(r"[.\-]", value.strip()))


def _compare(a: tuple, b: tuple) -> int:
    width = max(len(a), len(b))
    a, b = a + (0,) * (width - len(a)), b + (0,) * (width - len(b))
    return (a > b) - (a < b)


def _parse_date(value: str) -> datetime.date:
    return datetime.date.fromisoformat(value)


def _problem(label: str, url: str, resp: object) -> Optional[str]:
    if not isinstance(resp, dict):
        return f"{label}: fetch returned {type(resp).__name__} ({url})"
    if resp.get("status") is None:
        return f"{label}: request failed ({url}): {resp.get('error') or 'no status'}"
    return None


def check(package: str, version: str, *, fetch: Callable = _io.http_get,
          now: Optional[datetime.datetime] = None) -> dict:
    """Advisory hold report for submitting ``package`` at ``version``. Never raises."""
    try:
        return _check(package, version, fetch, now)
    except Exception as exc:  # noqa: BLE001 - advisory stage must never break cran-prep
        return _envelope("warn", "incomplete",
                         messages=[f"Submission-hold check failed: {type(exc).__name__}: {exc}"],
                         text="Submission holds: incomplete (internal error)")


def _check(package, version, fetch, now):
    if not _io.valid_package_name(package):
        return _envelope("warn", "incomplete",
                         messages=[f"Invalid R package name: {package!r}"],
                         text="Submission holds: incomplete (invalid package name)")
    today = (now or datetime.datetime.now(datetime.timezone.utc)).date()
    findings: list[dict] = []
    notes: list[str] = []
    problems: list[str] = []

    # --- queue ---------------------------------------------------------
    queued_in = []
    for queue in QUEUES:
        url = f"{CRAN}/incoming/{queue}/"
        resp = fetch(url)
        bad = _problem(f"incoming/{queue}", url, resp)
        if bad is None and resp["status"] != 200:
            bad = f"incoming/{queue}: HTTP {resp['status']} ({url})"
        if bad:
            problems.append(bad)
            continue
        for name, ver in _TARBALL_RE.findall(resp["body"]):
            if name == package:
                queued_in.append((queue, ver))
    for queue, ver in queued_in:
        findings.append({
            "kind": "queued", "severity": "warn", "queue": queue,
            "message": (f"{package}_{ver}.tar.gz is in CRAN's incoming/{queue} queue. "
                        "CRAN asks for no further submission of a package while an "
                        "upload is pending and you have no reply."),
        })

    # --- published state ------------------------------------------------
    page_url = f"{CRAN}/web/packages/{package}/index.html"
    resp = fetch(page_url)
    bad = _problem("package page", page_url, resp)
    on_cran = False
    cran_version = None
    if bad:
        problems.append(bad)
    elif resp["status"] == 404:
        notes.append(f"{package} is not on CRAN: spacing, settle-time and version "
                     "checks do not apply to a first submission.")
    elif resp["status"] != 200:
        problems.append(f"package page: HTTP {resp['status']} ({page_url})")
    else:
        pub = _PUBLISHED_RE.search(resp["body"])
        ver = _VERSION_RE.search(resp["body"])
        if not pub or not ver:
            problems.append(f"package page: Published/Version not found ({page_url}); "
                            "the page layout may have changed")
        else:
            on_cran, cran_version = True, ver.group(1)
            published = _parse_date(pub.group(1))
            days = (today - published).days
            if days <= SETTLE_DAYS:
                findings.append({
                    "kind": "settling", "severity": "warn", "days": days,
                    "message": (f"{package} {cran_version} was published {pub.group(1)}. "
                                "CRAN asks you to wait at least 48 hours for the check page to "
                                "update before submitting corrections (the date has no time, so "
                                "this may be under 48 hours).")})
            if days < TOO_SOON_DAYS:
                findings.append({
                    "kind": "too_soon", "severity": "warn", "days": days,
                    "message": (f"Published {days} day(s) ago. CRAN's guidance for established "
                                "packages is no more than one update every 1-2 months; this is "
                                "guidance, and fixes for CRAN-reported problems are the usual "
                                "exception.")})
            elif days < GUIDANCE_DAYS:
                findings.append({
                    "kind": "within_guidance", "severity": "info", "days": days,
                    "message": (f"Published {days} days ago, inside CRAN's 1-2 month "
                                "guidance for updates.")})

    # --- version must increase -------------------------------------------
    known = []
    if on_cran:
        known.append(("CRAN", cran_version))
        arch_url = f"{CRAN}/src/contrib/Archive/{package}/"
        resp = fetch(arch_url)
        bad = _problem("archive listing", arch_url, resp)
        if bad:
            problems.append(bad)
        elif resp["status"] == 200:
            known.extend(("archive", v) for v, _d in _ARCHIVE_ROW_RE.findall(resp["body"]))
        elif resp["status"] != 404:
            problems.append(f"archive listing: HTTP {resp['status']} ({arch_url})")
    mine = parse_version(version)
    if on_cran:
        if mine is None:
            problems.append(f"DESCRIPTION version {version!r} is not a numeric R version")
        else:
            top = max(((parse_version(v), src, v) for src, v in known if parse_version(v)),
                      key=lambda t: t[0], default=None)
            if top and _compare(mine, top[0]) <= 0:
                findings.append({
                    "kind": "version_not_increased", "severity": "warn",
                    "message": (f"DESCRIPTION version {version} is not above {top[2]} "
                                f"({top[1]}). Every submission needs an increased version.")})

    warn = any(f["severity"] == "warn" for f in findings)
    outcome = "incomplete" if problems else "measured"
    text = _text(package, version, findings, problems, on_cran, queued_in)
    messages = [text] + [f["message"] for f in findings] + notes + problems
    counts = {"queued": len(queued_in), "findings": len(findings)}
    return _envelope("warn" if (warn or problems) else "ok", outcome, findings=findings,
                     messages=messages, text=text, counts=counts)


def _text(package, version, findings, problems, on_cran, queued_in):
    if problems:
        return (f"Submission holds for {package} {version}: incomplete "
                f"({len(problems)} page(s) not read)")
    kinds = ", ".join(sorted({f["kind"] for f in findings}))
    if not findings:
        where = "on CRAN" if on_cran else "not on CRAN"
        return f"Submission holds for {package} {version}: none found ({where})"
    return f"Submission holds for {package} {version}: {kinds}"


# --- policy watch ------------------------------------------------------------

def normalize_policy(raw: str) -> str:
    """Policy page text: no markup, entities decoded, one space, plain quotes and dashes."""
    body = re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)
    body = re.sub(r"<[^>]+>", " ", body)
    body = html.unescape(body).replace("–", "-").replace("—", "-")
    body = body.replace("‘", "'").replace("’", "'")
    body = body.replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", body).strip().lower()


def policy_snapshot(*, fetch: Callable = _io.http_get,
                    now: Optional[datetime.datetime] = None) -> dict:
    """Current policy state: ``{ok, revision, sha256, anchors, missing, fetched_at, error}``."""
    resp = fetch(POLICY_URL)
    bad = _problem("policy page", POLICY_URL, resp)
    if bad is None and resp["status"] != 200:
        bad = f"policy page: HTTP {resp['status']} ({POLICY_URL})"
    if bad is None and not str(resp.get("body", "")).strip():
        bad = f"policy page: empty body ({POLICY_URL})"
    if bad:
        return {"ok": False, "error": bad}
    text = normalize_policy(resp["body"])
    anchors = {rule: re.search(pattern, text) is not None for rule, pattern in ANCHORS.items()}
    rev = _REVISION_RE.search(resp["body"])
    stamp = (now or datetime.datetime.now(datetime.timezone.utc)).isoformat()
    return {"ok": True, "revision": rev.group(1) if rev else None,
            "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "anchors": anchors, "missing": sorted(r for r, ok in anchors.items() if not ok),
            "fetched_at": stamp, "error": None}


def policy_diff(previous: Optional[dict], current: dict) -> dict:
    """Compare a saved snapshot with the current one.

    ``state`` is ``unreachable`` | ``first_seen`` | ``unchanged`` | ``changed``;
    ``rules_may_have_moved`` is true when any anchor phrase is missing, whether or
    not the hash changed (a rule can also vanish in the very first snapshot).
    """
    if not current.get("ok"):
        return {"state": "unreachable", "rules_may_have_moved": False,
                "message": current.get("error", "policy page not read")}
    moved = bool(current["missing"])
    if not previous or not previous.get("sha256"):
        state = "first_seen"
    elif previous["sha256"] == current["sha256"]:
        state = "unchanged"
    else:
        state = "changed"
    parts = [f"CRAN policy: {state.replace('_', ' ')}"]
    if state == "changed":
        parts.append(f"revision {previous.get('revision')} -> {current['revision']}")
    if moved:
        parts.append("anchors missing: " + ", ".join(current["missing"])
                     + "; rules may have changed, re-read policies.html")
    else:
        parts.append("anchors verified")
    return {"state": state, "rules_may_have_moved": moved, "missing": current["missing"],
            "revision": current["revision"], "message": "; ".join(parts)}


def default_snapshot_path() -> Path:
    return Path.home() / ".rforge" / "cran-policy" / "snapshot.json"


def load_snapshot(path: Path) -> Optional[dict]:
    try:
        data = json.loads(Path(path).read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def save_snapshot(path: Path, snapshot: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(snapshot, indent=2, sort_keys=True))
    tmp.replace(path)


# --- CLI -----------------------------------------------------------------------

def _main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(prog="lib._cransubmit", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("holds", help="advisory submission-hold report")
    h.add_argument("--path", default=".")
    h.add_argument("--package")
    h.add_argument("--version")
    h.add_argument("--format", choices=("text", "json"), default="text")
    p = sub.add_parser("policy", help="diff CRAN's policy page against the saved snapshot")
    p.add_argument("--save", action="store_true", help="write the snapshot after a successful read")
    p.add_argument("--snapshot", help="snapshot file (default ~/.rforge/cran-policy/snapshot.json)")
    p.add_argument("--format", choices=("text", "json"), default="text")
    args = ap.parse_args(argv)

    if args.cmd == "holds":
        package, version = args.package, args.version
        if not (package and version):
            from .discovery import read_description
            desc = read_description(Path(args.path) / "DESCRIPTION")
            if desc is None:
                print("error: pass --package and --version, or --path to a package", file=sys.stderr)
                return 2
            package, version = package or desc.package, version or desc.version
        env = check(package, version)
        print(json.dumps(env, indent=2) if args.format == "json" else "\n".join(env["messages"]))
        return 2 if env["outcome"] == "incomplete" else (1 if env["status"] == "warn" else 0)

    path = Path(args.snapshot).expanduser() if args.snapshot else default_snapshot_path()
    current = policy_snapshot()
    result = policy_diff(load_snapshot(path), current)
    saved = False
    if args.save and current.get("ok"):
        save_snapshot(path, current)
        saved = True
    result["saved"] = saved
    print(json.dumps(result, indent=2) if args.format == "json" else result["message"])
    return 2 if result["state"] == "unreachable" else (1 if result["rules_may_have_moved"] or result["state"] == "changed" else 0)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(_main())
