"""Release sources and read-only evidence checks for cran-comments.md (#165)."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
import os
import re
import subprocess
import tempfile
import threading
import unicodedata

from . import _cranio, _cranparse


_IGNORABLE = {"Cf", "Mn"}
_MAX_ENTRIES = 200_000
_MAX_BYTES = 4 << 30
_MAX_LISTING = 128 << 20
_TIMEOUT = 300
_DEVICES = re.compile(r"(con|prn|aux|nul|com[1-9\u00b9\u00b2\u00b3]|lpt[1-9\u00b9\u00b2\u00b3]) *(\..*)?$", re.I)
_UNSAFE_CHARS = re.compile(r'[<>"|?*\x00-\x1f]')


def _fold(part: str) -> str:
    """Casefold with Unicode ignorable characters removed, as HFS+ and NTFS compare names."""
    return "".join(c for c in unicodedata.normalize("NFC", part)
                   if unicodedata.category(c) not in _IGNORABLE).casefold()


def _bad_part(part: str) -> bool:
    """True for a component that is unsafe to write: special, drive-like, a Windows device or
    illegal name, a trailing dot or space, or a .git alias (including NTFS short names)."""
    if part in {"", ".", ".."} or "\\" in part or ":" in part or _UNSAFE_CHARS.search(part) \
            or part != part.rstrip(". ") or _DEVICES.match(part):
        return True
    plain = _fold(part)
    return plain == ".git" or re.fullmatch(r"gi(?:t|[0-9a-f]{4})~\d+", plain) is not None


def _records(stream, limit: int):
    """Yield NUL-separated records from a stream, refusing a listing larger than `limit` bytes."""
    rest, total = b"", 0
    while True:
        chunk = stream.read(1 << 16)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise ValueError(f"Unsupported tagged tree: listing is larger than {limit} bytes.")
        *done, rest = (rest + chunk).split(b"\0")
        yield from done
    if rest:
        yield rest


def _tree_entries(root: Path, commit: str):
    """Regular files of the tagged commit as (mode, blob sha, path), read from the tree object.

    `git archive` applies export-ignore and export-subst, so it can differ from the tag.
    The listing is streamed and stops at the entry or byte cap, so a tree built from reused
    sub-trees cannot be buffered whole.
    """
    try:
        proc = subprocess.Popen(["git", "--no-replace-objects", "-C", str(root), "ls-tree", "-r", "-z",
                                 "--full-tree", commit], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError as exc:
        raise ValueError("Cannot list the tagged tree.") from exc
    timed_out = []

    def expire():
        timed_out.append(True)
        try:
            proc.kill()
        except OSError:
            pass

    timer = threading.Timer(_TIMEOUT, expire)
    try:
        timer.start()
        entries = _checked_entries(_records(proc.stdout, _MAX_LISTING))
    finally:
        timer.cancel()
        if proc.poll() is None:
            try:
                proc.kill()
            except OSError:
                pass
        proc.stdout.close()
        code = proc.wait()
    if timed_out:
        raise ValueError("Listing the tagged tree timed out.")
    if code:
        raise ValueError("Cannot list the tagged tree.")
    return entries


def _checked_entries(records):
    entries, files, folders, spelled = [], set(), set(), {}
    for record in filter(None, records):
        if len(entries) >= _MAX_ENTRIES:
            raise ValueError(f"Unsupported tagged tree: more than {_MAX_ENTRIES} files.")
        meta, _, name = record.partition(b"\t")
        mode, kind, sha = meta.decode("ascii").split(" ")
        try:
            path = name.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Unsupported tagged entry: path is not UTF-8.") from exc
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise ValueError(f"Unsupported tagged entry: {path} (mode {mode}).")
        parts = path.split("/")
        if any(_bad_part(part) for part in parts):
            raise ValueError(f"Unsupported tagged entry: {path}")
        key = [_fold(p) for p in parts]
        for i in range(1, len(key)):
            if spelled.setdefault("/".join(key[:i]), "/".join(parts[:i])) != "/".join(parts[:i]):
                raise ValueError(f"Tagged paths collide: {path}")
        folders.update("/".join(key[:i]) for i in range(1, len(key)))
        full = "/".join(key)
        if full in files or full in folders:
            raise ValueError(f"Tagged paths collide: {path}")
        files.add(full)
        entries.append((mode, sha, path))
    if files & folders:
        raise ValueError("Tagged paths collide: a file and a folder share a name.")
    return entries


_CHUNK = 1 << 20


def _copy_exact(src, dst, size: int) -> None:
    """Copy exactly `size` bytes from a stream in bounded chunks."""
    left = size
    while left:
        chunk = src.read(min(_CHUNK, left))
        if not chunk:
            raise ValueError("Tagged blob ended early.")
        dst.write(chunk)
        left -= len(chunk)


def _write_blobs(root: Path, entries, source: Path) -> None:
    """Stream each blob's raw committed bytes into `source` (no eol, ident or replace-ref conversion)."""
    if not entries:
        return
    timed_out = []
    total = 0
    with tempfile.TemporaryFile() as wanted:
        wanted.write("".join(sha + "\n" for _mode, sha, _path in entries).encode("ascii"))
        wanted.seek(0)
        proc = subprocess.Popen(["git", "--no-replace-objects", "-C", str(root), "cat-file", "--batch"],
                                stdin=wanted, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)

        def expire():
            timed_out.append(True)
            try:
                proc.kill()
            except OSError:
                pass

        timer = threading.Timer(_TIMEOUT, expire)
        try:
            timer.start()
            for mode, sha, path in entries:
                head = proc.stdout.readline().rstrip(b"\n").split(b" ")
                if timed_out:
                    raise ValueError("Reading the tagged tree timed out.")
                if (len(head) != 3 or head[0].decode("ascii", "replace") != sha or head[1] != b"blob"
                        or not head[2].isdigit()):
                    raise ValueError(f"Cannot read tagged blob {sha}.")
                size = int(head[2])
                total += size
                if total > _MAX_BYTES:
                    raise ValueError(f"Unsupported tagged tree: more than {_MAX_BYTES} bytes.")
                dest = source.joinpath(*path.split("/"))
                if not dest.is_relative_to(source):
                    raise ValueError(f"Unsupported tagged entry: {path}")
                made = dest.parent
                made.mkdir(parents=True, exist_ok=True)
                for folder in (made, *made.parents):
                    if folder == source.parent:
                        break
                    if os.path.lexists(folder / ".git"):
                        raise ValueError(f"Unsupported tagged entry: {path}")
                try:
                    with dest.open("xb") as out:
                        _copy_exact(proc.stdout, out, size)
                except FileExistsError as exc:
                    raise ValueError(f"Tagged paths collide: {path}") from exc
                if proc.stdout.read(1) != b"\n":
                    raise ValueError(f"Cannot read tagged blob {sha}.")
                if mode == "100755":
                    dest.chmod(0o755)
        except ValueError:
            if timed_out:
                raise ValueError("Reading the tagged tree timed out.") from None
            raise
        finally:
            timer.cancel()
            if proc.poll() is None:
                try:
                    proc.kill()
                except OSError:
                    pass
            proc.stdout.close()
            proc.wait()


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
    entries = _tree_entries(root, commit)
    with tempfile.TemporaryDirectory(prefix="rforge-tag-") as temp:
        source = Path(temp) / "package"
        source.mkdir()
        _write_blobs(root, entries, source)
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
