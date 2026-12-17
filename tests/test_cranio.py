"""#160: transport and baseline store for /rforge:r:cran-status (lib/_cranio.py). Hermetic: no network."""
from __future__ import annotations

import io
import json
import os
import urllib.error

import pytest

from lib import _cranio as cio

PKG_URL = "https://cran.r-project.org/web/checks/check_results_medfit.html"
FLAVORS_URL = "https://cran.r-project.org/web/checks/check_flavors.html"


def resp(status, body="", error=None):
    return {"status": status, "body": body, "error": error}


class RecordingFetch:
    """Injected fetch: maps URL -> response dict and records every call."""

    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        return self.responses[url]


class FakeResponse:
    def __init__(self, status, body):
        self.status = status
        self._body = body

    def read(self, *args):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def snapshot(package="medfit", rows=None):
    return {
        "package": package,
        "fetched_at": "2026-12-06T00:00:00Z",
        "current_version": "0.1.0",
        "rows": rows if rows is not None else [{"flavor": "r-devel-linux-x86_64-debian-gcc", "status": "OK"}],
        "flavors": ["r-devel-linux-x86_64-debian-gcc"],
    }


# --- http_get -----------------------------------------------------------------


def test_http_get_ok_sends_generic_user_agent():
    seen = {}

    def opener(request, timeout):
        seen["ua"] = request.get_header("User-agent")
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        return FakeResponse(200, b"<html>ok</html>")

    r = cio.http_get(PKG_URL, opener=opener, timeout=5)
    assert r == {"status": 200, "body": "<html>ok</html>", "error": None}
    assert seen == {"ua": "rforge-cran-status", "url": PKG_URL, "timeout": 5}
    assert "@" not in cio.USER_AGENT


def test_http_get_404_is_status_with_body_not_error():
    def opener(request, timeout):
        raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, io.BytesIO(b"gone"))

    r = cio.http_get(PKG_URL, opener=opener)
    assert r == {"status": 404, "body": "gone", "error": None}


@pytest.mark.parametrize(
    "exc",
    [urllib.error.URLError("no route"), TimeoutError("timed out"), RuntimeError("boom")],
)
def test_http_get_network_failure_never_raises(exc):
    def opener(request, timeout):
        raise exc

    r = cio.http_get(PKG_URL, opener=opener)
    assert r["status"] is None and r["body"] == ""
    assert r["error"]


def test_http_get_oversized_body_is_failure_not_truncation(monkeypatch):
    monkeypatch.setattr(cio, "_MAX_BODY_BYTES", 8)
    r = cio.http_get(PKG_URL, opener=lambda request, timeout: FakeResponse(200, b"0123456789"))
    assert r["status"] is None and r["body"] == "" and "exceeds" in r["error"]
    r = cio.http_get(PKG_URL, opener=lambda request, timeout: FakeResponse(200, b"01234567"))
    assert r == {"status": 200, "body": "01234567", "error": None}


def test_http_get_read_failure_never_raises():
    class Broken(FakeResponse):
        def read(self, *args):
            raise ConnectionResetError("reset mid-body")

    r = cio.http_get(PKG_URL, opener=lambda request, timeout: Broken(200, b""))
    assert r["status"] is None and "reset" in r["error"]


# --- fetch_pages --------------------------------------------------------------


def test_fetch_pages_ok():
    fetch = RecordingFetch({PKG_URL: resp(200, "<pkg/>"), FLAVORS_URL: resp(200, "<flavors/>")})
    r = cio.fetch_pages("medfit", fetch=fetch)
    assert r == {"outcome": "ok", "package_html": "<pkg/>", "flavors_html": "<flavors/>", "error": ""}
    assert fetch.calls == [PKG_URL, FLAVORS_URL]


def test_fetch_pages_404_is_not_on_cran_and_skips_flavors():
    fetch = RecordingFetch({PKG_URL: resp(404, "Not Found")})
    r = cio.fetch_pages("medfit", fetch=fetch)
    assert r["outcome"] == "not_on_cran"
    assert r["package_html"] == "" and r["flavors_html"] == ""
    assert fetch.calls == [PKG_URL]


@pytest.mark.parametrize(
    "pkg_resp",
    [resp(200, ""), resp(200, "   \n"), resp(None, "", "URLError: no route"), resp(500, "oops"), resp(403, "no")],
    ids=["empty", "blank", "failed", "500", "403"],
)
def test_fetch_pages_package_page_problems_are_error(pkg_resp):
    fetch = RecordingFetch({PKG_URL: pkg_resp, FLAVORS_URL: resp(200, "<flavors/>")})
    r = cio.fetch_pages("medfit", fetch=fetch)
    assert r["outcome"] == "error"
    assert r["error"]
    assert r["package_html"] == "" and r["flavors_html"] == ""
    assert fetch.calls == [PKG_URL]


@pytest.mark.parametrize(
    "fl_resp",
    [resp(404, "Not Found"), resp(200, ""), resp(None, "", "TimeoutError: timed out"), resp(503, "")],
    ids=["404", "empty", "failed", "503"],
)
def test_fetch_pages_flavors_page_problems_are_error(fl_resp):
    fetch = RecordingFetch({PKG_URL: resp(200, "<pkg/>"), FLAVORS_URL: fl_resp})
    r = cio.fetch_pages("medfit", fetch=fetch)
    assert r["outcome"] == "error"
    assert "flavors page" in r["error"]
    assert r["package_html"] == "" and r["flavors_html"] == ""


def test_fetch_pages_raising_fetch_is_error():
    def fetch(url):
        raise OSError("injected")

    r = cio.fetch_pages("medfit", fetch=fetch)
    assert r["outcome"] == "error" and "injected" in r["error"]


@pytest.mark.parametrize(
    "name",
    ["", "1pkg", ".pkg", "med fit", "med/fit", "../etc", "medfit\n", "med_fit", "medfit?x=1", None, 42],
)
def test_fetch_pages_invalid_name_makes_no_request(name):
    fetch = RecordingFetch({})
    r = cio.fetch_pages(name, fetch=fetch)
    assert r["outcome"] == "error"
    assert "invalid" in r["error"]
    assert fetch.calls == []


@pytest.mark.parametrize("name", ["medfit", "data.table", "R6", "A"])
def test_valid_package_names(name):
    assert cio.valid_package_name(name)


# --- baseline store -----------------------------------------------------------


def test_default_baseline_path_under_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert cio.default_baseline_path("medfit") == tmp_path / ".rforge" / "cran-status" / "medfit.json"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name", ["../x", "medfit\n", "a/b", ""])
def test_default_baseline_path_rejects_invalid_name(name):
    with pytest.raises(ValueError):
        cio.default_baseline_path(name)


def test_baseline_round_trip_creates_parent(tmp_path):
    path = tmp_path / "deep" / "dir" / "medfit.json"
    snap = snapshot()
    cio.save_baseline(path, snap)
    assert cio.load_baseline(path, "medfit") == {"ok": True, "snapshot": snap, "error": None}
    assert [p.name for p in path.parent.iterdir()] == ["medfit.json"]


def test_load_missing_baseline_is_ok_none(tmp_path):
    assert cio.load_baseline(tmp_path / "nope.json", "medfit") == {"ok": True, "snapshot": None, "error": None}


def test_load_wrong_package_rejected(tmp_path):
    path = tmp_path / "medfit.json"
    cio.save_baseline(path, snapshot(package="probmed"))
    r = cio.load_baseline(path, "medfit")
    assert r["ok"] is False and r["snapshot"] is None
    assert "probmed" in r["error"]


@pytest.mark.parametrize(
    "content",
    [
        b"{not json", b"", b"[1, 2]", b'"medfit"', b"null", b"\xff\xfe\x00garbage", b'{"rows": []}',
        b'{"package": "medfit"}', b'{"package": "medfit", "rows": 5, "flavors": []}',
        b'{"package": "medfit", "rows": [], "flavors": "x"}', b"[" * 100000,
    ],
    ids=["corrupt", "empty", "list", "string", "null", "binary", "no-package",
         "no-rows", "rows-not-list", "flavors-not-list", "deep-nesting"],
)
def test_load_corrupt_or_non_snapshot_rejected(tmp_path, content):
    path = tmp_path / "medfit.json"
    path.write_bytes(content)
    r = cio.load_baseline(path, "medfit")
    assert r["ok"] is False and r["snapshot"] is None and r["error"]


def test_load_unreadable_dir_is_not_ok_and_never_raises(tmp_path):
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "medfit.json").write_text(json.dumps(snapshot()))
    locked.chmod(0)
    try:
        if os.access(locked / "medfit.json", os.R_OK):
            pytest.skip("running with permissions that ignore mode 000")
        r = cio.load_baseline(locked / "medfit.json", "medfit")
        assert r["ok"] is False and r["snapshot"] is None
    finally:
        locked.chmod(0o700)


def test_load_directory_rejected(tmp_path):
    path = tmp_path / "medfit.json"
    path.mkdir()
    r = cio.load_baseline(path, "medfit")
    assert r["ok"] is False and r["snapshot"] is None


def test_failed_save_leaves_existing_bytes_unchanged(tmp_path, monkeypatch):
    path = tmp_path / "medfit.json"
    cio.save_baseline(path, snapshot())
    before = path.read_bytes()

    def boom(src, dst):
        raise OSError("crash during rename")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        cio.save_baseline(path, snapshot(rows=[{"flavor": "x", "status": "ERROR"}]))
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["medfit.json"]


def test_unserializable_snapshot_touches_nothing(tmp_path):
    path = tmp_path / "sub" / "medfit.json"
    with pytest.raises(TypeError):
        cio.save_baseline(path, {"package": "medfit", "rows": [object()]})
    assert list(tmp_path.iterdir()) == []


# --- save policy --------------------------------------------------------------


@pytest.mark.parametrize(
    "headline,regression,accept,expected",
    [
        (h, reg, acc, h not in {"INCOMPLETE", "NOT-ON-CRAN", "PENDING"} and (not reg or acc))
        for h in ["FAILING", "PENDING", "WARNINGS", "CLEAN", "INCOMPLETE", "NOT-ON-CRAN"]
        for reg in (False, True)
        for acc in (False, True)
    ],
)
def test_should_save_truth_table(headline, regression, accept, expected):
    assert cio.should_save(headline, regression, accept) is expected


@pytest.mark.parametrize("headline", ["INCOMPLETE", "NOT-ON-CRAN", "PENDING"])
def test_accept_cannot_override_incomplete_or_not_on_cran(headline):
    assert cio.should_save(headline, False, True) is False
    assert cio.should_save(headline, True, True) is False


@pytest.mark.parametrize("headline", ["OK", "clean", "PENDING (3 flavors not rechecked)", "", None, ["CLEAN"]])
def test_should_save_unknown_headline_raises(headline):
    with pytest.raises(ValueError):
        cio.should_save(headline, False, False)


def test_refused_save_leaves_existing_baseline_unchanged(tmp_path):
    path = tmp_path / "medfit.json"
    cio.save_baseline(path, snapshot())
    before = path.read_bytes()
    current = snapshot(rows=[{"flavor": "r-devel-linux-x86_64-debian-gcc", "status": "ERROR"}])
    if cio.should_save("FAILING", regression=True, accept=False):
        cio.save_baseline(path, current)
    assert path.read_bytes() == before


def test_read_only_run_leaves_home_untouched(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    fetch = RecordingFetch({PKG_URL: resp(200, "<pkg/>"), FLAVORS_URL: resp(200, "<flavors/>")})
    pages = cio.fetch_pages("medfit", fetch=fetch)
    assert pages["outcome"] == "ok"
    path = cio.default_baseline_path("medfit")
    assert cio.load_baseline(path, "medfit")["snapshot"] is None
    assert cio.should_save("CLEAN", False, False) is True
    assert list(home.iterdir()) == []
