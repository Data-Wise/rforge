"""Internal advisory locale-collation checks for cran-prep (issue #162)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

# Mask comments and literals before looking for calls. R raw strings can
# contain quotes and hashes; their closing delimiter includes the same dashes.
_NONCODE = re.compile(
    r'[rR]"(?P<p>-*)\(.*?\)(?P=p)"'
    r'|[rR]"(?P<b>-*)\[.*?\](?P=b)"'
    r'|[rR]"(?P<c>-*)\{.*?\}(?P=c)"'
    r'|"(?:\\.|[^"\\])*"'
    r"|'(?:\\.|[^'\\])*'"
    r'|#[^\n]*',
    re.DOTALL,
)
_CHANGE = re.compile(
    r'(?<![\w.])(?:Sys\.setlocale|local_collate|with_collate|'
    r'local_locale|with_locale)\s*\('
    r'|(?<![\w.])(?:Sys\.setenv|Sys\.unsetenv|local_envvar|with_envvar)'
    r'\s*\([^)]*\bLC_[A-Z_]+\b'
)
_GUARD = re.compile(
    r'(?<![\w.])(?:skip_if\s*\(\s*|skip_if_not\s*\(\s*!\s*)'
    r'(?:[\w.]+:::{0,1})?collation_is_c\s*\(\s*\)\s*(?=[,)])'
)
_SORT = re.compile(
    r'(?<![\w.])(?:sort|sort\.list|order|rank|str_sort|str_order|'
    r'stri_sort|stri_order|xtfrm)\s*\('
)
_EXEMPT = re.compile(r'^#\s*rforge:\s*locale-exempt:\s*(\S.*?)\s*$')
_RESULT = "RFORGE_LOCALE_RESULT "


def _mask(text: str) -> tuple[str, str | None]:
    """Remove non-code without joining tokens; allow an explicit exemption."""
    reason = None

    def mask(match):
        nonlocal reason
        token = match.group()
        if token.startswith("#"):
            prefix = text[text.rfind("\n", 0, match.start()) + 1:match.start()]
            exemption = _EXEMPT.fullmatch(token)
            if exemption and not prefix.strip():
                reason = exemption.group(1)
        # Keep literal LC_* names for Sys.setenv("LC_COLLATE" = ...) etc.
        if re.fullmatch(r'''["']LC_[A-Z_]+["']''', token):
            return " " + token[1:-1] + " "
        return re.sub(r"[^\n]", " ", token)

    return _NONCODE.sub(mask, text), reason


def _envelope(kind, outcome, *, findings=None, messages=None,
              engine_missing=None, **extra):
    return {
        "kind": kind, "status": "ok" if outcome in ("pass", "not_applicable") else "warn",
        "outcome": outcome, "findings": findings or [], "messages": messages or [],
        "engine_missing": engine_missing or [], **extra,
    }


def _files(path):
    return sorted(p for p in (Path(path) / "tests" / "testthat").glob("test*.R")
                  if p.is_file())


def scan(path="."):
    """Classify files with locale setters or possible collation-sensitive calls."""
    findings, messages = [], []
    try:
        files = _files(path)
        for file in files:
            code, reason = _mask(file.read_text(encoding="utf-8-sig"))
            change, sort = bool(_CHANGE.search(code)), bool(_SORT.search(code))
            if not (change or sort):
                continue
            guarded = bool(_GUARD.search(code))
            label = "exempt" if reason else "guarded" if guarded else "unguarded"
            risk = "locale-change" if change else "possible-text-sorting"
            message = f"{file.name}: {label} ({risk})"
            if reason:
                message += f" — {reason}"
            findings.append({"file": file.name, "classification": label,
                             "risk": risk, "reason": reason, "message": message})
            messages.append(message)
    except (OSError, UnicodeError) as exc:
        messages.append(f"Locale scan incomplete: {exc}")
        return _envelope("locale-use", "incomplete", findings=findings, messages=messages)
    outcome = "fail" if any(f["classification"] == "unguarded" for f in findings) else "pass"
    if not files:
        outcome = "not_applicable"
        messages.append("No testthat test files found.")
    elif not findings:
        messages.append("No recognized locale-sensitive calls found.")
    return _envelope("locale-use", outcome, findings=findings, messages=messages)


def emulate(path=".", *, timeout=900, test_filter=None):
    """Run the testthat suite with a simulated ignored collation setter.

    test_filter is for targeted smoke tests; cran-prep always runs the full suite.
    """
    kind = "locale-emul"
    try:
        if not _files(path):
            return _envelope(kind, "not_applicable", messages=["No testthat test files found."])
        rscript = shutil.which("Rscript")
        if not rscript:
            return _envelope(kind, "incomplete", engine_missing=["R"],
                             messages=["Rscript unavailable; locale emulation not run."])
        script = Path(__file__).resolve().parent / "r" / "emulate-locale.R"
        env = os.environ.copy()
        # LC_ALL overrides LC_COLLATE/LC_CTYPE. Remove it, rather than
        # setting LC_ALL=C (which disables UTF-8 on many platforms).
        env.pop("LC_ALL", None)
        env["LC_COLLATE"] = "C"
        args = [rscript, "--vanilla", str(script), str(Path(path).resolve())]
        if test_filter is not None:
            args.append(test_filter)
        proc = subprocess.run(
            args,
            env=env, capture_output=True, encoding="utf-8", errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return _envelope(kind, "incomplete", messages=[f"Locale emulation not completed: {exc}"])

    result = None
    for line in reversed(proc.stdout.splitlines()):
        if line.startswith(_RESULT):
            try:
                result = json.loads(line[len(_RESULT):])
            except ValueError:
                pass
            break
    if not isinstance(result, dict) or result.get("outcome") not in ("pass", "fail", "incomplete"):
        return _envelope(kind, "incomplete", messages=[
            f"Locale emulator produced no valid result (exit {proc.returncode}).",
            (proc.stderr or proc.stdout)[-4000:],
        ])
    outcome = result["outcome"]
    expected = {"pass": 0, "fail": 1, "incomplete": 2}[outcome]
    if proc.returncode != expected:
        return _envelope(kind, "incomplete", messages=[
            f"Locale emulator exit {proc.returncode} disagrees with result {outcome}.",
            (proc.stderr or proc.stdout)[-4000:],
        ])
    return _envelope(kind, outcome, findings=result.get("findings"),
                     messages=result.get("messages"), engine_missing=result.get("engine_missing"),
                     counts=result.get("counts"), locale=result.get("locale"),
                     exit_status=proc.returncode)
