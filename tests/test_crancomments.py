"""Release evidence and comment audits (#165). Never contact CRAN."""
import json
import os
from pathlib import Path
import subprocess

import pytest

from lib import _cranio, rcmd

FIX = Path(__file__).parent / "fixtures" / "cranstatus"


@pytest.fixture
def pkg(tmp_path, monkeypatch):
    root = tmp_path / "package with spaces"
    root.mkdir()
    (root / "DESCRIPTION").write_text("Package: medfit\nVersion: 0.1.2\n")

    def fetch(url):
        name = "flavors.html" if url.endswith("check_flavors.html") else "mixed_version.html"
        return {"status": 200, "body": (FIX / name).read_text(), "error": None}

    monkeypatch.setattr(_cranio, "http_get", fetch)
    return root


def audit(pkg, capsys, text, *extra):
    path = pkg / "cran-comments.md"
    path.write_text(text)
    before = path.stat().st_mtime_ns
    code = rcmd.main(["--kind", "cran-prep", "--path", str(pkg), "--check", *extra])
    assert path.read_text() == text and path.stat().st_mtime_ns == before
    return code, json.loads(capsys.readouterr().out)


def test_flavor_versions_dates_days_and_coverage(pkg, capsys):
    code, env = audit(pkg, capsys, """Days since last update: 3
CRAN checks: r-release-windows-x86_64 still shows 0.1.2 OK.
As of 2026-12-03, five Windows and Linux rows still show 0.1.1.
Not run:
- macOS Ventura
- r-devel-windows-x86_64
""")
    assert code == 1
    assert {"day-count", "undated", "version-mismatch", "status-mismatch",
            "count-mismatch"} <= {f["rule"] for f in env["findings"]}
    assert "0.1.1" in str(env["findings"])
    assert "r-release-macos-x86_64" in env["not_run"]
    assert "r-release-macos-arm64" not in env["not_run"]
    assert "r-devel-windows-x86_64" in env["not_run"]


def test_current_dated_claims_and_older_file(pkg, capsys):
    text = ("CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.1 ERROR.\n"
            "As of 2026-12-03, four Windows and Linux rows still show 0.1.1.\n")
    log = pkg / "00check.log"
    log.touch()
    code, env = audit(pkg, capsys, text)
    assert code == 0 and not env["findings"]
    os.utime(log, (2000000000, 2000000000))
    code, env = audit(pkg, capsys, text)
    assert code == 1 and [f["rule"] for f in env["findings"]] == ["older-than-check"]


def test_offline_cannot_clear_claims(pkg, capsys, monkeypatch):
    monkeypatch.setattr(_cranio, "http_get", lambda url: {"status": 503})
    code, env = audit(pkg, capsys, "CRAN checks show all OK.")
    assert code == 2 and env["status"] == "incomplete"
    assert "undated" in str(env["findings"])


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), "-c", "user.name=Fixture",
                                    "-c", "user.email=test@example.invalid", *args], text=True).strip()


def tag_package(pkg):
    git(pkg, "init", "-q")
    git(pkg, "add", ".")
    git(pkg, "commit", "-qm", "fixture")
    git(pkg, "tag", "-a", "v0.1.2", "-m", "release")
    return git(pkg, "rev-parse", "HEAD")


@pytest.mark.parametrize("tag", ["HEAD", "main", "v0.1.2~0", "--help", "absent"])
def test_requires_exact_tag(pkg, tag, monkeypatch):
    tag_package(pkg)
    monkeypatch.setattr(rcmd, "run", lambda *a, **kw: pytest.fail("ran engine"))
    env = rcmd._run_cran_prep(str(pkg), tag=tag)
    assert env["status"] == "blocked"
    assert not (pkg / "cran-comments.md").exists()


def test_tag_guard_and_no_overwrite(pkg, monkeypatch):
    sha = tag_package(pkg)
    comments = pkg / "cran-comments.md"
    comments.write_text("Days since last update: 3")
    assert rcmd._run_cran_prep(str(pkg), tag="v0.1.2", multi_platform=True)["status"] == "blocked"
    paths = []

    def engine(kind, path, **kw):
        assert kind not in {"document", "winbuilder", "rhub"}
        assert Path(path) != pkg
        paths.append(Path(path))
        return {"status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2", no_cran_tests=True)
    assert paths and not paths[0].exists()
    assert env["source"]["commit"] == sha
    assert comments.read_text() == "Days since last update: 3"
    assert "day-count" in str(env["messages"])
    draft = Path(env["cran_comments_path"]).read_text()
    assert sha in draft and "not measured" in draft and "0 tests" not in draft


def test_negated_claim_is_not_verified(pkg, capsys):
    code, env = audit(pkg, capsys, "CRAN checks read 2026-12-03: "
                      "r-release-windows-x86_64 0.1.1 is no longer ERROR.\n")
    assert code == 1
    assert "unverified-claim" in {f["rule"] for f in env["findings"]}


def test_dated_section_row_count_is_compared(pkg, capsys):
    code, env = audit(pkg, capsys, "## CRAN checks read 2026-12-03\n"
                      "Five Windows and Linux rows at 0.1.1.\n")
    assert code == 1
    assert env["claims_reviewed"] == 1
    assert "count-mismatch" in {f["rule"] for f in env["findings"]}


def test_empty_check_log_never_prepares(pkg, capsys, monkeypatch):
    called = []
    monkeypatch.setattr(rcmd, "_prepare_source", lambda *a, **k: called.append(1))
    (pkg / "cran-comments.md").write_text("keep\n")
    code = rcmd.main(["--kind", "cran-prep", "--path", str(pkg), "--check-log", ""])
    assert code != 0 and not called
    assert (pkg / "cran-comments.md").read_text() == "keep\n"


@pytest.mark.parametrize("claim", [
    "CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.1 has no ERROR.",
    "CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.1 doesn\u2019t show ERROR.",
    "## CRAN checks read 2026-12-03\nFour Windows and two Linux rows at 0.1.1.",
])
def test_ambiguous_claims_are_unverified(pkg, capsys, claim):
    code, env = audit(pkg, capsys, claim + "\n")
    assert code == 1
    assert "unverified-claim" in {f["rule"] for f in env["findings"]}


@pytest.mark.parametrize("claim", [
    "CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.1 has 0 ERROR.",
    "CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.1 has 0 ERRORs.",
    "CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.1 has zero errors.",
    "## CRAN checks read 2026-12-03\nFour Windows and **two** Linux rows at 0.1.1.",
    "## CRAN checks read 2026-12-03\nFive Windows rows at 0.1.1 including r-release-windows-x86_64.",
])
def test_round3_false_clean_claims_are_unverified(pkg, capsys, claim):
    code, env = audit(pkg, capsys, claim + "\n")
    assert code == 1
    assert "unverified-claim" in {f["rule"] for f in env["findings"]}


@pytest.mark.parametrize("claim", [
    "r-release-windows-x86_64 0.1.1 (ERROR: 0).",
    "Five rows on Windows at 0.1.1 including r-release-windows-x86_64.",
    "Four Windows and __two__ Linux rows at 0.1.1.",
    "r-release-windows-x86_64 0.1.1 has no ERROR.",
])
def test_only_strict_forms_are_verified(pkg, capsys, claim):
    code, env = audit(pkg, capsys, "## CRAN checks read 2026-12-03\n" + claim + "\n")
    assert code == 1
    assert "unverified-claim" in {f["rule"] for f in env["findings"]}


def test_emphasis_is_stripped_before_comparison(pkg, capsys):
    code, env = audit(pkg, capsys, "## CRAN checks read 2026-12-03\n"
                      "r-release-windows-x86_64 0.1.1 _OK_.\n")
    assert code == 1
    assert "status-mismatch" in {f["rule"] for f in env["findings"]}


@pytest.mark.parametrize("claim,rule", [
    ("As of 2026-12-03, five Windows and Linux rows at 0.1.1.", "count-mismatch"),
    ("As of 2026-12-03, five Windows and Linux rows have 0.1.1.", "count-mismatch"),
    ("## CRAN checks read 2026-12-03\n_r-release-windows-x86_64_ 0.1.2 OK.", "version-mismatch"),
    ("## CRAN checks read 2026-12-03\n__r-release-windows-x86_64__ 0.1.2 OK.", "version-mismatch"),
    ("## CRAN checks read 2026-12-03\n* r-release-windows-x86_64 0.1.2 OK.", "version-mismatch"),
    ("## CRAN checks read 2026-12-03\n+ r-release-windows-x86_64 0.1.2 OK.", "version-mismatch"),
])
def test_candidates_follow_the_normalized_whitelist(pkg, capsys, claim, rule):
    code, env = audit(pkg, capsys, claim + "\n")
    assert code == 1 and env["claims_reviewed"] == 1
    assert rule in {f["rule"] for f in env["findings"]}


def test_matching_list_item_is_clean(pkg, capsys):
    code, env = audit(pkg, capsys, "## CRAN checks read 2026-12-03\n"
                      "- r-release-windows-x86_64 0.1.1 ERROR.\n")
    assert code == 0 and not env["findings"] and env["claims_reviewed"] == 1


@pytest.mark.parametrize("text,rules", [
    ("As of 2026-12-03, four Windows and two Linux rows at 0.1.1.", {"unverified-claim"}),
    ("Not run:\n- macOS Ventura\n\n- CRAN checks read 2026-12-03: r-release-windows-x86_64 0.1.2 OK.",
     {"version-mismatch"}),
])
def test_round6_candidates_reach_comparison(pkg, capsys, text, rules):
    code, env = audit(pkg, capsys, text + "\n")
    assert code == 1 and env["claims_reviewed"] == 1
    assert rules <= {f["rule"] for f in env["findings"]}
    assert "r-release-windows-x86_64" not in env["not_run"]


def test_emphasized_read_date_is_a_date(pkg, capsys):
    code, env = audit(pkg, capsys, "As of _2026-12-03_, four Windows and Linux rows at 0.1.1.\n")
    assert code == 0 and not env["findings"]
    code, env = audit(pkg, capsys, "## CRAN checks read _2026-12-03_\n"
                      "- r-release-windows-x86_64 0.1.1 ERROR.\n")
    assert code == 0 and not env["findings"]
