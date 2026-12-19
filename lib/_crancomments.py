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
_FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})(.*)$")
_LEGACY = re.compile(r"^(?:#+\s*)?(?:platforms? )?not run\b\s*(?::|$)", re.I)
_KEYS = {"read", "not-run"}
_FLAVOR_NAME = re.compile(r"r-[a-z0-9]+(?:-[a-z0-9_]+)+")
_TODO = "TODO"
BLOCK_TEMPLATE = ("```rforge-cran\n"
                  f"read: {_TODO}\n"
                  f"not-run: {_TODO}\n"
                  "```\n")


def _mentions(raw):
    """True for a fence-like line that names rforge-cran in any spelling, case or separator."""
    return bool(re.search(r"[`~]{3,}", raw)) and "rforgecran" in re.sub(r"[^a-z]", "", raw.lower())


def _scan(text):
    """Split comments into prose lines and rforge-cran blocks.

    Returns (prose, blocks, problems): prose is [(line number, text)] outside every fence;
    blocks is [(line number, [(line number, body line)])]; problems is [(line number, message)].
    Content of any other fence is skipped. A block must open at column 0 with the info string
    exactly `rforge-cran`; any other spelling of that header, and any fence left open at the end
    of the file, is a problem, so nothing can hide a block silently.
    """
    prose, blocks, problems = [], [], []
    fence = None
    for n, raw in enumerate(text.lstrip("\ufeff").splitlines(), 1):
        if fence is None:
            m = _FENCE.match(raw)
            if m and m[2][0] == "`" and "`" in m[3]:
                m = None  # inline code, not a fence (CommonMark 4.5)
            if not m:
                if _mentions(raw):
                    problems.append((n, "Write the rforge-cran fence at column 0 as exactly "
                                        "```rforge-cran."))
                prose.append((n, raw))
                continue
            indent, marks, info = m.groups()
            info = info.strip()
            exact = not indent and info == "rforge-cran"
            if not exact and _mentions(raw):
                problems.append((n, "Write the rforge-cran fence at column 0 as exactly "
                                    "```rforge-cran."))
            fence = {"char": marks[0], "len": len(marks), "line": n, "body": [] if exact else None}
            continue
        closing = re.fullmatch(r" {0,3}(`{3,}|~{3,})\s*", raw)
        if closing and closing[1][0] == fence["char"] and len(closing[1]) >= fence["len"]:
            if fence["body"] is not None:
                blocks.append((fence["line"], fence["body"]))
            fence = None
        elif fence["body"] is not None:
            fence["body"].append((n, raw))
        elif _mentions(raw):
            problems.append((n, "An rforge-cran header sits inside another code fence; close "
                                "that fence first."))
    if fence is not None:
        what = "rforge-cran block" if fence["body"] is not None else "code fence"
        problems.append((fence["line"], f"The {what} is not closed."))
    return prose, blocks, problems


def _parse_block(body):
    """(read, not_run, problems, unfilled) from one block body."""
    read, not_run, problems, unfilled, seen = None, [], [], False, set()
    for n, raw in body:
        if not raw.strip():
            continue
        key, sep, value = raw.partition(":")
        key, value = key.strip(), value.strip()
        if not sep or key not in _KEYS or not value:
            problems.append((n, f"Expected 'read: YYYY-MM-DD' or 'not-run: <flavor>', got: {raw.strip()[:60]}"))
        elif value.upper() == _TODO:
            unfilled = True
        elif key == "read":
            if "read" in seen:
                problems.append((n, "Duplicate read key."))
            elif not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                problems.append((n, "read must be an ISO date (YYYY-MM-DD)."))
            else:
                try:
                    read = date.fromisoformat(value)
                except ValueError:
                    problems.append((n, "read is not a real date."))
            seen.add("read")
        else:
            not_run.append((n, value))
    if "read" not in seen and not unfilled:
        problems.append((body[0][0] if body else 0, "The block needs a read date."))
    return read, not_run, problems, unfilled


def audit(root, package, *, live=False, logs=(), source=None):
    """Inspect existing comments before a write or during a network-opt-in --check.

    Only the fenced `rforge-cran` block is read for platforms and dates. Prose is never parsed
    for either; one unconditional `manual-review` note says so.
    """
    path = root / "cran-comments.md"
    findings = []
    result = {"kind": "comments", "findings": findings, "not_run": None, "status": "ok",
              "latest_check": None}

    def add(rule, message, line=0, level="warn"):
        findings.append({"rule": rule, "line": line, "message": message})
        if level == "incomplete":
            result["status"] = "incomplete"
        elif level == "warn" and result["status"] == "ok":
            result["status"] = "warn"

    if not path.is_file() or path.is_symlink():
        add("missing-comments", "Expected a regular cran-comments.md file.", level="incomplete")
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
            add("older-than-check", f"Comments predate {latest}.")
    else:
        add("no-check-log", "No 00check.log found, so the read date cannot be compared with a check run.",
            level="note")
    if source and re.findall(r"^Source commit: (.+)$", text, re.M) != [source["commit"]]:
        add("source-mismatch", "Comments lack the selected release commit.")
    flavors = {}
    if live:
        pages = _cranio.fetch_pages(package, fetch=_cranio.http_get)
        result["read_at"] = datetime.now(timezone.utc).isoformat()
        try:
            if pages["outcome"] == "not_on_cran":
                pages = _cranio.fetch_flavors_page(fetch=_cranio.http_get)
                add("not-on-cran", "The package is not on CRAN yet; flavor names were checked "
                                   "against the flavors page only.", level="note")
            if pages["outcome"] != "ok":
                raise ValueError(pages["error"])
            flavors = _cranparse.parse_flavors(pages["flavors_html"])
            if not flavors:
                raise ValueError("empty CRAN data")
        except ValueError as exc:
            add("cran-unavailable", str(exc), level="incomplete")
    prose, blocks, problems = _scan(text)
    for n, message in problems:
        add("malformed-block", message, n, "incomplete")
    for n, line in prose:
        plain = line.strip().replace("`", "").replace("*", "")
        if _DAY.search(plain.replace("_", "")):
            add("day-count", "Refresh the feasibility NOTE day count before uploading.", n)
        if _LEGACY.match(plain):
            add("legacy-not-run", "Prose 'Not run' is not read. Declare gaps in an rforge-cran block.", n)
    if len(blocks) > 1:
        add("malformed-block", "Only one rforge-cran block is allowed.", blocks[1][0], "incomplete")
    elif blocks:
        line, body = blocks[0]
        read, not_run, bad, unfilled = _parse_block(body)
        for n, message in bad:
            add("malformed-block", message, n, "incomplete")
        if unfilled:
            add("unfilled-block", "Fill in the TODO values of the rforge-cran block "
                                  "(read date and not-run flavors).", line, "incomplete")
        if read is not None and (read > datetime.now(timezone.utc).date()
                                 or (floor is not None and read < floor)):
            add("stale-date", "The read date predates the newest check log or is in the future.", line)
        if not (bad or unfilled or problems):
            names = [v for _n, v in not_run]
            for n, v in not_run:
                if (v not in flavors) if flavors else not _FLAVOR_NAME.fullmatch(v):
                    add("unknown-platform", f"No current CRAN flavor is named {v}.", n)
            if live and flavors:
                result["not_run"] = sorted({v for v in names if v in flavors})
    else:
        add("no-declaration", "No rforge-cran block was read. Add one, or the skipped platforms and "
                              "read date are undeclared.")
    add("manual-review", "Prose is not read. Compare every CRAN statement with the CRAN check "
                         "page yourself. An ok result covers structure only.", level="note")
    return result
