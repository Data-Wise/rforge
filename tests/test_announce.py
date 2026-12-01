"""Tests for lib.announce — the release-announcement accuracy gate.

Every check has a passing draft and a planted-defect draft (positive control).
The fixture is a throwaway git repo with two tags; nothing touches the network.
"""
import json
import os
import shutil
import subprocess
import sys

import pytest

from lib import announce

HAS_R = shutil.which("Rscript") is not None

CITATION = """bibentry(
  bibtype = "Manual",
  title = "{toypkg}: A Toy Package for Testing",
  author = person("Ada", "Lovelace"),
  year = "2026",
  note = "R package version 0.2.0"
)
"""


def _git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True,
                   capture_output=True, text=True)


def _commit_tag(repo, version, exports, tag):
    (repo / "DESCRIPTION").write_text(
        f"Package: toypkg\nVersion: {version}\nTitle: Toy\n")
    (repo / "NAMESPACE").write_text(
        "".join(f"export({e})\n" for e in exports))
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", f"v{version}")
    _git(repo, "tag", tag)


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "toypkg"
    r.mkdir()
    _git(r, "init", "-q")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "T")
    (r / "NEWS.md").write_text("# toypkg 0.1.0\n\n* first\n")
    _commit_tag(r, "0.1.0", ["alpha"], "v0.1.0")
    (r / "inst").mkdir()
    (r / "inst" / "CITATION").write_text(CITATION)
    (r / "NEWS.md").write_text(
        "# toypkg 0.2.0\n\n* beta() added\n\n# toypkg 0.1.0\n\n* first\n")
    _commit_tag(r, "0.2.0", ["alpha", "beta"], "v0.2.0")
    return r


GOOD = """# drafts

## LinkedIn (body)

toypkg 0.2.0 is out.

New since 0.1.0:

- beta(): a second function

Install: pak::pak("me/toypkg@v0.2.0")
Cite: Lovelace, A. (2026). toypkg: A Toy Package for Testing (R package version 0.2.0).

## Bluesky (300 characters or fewer)

toypkg 0.2.0 adds beta().

## Mastodon (500 characters or fewer)

toypkg 0.2.0 adds beta() next to alpha().
"""


def run(repo, text, **kw):
    kw.setdefault("run_code", False)
    return announce.check(text, str(repo), "v0.2.0", **kw)


def by(env, check, status=None):
    return [r for r in env["results"]
            if r["check"] == check and (status is None or r["status"] == status)]


# ─────────────────────────── passing draft ──────────────────────────────

def test_good_draft_has_no_fail(repo):
    env = run(repo, GOOD)
    assert env["status"] == "ok", [r for r in env["results"] if r["status"] == "fail"]
    assert env["counts"]["fail"] == 0
    assert env["package"] == "toypkg" and env["version"] == "0.2.0"


def test_envelope_shape(repo):
    env = run(repo, GOOD)
    assert env["kind"] == "announce"
    assert set(env["counts"]) == {"pass", "fail", "manual"}
    for r in env["results"]:
        assert set(r) == {"status", "check", "message"}
        assert r["status"] in {"pass", "fail", "manual"}


# ─────────────────────────── planted defects ────────────────────────────

def test_wrong_version_fails(repo):
    env = run(repo, GOOD.replace("toypkg 0.2.0 adds beta().", "toypkg 0.9.9 adds beta()."))
    assert any("0.9.9" in r["message"] for r in by(env, "version", "fail"))


def test_release_version_never_stated_fails(repo):
    env = run(repo, GOOD.replace("0.2.0", "").replace("@v", "@"))
    assert any("never stated" in r["message"] for r in by(env, "version", "fail"))


def test_unexported_function_fails(repo):
    env = run(repo, GOOD.replace("adds beta().", "adds gamma()."))
    assert any("gamma" in r["message"] for r in by(env, "exports", "fail"))


def test_old_function_claimed_new_fails(repo):
    env = run(repo, GOOD.replace("- beta(): a second function",
                                 "- alpha(): the first function"))
    assert any("alpha" in r["message"] for r in by(env, "new-since", "fail"))


def test_old_function_with_change_verb_is_not_fail(repo):
    env = run(repo, GOOD.replace("- beta(): a second function",
                                 "- alpha() now handles missing data"))
    assert not by(env, "new-since", "fail")


def test_missing_prev_tag_is_manual(repo):
    env = run(repo, GOOD.replace("New since 0.1.0", "New since 0.0.5"))
    assert by(env, "new-since", "manual")
    assert not by(env, "new-since", "fail")


def test_wrong_citation_title_fails(repo):
    env = run(repo, GOOD.replace("A Toy Package for Testing", "A Toy Package for Estimation"))
    assert by(env, "citation", "fail")


def test_citation_title_before_version_parenthetical(repo):
    """Regression: the title regex once stopped at the '0.' in 'version 0.2.0'."""
    env = run(repo, GOOD)
    titles = [r for r in by(env, "citation") if r["message"].startswith("title")]
    assert titles and titles[0]["status"] == "pass"
    assert "Testing" in titles[0]["message"]


def test_wrong_citation_year_fails(repo):
    env = run(repo, GOOD.replace("(2026)", "(2019)"))
    assert any("2019" in r["message"] for r in by(env, "citation", "fail"))


def test_install_tag_missing_fails(repo):
    env = run(repo, GOOD.replace("@v0.2.0", "@v0.3.0"))
    assert any("v0.3.0" in r["message"] for r in by(env, "install", "fail"))


def test_bluesky_over_limit_fails(repo):
    long = "toypkg 0.2.0 adds beta(). " + "x" * 300
    env = run(repo, GOOD.replace("toypkg 0.2.0 adds beta().", long))
    assert any("Bluesky" in r["message"] for r in by(env, "length", "fail"))


def test_emoji_fails(repo):
    env = run(repo, GOOD.replace("is out.", "is out. \U0001F680"))
    assert any("emoji" in r["message"] for r in by(env, "style", "fail"))


def test_em_dash_fails(repo):
    env = run(repo, GOOD.replace("is out.", "is out — finally."))
    assert any("em dash" in r["message"] for r in by(env, "style", "fail"))


def test_slop_word_fails(repo):
    env = run(repo, GOOD.replace("is out.", "is out. We are thrilled."))
    assert any("thrilled" in r["message"].lower() for r in by(env, "style", "fail"))


def test_unknown_tag_raises(repo):
    with pytest.raises(announce.AnnounceError):
        announce.check(GOOD, str(repo), "v9.9.9", run_code=False)


# ─────────────────────────── framing claims ─────────────────────────────

def test_prose_number_claim_listed_manual(repo):
    env = run(repo, GOOD.replace("is out.", "is out. Most analyses take three packages."))
    assert any("three packages" in r["message"] for r in by(env, "claims", "manual"))


# ─────────────────────────── numbers (R) ────────────────────────────────

def test_numbers_manual_without_r(repo, monkeypatch):
    monkeypatch.setattr(announce.shutil, "which", lambda _: None)
    text = GOOD.replace("is out.", "is out.\n\n    x <- 1/3\n    print(x)\n    # 0.333\n")
    env = announce.check(text, str(repo), "v0.2.0", run_code=True)
    assert by(env, "numbers", "manual")


@pytest.mark.skipif(not HAS_R, reason="Rscript not available")
def test_numbers_match_and_mismatch(repo, tmp_path):
    pkg_dir = tmp_path / "plain"
    pkg_dir.mkdir()
    ok = GOOD.replace("is out.", "is out.\n\n    x <- 1/3\n    print(x)\n    # 0.333\n")
    bad = ok.replace("# 0.333", "# 0.444")
    env_ok = announce.check(ok, str(repo), "v0.2.0", run_code=True, load_pkg=False)
    env_bad = announce.check(bad, str(repo), "v0.2.0", run_code=True, load_pkg=False)
    assert by(env_ok, "numbers", "pass")
    assert by(env_bad, "numbers", "fail")


# ─────────────────────────── CLI ────────────────────────────────────────

def _cli(*args):
    return subprocess.run([sys.executable, "-m", "lib.announce", *args],
                          capture_output=True, text=True)


def test_cli_exit_codes_and_json(repo, tmp_path):
    good = tmp_path / "good.md"
    good.write_text(GOOD)
    bad = tmp_path / "bad.md"
    bad.write_text(GOOD.replace("adds beta().", "adds gamma()."))
    r = _cli("check", str(good), "--repo", str(repo), "--tag", "v0.2.0",
             "--no-run", "--format", "json")
    assert r.returncode == 0, r.stdout + r.stderr
    assert json.loads(r.stdout)["kind"] == "announce"
    r = _cli("check", str(bad), "--repo", str(repo), "--tag", "v0.2.0", "--no-run")
    assert r.returncode == 1
    assert "1 fail" in r.stdout or "fail" in r.stdout


def test_cli_usage_error_exit_2(repo, tmp_path):
    r = _cli("check", str(tmp_path / "missing.md"), "--repo", str(repo),
             "--tag", "v0.2.0")
    assert r.returncode == 2
    r = _cli("check", str(tmp_path / "x.md"), "--repo", str(repo), "--tag", "v9.9.9")
    assert r.returncode == 2


# ─────────────────────────── review fixes (Codex round 1) ───────────────

def test_run_code_defaults_off(repo, monkeypatch):
    """Blocker: draft R code must never run unless explicitly requested."""
    called = []
    monkeypatch.setattr(announce.subprocess, "run",
                        lambda *a, **k: called.append(a) or _real_run(*a, **k))
    text = GOOD.replace("is out.", "is out.\n\n    x <- 1/3\n    # 0.333\n")
    announce.check(text, str(repo), "v0.2.0")
    assert not any("Rscript" in str(a) for a in called)


_real_run = subprocess.run


def test_cli_run_flag_is_opt_in(repo, tmp_path):
    p = tmp_path / "g.md"
    p.write_text(GOOD)
    r = _cli("check", str(p), "--repo", str(repo), "--tag", "v0.2.0", "--format", "json")
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["code_run"] is False


def test_old_version_next_to_package_fails(repo):
    env = run(repo, GOOD.replace("toypkg 0.2.0 adds beta().", "toypkg 0.1.0 adds beta()."))
    assert any("0.1.0" in r["message"] for r in by(env, "version", "fail"))


def test_version_before_sentence_period_is_seen(repo):
    env = run(repo, GOOD.replace("toypkg 0.2.0 adds beta().", "Now toypkg 9.9.9."))
    assert any("9.9.9" in r["message"] for r in by(env, "version", "fail"))


def test_pkg_prefixed_unexported_fails(repo):
    env = run(repo, GOOD.replace("adds beta().", "adds toypkg::oops()."))
    assert any("oops" in r["message"] for r in by(env, "exports", "fail"))


def test_base_call_with_args_not_flagged(repo):
    env = run(repo, GOOD.replace("is out.", "is out. Works with mean(x)."))
    assert not by(env, "exports", "fail")


def test_multi_name_export_and_s3(repo):
    (repo / "NAMESPACE").write_text("export(alpha, beta)\nS3method(print,widget)\n")
    _git(repo, "commit", "-qam", "ns")
    _git(repo, "tag", "v0.2.1")
    (repo / "DESCRIPTION").write_text("Package: toypkg\nVersion: 0.2.1\nTitle: Toy\n")
    text = "toypkg 0.2.1 adds beta() and print.widget()."
    env = announce.check(text, str(repo), "v0.2.1")
    assert by(env, "exports", "pass") and any("beta" in r["message"] for r in by(env, "exports", "pass"))
    assert any("print.widget" in r["message"] for r in by(env, "exports", "fail"))


def test_export_pattern_makes_unlisted_names_manual_not_fail(repo):
    """A name exported only through exportPattern() is not in the explicit export() list."""
    (repo / "NAMESPACE").write_text('export(alpha)\nexportPattern("^[^.]")\n')
    _git(repo, "commit", "-qam", "pattern ns")
    _git(repo, "tag", "v0.2.2")
    (repo / "DESCRIPTION").write_text("Package: toypkg\nVersion: 0.2.2\nTitle: Toy\n")
    env = announce.check("toypkg 0.2.2 adds gamma() next to alpha().", str(repo), "v0.2.2")
    assert any("alpha" in r["message"] for r in by(env, "exports", "pass"))
    assert any("gamma" in r["message"] for r in by(env, "exports", "manual"))
    assert not by(env, "exports", "fail")


def test_new_since_is_manual_when_previous_tag_uses_export_pattern(repo):
    """With a pattern at the previous tag, absence from export() does not prove a name is new."""
    (repo / "NAMESPACE").write_text('export(alpha)\nexportPattern("^[^.]")\n')
    _git(repo, "commit", "-qam", "pattern ns")
    _git(repo, "tag", "v0.1.5")
    text = "toypkg 0.2.0 is out.\n\nNew since 0.1.5:\n\n- beta(): a second function\n"
    env = announce.check(text, str(repo), "v0.2.0", prev_tag="v0.1.5")
    assert not by(env, "new-since", "pass")
    assert by(env, "new-since", "manual")


def test_export_tree_failure_raises_announce_error_and_removes_temp_dir(repo, monkeypatch):
    """A failing git archive must be a clean AnnounceError (exit 2), not a traceback, and leak nothing."""
    made = []
    real_mkdtemp = announce.tempfile.mkdtemp

    def spy(*a, **kw):
        path = real_mkdtemp(*a, **kw)
        made.append(path)
        return path

    monkeypatch.setattr(announce.tempfile, "mkdtemp", spy)
    with pytest.raises(announce.AnnounceError, match="git archive"):
        announce._export_tree(str(repo), "no-such-tag")
    assert made and not any(os.path.exists(p) for p in made)


def test_cli_export_tree_failure_exits_2(repo, tmp_path, monkeypatch, capsys):
    def boom(repo_path, tag):
        raise announce.AnnounceError("git archive failed for tag")

    monkeypatch.setattr(announce, "_export_tree", boom)
    monkeypatch.setattr(announce.shutil, "which", lambda name: "/usr/bin/Rscript")
    draft = tmp_path / "d.md"
    draft.write_text("toypkg 0.2.0 adds beta().\n\n```r\nx <- 1.5  # 1.5\n```\n")
    rc = announce.main(["check", str(draft), "--repo", str(repo), "--tag", "v0.2.0", "--run"])
    assert rc == 2
    assert "git archive failed" in capsys.readouterr().err


def test_missing_namespace_is_manual(repo):
    _git(repo, "rm", "-q", "NAMESPACE")
    _git(repo, "commit", "-qm", "no ns")
    _git(repo, "tag", "v0.2.9")
    env = announce.check("toypkg 0.2.0 adds beta().", str(repo), "v0.2.9")
    assert by(env, "exports", "manual") and not by(env, "exports", "fail")


def test_mixed_new_since_line_flags_old_name(repo):
    env = run(repo, GOOD.replace("- beta(): a second function",
                                 "alpha() and beta() now handle larger data"))
    assert any("alpha" in r["message"] for r in by(env, "new-since", "manual"))


def test_prev_tag_flag_overrides(repo):
    env = run(repo, GOOD.replace("New since 0.1.0", "New since the last release"),
              prev_tag="v0.1.0")
    assert by(env, "new-since", "pass")


def test_bare_prev_tag_resolves(repo):
    _git(repo, "tag", "0.1.0", "v0.1.0")
    _git(repo, "tag", "-d", "v0.1.0")
    env = run(repo, GOOD)
    assert by(env, "new-since", "pass") and not by(env, "new-since", "manual")


def test_citation_author_mismatch_fails(repo):
    env = run(repo, GOOD.replace("Lovelace, A.", "Babbage, C."))
    assert any("author" in r["message"] for r in by(env, "citation", "fail"))


def test_citation_year_must_be_entry_year(repo):
    env = run(repo, GOOD.replace("(2026)", "(0.2)").replace("(0.2)", "(2020)"))
    assert by(env, "citation", "fail")


def test_install_must_name_release_tag(repo):
    env = run(repo, GOOD.replace("@v0.2.0", "@v0.1.0"))
    assert any("v0.1.0" in r["message"] for r in by(env, "install", "fail"))


def test_install_other_package_fails(repo):
    env = run(repo, GOOD.replace('pak::pak("me/toypkg@v0.2.0")',
                                 "remotes::install_github('me/other', ref = 'v0.2.0')"))
    assert any("other" in r["message"] for r in by(env, "install", "fail"))


def test_unknown_section_is_manual(repo):
    env = run(repo, GOOD + "\n## Details\n\n" + "y" * 400 + "\n")
    assert any("Details" in r["message"] for r in by(env, "length", "manual"))


def test_flag_emoji_fails(repo):
    env = run(repo, GOOD.replace("is out.", "is out. \U0001F1FA\U0001F1F8"))
    assert any("emoji" in r["message"] for r in by(env, "style", "fail"))


def test_claims_ignore_urls_and_list_numbers(repo):
    env = run(repo, GOOD.replace("is out.", "is out.\n\n1. See https://x.org/2026/post"))
    assert not by(env, "claims")


def test_unknown_ref_rejected_even_if_commit(repo):
    with pytest.raises(announce.AnnounceError):
        announce.check(GOOD, str(repo), "HEAD")


def test_numbers_timeout_is_fail(repo, monkeypatch):
    monkeypatch.setattr(announce.shutil, "which", lambda _: "/usr/bin/Rscript")
    def boom(cmd, **k):
        if cmd and cmd[0] == "Rscript":
            raise subprocess.TimeoutExpired(cmd, 1)
        return _real_run(cmd, **k)
    monkeypatch.setattr(announce.subprocess, "run", boom)
    text = GOOD.replace("is out.", "is out.\n\n    Sys.sleep(999)\n    # 0.5\n")
    env = announce.check(text, str(repo), "v0.2.0", run_code=True, load_pkg=False)
    assert any("timed out" in r["message"] for r in by(env, "numbers", "fail"))


@pytest.mark.skipif(not HAS_R, reason="Rscript not available")
def test_integer_only_claim_checked(repo):
    text = GOOD.replace("is out.", "is out.\n\n    print(1)\n    # 999\n")
    env = announce.check(text, str(repo), "v0.2.0", run_code=True, load_pkg=False)
    assert by(env, "numbers", "fail")


def test_export_tree_cleaned_up(repo, monkeypatch, tmp_path):
    monkeypatch.setattr(announce.tempfile, "tempdir", str(tmp_path / "t"))
    (tmp_path / "t").mkdir()
    monkeypatch.setattr(announce.shutil, "which", lambda _: "/usr/bin/Rscript")
    monkeypatch.setattr(announce, "_check_numbers", lambda *a, **k: None)
    text = GOOD.replace("is out.", "is out.\n\n    x <- 1\n    # 1.0\n")
    announce.check(text, str(repo), "v0.2.0", run_code=True)
    assert not any(p.name.startswith("rforge-announce-") for p in (tmp_path / "t").iterdir())
