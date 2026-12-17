"""Release sources and read-only evidence checks for cran-comments.md (#165)."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
import os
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
            ["git", "--no-replace-objects", "-C", str(root), *args], check=True, capture_output=True,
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


def preflight(root):
    """Raise ValueError/OSError if cran-comments.md could not be read and written later."""
    target = root / "cran-comments.md"
    if target.is_symlink():
        raise ValueError("Refusing to write through a symlink to cran-comments.md.")
    if target.exists():
        target.read_text(encoding="utf-8")
        if not os.access(target, os.W_OK):
            raise ValueError("cran-comments.md is not writable.")
    elif not os.access(root, os.W_OK):
        raise ValueError("Package directory is not writable.")


def _publish_new(target, text):
    """Write a temp file beside target, then link it into place without overwriting."""
    fd, name = tempfile.mkstemp(prefix=".cran-comments-", dir=target.parent)
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            out.write(text)
        os.link(tmp, target)  # raises FileExistsError when target exists
    finally:
        tmp.unlink(missing_ok=True)


def write_draft(root, text, tagged):
    target = root / "cran-comments.md"
    if tagged:
        try:
            _publish_new(target, text)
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
_NUMBERS = "zero one two three four five six seven eight nine ten eleven twelve".split()
_MAC = {"monterey": "12", "ventura": "13", "sonoma": "14", "sequoia": "15", "tahoe": "26"}


_READ_DATE = re.compile(r"\b(?:read|as of|checked|retrieved|accessed)(?:\s+on)?\s+(\d{4}-\d{2}-\d{2})\b", re.I)


def _date_state(text, floor=None):
    """ok | missing | stale | ambiguous for the read date of one statement."""
    found = _DATE.findall(text)
    if not found:
        return "missing"
    if len(found) > 1:
        labeled = set(_READ_DATE.findall(text))
        if len(labeled) != 1:
            return "ambiguous"
        found = list(labeled)
    try:
        when = date.fromisoformat(found[0])
    except ValueError:
        return "stale"
    if when > datetime.now(timezone.utc).date() or (floor is not None and when < floor):
        return "stale"
    return "ok"


def _dated(text, floor=None):
    return _date_state(text, floor) == "ok"


def _strip_md(sentence):
    """Drop heading marks, one list marker and Markdown emphasis; keep underscores inside words."""
    text = re.sub(r"^[-+*]\s+", "", sentence.lstrip("# ").strip())
    return re.sub(r"(?<!\w)_+|_+(?!\w)|\*+", "", text).strip()


def _normalize(sentence):
    """Drop Markdown emphasis, heading marks and read dates."""
    return re.sub(r"\s+", " ", _DATE.sub("", _strip_md(sentence))).strip()


_ROW_COUNT = re.compile(r"\b(?:\d{1,4}|" + "|".join(_NUMBERS) + r")\b", re.I)


_PLATFORM_WORDS = {
    "windows", "linux", "macos", "mac", "os", "x", "ubuntu", "debian", "fedora", "solaris",
    "clang", "gcc", "gfortran", "valgrind", "asan", "ubsan", "atlas", "mkl", "nold", "noremap",
    "intel", "arm64", "aarch64", "x86", "x86_64", "r", "devel", "release", "patched", "oldrel",
    "on", "and", "or", "with", "the", "a", *_MAC,
}


def _platform_only(item):
    """True when a list entry holds nothing but platform names, versions and joiners."""
    text = _strip_md(item).rstrip(".")
    if _FLAVOR.fullmatch(text.strip()):
        return True
    words = re.findall(r"[A-Za-z_][\w.-]*|\d[\w.-]*", text)
    return bool(words) and all(
        w.lower() in _PLATFORM_WORDS or _FLAVOR.fullmatch(w) or re.fullmatch(r"v?\d[\w.-]*", w)
        for w in words)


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
              "latest_check": None, "manual_claims": 0}
    line = 0

    def warn(rule, message):
        findings.append({"rule": rule, "line": line, "message": message})
        if result["status"] == "ok":
            result["status"] = "warn"

    def note(rule, message):
        findings.append({"rule": rule, "line": line, "message": message})

    if not path.is_file() or path.is_symlink():
        warn("missing-comments", "Expected a regular cran-comments.md file.")
        result["status"] = "incomplete"
        return result
    text = path.read_text(encoding="utf-8")
    candidates = [root / "00check.log", root / f"{package}.Rcheck/00check.log",
                  root.parent / f"{package}.Rcheck/00check.log", *map(Path, logs)]
    floor = None
    latest = max((p for p in candidates if p.is_file()), key=lambda p: p.stat().st_mtime_ns, default=None)
    if latest:
        result["latest_check"] = str(latest)
        floor = datetime.fromtimestamp(latest.stat().st_mtime, timezone.utc).date()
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
            head_state = _date_state(_strip_md(raw), floor) if in_section else "missing"
            section_dated = head_state == "ok"
            if head_state == "ambiguous":
                warn("ambiguous-date", "Several dates in one heading; mark the read date "
                                       "with 'read', 'as of' or 'checked'.")
            elif head_state == "stale":
                warn("stale-date", "The read date predates the newest check log or is in the future.")
            if _PAGE.search(raw) and not _FLAVOR.search(raw) and not _VERSION.search(_DATE.sub("", raw)) and not _STATUS.search(raw):
                listing = False
                continue
        if _DAY.search(_strip_md(raw)):
            warn("day-count", "Refresh the feasibility NOTE day count before uploading.")
        heading = re.match(r"^(?:#+\s*)?(?:platforms? )?not run\b\s*(?::\s*(.*)|$)", raw.replace("**", ""), re.I)
        bullet = bool(listing and re.match(r"^[-*+]\s", raw))

        def review(text_):
            state = _date_state(_strip_md(text_), floor)
            if state == "ok" or (state == "missing" and section_dated):
                pass
            elif state == "ambiguous":
                warn("ambiguous-date", "Several dates in one statement; mark the read date "
                                       "with 'read', 'as of' or 'checked'.")
            elif state == "stale":
                warn("stale-date", "The read date predates the newest check log or is in the future.")
            else:
                warn("undated", "Add a YYYY-MM-DD read date to the CRAN claim.")
            result["manual_claims"] += 1
            note("manual-claim", "Compare this CRAN statement with the CRAN check page yourself; "
                                 "the audit does not read prose claims.")

        if heading or bullet:
            listing = True
            items = (heading[1] or "") if heading else raw[2:]
            if items.strip() and not _platform_only(items):
                review(items)  # not a platform declaration: audit it as a claim
                continue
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
            norm = _normalize(claim)
            counted = in_section and _OS.search(norm) and "row" in norm.lower()
            row_count = "row" in norm.lower() and _OS.search(norm) and _ROW_COUNT.search(norm)
            if _FLAVOR.search(norm) or _PAGE.search(norm) or counted or row_count:
                review(claim)
    result["not_run"] = sorted(uncovered)
    return result
