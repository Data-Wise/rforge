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
_EMOJI = re.compile(
    "[\U0001F1E6-\U0001F1FF\U0001F300-\U0001FAFF\u2600-\u27BF\u2B50\u2B55\u2B1B\u2B1C\u231A\u231B\u23E9-\u23FA\u2705\u274C\u2728]"
    "|\uFE0F|\u200D"
)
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
        data = path.read_bytes()
    except OSError as exc:
        return bad(f"unreadable: {type(exc).__name__}")
    if len(data) > MAX_BYTES:
        return bad("file is over the size cap")
    if re.search(rb"<!\s*(DOCTYPE|ENTITY)", data, re.IGNORECASE):
        return bad("contains a DTD or entity declaration, which the standard rejects")
    try:
        tree = ET.fromstring(data)
    except (ET.ParseError, ValueError) as exc:
        return bad(f"is not parseable SVG ({type(exc).__name__})")
    if tree.tag.rsplit("}", 1)[-1] != "svg":
        return bad("the root element is not <svg>")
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
    data = Path(path).read_bytes()[:33]
    if len(data) < 33 or data[:8] != _PNG or data[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", data[16:24])


def check_favicons(root, bundle):
    findings = []
    base = Path(root) / FAVICON_DIR
    if not base.is_dir():
        return findings
    for png in sorted(base.glob("*.png")):
        rel = f"{FAVICON_DIR}/{png.name}"
        try:
            size = png_size(png) if _inside(root, png) else None
        except OSError as exc:
            findings.append(_f(bundle, "standard-favicon", "error", rel, f"unreadable: {type(exc).__name__}"))
            continue
        if size is None:
            findings.append(_f(bundle, "standard-favicon", "error", rel, "is not a complete PNG (bad or truncated header)"))
        elif size[0] != size[1]:
            findings.append(_f(bundle, "standard-favicon", "error", rel, f"is {size[0]}x{size[1]}; a favicon must be square"))
    manifest = base / "site.webmanifest"
    rel = f"{FAVICON_DIR}/site.webmanifest"
    if manifest.exists():
        try:
            if not _inside(root, manifest):
                raise ValueError("resolves outside the package")
            doc = json.loads(manifest.read_text(encoding="utf-8"))
            icons = doc.get("icons") if isinstance(doc, dict) else None
            if not isinstance(icons, list):
                raise ValueError("has no `icons` list")
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            findings.append(_f(bundle, "standard-favicon", "error", rel, f"is not a usable web manifest ({type(exc).__name__})"))
            return findings
        for icon in icons:
            src = icon.get("src") if isinstance(icon, dict) else None
            if not isinstance(src, str) or not src:
                findings.append(_f(bundle, "standard-favicon", "error", rel, "an icon has no `src`"))
                continue
            target = (manifest.parent / src.lstrip("/")) if not src.startswith("/") else (Path(root) / FAVICON_DIR / Path(src).name)
            if not target.is_file() or not _inside(root, target):
                findings.append(_f(bundle, "standard-favicon", "error", rel, f"icon {src!r} does not exist inside the package"))
                continue
            declared = str(icon.get("sizes", ""))
            size = png_size(target) if target.suffix.lower() == ".png" else None
            if size is not None and declared and declared != f"{size[0]}x{size[1]}":
                findings.append(_f(bundle, "standard-favicon", "error", rel, f"icon {src!r} declares {declared} but is {size[0]}x{size[1]}"))
    return findings


def _strip_code(text):
    text = re.sub(r"^(```|~~~).*?^\1[ \t]*$", "", text, flags=re.S | re.M)
    return re.sub(r"`[^`\n]*`", "", text)


def check_emoji(root, bundle):
    """Emoji in the prose of README, NEWS and the site index (warn). Returns (findings, scanned files)."""
    findings, scanned = [], []
    for rel in EMOJI_FILES:
        path = Path(root) / rel
        if not path.is_file() or not _inside(root, path):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        scanned.append(rel)
        hits = sorted({m.group() for m in _EMOJI.finditer(_strip_code(text))})
        if hits:
            shown = " ".join(f"U+{ord(h):04X}" for h in hits[:6])
            findings.append(_f(bundle, "standard-emoji", "warn", rel, f"emoji or emoji modifiers in prose ({shown}); the standard uses none"))
    return findings, scanned


def check_badges(root, bundle):
    """Reuse `badges.audit(local=True)`; rules that need the manifest or the network are marked, not trusted."""
    from . import badges
    try:
        report = badges.audit(root, local=True)
    except Exception as exc:  # noqa: BLE001 - a badge failure must not crash the stage
        return [], f"badge audit did not run ({type(exc).__name__})"
    out = []
    for item in report.get("findings", []):
        rule = item["rule"]
        note = " (not evaluable offline: re-run `/rforge:badges --live` or with the manifest)" if rule in _NEEDS_MANIFEST else ""
        out.append(_f(bundle, "standard-badge", "info" if note else item.get("severity", "warn"), "README.md",
                      f"{rule}: {item['message']}{note}"))
    return out, None


def audit_marks(root, bundle, stage):
    """Run the 1b rules; returns findings and records scanned files and what is not enforced on the stage."""
    findings = []
    brand = Path(root) / MARK_DIR
    if brand.is_dir():
        for svg in sorted(brand.glob("*.svg")):
            findings.extend(check_svg(root, f"{MARK_DIR}/{svg.name}", bundle))
    findings.extend(check_favicons(root, bundle))
    emoji, scanned = check_emoji(root, bundle)
    findings.extend(emoji)
    stage["scanned"] = scanned
    stage["not_enforced"] = ["logo width (no file or key named)", "maintainer-link denylist (no profile key)"]
    badge, why = check_badges(root, bundle)
    if why:
        stage["state"] = "incomplete"
        stage["reasons"].append(why)
    findings.extend(badge)
    return findings
