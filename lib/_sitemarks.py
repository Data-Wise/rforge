"""`docs:check --standard`, PR 1b rules: brand marks, favicons, emoji and the badge audit (#262). Internal module.

Called from `lib/_sitestd.py`. Every check is offline and stdlib-only. A file that cannot be
read or parsed is an error finding (the standard names it) or an INCOMPLETE reason when the
cause is the environment, never a silent pass.
"""
from __future__ import annotations

import errno
import json
import os
import re
import stat
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
MARK_VIEWBOX = (-30.0, 0.0, 460.0, 460.0)
MARK_DIR = "pkgdown/brand"
FAVICON_DIR = "pkgdown/favicon"
LOGO_PATHS = ("logo.svg", "man/figures/logo.svg", "logo.png", "man/figures/logo.png")  # pkgdown's lookup order
EMOJI_FILES = ("README.md", "README.qmd", "README.Rmd", "NEWS.md", "pkgdown/index.md")
_PNG = b"\x89PNG\r\n\x1a\n"
_PICT = ("\U0001F000-\U0001F2FF\U0001F300-\U0001FAFF\u2600-\u26FF\u2700-\u2712\u2714-\u2716\u2718-\u27BF"
         "\u2B50\u2B55\u2B1B\u2B1C\u231A\u231B\u23E9-\u23FA")
# a pictograph, a regional-indicator flag, a variation selector after one, or a ZWJ joining two
_EMOJI = re.compile(f"[{_PICT}][\uFE0F]?(?:\u200D[{_PICT}][\uFE0F]?)*|[\U0001F1E6-\U0001F1FF]{{2}}|(?<=\\S)\uFE0F")
_SVG_NS = "{http://www.w3.org/2000/svg}svg"
# badge rules that need the ecosystem manifest or the network to reach a verdict
_NEEDS_MANIFEST = {"cran", "rhub"}


def _f(bundle, check, severity, file, message):
    return {"check": check, "severity": severity, "file": file, "line": 1, "function": "", "arg": None,
            "message": message, "bundle": bundle}


def _inside(root, path):
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except (ValueError, OSError, RuntimeError):  # RuntimeError: symlink loop on Python 3.11 and 3.12
        return False


def _mode(path):
    """`st_mode`, or None when nothing is there. A permission problem raises (3.15's pathlib returns False)."""
    try:
        return os.stat(path).st_mode
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
            return None
        raise


def _is_file(path):
    return stat.S_ISREG(_mode(path) or 0)


def _is_dir(path):
    return stat.S_ISDIR(_mode(path) or 0)


def check_svg(root, rel, bundle):
    """A brand mark: no DTD or entities, bounded size, namespaced `svg` root, exact viewBox."""
    bad = lambda msg: [_f(bundle, "standard-mark", "error", rel, msg)]
    path = Path(root) / rel
    if not _inside(root, path):
        return bad("resolves outside the package")
    try:
        if not _is_file(path):
            return bad("is not a regular file")
        if path.stat().st_size > MAX_BYTES:
            return bad("file is over the size cap")
        data = path.read_bytes()
    except OSError as exc:
        return bad(f"unreadable: {type(exc).__name__}")
    try:
        text = data.decode("utf-8")  # UTF-16/32 would hide a DTD from the byte scan, so only UTF-8 is accepted
    except UnicodeDecodeError:
        return bad("is not UTF-8 text")
    if "\x00" in text:
        return bad("contains NUL bytes (looks like UTF-16 without a BOM)")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        return bad("contains a DTD or entity declaration, which the standard rejects")
    try:
        tree = ET.fromstring(data)
    except (ET.ParseError, ValueError) as exc:
        return bad(f"is not parseable SVG ({type(exc).__name__})")
    if tree.tag != _SVG_NS:
        return bad("the root element is not an <svg> in the SVG namespace")
    raw = tree.get("viewBox", "")
    try:
        box = tuple(float(x) for x in raw.replace(",", " ").split())
    except ValueError:
        box = ()
    if box != MARK_VIEWBOX:
        return bad(f"viewBox is {raw!r}; the standard requires '-30 0 460 460'")
    return []


def png_size(path):
    """(width, height) from the IHDR chunk, or None when the file is not a complete PNG header."""
    if not _is_file(path):
        raise OSError("not a regular file")
    with open(path, "rb") as fh:
        data = fh.read(33)
    if len(data) < 33 or data[:8] != _PNG or data[8:12] != b"\x00\x00\x00\x0d" or data[12:16] != b"IHDR":
        return None
    w, h = struct.unpack(">II", data[16:24])
    return (w, h) if w > 0 and h > 0 else None


def _declared_ok(declared, size):
    """`sizes` is a space-separated list of WxH (any case) or `any`; absent or null means nothing to compare."""
    if declared is None:
        return True
    if not isinstance(declared, str) or not declared.strip():
        return False
    tokens = declared.lower().split()
    return "any" in tokens or f"{size[0]}x{size[1]}" in tokens


def _png_paths(favicons, problems):
    """Everything named `*.png` under `favicons`, subfolders included (linked folders are not followed)."""
    found = []
    for folder, dirs, files in os.walk(favicons, onerror=problems.append):
        found += [Path(folder) / name for name in dirs + files if Path(name).suffix.lower() == ".png"]
    return sorted(found)


def check_favicons(root, bundle, failed=None):
    findings = []
    base = Path(root) / FAVICON_DIR
    err = lambda rel, msg: findings.append(_f(bundle, "standard-favicon", "error", rel, msg))
    inside = _inside(root, base)  # first, so nothing outside the package is even looked for
    if inside and not _exists(base):
        return findings
    if not inside or not _is_dir(base):
        err(FAVICON_DIR, "is not a directory inside the package")
        return findings
    os.listdir(base)  # an unreadable favicon folder raises here: audit_marks marks it INCOMPLETE
    problems = []
    for png in _png_paths(base, problems):
        rel = f"{FAVICON_DIR}/{png.relative_to(base).as_posix()}"
        if not _inside(base, png):
            err(rel, f"resolves outside {FAVICON_DIR}/ (a symlink or path that leaves the favicon directory)")
            continue
        try:
            size = png_size(png)
        except OSError as exc:
            err(rel, f"unreadable: {type(exc).__name__}")
            continue
        if size is None:
            err(rel, "is not a complete PNG (bad, empty or truncated header)")
        elif size[0] != size[1]:
            err(rel, f"is {size[0]}x{size[1]}; a favicon must be square")
    for problem in problems:  # a subfolder that could not be listed; what was found is kept
        if failed is None:
            raise problem
        failed(f"favicons could not be listed ({type(problem).__name__})")
    manifest = base / "site.webmanifest"
    rel = f"{FAVICON_DIR}/site.webmanifest"
    try:
        inside = _inside(base, manifest)
        if inside and not _exists(manifest):
            return findings
        if not inside or not _is_file(manifest):
            raise ValueError("is not a regular file inside the favicon directory")
        if manifest.stat().st_size > MAX_BYTES:
            raise ValueError("over the size cap")
        doc = json.loads(manifest.read_text(encoding="utf-8"))
        icons = doc.get("icons") if isinstance(doc, dict) else None
        if not isinstance(icons, list):
            raise ValueError("has no `icons` list")
    except (OSError, UnicodeDecodeError, ValueError, RecursionError) as exc:
        err(rel, f"is not a usable web manifest ({type(exc).__name__})")
        return findings
    for icon in icons:
        src = icon.get("src") if isinstance(icon, dict) else None
        if not isinstance(src, str) or not src:
            err(rel, "an icon has no `src`")
            continue
        clean = src.split("?", 1)[0].split("#", 1)[0].lstrip("/")
        target = base / clean
        try:
            ok = _inside(base, target) and _is_file(target)
            size = png_size(target) if ok else None
        except OSError as exc:
            err(rel, f"icon {src!r} is unreadable: {type(exc).__name__}")
            continue
        if not ok:
            err(rel, f"icon {src!r} does not exist inside {FAVICON_DIR}/")
        elif target.suffix.lower() == ".png":
            if size is None:
                err(rel, f"icon {src!r} is not a complete PNG")
            elif size[0] != size[1]:
                err(rel, f"icon {src!r} is {size[0]}x{size[1]}; a favicon must be square")
            elif not _declared_ok(icon.get("sizes"), size):
                err(rel, f"icon {src!r} declares {icon.get('sizes')!r} but is {size[0]}x{size[1]}")
    return findings


def _exists(path):
    """True if anything is at `path`. Only absence is False: a permission problem raises."""
    try:
        path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


def _has_png(favicons):
    """True when a regular file with a PNG header sits inside `favicons`, subfolders included.

    An unreadable folder or file raises OSError only when no icon is found elsewhere.
    """
    problems = []
    for path in _png_paths(favicons, problems):
        if _inside(favicons, path):
            try:
                if _is_file(path) and png_size(path):
                    return True
            except OSError as exc:
                problems.append(exc)
    if problems:
        raise problems[0]
    return False


def check_png_present(root, bundle):
    favicons = Path(root) / FAVICON_DIR
    if _inside(root, favicons) and _is_dir(favicons) and not _has_png(favicons):
        return [_f(bundle, "standard-favicon", "warn", FAVICON_DIR, "has no PNG icon")]
    return []


def _mark_presence(root, warn):
    brand = root / MARK_DIR
    if not _inside(root, brand):
        return  # reported as an error by audit_marks
    if _exists(brand) and (not _is_dir(brand) or any(p.suffix.lower() == ".svg" and not _is_dir(p) for p in brand.iterdir())):
        return
    warn("standard-mark", MARK_DIR, "no brand mark: the standard keeps the package's SVG mark here (rforge does not ship the marks)")


def _logo_presence(root, warn):
    for rel in LOGO_PATHS:  # pkgdown takes the first that exists, so only that one is judged
        path = root / rel
        if not _inside(root, path):
            warn("standard-mark", rel, f"no package logo to use: {rel} resolves outside the package, and pkgdown takes it first")
            break
        if _exists(path):
            if not _is_file(path):
                warn("standard-mark", rel, f"no package logo to use: {rel} is not a regular file, and pkgdown takes it first")
            break
    else:
        warn("standard-mark", "man/figures/logo.svg", f"no package logo where pkgdown looks ({', '.join(LOGO_PATHS)})")


def _favicon_presence(root, warn):
    favicons = root / FAVICON_DIR
    if not _inside(root, favicons):
        return  # reported as an error by check_favicons
    if not _exists(favicons):
        warn("standard-favicon", FAVICON_DIR, "no favicon set (PNG icons and site.webmanifest); `pkgdown::build_favicons()` creates one")
    elif _is_dir(favicons):
        manifest = favicons / "site.webmanifest"
        if _inside(favicons, manifest) and not _exists(manifest):
            warn("standard-favicon", FAVICON_DIR, "has no site.webmanifest")


def check_presence(root, bundle, failed):
    """The artwork a conforming site has. Absence is a warn; a file that is there is judged by the other rules."""
    findings = []
    warn = lambda check, rel, msg: findings.append(_f(bundle, check, "warn", rel, msg))
    for part in (_mark_presence, _logo_presence, _favicon_presence):
        try:  # each on its own: one unreadable folder must not drop the others' findings
            part(Path(root), warn)
        except OSError as exc:
            failed(f"artwork could not be listed ({type(exc).__name__})")
    return findings


def _strip_spans(text):
    """Remove inline code spans per CommonMark: a run of N backticks closes on the next run of exactly N.

    `text` is one paragraph (lines joined by newlines), so a span may cross a line break. A backtick preceded by an
    odd number of backslashes is literal: it is dropped from the front of an opening run (inside a span a backslash
    is literal, so a closing run uses its raw length). Linear: per-length cursors only move forward.
    """
    runs = []  # (start, end, opener length, closer length)
    for m in re.finditer(r"(?<!\\)(\\*)(`+)", text):
        st, en = m.start(2), m.end(2)
        opener = en - st - (1 if len(m.group(1)) % 2 else 0)
        runs.append((st, en, opener, en - st))
    if not runs:
        return text
    by_len = {}
    for idx, run in enumerate(runs):
        by_len.setdefault(run[3], []).append(idx)
    cursor = dict.fromkeys(by_len, 0)
    out, pos, i = [], 0, 0
    while i < len(runs):
        st, en, want, _ = runs[i]
        lst = by_len.get(want)
        if not lst:  # escaped single tick (want 0) or a length with no run at all
            i += 1
            continue
        k = cursor[want]
        while k < len(lst) and lst[k] <= i:
            k += 1
        cursor[want] = k
        if k == len(lst):
            i += 1
            continue
        out.append(text[pos:en - want])
        pos = runs[lst[k]][1]
        i = lst[k] + 1
    out.append(text[pos:])
    return "".join(out)


_FENCE = re.compile(r"[ \t]*(`{3,}|~{3,})(.*)$")
_FENCE_TOP = re.compile(r" {0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r" {0,3}#{1,6}(?:[ \t]|$)")
_LIST_ITEM = re.compile(r"[ \t]*(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$)")
_LIST_ITEM_TOP = re.compile(r" {0,3}(?:[-*+]|\d{1,9}[.)])(?:[ \t]|$)")  # outside a list a 4-space indent is code, not an item


def _strip_code(text):
    """Blank fenced blocks, indented code and inline code spans in one linear pass (no backtracking regex).

    Approximation of CommonMark, not a parser. A line indented 4+ spaces or a tab is indented code only at the start
    of the document or after a blank line, and never inside a list (it is a list item, nested item or continuation:
    prose). A fence inside a list may be indented any amount. Inline spans are matched per paragraph, so they may
    cross line breaks but not blank lines or block code. Still wrong: a list item's real content offset is not
    tracked (code indented 8+ spaces inside an item is read as prose); a list is considered over only by a
    non-indented non-list line after a blank; block quotes, setext headings, HTML blocks and tables are not modeled.
    """
    text = text.removeprefix("\ufeff")
    paras, cur = [], []
    fence, in_list, boundary = None, False, True  # boundary: start, blank line or end of a block

    def flush():
        if cur:
            paras.append(_strip_spans("\n".join(cur)))
            cur.clear()

    for line in text.split("\n"):
        m = (_FENCE if in_list else _FENCE_TOP).match(line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence, boundary = None, True
            continue
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            flush()
            fence = m.group(1)
            continue
        if not line.strip():
            flush()
            boundary = True
            continue
        indented = line.startswith(("    ", "\t"))
        if indented and not in_list and boundary:
            flush()
            continue  # indented code; boundary stays True so the next indented line is code too
        if (_LIST_ITEM if in_list else _LIST_ITEM_TOP).match(line):
            flush()  # each item, nested or not, is its own paragraph, so a stray tick cannot pair across items
            in_list = True
        elif not indented:
            if _HEADING.match(line):
                flush()
                in_list = False
            elif boundary:
                in_list = False
        boundary = False
        cur.append(line)
    flush()
    return "\n".join(paras)


def check_emoji(root, bundle, skipped=None):
    """Emoji in the prose of README, NEWS and the site index (warn). Returns (findings, scanned files)."""
    findings, scanned = [], []
    for rel in EMOJI_FILES:
        path = Path(root) / rel
        try:
            if not _inside(root, path):
                raise ValueError("resolves outside the package")
            if not _exists(path):
                continue
            if not _is_file(path):
                raise ValueError("is not a regular file")
            if path.stat().st_size > MAX_BYTES:
                raise ValueError("over the size cap")
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            if skipped is not None:
                skipped.append(f"{rel}: {type(exc).__name__}")
            continue
        scanned.append(rel)
        hits = sorted({m.group()[0] for m in _EMOJI.finditer(_strip_code(text))})
        if hits:
            shown = " ".join(f"U+{ord(h):04X}" for h in hits[:6])
            findings.append(_f(bundle, "standard-emoji", "warn", rel, f"emoji or emoji modifiers in prose ({shown}); the standard uses none"))
    return findings, scanned


def check_badges(root, bundle):
    """Reuse `badges.audit(local=True)`; rules that need the manifest or the network are marked, not trusted."""
    from . import badges
    try:
        report = badges.audit(Path(root), local=True)
        items = [(i["rule"], i["message"], i.get("severity") or "warn") for i in report["findings"]]
    except Exception as exc:  # noqa: BLE001 - a badge failure must not crash the stage
        # only quote a message badges wrote itself: library errors (urlsplit) and OSError carry file text or paths
        tb = exc.__traceback__
        while tb.tb_next:
            tb = tb.tb_next
        ours = type(exc) is ValueError and tb.tb_frame.f_code.co_filename == badges.__file__
        detail = f": {exc}" if ours else ""
        return [], f"badge audit did not run ({type(exc).__name__}{detail})"
    out = []
    for rule, message, severity in items:
        note = " (not evaluable offline: re-run `/rforge:badges --live` or with the manifest)" if rule in _NEEDS_MANIFEST else ""
        out.append(_f(bundle, "standard-badge", "info" if note else severity, "README.md", f"{rule}: {message}{note}"))
    return out, None


def audit_marks(root, bundle, stage):
    """Run the 1b rules; returns findings and records scanned files and what is not enforced on the stage."""
    findings = []
    fail = lambda why: (stage.__setitem__("state", "incomplete"), stage["reasons"].append(why))
    brand = Path(root) / MARK_DIR
    try:
        inside = _inside(root, brand)
        if not inside or _exists(brand):
            if not inside or not _is_dir(brand):
                findings.append(_f(bundle, "standard-mark", "error", MARK_DIR, "is not a directory inside the package"))
            else:
                for svg in sorted(p for p in brand.iterdir() if p.suffix.lower() == ".svg"):
                    findings.extend(check_svg(root, f"{MARK_DIR}/{svg.name}", bundle))
    except OSError as exc:
        fail(f"marks could not be listed ({type(exc).__name__})")
    try:
        findings.extend(check_favicons(root, bundle, fail))
    except OSError as exc:
        fail(f"favicons could not be listed ({type(exc).__name__})")
    findings.extend(check_presence(root, bundle, fail))
    try:  # its own block: an unreadable icon folder must not drop the findings above
        findings.extend(check_png_present(root, bundle))
    except OSError as exc:
        fail(f"favicons could not be searched ({type(exc).__name__})")
    skipped = []
    emoji, scanned = check_emoji(root, bundle, skipped)
    findings.extend(emoji)
    for item in skipped:
        fail(f"emoji scan skipped {item}")
    stage["scanned"] = scanned
    stage["not_enforced"] = ["logo width (no file or key named)", "maintainer-link denylist (no profile key)",
                             "package-local font-family and other CSS overrides (only core tokens are checked)",
                             "property names built with SCSS interpolation"]
    badge, why = check_badges(root, bundle)
    if why:
        fail(why)
    findings.extend(badge)
    return findings
