"""#160: integration and replay tests for /rforge:r:cran-status (lib/cranstatus.py).

Hermetic: every run injects a ``fetch`` that serves the committed fixtures in
``tests/fixtures/cranstatus/``; nothing touches the network or the real HOME.
The unit modules (``_cran*``) have their own tests; these exercise the facade's
wiring against the spec's criteria (headline precedence, exit codes, baseline
policy, fail-closed behavior).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from lib import cranstatus as cs

FIX = Path(__file__).parent / "fixtures" / "cranstatus"
FAILING_MAC = {"r-oldrel-macos-arm64", "r-oldrel-macos-x86_64", "r-release-macos-x86_64"}
STATUS_KEYS = {
    "package", "headline", "headline_text", "exit_code", "current_version", "counts",
    "rows", "slow", "diff", "baseline", "notes", "error",
}


def _read(name: str) -> str:
    return (FIX / name).read_text()


def _drop_flavors_row(html: str, flavor: str) -> str:
    """Remove ``flavor``'s row from the flavors-page table (CRAN retiring a builder)."""
    kept = [ln for ln in html.splitlines() if not ln.startswith(f'<tr id="{flavor}">')]
    assert len(kept) == len(html.splitlines()) - 1, f"expected exactly one flavors row for {flavor}"
    return "\n".join(kept)


def _drop_flavor(html: str, flavor: str) -> str:
    """Remove ``flavor`` from a package page: its table row and its details block.

    Dropping only the table row would leave a details block that matches no row,
    which the parser (rightly) rejects; this models CRAN no longer listing the flavor.
    """
    lines = html.splitlines()
    rows = [i for i, ln in enumerate(lines) if ln.startswith("<tr>") and f'#{flavor}"' in ln]
    assert len(rows) == 1, f"expected exactly one table row for {flavor}"
    drop = set(rows)
    flavor_lines = [i for i, ln in enumerate(lines) if ln.startswith("Flavor:") and f">{flavor}<" in ln]
    for i in flavor_lines:  # each details block here lists one flavor: <p> ... Flavor: ... </p>
        start = max(j for j in range(i) if lines[j] == "<p>")
        end = next(j for j in range(i, len(lines)) if lines[j] == "</p>")
        drop.update(range(start, end + 1))
    return "\n".join(ln for i, ln in enumerate(lines) if i not in drop)


def make_fetch(package_html: str, *, flavors_html: str | None = None, status: int = 200):
    flavors_html = _read("flavors.html") if flavors_html is None else flavors_html

    def fetch(url, *args, **kwargs):
        if url.endswith("check_flavors.html"):
            return {"status": 200, "body": flavors_html, "error": None}
        return {"status": status, "body": package_html, "error": None}

    return fetch


def run(fixture: str = "medfit.html", package: str = "medfit", **kw):
    fetch = kw.pop("fetch", None) or make_fetch(_read(fixture))
    return cs.fetch_status(package, fetch=fetch, **kw)


def by_flavor(report: dict) -> dict:
    return {r["flavor"]: r for r in report["rows"]}


# --- medfit replay (criterion 4) ------------------------------------------------


def test_medfit_replay_shape_and_exit():
    r = run()
    assert set(r) == STATUS_KEYS
    assert r["headline"] == "FAILING" and r["exit_code"] == 1
    assert r["current_version"] == "0.21.3"
    assert r["counts"] == {"failing": 3, "warning": 0, "pending": 0, "ok": 10}
    assert len(r["rows"]) == 13
    rows = by_flavor(r)
    failing = {f for f, row in rows.items() if row["state"] == "failing"}
    assert failing == FAILING_MAC


def test_medfit_failing_rows_carry_os_and_class():
    rows = by_flavor(run())
    for flavor in FAILING_MAC:
        row = rows[flavor]
        assert row["class"] == "tests"
        assert row["os_info"].startswith("macOS 13")
        assert row["cpu_info"]
    assert rows["r-oldrel-macos-arm64"]["os_info"].startswith("macOS 13.4")


def test_medfit_slow_flag_is_x86_64_mac_only():
    r = run()
    slow = set(r["slow"])
    assert {"r-oldrel-macos-x86_64", "r-release-macos-x86_64"} <= slow
    assert "r-oldrel-macos-arm64" not in slow
    assert by_flavor(r)["r-oldrel-macos-x86_64"]["slow"] is True


def test_report_omits_long_check_output():
    r = run()
    for row in r["rows"]:
        for check in row["checks"]:
            assert set(check) == {"check", "result"}


def test_text_report_lists_failing_rows_with_os_first():
    text = cs.render_text(run())
    lines = text.splitlines()
    assert lines[0] == "medfit: FAILING"
    assert lines[2] == "failing 3 / warning 0 / pending 0 / ok 10"
    ok_line = next(i for i, ln in enumerate(lines) if ln.startswith("OK: 10 flavors"))
    assert lines.index("FAILING") < ok_line
    assert any("r-oldrel-macos-arm64" in ln and "macOS 13.4" in ln and "Apple M1" in ln for ln in lines)


def test_fail_on_none_hides_failing_exit_but_not_headline():
    r = run(fail_on="none")
    assert r["headline"] == "FAILING"
    assert r["exit_code"] == 0


def test_fail_on_none_never_hides_incomplete_or_not_on_cran():
    bad = cs.fetch_status("medfit", fetch=lambda url, *a, **k: {"status": None, "body": "", "error": "boom"}, fail_on="none")
    assert bad["exit_code"] == 2
    gone = cs.fetch_status("medfit", fetch=make_fetch("", status=404), fail_on="none")
    assert gone["exit_code"] == 3


def test_fail_on_none_never_hides_late_incomplete(tmp_path):
    path = tmp_path / "b.json"
    run(save=True, baseline_path=path)
    gone = _drop_flavor(_read("medfit.html"), "r-release-macos-x86_64")
    r = run(use_baseline=True, baseline_path=path, fetch=make_fetch(gone), fail_on="none")
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)


def test_unknown_fail_on_raises():
    with pytest.raises(ValueError):
        run(fail_on="warn")


# --- pending, warnings, install class (criteria 2, 3, 10) -----------------------


def test_stale_error_rows_are_pending_not_failing():
    r = run("mixed_version.html", package="x")
    assert r["headline"] == "PENDING" and r["exit_code"] == 0
    assert r["counts"] == {"failing": 0, "warning": 0, "pending": 4, "ok": 9}
    assert r["current_version"] == "0.1.2"
    stale = [row for row in r["rows"] if row["state"] == "not-rechecked"]
    assert len(stale) == 4 and all(row["status"] == "ERROR" for row in stale)
    assert "NOT RECHECKED" in cs.render_text(r)


def test_dash_versions_compare_numerically():
    r = run("mixed_version_dash.html", package="x")
    assert r["current_version"] == "0.8-4"
    assert r["counts"]["pending"] == 2


def test_warning_only_page_is_warnings_exit_zero():
    r = run("warning_only.html", package="x")
    assert r["headline"] == "WARNINGS" and r["exit_code"] == 0
    assert r["headline_text"].startswith("WARNINGS (3")
    assert r["counts"] == {"failing": 0, "warning": 3, "pending": 0, "ok": 10}


def test_warning_rows_are_listed_with_status_and_os():
    text = cs.render_text(run("warning_only.html", package="x"))
    assert "WARNINGS" in text.splitlines()
    assert any("r-oldrel-macos-arm64" in ln and "WARN" in ln and "macOS 13.4" in ln for ln in text.splitlines())
    assert any("r-devel-linux-x86_64-debian-gcc" in ln and "NOTE" in ln for ln in text.splitlines())


def test_install_failure_rows_are_classed_install():
    r = run("install_failure.html", package="x")
    failing = [row for row in r["rows"] if row["state"] == "failing"]
    assert len(failing) == 4 and {row["class"] for row in failing} == {"install"}
    assert r["exit_code"] == 1


# --- fail closed (criteria 5, 6) ------------------------------------------------


def test_404_is_not_on_cran_exit_3():
    r = cs.fetch_status("zzznotapkgqq", fetch=make_fetch(_read("not_found.html"), status=404))
    assert (r["headline"], r["exit_code"]) == ("NOT-ON-CRAN", 3)
    assert r["rows"] == [] and "not on CRAN" in r["notes"][0]


def test_not_found_body_with_200_is_not_on_cran():
    r = cs.fetch_status("zzznotapkgqq", fetch=make_fetch(_read("not_found.html")))
    assert (r["headline"], r["exit_code"]) == ("NOT-ON-CRAN", 3)


@pytest.mark.parametrize(
    "fetch",
    [
        lambda url, *a, **k: {"status": None, "body": "", "error": "timed out"},
        lambda url, *a, **k: {"status": 500, "body": "oops", "error": None},
        lambda url, *a, **k: {"status": 200, "body": "", "error": None},
        lambda url, *a, **k: {"status": 200, "body": "<html><body><p>hello</p></body></html>", "error": None},
    ],
    ids=["network-error", "http-500", "empty-body", "no-table"],
)
def test_bad_fetch_or_page_is_incomplete_never_clean(fetch):
    r = cs.fetch_status("medfit", fetch=fetch)
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)
    assert r["error"]


def test_raising_fetch_is_incomplete():
    def boom(url, *a, **k):
        raise OSError("down")

    r = cs.fetch_status("medfit", fetch=boom)
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)


def test_one_bad_row_makes_the_whole_report_incomplete():
    html = _read("medfit.html").replace("<td> 0.21.3 </td>", "<td> not a version </td>", 1)
    r = cs.fetch_status("medfit", fetch=make_fetch(html))
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)
    assert r["rows"] == []


def test_unknown_status_text_is_incomplete():
    html = _read("medfit.html").replace("> OK </a>", "> MAYBE </a>", 1)
    r = cs.fetch_status("medfit", fetch=make_fetch(html))
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)


def test_flavors_page_failure_is_incomplete():
    r = cs.fetch_status("medfit", fetch=make_fetch(_read("medfit.html"), flavors_html="<html><body>nope</body></html>"))
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)


def test_invalid_package_name_is_incomplete_without_a_request():
    calls = []
    r = cs.fetch_status("../etc", fetch=lambda *a, **k: calls.append(a))
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2) and calls == []


def test_flavor_missing_from_flavors_page_is_noted_not_dropped():
    flavors = _drop_flavors_row(_read("flavors.html"), "r-oldrel-macos-arm64")
    r = cs.fetch_status("medfit", fetch=make_fetch(_read("medfit.html"), flavors_html=flavors))
    row = by_flavor(r)["r-oldrel-macos-arm64"]
    assert row["state"] == "failing" and row["os_info"] is None
    assert any("r-oldrel-macos-arm64" in n for n in r["notes"])


# --- baseline (criteria 1, 7, 11) -----------------------------------------------


def _snapshot(path: Path) -> dict:
    return json.loads(path.read_text())


def test_run_without_save_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    run()
    run(use_baseline=True)
    assert not (tmp_path / ".rforge").exists()


def test_default_baseline_path_is_under_home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    r = run(save=True)
    expected = tmp_path / ".rforge" / "cran-status" / "medfit.json"
    assert expected.is_file() and r["baseline"]["saved"] is True and r["baseline"]["path"] == str(expected)
    snap = _snapshot(expected)
    assert snap["package"] == "medfit" and snap["current_version"] == "0.21.3"
    assert len(snap["rows"]) == 13 and len(snap["flavors"]) == 13
    assert all("checks" not in row for row in snap["rows"])


def test_no_baseline_yet_is_not_a_diff(tmp_path):
    r = run(use_baseline=True, baseline_path=tmp_path / "b.json")
    assert r["diff"] is None and r["baseline"]["used"] is False
    assert "no baseline yet" in r["baseline"]["note"]
    assert r["exit_code"] == 1  # one-shot rule: failing rows still fail


def test_text_report_says_when_the_baseline_was_saved(tmp_path):
    path = tmp_path / "b.json"
    text = cs.render_text(run(use_baseline=True, save=True, baseline_path=path))
    assert "baseline: no baseline yet" in text
    assert f"baseline saved: {path}" in text


def test_unchanged_failing_table_against_baseline_exits_zero(tmp_path):
    path = tmp_path / "b.json"
    first = run(save=True, baseline_path=path)
    assert first["exit_code"] == 1 and first["baseline"]["saved"]
    second = run(use_baseline=True, baseline_path=path)
    assert second["baseline"]["used"] is True
    assert second["diff"]["regression"] is False
    assert set(second["diff"]["outcomes"].values()) == {"unchanged"}
    assert second["exit_code"] == 0
    assert second["headline"] == "FAILING"  # state is still red; only the exit says "nothing new"
    assert "no change since baseline" in cs.render_text(second)


def _healthy_baseline(tmp_path: Path) -> Path:
    """A baseline in which the three mac flavors were still OK."""
    path = tmp_path / "healthy.json"
    run(save=True, baseline_path=path)
    snap = _snapshot(path)
    for row in snap["rows"]:
        if row["flavor"] in FAILING_MAC:
            row["status"], row["state"] = "OK", "ok"
    path.write_text(json.dumps(snap))
    return path


def test_new_failing_is_a_regression_exit_one(tmp_path):
    path = _healthy_baseline(tmp_path)
    r = run(use_baseline=True, baseline_path=path)
    assert r["exit_code"] == 1 and r["diff"]["regression"] is True
    assert {f for f, o in r["diff"]["outcomes"].items() if o == "new-failing"} == FAILING_MAC
    text = cs.render_text(r)
    assert "CHANGES SINCE BASELINE" in text
    assert any(ln.strip().startswith("new-failing: r-oldrel-macos-arm64") and "macOS 13.4" in ln for ln in text.splitlines())


def test_save_baseline_does_not_advance_past_a_regression(tmp_path):
    path = _healthy_baseline(tmp_path)
    before = path.read_bytes()
    r = run(use_baseline=True, save=True, baseline_path=path)
    assert r["exit_code"] == 1 and r["baseline"]["saved"] is False
    assert "--accept" in r["baseline"]["note"]
    assert path.read_bytes() == before


def test_save_alone_does_not_overwrite_a_clean_baseline_with_a_regression(tmp_path):
    path = _healthy_baseline(tmp_path)
    before = path.read_bytes()
    r = run(save=True, baseline_path=path)          # no --baseline flag
    assert r["exit_code"] == 1 and r["baseline"]["saved"] is False
    assert "--accept" in r["baseline"]["note"]
    assert path.read_bytes() == before


def test_save_alone_replaces_a_corrupt_baseline(tmp_path):
    path = tmp_path / "b.json"
    path.write_text("{not json")
    r = run(save=True, baseline_path=path)
    assert r["baseline"]["saved"] is True and json.loads(path.read_text())


def test_save_alone_with_accept_still_advances(tmp_path):
    path = _healthy_baseline(tmp_path)
    before = path.read_bytes()
    r = run(save=True, accept=True, baseline_path=path)
    assert r["baseline"]["saved"] is True and path.read_bytes() != before


def test_accept_advances_past_a_regression(tmp_path):
    path = _healthy_baseline(tmp_path)
    before = path.read_bytes()
    r = run(use_baseline=True, save=True, accept=True, baseline_path=path)
    assert r["baseline"]["saved"] is True and path.read_bytes() != before
    again = run(use_baseline=True, baseline_path=path)
    assert again["exit_code"] == 0


def test_recovered_flavors_are_reported_and_baseline_advances(tmp_path):
    path = tmp_path / "b.json"
    run(save=True, baseline_path=path)
    snap = _snapshot(path)
    for row in snap["rows"]:
        if row["flavor"] == "r-oldrel-macos-arm64":
            row["status"], row["state"] = "ERROR", "failing"
    path.write_text(json.dumps(snap))
    healthy = _read("medfit.html")
    r = run(use_baseline=True, save=True, baseline_path=path, fetch=make_fetch(healthy))
    assert r["diff"]["regression"] is False
    assert r["baseline"]["saved"] is True


@pytest.mark.parametrize("save_flags", [{}, {"save": True}, {"save": True, "accept": True}])
def test_vanished_failing_flavor_is_incomplete_and_never_recovered(tmp_path, save_flags):
    path = tmp_path / "b.json"
    run(save=True, baseline_path=path)
    before = path.read_bytes()
    gone = _drop_flavor(_read("medfit.html"), "r-release-macos-x86_64")
    r = run(use_baseline=True, baseline_path=path, fetch=make_fetch(gone), **save_flags)
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)
    assert r["diff"]["outcomes"]["r-release-macos-x86_64"] == "missing"
    assert "r-release-macos-x86_64" in r["error"]
    assert path.read_bytes() == before


def test_flavor_retired_by_cran_is_not_incomplete(tmp_path):
    path = tmp_path / "b.json"
    run(save=True, baseline_path=path)
    gone = _drop_flavor(_read("medfit.html"), "r-release-macos-x86_64")
    flavors = _drop_flavors_row(_read("flavors.html"), "r-release-macos-x86_64")
    r = run(use_baseline=True, baseline_path=path, fetch=make_fetch(gone, flavors_html=flavors))
    assert r["headline"] != "INCOMPLETE"
    assert r["diff"]["outcomes"]["r-release-macos-x86_64"] == "retired"
    assert r["exit_code"] == 0


@pytest.mark.parametrize(
    "fetch",
    [
        lambda url, *a, **k: {"status": None, "body": "", "error": "down"},
        lambda url, *a, **k: {"status": 200, "body": "", "error": None},
        lambda url, *a, **k: {"status": 200, "body": "<html><body>x</body></html>", "error": None},
        make_fetch("", status=404),
    ],
    ids=["network", "empty", "unparsable", "not-on-cran"],
)
def test_failed_runs_never_touch_an_existing_baseline(tmp_path, fetch):
    path = tmp_path / "b.json"
    run(save=True, baseline_path=path)
    before = path.read_bytes()
    for accept in (False, True):
        r = cs.fetch_status("medfit", fetch=fetch, use_baseline=True, save=True, accept=accept, baseline_path=path)
        assert r["exit_code"] in (2, 3) and r["baseline"]["saved"] is False
        assert path.read_bytes() == before


def test_corrupt_baseline_is_incomplete_and_left_alone(tmp_path):
    path = tmp_path / "b.json"
    path.write_text("{not json")
    r = run(use_baseline=True, save=True, accept=True, baseline_path=path)
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)
    assert path.read_text() == "{not json"


def test_baseline_for_another_package_is_not_trusted(tmp_path):
    path = tmp_path / "b.json"
    run("warning_only.html", package="otherpkg", save=True, baseline_path=path)
    r = run(use_baseline=True, baseline_path=path)
    assert (r["headline"], r["exit_code"]) == ("INCOMPLETE", 2)
    assert "otherpkg" in r["error"] or "package" in r["error"]


def test_save_failure_sets_exit_two(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file, not a directory")
    r = run(save=True, baseline_path=blocker / "b.json")
    assert r["exit_code"] == 2 and r["baseline"]["saved"] is False
    assert "save failed" in r["baseline"]["note"]


def test_fetched_at_uses_injected_clock(tmp_path):
    import datetime

    path = tmp_path / "b.json"
    moment = datetime.datetime(2026, 12, 6, 12, 0, 0, tzinfo=datetime.timezone.utc)
    run(save=True, baseline_path=path, now=lambda: moment)
    assert _snapshot(path)["fetched_at"] == "2026-12-06T12:00:00+00:00"


# --- CLI ------------------------------------------------------------------------


@pytest.fixture
def cli(monkeypatch):
    """Route ``main()`` through the fixture-backed fetch."""
    orig = cs.fetch_status

    def install(package_html: str, **fetch_kw):
        fetch = make_fetch(package_html, **fetch_kw)
        monkeypatch.setattr(cs, "fetch_status", lambda pkg, **kw: orig(pkg, fetch=fetch, **kw))

    return install


def test_help_lists_every_flag(capsys):
    with pytest.raises(SystemExit) as exc:
        cs.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--package", "--path", "--baseline", "--save-baseline", "--accept", "--fail-on", "--format"):
        assert flag in out


def test_accept_requires_save_baseline(capsys):
    with pytest.raises(SystemExit) as exc:
        cs.main(["--package", "medfit", "--accept"])
    assert exc.value.code == 2
    assert "--save-baseline" in capsys.readouterr().err


def test_main_text_and_exit(cli, capsys):
    cli(_read("medfit.html"))
    assert cs.main(["--package", "medfit"]) == 1
    assert capsys.readouterr().out.startswith("medfit: FAILING")


def test_main_json_has_stable_keys(cli, capsys):
    cli(_read("medfit.html"))
    assert cs.main(["--package", "medfit", "--format", "json", "--fail-on", "none"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert set(data) == STATUS_KEYS
    assert data["counts"] == {"failing": 3, "warning": 0, "pending": 0, "ok": 10}


def test_main_reads_package_from_description(cli, capsys, tmp_path):
    (tmp_path / "DESCRIPTION").write_text("Package: medfit\nVersion: 0.21.3\nTitle: x\n")
    cli(_read("medfit.html"))
    cs.main(["--path", str(tmp_path), "--format", "json"])
    assert json.loads(capsys.readouterr().out)["package"] == "medfit"


def test_main_without_package_or_description_exits_two(capsys, tmp_path):
    assert cs.main(["--path", str(tmp_path)]) == 2
    assert "DESCRIPTION" in capsys.readouterr().err


def test_bare_baseline_flag_uses_the_default_path(cli, capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    cli(_read("medfit.html"))
    assert cs.main(["--package", "medfit", "--baseline", "--save-baseline", "--format", "json"]) == 1
    saved = tmp_path / ".rforge" / "cran-status" / "medfit.json"
    assert saved.is_file()
    capsys.readouterr()
    assert cs.main(["--package", "medfit", "--baseline", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["baseline"]["used"] is True


def test_baseline_with_explicit_file(cli, capsys, tmp_path):
    cli(_read("medfit.html"))
    target = tmp_path / "custom.json"
    cs.main(["--package", "medfit", "--baseline", str(target), "--save-baseline"])
    assert target.is_file()
    capsys.readouterr()
    assert cs.main(["--package", "medfit", "--baseline", str(target)]) == 0


def test_python_dash_m_entry_point_runs(tmp_path):
    import subprocess
    import sys

    root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-m", "lib.cranstatus", "--help"], cwd=root, capture_output=True, text=True, timeout=60
    )
    assert proc.returncode == 0 and "--save-baseline" in proc.stdout


# --- a pending run must not erase the ranks a later diff needs -------------------


def test_pending_run_does_not_overwrite_an_ok_baseline(tmp_path):
    """A PENDING snapshot holds rank-less ``not-rechecked`` rows; saving it would turn
    a later OK -> WARN into ``version-changed`` instead of ``worsened``."""
    path = tmp_path / "ok.json"
    clean = run("mixed_version.html", package="x")
    stale = {r["flavor"] for r in clean["rows"] if r["state"] == "not-rechecked"}
    assert stale
    snap = _snapshot_for_pending(path)          # baseline where the stale flavors were OK
    before = path.read_bytes()
    r = run("mixed_version.html", package="x", use_baseline=True, save=True, baseline_path=path)
    assert r["headline"] == "PENDING" and r["baseline"]["saved"] is False
    assert "PENDING" in r["baseline"]["note"]
    assert path.read_bytes() == before
    assert {row["flavor"]: row["state"] for row in snap["rows"] if row["flavor"] in stale} == {f: "ok" for f in stale}


def test_pending_first_run_saves_no_baseline(tmp_path):
    path = tmp_path / "none.json"
    r = run("mixed_version.html", package="x", save=True, baseline_path=path)
    assert r["baseline"]["saved"] is False and not path.exists()
    assert "PENDING" in r["baseline"]["note"]


def _snapshot_for_pending(path: Path) -> dict:
    """Write a baseline for package ``x`` where every flavor is OK, at the older version."""
    first = run("warning_only.html", package="x", save=True, baseline_path=path)
    snap = json.loads(path.read_text())
    for row in snap["rows"]:
        row["status"], row["state"] = "OK", "ok"
    path.write_text(json.dumps(snap))
    assert first["baseline"]["saved"] is True
    return snap
