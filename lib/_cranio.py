"""
Transport and baseline store for ``/rforge:r:cran-status`` (#160).

Internal module (no reference page). It owns the two side effects of the
command and nothing else:

* **Transport.** ``http_get`` makes one HTTP GET through ``urllib`` with a
  generic ``User-Agent`` and never raises: a network failure comes back as
  ``status=None`` with error text, and an HTTP error status (404 included)
  comes back as that status with its body. ``fetch_pages`` reads CRAN's
  per-package check-results page and the check-flavors page, one request
  each, and reduces the outcome to ``ok`` / ``not_on_cran`` / ``error``.
  A 404 on the package page is ``not_on_cran`` and the flavors page is not
  fetched; a non-200, an empty body or a failed fetch on either page is
  ``error``.
* **Baseline store.** ``load_baseline`` / ``save_baseline`` read and write a
  Snapshot dict (``{package, fetched_at, current_version, rows, flavors}``;
  rows are opaque JSON data here) at ``~/.rforge/cran-status/<package>.json``
  by default. A load never trusts a corrupt file, a non-dict JSON value or a
  snapshot for another package. A save is atomic (temp file in the same
  directory, then ``os.replace``), so a failed save leaves any existing file's
  bytes unchanged. ``should_save`` is the save policy: never after an
  ``INCOMPLETE`` or ``NOT-ON-CRAN`` run, never past a regression unless the
  caller accepts it.

Package names are validated against ``^[A-Za-z][A-Za-z0-9.]*$`` before any
URL or path is built. Stdlib only; no imports from the other cran-status
modules (they are coupled only by plain-dict schemas).
"""

from __future__ import annotations

import json
import os
import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Optional

__all__ = [
    "USER_AGENT",
    "CRAN_CHECKS_BASE",
    "HEADLINES",
    "valid_package_name",
    "package_url",
    "flavors_url",
    "http_get",
    "fetch_pages",
    "default_baseline_path",
    "load_baseline",
    "save_baseline",
    "should_save",
]

USER_AGENT = "rforge-cran-status"
CRAN_CHECKS_BASE = "https://cran.r-project.org/web/checks"
HEADLINES = frozenset(
    {"FAILING", "PENDING", "WARNINGS", "CLEAN", "INCOMPLETE", "NOT-ON-CRAN"}
)
# PENDING is never saved: its not-rechecked rows carry no rank, so saving it would erase
# the ok/warning ranks a later diff needs to call a new WARN "worsened".
_NEVER_SAVE = frozenset({"INCOMPLETE", "NOT-ON-CRAN", "PENDING"})

_DEFAULT_TIMEOUT = 20
_MAX_BODY_BYTES = 16 * 1024 * 1024
_PACKAGE_RE = re.compile(r"[A-Za-z][A-Za-z0-9.]*")


def valid_package_name(package: object) -> bool:
    """True when ``package`` is a string matching ``^[A-Za-z][A-Za-z0-9.]*$`` in full."""
    return isinstance(package, str) and _PACKAGE_RE.fullmatch(package) is not None


def _require_package(package: object) -> str:
    if not valid_package_name(package):
        raise ValueError(f"invalid R package name: {package!r}")
    return package  # type: ignore[return-value]


def package_url(package: str) -> str:
    """CRAN check-results URL for ``package`` (validated; raises ValueError otherwise)."""
    return f"{CRAN_CHECKS_BASE}/check_results_{_require_package(package)}.html"


def flavors_url() -> str:
    """CRAN check-flavors URL."""
    return f"{CRAN_CHECKS_BASE}/check_flavors.html"


def _decode(raw: bytes) -> str:
    return raw.decode("utf-8", errors="replace")


def http_get(
    url: str,
    opener: Optional[Callable] = None,
    timeout: float = _DEFAULT_TIMEOUT,
) -> dict:
    """One GET request. Never raises.

    ``opener`` is ``urllib.request.urlopen``-compatible: called as
    ``opener(request, timeout=timeout)`` and returning a context-manager
    response with ``.status`` and ``.read()``. ``timeout`` bounds each socket
    operation, not the whole transfer. A body larger than 16 MiB is a failure,
    never a silently truncated page. Returns
    ``{"status": int|None, "body": str, "error": str|None}``: an HTTP error
    status (404 included) is returned as that status with its body and no
    error; a network or read failure is ``status=None`` with error text.
    """
    open_fn = opener if opener is not None else urllib.request.urlopen
    try:
        request = urllib.request.Request(
            url, headers={"User-Agent": USER_AGENT}, method="GET"
        )
        with open_fn(request, timeout=timeout) as resp:
            status = getattr(resp, "status", None)
            if status is None and hasattr(resp, "getcode"):
                status = resp.getcode()
            raw = resp.read(_MAX_BODY_BYTES + 1)
        if len(raw) > _MAX_BODY_BYTES:
            return {
                "status": None,
                "body": "",
                "error": f"response body exceeds {_MAX_BODY_BYTES} bytes ({url})",
            }
        return {"status": status, "body": _decode(raw), "error": None}
    except urllib.error.HTTPError as exc:
        try:
            body = _decode(exc.read() or b"")
        except Exception:  # noqa: BLE001 - an unreadable error body is still a status
            body = ""
        return {"status": exc.code, "body": body, "error": None}
    except Exception as exc:  # noqa: BLE001 - transport degrades, never raises
        reason = getattr(exc, "reason", None)
        detail = f"{type(exc).__name__}: {reason if reason is not None else exc}"
        return {"status": None, "body": "", "error": detail}


def _page_problem(label: str, url: str, resp: dict) -> Optional[str]:
    """Error text when ``resp`` is not a usable 200 page, else None."""
    if not isinstance(resp, dict):
        return f"{label}: fetch returned {type(resp).__name__}, not a response dict ({url})"
    status = resp.get("status")
    if status is None:
        return f"{label}: request failed ({url}): {resp.get('error') or 'no status'}"
    if status != 200:
        return f"{label}: HTTP {status} ({url})"
    body = resp.get("body")
    if not isinstance(body, str) or not body.strip():
        return f"{label}: empty body ({url})"
    return None


def fetch_flavors_page(fetch: Callable = http_get) -> dict:
    """Fetch only the flavors page. Never raises. Same shape as `fetch_pages`."""
    result = {"outcome": "error", "package_html": "", "flavors_html": "", "error": ""}
    url = flavors_url()
    try:
        resp = fetch(url)
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"flavors page: request failed ({url}): {type(exc).__name__}: {exc}"
        return result
    problem = _page_problem("flavors page", url, resp)
    if problem:
        result["error"] = problem
        return result
    result.update(outcome="ok", flavors_html=resp["body"])
    return result


def fetch_pages(package: str, fetch: Callable = http_get) -> dict:
    """Fetch the package check page, then the flavors page. Never raises.

    Returns ``{"outcome": "ok"|"not_on_cran"|"error", "package_html",
    "flavors_html", "error"}``. The package name is validated before any URL
    is built (no request is made for an invalid name). A 404 on the package
    page is ``not_on_cran`` and the flavors page is not requested.
    """
    result = {"outcome": "error", "package_html": "", "flavors_html": "", "error": ""}
    if not valid_package_name(package):
        result["error"] = f"invalid R package name: {package!r}"
        return result

    pkg_url = package_url(package)
    try:
        pkg_resp = fetch(pkg_url)
    except Exception as exc:  # noqa: BLE001 - an injected fetch may raise
        result["error"] = f"package page: request failed ({pkg_url}): {type(exc).__name__}: {exc}"
        return result
    if isinstance(pkg_resp, dict) and pkg_resp.get("status") == 404:
        result["outcome"] = "not_on_cran"
        result["error"] = f"{package} is not on CRAN (HTTP 404 for {pkg_url})"
        return result
    problem = _page_problem("package page", pkg_url, pkg_resp)
    if problem:
        result["error"] = problem
        return result

    fl_url = flavors_url()
    try:
        fl_resp = fetch(fl_url)
    except Exception as exc:  # noqa: BLE001
        result["error"] = f"flavors page: request failed ({fl_url}): {type(exc).__name__}: {exc}"
        return result
    problem = _page_problem("flavors page", fl_url, fl_resp)
    if problem:
        result["error"] = problem
        return result

    result.update(
        outcome="ok",
        package_html=pkg_resp["body"],
        flavors_html=fl_resp["body"],
        error="",
    )
    return result


def default_baseline_path(package: str) -> Path:
    """``~/.rforge/cran-status/<package>.json`` (validated name; creates nothing)."""
    return Path.home() / ".rforge" / "cran-status" / f"{_require_package(package)}.json"


def load_baseline(path, package: str) -> dict:
    """Read a saved snapshot. Never raises.

    Returns ``{"ok": bool, "snapshot": dict|None, "error": str|None}``. A
    missing file is ok with ``snapshot=None``. An unreadable or corrupt file,
    a non-dict JSON value, a snapshot whose ``package`` differs from
    ``package``, or one whose ``rows`` or ``flavors`` is not a list is not ok
    and its snapshot is never returned.
    """
    p = Path(path)
    try:
        text = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {"ok": True, "snapshot": None, "error": None}
    except (OSError, UnicodeDecodeError) as exc:
        return {"ok": False, "snapshot": None, "error": f"cannot read baseline {p}: {exc}"}
    try:
        data = json.loads(text)
    except (ValueError, RecursionError) as exc:
        return {"ok": False, "snapshot": None, "error": f"corrupt baseline {p}: {type(exc).__name__}: {exc}"}
    if not isinstance(data, dict):
        return {
            "ok": False,
            "snapshot": None,
            "error": f"baseline {p} is {type(data).__name__}, not a snapshot object",
        }
    if data.get("package") != package:
        return {
            "ok": False,
            "snapshot": None,
            "error": f"baseline {p} is for package {data.get('package')!r}, not {package!r}",
        }
    for key in ("rows", "flavors"):
        if not isinstance(data.get(key), list):
            return {
                "ok": False,
                "snapshot": None,
                "error": f"baseline {p} has no {key!r} list",
            }
    return {"ok": True, "snapshot": data, "error": None}


def save_baseline(path, snapshot: dict) -> None:
    """Write ``snapshot`` atomically, creating the parent directory.

    The snapshot is serialized before any file is touched, written to a temp
    file in the target directory, fsynced, then moved into place with
    ``os.replace``. Any failure removes the temp file and re-raises, leaving an
    existing baseline's bytes unchanged.
    """
    p = Path(path)
    payload = json.dumps(snapshot, indent=2, sort_keys=True) + "\n"
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{p.name}.", suffix=".tmp", dir=p.parent)
    try:
        try:
            fh = os.fdopen(fd, "w", encoding="utf-8")
        except BaseException:
            os.close(fd)
            raise
        with fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, p)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    _fsync_dir(p.parent)


def _fsync_dir(directory: Path) -> None:
    """Best-effort fsync of ``directory`` so the rename itself is durable."""
    try:
        dir_fd = os.open(directory, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(dir_fd)
    except OSError:
        pass
    finally:
        os.close(dir_fd)


def should_save(headline: str, regression: bool, accept: bool) -> bool:
    """Baseline save policy.

    ``headline`` is one of the bare tokens in ``HEADLINES`` (an unknown value
    raises ValueError). Never save after ``INCOMPLETE``, ``NOT-ON-CRAN`` or
    ``PENDING`` (rank-less ``not-rechecked`` rows), even with ``accept``; never save past a regression unless ``accept``;
    otherwise save.
    """
    if not isinstance(headline, str) or headline not in HEADLINES:
        raise ValueError(f"unknown headline: {headline!r}")
    if headline in _NEVER_SAVE:
        return False
    if regression and not accept:
        return False
    return True
