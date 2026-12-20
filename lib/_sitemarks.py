"""`docs:check --standard`, PR 1b rules: brand marks, favicons, emoji and the badge audit (#262). Internal module.

Called from `lib/_sitestd.py`. Every check is offline and stdlib-only. A file that cannot be
read or parsed is an error finding (the standard names it) or an INCOMPLETE reason when the
cause is the environment, never a silent pass.
"""
from __future__ import annotations

import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_BYTES = 5 * 1024 * 1024
MARK_VIEWBOX = (-30.0, 0.0, 460.0, 460.0)
MARK_DIR = "pkgdown/brand"
FAVICON_DIR = "pkgdown/favicon"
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
    except (ValueError, OSError):
        return False


def check_svg(root, rel, bundle):
    """A brand mark: no DTD or entities, bounded size, namespaced `svg` root, exact viewBox."""
    bad = lambda msg: [_f(bundle, "standard-mark", "error", rel, msg)]
    path = Path(root) / rel
    if not _inside(root, path):
        return bad("resolves outside the package")
    try:
        if not path.is_file():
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
    if not Path(path).is_file():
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


def check_favicons(root, bundle):
    findings = []
    base = Path(root) / FAVICON_DIR
    err = lambda rel, msg: findings.append(_f(bundle, "standard-favicon", "error", rel, msg))
    if not base.exists() and not base.is_symlink():
        return findings
    if not _inside(root, base) or not base.is_dir():
        err(FAVICON_DIR, "is not a directory inside the package")
        return findings
    pngs = sorted(p for p in base.iterdir() if p.suffix.lower() == ".png")  # OSError -> audit_marks marks INCOMPLETE
    for png in pngs:
        rel = f"{FAVICON_DIR}/{png.name}"
        try:
            size = png_size(png) if _inside(base, png) else None
        except OSError as exc:
            err(rel, f"unreadable: {type(exc).__name__}")
            continue
        if size is None:
            err(rel, "is not a complete PNG (bad, empty or truncated header)")
        elif size[0] != size[1]:
            err(rel, f"is {size[0]}x{size[1]}; a favicon must be square")
    manifest = base / "site.webmanifest"
    rel = f"{FAVICON_DIR}/site.webmanifest"
    try:
        if not manifest.exists() and not manifest.is_symlink():
            return findings
        if not _inside(base, manifest) or not manifest.is_file():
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
            ok = _inside(base, target) and target.is_file()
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


def _strip_spans(line):
    """Remove inline code spans per CommonMark: a run of N backticks closes on the next run of exactly N (linear)."""
    runs = [(m.start(), m.end()) for m in re.finditer(r"`+", line)]
    if not runs:
        return line
    out, pos, i = [], 0, 0
    by_len = {}
    for idx, (st, en) in enumerate(runs):
        by_len.setdefault(en - st, []).append(idx)
    cursor = dict.fromkeys(by_len, 0)  # per-length index; only moves forward, so the scan stays linear
    while i < len(runs):
        st, en = runs[i]
        lst, k = by_len[en - st], cursor[en - st]
        while k < len(lst) and lst[k] <= i:
            k += 1
        cursor[en - st] = k
        nxt = lst[k] if k < len(lst) else None
        if nxt is None:
            i += 1
            continue
        out.append(line[pos:st])
        pos = runs[nxt][1]
        i = nxt + 1
    out.append(line[pos:])
    return "".join(out)


def _strip_code(text):
    """Blank fenced blocks, 4-space code and inline code spans in one linear pass (no backtracking regex)."""
    out, fence = [], None
    for line in text.split("\n"):
        m = re.match(r" {0,3}(`{3,}|~{3,})(.*)$", line)
        if fence:
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
            continue
        if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
            fence = m.group(1)
            continue
        if line.startswith(("    ", "\t")):
            continue
        out.append(_strip_spans(line))
    return "\n".join(out)


def check_emoji(root, bundle, skipped=None):
    """Emoji in the prose of README, NEWS and the site index (warn). Returns (findings, scanned files)."""
    findings, scanned = [], []
    for rel in EMOJI_FILES:
        path = Path(root) / rel
        try:
            if not path.exists() and not path.is_symlink():
                continue
            if not _inside(root, path):
                raise ValueError("resolves outside the package")
            if not path.is_file():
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
        return [], f"badge audit did not run ({type(exc).__name__})"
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
        if brand.exists() or brand.is_symlink():
            if not _inside(root, brand) or not brand.is_dir():
                findings.append(_f(bundle, "standard-mark", "error", MARK_DIR, "is not a directory inside the package"))
            else:
                for svg in sorted(p for p in brand.iterdir() if p.suffix.lower() == ".svg"):
                    findings.extend(check_svg(root, f"{MARK_DIR}/{svg.name}", bundle))
    except OSError as exc:
        fail(f"marks could not be listed ({type(exc).__name__})")
    try:
        findings.extend(check_favicons(root, bundle))
    except OSError as exc:
        fail(f"favicons could not be listed ({type(exc).__name__})")
    skipped = []
    emoji, scanned = check_emoji(root, bundle, skipped)
    findings.extend(emoji)
    for item in skipped:
        fail(f"emoji scan skipped {item}")
    stage["scanned"] = scanned
    stage["not_enforced"] = ["logo width (no file or key named)", "maintainer-link denylist (no profile key)"]
    badge, why = check_badges(root, bundle)
    if why:
        fail(why)
    findings.extend(badge)
    return findings
