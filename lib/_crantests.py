"""Internal advisory CRAN-mode test report for cran-prep (issue #163).

Measures which test files actually run on CRAN: the package's own tests run in a
CRAN-like environment with a JUnit reporter, and the counts come from that run,
never from reading ``tests/testthat.R``. The measuring is done by
``lib/r/cran-tests.R``; this module runs it with a timeout and turns its one
result line into an envelope. Pure stdlib, internal (no reference page).

The contract with the R script (the only coupling between the two):

* ``Rscript --vanilla lib/r/cran-tests.R <package source dir>``
* the LAST line on stdout is ``RFORGE_CRANTESTS_RESULT `` followed by JSON::

    {"outcome": "measured" | "incomplete" | "not_applicable",
     "files_present": int, "files_run": int,
     "files_filtered": [names], "files_all_skipped": [names],
     "tests_run": int, "tests_skipped": int, "tests_failed": int,
     "elapsed_seconds": number, "no_test_check": bool,
     "driver_error": bool (optional, default false),
     "messages": [str], "engine_missing": [str]}

* exit 0 when it measured, 2 when it could not (this side also tolerates 1 for
  a measured run, e.g. failing tests, and treats any other exit with a
  measured/not_applicable line as not measured). ``driver_error`` is true when
  tests/testthat.R exited nonzero although no test failed (it stopped outside
  the tests); the stage then warns. Counts are integers and names
  are strings, never null; ``incomplete`` always carries a message.

The envelope is ``{kind: "cran-tests", status, outcome, counts, findings,
messages, engine_missing, text}``. ``status`` is ``ok`` or ``warn`` and nothing
else: the stage is advisory and never blocks. ``ok`` needs a parsed result line
AND nothing filtered out, all-skipped, none-ran, unaccounted for,
``no_test_check`` or ``driver_error``. A missing
or unparsable line, a nonzero exit without a line, a timeout, a script that
disagrees with its own exit code, or an ``incomplete`` outcome is ``warn`` with
the reason, never ``ok``.
"""

from __future__ import annotations

import json
import math
import os
import shutil
import signal
import subprocess
from pathlib import Path

__all__ = ["run", "interpret", "parse_line", "MAX_NAMES"]

KIND = "cran-tests"
_RESULT = "RFORGE_CRANTESTS_RESULT "
_SCRIPT = Path(__file__).resolve().parent / "r" / "cran-tests.R"
_OUTCOMES = ("measured", "incomplete", "not_applicable")
_TAIL = 2000
MAX_NAMES = 20  # filtered / all-skipped names shown; the rest become a count

_COUNT_KEYS = ("files_present", "files_run", "tests_run", "tests_skipped", "tests_failed")
_LOCAL_TIME_NOTE = ("The time is local: CRAN's builders are slower, and builder "
                    "speed is not reproducible here.")


def _envelope(status, outcome, *, counts=None, findings=None, messages=None,
              engine_missing=None, text=""):
    return {
        "kind": KIND, "status": status, "outcome": outcome,
        "counts": counts or {}, "findings": findings or [],
        "messages": messages or [], "engine_missing": engine_missing or [],
        "text": text,
    }


def _warn(messages, *, engine_missing=None):
    """A fail-closed envelope: the report could not be measured."""
    reason = messages[0] if messages else "not measured"
    return _envelope("warn", "incomplete", messages=messages,
                     engine_missing=engine_missing,
                     text=f"CRAN-mode tests: not measured ({reason})")


def _tail(text):
    return (text or "")[-_TAIL:].strip()


def parse_line(stdout):
    """Return ``(result, problem)`` from a script's stdout.

    ``result`` is the parsed dict of the last ``RFORGE_CRANTESTS_RESULT`` line,
    or None with ``problem`` saying why (no line, malformed JSON, not an object).
    """
    for line in reversed((stdout or "").splitlines()):
        if line.startswith(_RESULT):
            try:
                result = json.loads(line[len(_RESULT):])
            except ValueError as exc:
                return None, f"result line is not valid JSON ({exc})"
            if not isinstance(result, dict):
                return None, "result line is not a JSON object"
            return result, None
    return None, "no result line on stdout"


def _count(value):
    """An int count from an int (or whole float); None if not a count."""
    if isinstance(value, bool):
        return None
    if isinstance(value, float) and math.isfinite(value) and value.is_integer():
        value = int(value)
    return value if isinstance(value, int) and value >= 0 else None


def _names(value):
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return list(value)
    return None


def _validate(result):
    """Return ``(clean, problems)``: the typed fields, or why the line is unusable.

    Only a ``measured`` outcome needs every count; ``incomplete`` and
    ``not_applicable`` need just a usable message list.
    """
    outcome = result.get("outcome")
    if outcome not in _OUTCOMES:
        return None, [f"unknown outcome {outcome!r}"]
    problems = []
    clean = {"outcome": outcome}
    for key in ("messages", "engine_missing"):
        value = _names(result.get(key, []))
        if value is None:
            problems.append(f"{key} is not a list of strings")
        else:
            clean[key] = value
    if outcome != "measured":
        return (None, problems) if problems else (clean, [])
    for key in _COUNT_KEYS:
        value = _count(result.get(key))
        if value is None:
            problems.append(f"{key} is not a non-negative integer")
        else:
            clean[key] = value
    for key in ("files_filtered", "files_all_skipped"):
        value = _names(result.get(key))
        if value is None:
            problems.append(f"{key} is not a list of strings")
        else:
            clean[key] = value
    elapsed = result.get("elapsed_seconds")
    if (isinstance(elapsed, bool) or not isinstance(elapsed, (int, float))
            or not math.isfinite(elapsed) or elapsed < 0):
        problems.append("elapsed_seconds is not a non-negative number")
    else:
        clean["elapsed_seconds"] = float(elapsed)
    flag = result.get("no_test_check")
    if not isinstance(flag, bool):
        problems.append("no_test_check is not a boolean")
    else:
        clean["no_test_check"] = flag
    driver = result.get("driver_error", False)
    if not isinstance(driver, bool):
        problems.append("driver_error is not a boolean")
    else:
        clean["driver_error"] = driver
    return (None, problems) if problems else (clean, [])


def _cap(names):
    shown = names[:MAX_NAMES]
    return shown, len(names) - len(shown)


def _list_message(prefix, names):
    shown, more = _cap(names)
    tail = f" (and {more} more)" if more else ""
    return f"{prefix}: {', '.join(shown)}{tail}"


def _text(clean):
    present, ran = clean["files_present"], clean["files_run"]
    filtered = len(clean["files_filtered"])
    out = f"CRAN-mode tests: {ran} of {present} files ran"
    if clean["no_test_check"]:
        out += " (none run: tests/testthat.R never calls test_check())"
    elif filtered:
        out += f" ({filtered} filtered out by tests/testthat.R)"
    out += (f", {clean['tests_skipped']} of {clean['tests_run']} tests skipped, "
            f"{clean['elapsed_seconds']:.1f} s. {_LOCAL_TIME_NOTE}")
    return out


def interpret(result):
    """Build the envelope from a parsed result dict (pure; needs no R).

    Malformed or inconsistent input is never ``ok``: it becomes an incomplete
    ``warn`` that says what was wrong.
    """
    if not isinstance(result, dict):
        return _warn(["CRAN-mode result is not a JSON object."])
    clean, problems = _validate(result)
    if clean is None:
        return _warn(["CRAN-mode result is malformed: " + "; ".join(problems)])
    outcome = clean["outcome"]
    engine_missing = clean["engine_missing"]
    if outcome == "incomplete":
        messages = clean["messages"] or ["The R script reported incomplete without a reason."]
        return _warn(messages, engine_missing=engine_missing)
    if outcome == "not_applicable":
        messages = clean["messages"] or ["Not applicable: no testthat tests found."]
        return _envelope("ok", "not_applicable", messages=messages,
                         engine_missing=engine_missing,
                         text=f"CRAN-mode tests: not applicable ({messages[0]})")

    findings = []
    # With no test_check() call the script lists every file as "filtered", but
    # nothing runs them at all: the no_test_check finding says so, so the
    # filtered / none-ran findings would only repeat it with a wrong reason.
    if clean["files_filtered"] and not clean["no_test_check"]:
        shown, more = _cap(clean["files_filtered"])
        findings.append({
            "kind": "files_filtered", "count": len(clean["files_filtered"]),
            "files": shown, "more": more,
            "message": _list_message(
                f"{len(clean['files_filtered'])} test file(s) filtered out by "
                "tests/testthat.R in CRAN mode", clean["files_filtered"]),
        })
    if clean["files_all_skipped"]:
        shown, more = _cap(clean["files_all_skipped"])
        findings.append({
            "kind": "files_all_skipped", "count": len(clean["files_all_skipped"]),
            "files": shown, "more": more,
            "message": _list_message(
                f"{len(clean['files_all_skipped'])} test file(s) ran but skipped "
                "every test in CRAN mode", clean["files_all_skipped"]),
        })
    if (clean["files_present"] > 0 and clean["files_run"] == 0
            and not clean["no_test_check"]):
        findings.append({
            "kind": "none_ran",
            "message": (f"None of the {clean['files_present']} test file(s) ran "
                        "in CRAN mode."),
        })
    unaccounted = clean["files_present"] - clean["files_run"] - len(clean["files_filtered"])
    if unaccounted > 0 and not clean["no_test_check"]:
        findings.append({
            "kind": "unaccounted_files", "count": unaccounted,
            "message": (f"{unaccounted} test file(s) are neither in the run nor "
                        "named as filtered out; the counts do not add up."),
        })
    if clean["no_test_check"]:
        findings.append({
            "kind": "no_test_check",
            "message": ("testthat files exist, but nothing in tests/ runs them "
                        "on CRAN (tests/testthat.R never calls test_check())."),
        })

    if clean["driver_error"]:
        findings.append({
            "kind": "driver_error",
            "message": ("tests/testthat.R exited with an error although no test "
                        "failed (it stopped outside the tests); R CMD check "
                        "would fail this package."),
        })

    if clean["tests_failed"]:
        findings.append({
            "kind": "tests_failed", "count": clean["tests_failed"],
            "message": (f"{clean['tests_failed']} test(s) failed in the CRAN-mode "
                        "run (NOT_CRAN and CI removed). Earlier stages may have "
                        "run with NOT_CRAN=true and passed, so a CRAN-only "
                        "failure would not show there."),
        })

    text = _text(clean)
    messages = [text] + [f["message"] for f in findings]
    messages.extend(clean["messages"])
    counts = {
        "files_present": clean["files_present"], "files_run": clean["files_run"],
        "files_filtered": len(clean["files_filtered"]),
        "files_all_skipped": len(clean["files_all_skipped"]),
        "tests_run": clean["tests_run"], "tests_skipped": clean["tests_skipped"],
        "tests_failed": clean["tests_failed"],
        "elapsed_seconds": clean["elapsed_seconds"],
    }
    return _envelope("warn" if findings else "ok", "measured", counts=counts,
                     findings=findings, messages=messages,
                     engine_missing=engine_missing, text=text)


def _kill_group(proc):
    """Stop the script and the R processes it started (own session/group)."""
    try:
        if hasattr(os, "killpg"):
            os.killpg(proc.pid, signal.SIGKILL)
        else:  # pragma: no cover - non-POSIX
            proc.kill()
    except (OSError, ProcessLookupError):
        pass


def run(path=".", *, timeout=900):
    """Measure the CRAN-mode test run of the package at ``path``.

    Executes package code (like r:test), so it is recommend-only for the
    orchestrator. Every failure to measure is a ``warn`` envelope with the
    reason; nothing here raises.
    """
    try:
        root = Path(path).resolve()
        if not (root / "tests").is_dir():
            return _envelope("ok", "not_applicable",
                             messages=["No tests/ directory; nothing runs on CRAN."],
                             text="CRAN-mode tests: not applicable (no tests/ directory)")
        rscript = shutil.which("Rscript")
        if not rscript:
            return _warn(["Rscript unavailable; CRAN-mode tests not measured."],
                         engine_missing=["R"])
        if not _SCRIPT.is_file():
            return _warn([f"CRAN-mode script missing ({_SCRIPT.name}); not measured."])
        proc = subprocess.Popen(
            [rscript, "--vanilla", str(_SCRIPT), str(root)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", start_new_session=True,
        )
        try:
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _kill_group(proc)
            try:
                proc.communicate(timeout=10)
            except (subprocess.TimeoutExpired, OSError):
                pass
            return _warn([f"CRAN-mode tests timed out after {timeout} s; not measured."])
    except (OSError, ValueError) as exc:
        return _warn([f"CRAN-mode tests not completed: {exc}"])

    code = proc.returncode
    result, problem = parse_line(stdout)
    if result is None:
        return _warn([f"CRAN-mode script produced no valid result ({problem}; exit {code}).",
                      *filter(None, [_tail(stderr or stdout)])])
    env = interpret(result)
    # Fail closed on a script that contradicts itself: "measured" with the
    # could-not-measure exit code means the run is not to be trusted.
    if env["outcome"] in ("measured", "not_applicable") and code not in (0, 1):
        return _warn([f"CRAN-mode script reported {env['outcome']} but exited {code}; "
                      "treated as not measured.", *filter(None, [_tail(stderr)])])
    return env
