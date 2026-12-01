"""Release-docs drift rules for `/rforge:docs:check --release-docs` (#121). Internal; pure stdlib, read-only.

A release can ship docs that still describe the previous state. These advisory rules compare README, NEWS,
CITATION, articles and status files with the version `DESCRIPTION` declares. They run only when asked for
(`--release-docs`); the default audit never calls this module.

Checks (see SPEC-release-docs-drift-2026-11-30.md):

- ``release-version-agree`` (warn): README states a current-version claim (``Version: X`` or a
  ``badge/version-X`` badge) or CITATION hard-codes ``R package version X`` that is not the DESCRIPTION version.
  CITATION that derives from ``meta$Version`` is exempt; historical mentions ("added in pkg 0.1.0") are not claims.
- ``release-news-heading`` (warn): NEWS.md has no ``# <pkg> X.Y.Z`` heading for the DESCRIPTION version
  (skipped for development versions ``.9000``, which use ``# <pkg> (development version)``).
- ``release-news-wording`` (warn, needs a tag): the **current** NEWS entry says "development version" or "unreleased".
  Older entries are never scanned.
- ``release-prose-wording`` (warn, needs a tag): README or an article says "development version" or "unreleased"
  outside code, blockquotes and quoted text. Lines about installing or where to get a build (mentioning install,
  GitHub, r-universe, devtools, remotes or pak) are exempt: "install the development version from GitHub" stays true.
- ``release-status-version`` (info, needs tags): the ``version:`` key in ``.STATUS`` or the ``**Version:**`` line in
  ``CLAUDE.md`` names a version that is neither the DESCRIPTION version nor the latest tag.

When git tags cannot be read, the three tag-dependent rules are skipped **and a note is added**, which marks the run
incomplete instead of letting it read as clean.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Optional

CHECKS = frozenset({"release-version-agree", "release-news-heading", "release-news-wording",
                    "release-prose-wording", "release-status-version"})

_VER = r"\d+\.\d+\.\d+(?:\.\d+)?"
_WORDING = re.compile(r"\b(?:development version|unreleased)\b", re.I)
# "Install the development version from GitHub" stays true after a release (probmed, medrobust READMEs), so a line
# about installing or where to get a build is never a stale-state claim.
_INSTALL_CONTEXT = re.compile(r"install|github|r-universe|devtools|remotes|\bpak\b", re.I)
_FENCE = re.compile(r"^\s*(`{3,}|~{3,})")
_QUOTED = re.compile(r'"[^"\n]*"|“[^”\n]*”|`[^`\n]*`')
_NEWS_HEADING = re.compile(r"^#{1,2}\s+\S+\s+(?:v?(\d[\w.\-]*)|\()")
_README_VERSION = re.compile(rf"(?im)\bversion\*{{0,2}}:\*{{0,2}}\s*v?({_VER})\b|badge/version-v?({_VER})")
_CITATION_VERSION = re.compile(rf"R package version\s+v?({_VER})")
_STATUS_VERSION = re.compile(r"(?m)^version:\s*(.+)$")
_CLAUDE_VERSION = re.compile(rf"(?mi)^\*\*Version:\*\*\s*v?({_VER})")
_TAG = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?$")


def _finding(check: str, severity: str, file: str, line: int, message: str) -> dict:
    return {"check": check, "severity": severity, "file": file, "line": line, "function": "", "arg": None,
            "message": message}


def _read(path: Path, notes: list, rel: str) -> Optional[str]:
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        notes.append(f"{rel} unreadable: {type(exc).__name__}: {exc}")
        return None


def _tags(root: Path, notes: list) -> Optional[list]:
    """Tag names, or None (with a note) when they cannot be read."""
    try:
        r = subprocess.run(["git", "tag", "--list"], cwd=root, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError) as exc:
        notes.append(f"release-docs: git tags unreadable ({type(exc).__name__}); "
                     "the wording and status rules were skipped")
        return None
    if r.returncode != 0:
        notes.append("release-docs: git tags unreadable (not a git checkout?); the wording and status rules were skipped")
        return None
    return [t.strip() for t in r.stdout.splitlines() if t.strip()]


def _latest_tag_version(tags: list) -> Optional[str]:
    best, best_key = None, None
    for t in tags:
        m = _TAG.match(t)
        if m:
            key = tuple(int(g or 0) for g in m.groups())
            if best_key is None or key > best_key:
                best, best_key = t.lstrip("v"), key
    return best


def prose_lines(text: str, start: int = 1):
    """(line number, line) outside fenced and indented code, blockquotes, inline code and quoted text."""
    fenced = False
    for i, raw in enumerate(text.splitlines(), start):
        if _FENCE.match(raw):
            fenced = not fenced
            continue
        if fenced or raw.startswith(("    ", "\t")) or raw.lstrip().startswith(">"):
            continue
        yield i, _QUOTED.sub(" ", raw)


def _wording(findings: list, check: str, rel: str, lines, why: str) -> None:
    for i, line in lines:
        m = _WORDING.search(line)
        if m and not _INSTALL_CONTEXT.search(line):
            findings.append(_finding(check, "warn", rel, i,
                                     f"says \"{m.group(0)}\" although {why}"))


def _news_sections(news: str) -> list:
    """[(version-or-None, heading line, last line)] for the `#`/`##` headings outside code fences."""
    heads, fenced = [], False
    lines = news.splitlines()
    for i, raw in enumerate(lines, 1):
        if _FENCE.match(raw):
            fenced = not fenced
            continue
        m = _NEWS_HEADING.match(raw) if not fenced else None
        if m:
            heads.append([m.group(1), i])
    return [(v, start, (heads[k + 1][1] - 1 if k + 1 < len(heads) else len(lines)))
            for k, (v, start) in enumerate(heads)]


def audit(root: Path, texts: dict, notes: list) -> list:
    """Release-docs findings for the package at `root`. `texts` maps README/vignette paths to their text."""
    desc = _read(root / "DESCRIPTION", notes, "DESCRIPTION") or ""
    m = re.search(r"(?m)^Version:\s*(\S+)", desc)
    if not m:
        notes.append("release-docs: DESCRIPTION has no Version; the rules were skipped")
        return []
    version = m.group(1)
    findings: list = []
    tags = _tags(root, notes)
    shipped = tags is not None and any(t.lstrip("v") == version for t in tags)

    # release-version-agree
    for rel, text in texts.items():
        if not rel.lower().startswith("readme"):
            continue
        for i, line in enumerate(text.splitlines(), 1):
            for hit in _README_VERSION.finditer(line):
                claimed = hit.group(1) or hit.group(2)
                if claimed != version:
                    findings.append(_finding("release-version-agree", "warn", rel, i,
                                             f"states version {claimed} but DESCRIPTION is {version}"))
    cit = _read(root / "inst" / "CITATION", notes, "inst/CITATION")
    if cit is not None and "meta$Version" not in cit and 'meta[["Version"]]' not in cit:
        for i, line in enumerate(cit.splitlines(), 1):
            for hit in _CITATION_VERSION.finditer(line):
                if hit.group(1) != version:
                    findings.append(_finding("release-version-agree", "warn", "inst/CITATION", i,
                                             f"hard-codes version {hit.group(1)} but DESCRIPTION is {version}"))

    # release-news-heading, release-news-wording
    news = _read(root / "NEWS.md", notes, "NEWS.md")
    if news is not None:
        sections = _news_sections(news)
        current = next(((s, e) for v, s, e in sections if v == version), None)
        if current is None and not re.search(r"\.9\d{3}$", version):
            findings.append(_finding("release-news-heading", "warn", "NEWS.md", 1,
                                     f"has no heading for DESCRIPTION version {version}"))
        if current is not None and shipped:
            body = "\n".join(news.splitlines()[current[0]:current[1]])
            _wording(findings, "release-news-wording", "NEWS.md", prose_lines(body, current[0] + 1),
                     f"{version} is tagged and released")

    # release-prose-wording
    if shipped:
        for rel, text in texts.items():
            _wording(findings, "release-prose-wording", rel, prose_lines(text),
                     f"{version} is tagged and released")

    # release-status-version
    if tags is not None:
        latest = _latest_tag_version(tags)
        ok = {version} | ({latest} if latest else set())
        status = _read(root / ".STATUS", notes, ".STATUS")
        if status:
            hit = _STATUS_VERSION.search(status)
            named = re.search(_VER, hit.group(1)) if hit else None
            if named and named.group(0) not in ok:
                line = status[:hit.start()].count("\n") + 1
                findings.append(_finding("release-status-version", "info", ".STATUS", line,
                                         f"version: names {named.group(0)}, not {version}"
                                         + (f" or the latest tag {latest}" if latest else "")))
        claude = _read(root / "CLAUDE.md", notes, "CLAUDE.md")
        if claude:
            hit = _CLAUDE_VERSION.search(claude)
            if hit and hit.group(1) not in ok:
                line = claude[:hit.start()].count("\n") + 1
                findings.append(_finding("release-status-version", "info", "CLAUDE.md", line,
                                         f"**Version:** names {hit.group(1)}, not {version}"
                                         + (f" or the latest tag {latest}" if latest else "")))
    return findings
