"""Hermetic tests for lib/_cransubmit.py (advisory CRAN submission holds).

Every fetch is injected and serves real CRAN pages saved in
tests/fixtures/cran_submit/. Nothing touches the network or the real HOME.
Time is injected, so the date rules are deterministic.
"""
from __future__ import annotations

import datetime
import json
from pathlib import Path

import pytest

from lib import _cransubmit as cs

FIX = Path(__file__).parent / "fixtures" / "cran_submit"
EMPTY_QUEUE = "<html><body><h1>Index of /incoming</h1></body></html>"
NOT_FOUND = {"status": 404, "body": "Not Found", "error": None}


def _read(name):
    return (FIX / name).read_text()


def _page(body, status=200):
    return {"status": status, "body": body, "error": None}


def make_fetch(**over):
    """Fetch serving fixtures; ``over`` maps a URL suffix to a response dict."""
    table = {f"/incoming/{q}/": _page(EMPTY_QUEUE) for q in cs.QUEUES}
    table["/incoming/waiting/"] = _page(_read("queue_waiting.html"))
    table["/incoming/pending/"] = _page(_read("queue_pending.html"))
    table["/web/packages/mediation/index.html"] = _page(_read("package_mediation.html"))
    table["/src/contrib/Archive/mediation/"] = _page(_read("archive_mediation.html"))
    table["/web/packages/policies.html"] = _page(_read("policies.html"))
    table.update(over)
    calls = []

    def fetch(url):
        calls.append(url)
        for suffix, resp in table.items():
            if url.endswith(suffix):
                return resp
        return NOT_FOUND
    fetch.calls = calls
    return fetch


def at(y, m, d):
    return datetime.datetime(y, m, d, 12, 0, tzinfo=datetime.timezone.utc)


def kinds(env):
    return sorted(f["kind"] for f in env["findings"])


# mediation 4.5.1 was published 2025-06-07 (fixture)

def test_clean_when_published_long_ago_and_version_increased():
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(), now=at(2025, 9, 5))
    assert env["status"] == "ok" and env["outcome"] == "measured"
    assert env["findings"] == []
    assert "none found" in env["text"]


def test_settling_and_too_soon_one_day_after_publication():
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(), now=at(2025, 6, 8))
    assert kinds(env) == ["settling", "too_soon"]
    assert env["status"] == "warn"
    settle = next(f for f in env["findings"] if f["kind"] == "settling")
    assert "48 hours" in settle["message"] and "no time" in settle["message"]


def test_too_soon_without_settling_after_ten_days():
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(), now=at(2025, 6, 17))
    assert kinds(env) == ["too_soon"]


def test_within_guidance_is_info_and_does_not_warn():
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(), now=at(2025, 7, 22))
    assert kinds(env) == ["within_guidance"]
    assert env["findings"][0]["severity"] == "info"
    assert env["status"] == "ok"


def test_boundaries_of_the_spacing_window():
    f = make_fetch()   # published 2025-06-07
    assert kinds(cs.check("mediation", "4.6.0", fetch=f, now=at(2025, 7, 6))) == ["too_soon"]          # day 29
    assert kinds(cs.check("mediation", "4.6.0", fetch=f, now=at(2025, 7, 7))) == ["within_guidance"]   # day 30
    assert kinds(cs.check("mediation", "4.6.0", fetch=f, now=at(2025, 8, 5))) == ["within_guidance"]   # day 59
    assert kinds(cs.check("mediation", "4.6.0", fetch=f, now=at(2025, 8, 6))) == []                    # day 60


def test_settling_covers_day_two_because_the_date_has_no_time():
    f = make_fetch()
    assert "settling" in kinds(cs.check("mediation", "4.6.0", fetch=f, now=at(2025, 6, 9)))       # day 2
    assert "settling" not in kinds(cs.check("mediation", "4.6.0", fetch=f, now=at(2025, 6, 10)))  # day 3


@pytest.mark.parametrize("mine", ["4.5.1", "4.5.0", "4.5", "3.9"])
def test_version_not_increased(mine):
    env = cs.check("mediation", mine, fetch=make_fetch(), now=at(2025, 9, 5))
    assert kinds(env) == ["version_not_increased"]
    assert env["status"] == "warn"


def test_version_compare_is_numeric_not_textual():
    # "4.10" is above "4.9" numerically; a string compare would say it is below.
    assert cs._compare(cs.parse_version("4.10"), cs.parse_version("4.9")) == 1
    over = {"/web/packages/mediation/index.html": _page(
        _read("package_mediation.html").replace("<td>4.5.1</td>", "<td>4.9</td>"))}
    env = cs.check("mediation", "4.10", fetch=make_fetch(**over), now=at(2025, 9, 5))
    assert env["findings"] == []


def test_version_equal_after_zero_padding_is_not_increased():
    assert cs._compare(cs.parse_version("4.5.1.0"), cs.parse_version("4.5.1")) == 0


def test_archived_version_above_current_counts():
    over = {"/src/contrib/Archive/mediation/": _page(
        _read("archive_mediation.html").replace("mediation_4.5.0", "mediation_4.7.0"))}
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(**over), now=at(2025, 9, 5))
    assert kinds(env) == ["version_not_increased"]


def test_queued_package_is_flagged_with_its_queue():
    env = cs.check("CALF", "1.3.2", fetch=make_fetch(), now=at(2025, 9, 5))
    assert kinds(env) == ["queued"] and env["findings"][0]["queue"] == "waiting"
    assert env["status"] == "warn"
    assert any("not on CRAN" in m for m in env["messages"])   # skips spacing/version checks


def test_queue_match_is_exact_not_a_prefix():
    for name in ("CAL", "CALFX", "R4H", "calf"):
        env = cs.check(name, "1.0", fetch=make_fetch(), now=at(2025, 9, 5))
        assert "queued" not in kinds(env), name


def test_not_on_cran_skips_date_and_version_checks():
    env = cs.check("zzznotreal", "0.1.0", fetch=make_fetch(), now=at(2025, 9, 5))
    assert env["status"] == "ok" and env["outcome"] == "measured"
    assert env["findings"] == []
    assert any("not on CRAN" in m for m in env["messages"])


# --- fail closed ---------------------------------------------------------------

def test_unreachable_queue_is_incomplete_not_ok():
    bad = {"/incoming/pending/": {"status": None, "body": "", "error": "URLError: down"}}
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(**bad), now=at(2025, 9, 5))
    assert env["outcome"] == "incomplete" and env["status"] == "warn"
    assert any("incoming/pending" in m for m in env["messages"])


def test_queue_http_error_is_incomplete():
    bad = {"/incoming/inspect/": _page("oops", status=503)}
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(**bad), now=at(2025, 9, 5))
    assert env["outcome"] == "incomplete"


def test_unrecognized_package_page_layout_is_incomplete():
    bad = {"/web/packages/mediation/index.html": _page("<html>redesigned</html>")}
    env = cs.check("mediation", "4.6.0", fetch=make_fetch(**bad), now=at(2025, 9, 5))
    assert env["outcome"] == "incomplete" and env["status"] == "warn"


def test_archive_failure_is_incomplete_but_missing_archive_is_fine():
    down = {"/src/contrib/Archive/mediation/": {"status": None, "body": "", "error": "timeout"}}
    assert cs.check("mediation", "4.6.0", fetch=make_fetch(**down), now=at(2025, 9, 5))["outcome"] == "incomplete"
    gone = {"/src/contrib/Archive/mediation/": NOT_FOUND}
    assert cs.check("mediation", "4.6.0", fetch=make_fetch(**gone), now=at(2025, 9, 5))["outcome"] == "measured"


def test_non_numeric_version_is_incomplete():
    env = cs.check("mediation", "devel", fetch=make_fetch(), now=at(2025, 9, 5))
    assert env["outcome"] == "incomplete"


def test_invalid_package_name_makes_no_request():
    fetch = make_fetch()
    env = cs.check("../etc", "1.0", fetch=fetch, now=at(2025, 9, 5))
    assert env["outcome"] == "incomplete" and fetch.calls == []


def test_a_raising_fetch_never_escapes():
    def boom(url):
        raise RuntimeError("nope")
    env = cs.check("mediation", "4.6.0", fetch=boom, now=at(2025, 9, 5))
    assert env["outcome"] == "incomplete" and env["status"] == "warn"


def test_one_request_per_queue_and_page():
    fetch = make_fetch()
    cs.check("mediation", "4.6.0", fetch=fetch, now=at(2025, 9, 5))
    assert len(fetch.calls) == len(cs.QUEUES) + 2 and len(set(fetch.calls)) == len(fetch.calls)


# --- policy watch ----------------------------------------------------------------

def test_policy_snapshot_finds_revision_and_every_anchor():
    snap = cs.policy_snapshot(fetch=make_fetch(), now=at(2026, 12, 7))
    assert snap["ok"] and snap["revision"] == "6985"
    assert snap["missing"] == [] and all(snap["anchors"].values())
    assert len(snap["sha256"]) == 64


def test_unchanged_when_only_markup_or_whitespace_differs():
    first = cs.policy_snapshot(fetch=make_fetch())
    noisy = _read("policies.html").replace("<p>", "<p>  \n ", 3) + "\n<!-- note -->\n"
    second = cs.policy_snapshot(fetch=make_fetch(**{"/web/packages/policies.html": _page(noisy)}))
    assert cs.policy_diff(first, second)["state"] == "unchanged"


def test_changed_when_text_changes_and_anchor_removed_is_flagged():
    first = cs.policy_snapshot(fetch=make_fetch())
    edited = _read("policies.html").replace("1&ndash;2 months", "3 months")
    assert edited != _read("policies.html")
    second = cs.policy_snapshot(fetch=make_fetch(**{"/web/packages/policies.html": _page(edited)}))
    diff = cs.policy_diff(first, second)
    assert diff["state"] == "changed" and diff["rules_may_have_moved"]
    assert "spacing" in diff["missing"] and "re-read policies.html" in diff["message"]


def test_missing_anchor_is_flagged_even_on_first_snapshot():
    edited = _read("policies.html").replace("48 hours", "two days")
    snap = cs.policy_snapshot(fetch=make_fetch(**{"/web/packages/policies.html": _page(edited)}))
    diff = cs.policy_diff(None, snap)
    assert diff["state"] == "first_seen" and diff["rules_may_have_moved"]
    assert "settle_time" in diff["missing"]


def test_first_seen_prints_anchors_verified():
    snap = cs.policy_snapshot(fetch=make_fetch())
    diff = cs.policy_diff(None, snap)
    assert diff["state"] == "first_seen" and "anchors verified" in diff["message"]


def test_policy_unreachable_is_not_unchanged():
    down = {"/web/packages/policies.html": {"status": None, "body": "", "error": "timeout"}}
    snap = cs.policy_snapshot(fetch=make_fetch(**down))
    assert not snap["ok"]
    prev = cs.policy_snapshot(fetch=make_fetch())
    assert cs.policy_diff(prev, snap)["state"] == "unreachable"


def test_snapshot_round_trip_and_atomic_write(tmp_path):
    path = tmp_path / "sub" / "snapshot.json"
    snap = cs.policy_snapshot(fetch=make_fetch())
    cs.save_snapshot(path, snap)
    assert cs.load_snapshot(path)["sha256"] == snap["sha256"]
    assert not list(path.parent.glob("*.tmp"))
    assert cs.load_snapshot(tmp_path / "absent.json") is None
    (tmp_path / "bad.json").write_text("{nope")
    assert cs.load_snapshot(tmp_path / "bad.json") is None


def test_cli_policy_save_only_writes_after_a_good_read(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cs, "policy_snapshot", lambda **k: {"ok": False, "error": "policy page: down"})
    path = tmp_path / "s.json"
    rc = cs._main(["policy", "--save", "--snapshot", str(path), "--format", "json"])
    assert rc == 2 and not path.exists()
    assert json.loads(capsys.readouterr().out)["saved"] is False
