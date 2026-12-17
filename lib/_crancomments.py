"""Release sources and read-only evidence checks for cran-comments.md (#165)."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile

from . import _cranio, _cranparse


@contextmanager
def release_tree(root: Path, tag: str):
    """Export an exact local tag by immutable commit, never a branch or revision expression."""
    def git(*args):
        return subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True,
            timeout=120, text=True,
        ).stdout.strip()

    ref = "refs/tags/" + tag
    if not tag or tag.startswith("-") or git("rev-parse", "--show-prefix"):
        raise ValueError("Use a local tag name and the package repository root.")
    try:
        git("check-ref-format", ref)
        obj = git("show-ref", "--verify", "--hash", ref)
        commit = git("rev-parse", "--verify", obj + "^{commit}")
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"Cannot resolve local tag {tag!r} to a commit.") from exc
    if re.search(r"^160000 ", git("ls-tree", "-r", commit), re.M):
        raise ValueError("Tagged submodules cannot be included by git archive.")
    with tempfile.TemporaryDirectory(prefix="rforge-tag-") as temp:
        archive = Path(temp) / "source.tar"
        git("archive", "--format=tar", "-o", str(archive), commit)
        source = Path(temp) / "package"
        source.mkdir()
        with tarfile.open(archive) as files:
            for entry in files:
                name = Path(entry.name)
                if (name.is_absolute() or ".." in name.parts or ".git" in name.parts
                        or not (entry.isdir() or entry.isfile())):
                    raise ValueError(f"Unsupported archive entry: {name}")
                dest = source / name
                if entry.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with files.extractfile(entry) as src, dest.open("xb") as dst:
                        shutil.copyfileobj(src, dst)
                    if entry.mode & 0o111:
                        dest.chmod(0o755)
        yield source, {"tag": tag, "commit": commit}


def evidence(source, tests):
    lines = ["## Release evidence", "", f"Source tag: {source['tag']}",
             f"Source commit: {source['commit']}"]
    if tests["outcome"] == "measured" and not any(
        f["kind"] in {"driver_error", "no_test_check", "none_ran"} for f in tests["findings"]
    ):
        c = tests["counts"]
        lines.extend(["", "Local CRAN-mode run on the tagged source tarball",
                      f"Test cases: {c['tests_run']} (including skips)",
                      f"Skipped: {c['tests_skipped']}", f"Failed: {c['tests_failed']}",
                      f"Test files run: {c['files_run']} of {c['files_present']}"])
        if tests["status"] != "ok":
            lines.append("Review CRAN-mode findings before using these counts.")
    else:
        lines.append("CRAN-mode tests not measured reliably. Review the stage report.")
    return "\n".join(lines) + "\n\n"


def write_draft(root, text, tagged):
    target = root / "cran-comments.md"
    if tagged:
        try:
            with target.open("x", encoding="utf-8") as out:
                out.write(text)
            return target
        except FileExistsError:
            target = Path(tempfile.mkdtemp(prefix="rforge-draft-")) / target.name
    if target.is_symlink():
        raise ValueError("Refusing to write through a symlink to cran-comments.md.")
    target.write_text(text, encoding="utf-8")
    return target


_DAY = re.compile(r"\bdays? since (?:the )?last (?:update|submission|release)\s*[:=]?\s*\d+|\b\d+ days? since (?:the )?last (?:update|release|submission)", re.I)
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_FLAVOR = re.compile(r"\br-(?:devel|patched|release|oldrel\d*)-[\w-]+", re.I)
_VERSION = re.compile(r"(?<![\w.-])v?(\d+(?:[.-]\d+)+)(?![\w-])", re.I)
_STATUS = re.compile(r"\b(OK|ERROR|WARN(?:ING)?|NOTE|FAIL)\b", re.I)
_PAGE = re.compile(r"\bCRAN(?:'s|’s)? (?:check(?:s| results)?|page|status|results|flavors?|rows?)\b|\b(?:rows?|flavors?) (?:still )?(?:show|report|have)", re.I)
_OS = re.compile(r"\b(?:windows|linux|macos)\b", re.I)
_NEGATED = re.compile(r"\b(?:no longer|not|never|formerly|previously|used to|was|were|"
                      r"resolved|fixed|cleared|no|without|neither|nor)\b|n['’]t"
                      r"|\b(?:0|zero)\s+(?:errors?|warn(?:ing)?s?|notes?|fails?)\b", re.I)
_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_MAC = {"monterey": "12", "ventura": "13", "sonoma": "14", "sequoia": "15", "tahoe": "26"}


def _dated(text):
    for raw in _DATE.findall(text):
        try:
            if date.fromisoformat(raw) <= datetime.now(timezone.utc).date():
                return True
        except ValueError:
            pass
    return False


def _compare(sentence, rows, warn):
    """Compare unambiguous literal claims. Keep unknown prose visible for manual review."""
    if _NEGATED.search(sentence):
        warn("unverified-claim", "Negated or historical claim; compare it manually with CRAN.")
        return
    text = _DATE.sub("", sentence)
    quantified = [m for m in re.finditer(r"\b(\w+)\s+(?:Windows|Linux|macOS)\b", text, re.I)
                  if m[1].lower() in _NUMBERS or m[1].isdecimal()]
    names = list(_FLAVOR.finditer(text))
    if len(quantified) > 1 or (quantified and names):
        warn("unverified-claim", "Mixed or several platform counts in one statement; compare each manually.")
        return
    if names:
        for i, name in enumerate(names):
            key = name.group().lower()
            row = rows.get(key)
            end = names[i+1].start() if i+1 < len(names) else len(text)
            part = text[name.end():end] if len(names) > 1 else _FLAVOR.sub("", text)
            versions = _VERSION.findall(part)
            statuses = _STATUS.findall(part)
            if not row or not (versions or statuses) or len(versions) > 1 or len(statuses) > 1:
                warn("unverified-claim", f"Check {key} manually.")
                continue
            if versions and versions[0] != row["version"]:
                warn("version-mismatch", f"{key} claims {versions[0]}, CRAN shows {row['version']}.")
            if statuses and statuses[0].upper().replace("WARNING", "WARN") != row["status"]:
                warn("status-mismatch", f"{key} claims {statuses[0]}, CRAN shows {row['status']}.")
        return
    systems = {s.lower() for s in _OS.findall(text)}
    versions = _VERSION.findall(text)
    count = re.search(r"\b(\w+)\s+(?:Windows|Linux|macOS)\b", text, re.I)
    if systems and count and len(versions) == 1 and "row" in text.lower():
        word = count[1].lower()
        expected = _NUMBERS.index(word) if word in _NUMBERS else int(word) if word.isdecimal() and len(word)<5 else None
        pool = [r for key, r in rows.items() if any(f"-{s}-" in key for s in systems)]
        statuses = _STATUS.findall(text)
        if expected is not None and pool and len(statuses) <= 1:
            actual = sum(r["version"] == versions[0] and (
                not statuses or r["status"] == statuses[0].upper().replace("WARNING", "WARN")
            ) for r in pool)
            if actual != expected:
                warn("count-mismatch", f"Claimed {expected} rows at {versions[0]}, found {actual}.")
            return
    warn("unverified-claim", "Compare this statement manually with the CRAN check page.")


def _not_run(item, flavors):
    if _FLAVOR.search(item):
        return set(_FLAVOR.findall(item.lower())) & flavors.keys()
    words = re.findall(r"[\w.]+", item.lower().rstrip("."))
    terms = [_MAC.get(w, w) for w in words if w not in {"on", "and", "or"}]
    return {name for name, info in flavors.items() if terms and all(
        re.search(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])",
                  (name + " " + (info.get("os_info") or "")).lower())
        for term in terms)}


def audit(root, package, *, live=False, logs=(), source=None):
    """Inspect existing comments before a write or during a network-opt-in --check."""
    path = root / "cran-comments.md"
    findings = []
    result = {"kind": "comments", "findings": findings, "not_run": [], "status": "ok",
              "latest_check": None, "claims_reviewed": 0}
    line = 0

    def warn(rule, message):
        findings.append({"rule": rule, "line": line, "message": message})
        if result["status"] == "ok":
            result["status"] = "warn"

    if not path.is_file() or path.is_symlink():
        warn("missing-comments", "Expected a regular cran-comments.md file.")
        result["status"] = "incomplete"
        return result
    text = path.read_text(encoding="utf-8")
    candidates = [root / "00check.log", root / f"{package}.Rcheck/00check.log",
                  root.parent / f"{package}.Rcheck/00check.log", *map(Path, logs)]
    latest = max((p for p in candidates if p.is_file()), key=lambda p: p.stat().st_mtime_ns, default=None)
    if latest:
        result["latest_check"] = str(latest)
        if path.stat().st_mtime_ns < latest.stat().st_mtime_ns:
            warn("older-than-check", f"Comments predate {latest}.")
    if source and re.findall(r"^Source commit: (.+)$", text, re.M) != [source["commit"]]:
        warn("source-mismatch", "Comments lack the selected release commit.")
    rows, flavors = {}, {}
    if live:
        pages = _cranio.fetch_pages(package, fetch=_cranio.http_get)
        result["read_at"] = datetime.now(timezone.utc).isoformat()
        try:
            if pages["outcome"] != "ok":
                raise ValueError(pages["error"])
            flavors = _cranparse.parse_flavors(pages["flavors_html"])
            parsed = _cranparse.parse_package_page(pages["package_html"])
            rows = {r["flavor"]: r for r in parsed["rows"]}
            if not rows or not flavors:
                raise ValueError("empty CRAN data")
        except ValueError as exc:
            warn("cran-unavailable", str(exc))
            result["status"] = "incomplete"
    listing = False
    section_dated = in_section = False
    uncovered = set()
    for line, raw in enumerate(text.splitlines(), 1):
        raw = raw.strip().replace("`", "")
        if not raw:
            continue
        if raw.startswith("#"):
            in_section = bool(_PAGE.search(raw))
            section_dated = in_section and _dated(raw)
            if _PAGE.search(raw) and not _FLAVOR.search(raw) and not _VERSION.search(_DATE.sub("", raw)) and not _STATUS.search(raw):
                listing = False
                continue
        if _DAY.search(raw):
            warn("day-count", "Refresh the feasibility NOTE day count before uploading.")
        heading = re.match(r"^(?:#+\s*)?(?:platforms? )?not run\b\s*:?\s*(.*)", raw.replace("**", ""), re.I)
        if heading or (listing and re.match(r"^[-*+]\s", raw)):
            listing = True
            items = heading[1] if heading else raw[2:]
            if live and flavors:
                for item in re.split(r"[,;]|\s+and\s+", items, flags=re.I):
                    if not item.strip():
                        continue
                    hits = _not_run(item, flavors)
                    if not hits:
                        warn("unknown-platform", f"No current flavor matched {item.strip()}.")
                    uncovered.update(hits)
            continue
        listing = False
        for claim in re.split(r"(?<=[.!?])\s+", raw):
            claim = claim.replace("*", "")
            counted = in_section and _OS.search(claim) and "row" in claim.lower()
            if not (_FLAVOR.search(claim) or _PAGE.search(claim) or counted):
                continue
            if not _dated(claim) and not (section_dated and not _DATE.search(claim)):
                warn("undated", "Add a YYYY-MM-DD read date to the CRAN claim.")
            if live and rows:
                result["claims_reviewed"] += 1
                _compare(claim, rows, warn)
    result["not_run"] = sorted(uncovered)
    return result
