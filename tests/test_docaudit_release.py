"""#121: opt-in release-docs drift rules (`--release-docs`) for lib/docaudit.py."""
from __future__ import annotations

import json
import subprocess

import pytest

from lib import docaudit

CHECKS = {"release-version-agree", "release-news-heading", "release-news-wording",
          "release-prose-wording", "release-status-version"}


def _git(path, *args):
    subprocess.run(["git", "-C", str(path), *args], check=True, capture_output=True, text=True)


def make_pkg(tmp_path, *, version="0.2.0", name="toypkg", news=None, readme=None, citation=None,
             status=None, claude=None, articles=None, tags=("v0.2.0",), git=True, allowlist=None):
    pkg = tmp_path / name
    pkg.mkdir()
    (pkg / "DESCRIPTION").write_text(f"Package: {name}\nVersion: {version}\nTitle: Toy\n")
    (pkg / "NAMESPACE").write_text("export(alpha)\n")
    (pkg / "README.md").write_text(readme if readme is not None else f"# {name}\n\nA toy package.\n")
    if news is not None:
        (pkg / "NEWS.md").write_text(news)
    if citation is not None:
        (pkg / "inst").mkdir()
        (pkg / "inst" / "CITATION").write_text(citation)
    if status is not None:
        (pkg / ".STATUS").write_text(status)
    if claude is not None:
        (pkg / "CLAUDE.md").write_text(claude)
    for rel, text in (articles or {}).items():
        (pkg / rel).parent.mkdir(parents=True, exist_ok=True)
        (pkg / rel).write_text(text)
    if allowlist:
        (pkg / ".rforge.yaml").write_text("docs:\n  allowlist:\n" + "".join(f"    - {a}\n" for a in allowlist))
    if git:
        _git(pkg, "init", "-q")
        _git(pkg, "config", "user.email", "t@example.com")
        _git(pkg, "config", "user.name", "T")
        _git(pkg, "add", "-A")
        _git(pkg, "commit", "-q", "-m", "init")
        for t in tags:
            _git(pkg, "tag", t)
    return pkg


def run(pkg, **kw):
    kw.setdefault("release_docs", True)
    return docaudit.audit_package(pkg, **kw)


def found(report, check):
    return [f for f in report["findings"] if f["check"] == check]


CLEAN_NEWS = "# toypkg 0.2.0\n\n* Added beta().\n\n# toypkg 0.1.0\n\n* First release.\n"


# ───────────────────────── default run is unchanged ─────────────────────────

def test_default_run_never_emits_release_checks(tmp_path):
    pkg = make_pkg(tmp_path, news="# toypkg 0.1.0\n\n* old\n", readme="# toypkg\n\nThe development version is out.\n")
    default = docaudit.audit_package(pkg)
    assert not CHECKS & {f["check"] for f in default["findings"]}
    assert default == docaudit.audit_package(pkg, release_docs=False)


def test_release_checks_are_registered_as_opt_in():
    assert CHECKS <= docaudit.OPT_IN_CHECKS
    assert not CHECKS & docaudit.IMPLEMENTED_CHECKS


# ───────────────────────── release-version-agree ─────────────────────────

def test_readme_version_claim_that_disagrees_fails(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, readme="# toypkg\n\n**Version:** 0.1.0\n")
    hits = found(run(pkg), "release-version-agree")
    assert [(f["file"], f["line"], f["severity"]) for f in hits] == [("README.md", 3, "warn")]


def test_readme_badge_version_that_disagrees_fails(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS,
                   readme="# toypkg\n\n![v](https://img.shields.io/badge/version-0.1.0-blue)\n")
    assert found(run(pkg), "release-version-agree")


def test_readme_claim_that_agrees_and_historical_mentions_pass(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS,
                   readme="# toypkg\n\n**Version:** 0.2.0\n\nbeta() was added after toypkg 0.1.0.\n")
    assert not found(run(pkg), "release-version-agree")


def test_citation_literal_version_that_disagrees_fails(tmp_path):
    cit = 'bibentry("Manual", title = "toypkg", note = "R package version 0.1.0")\n'
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, citation=cit)
    hits = found(run(pkg), "release-version-agree")
    assert [f["file"] for f in hits] == ["inst/CITATION"]


def test_citation_deriving_from_meta_version_is_exempt(tmp_path):
    cit = 'bibentry("Manual", title = "toypkg", note = paste("R package version", meta$Version))\n'
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, citation=cit)
    assert not found(run(pkg), "release-version-agree")


# ───────────────────────── release-news-heading ─────────────────────────

def test_news_without_heading_for_the_version_fails(tmp_path):
    pkg = make_pkg(tmp_path, news="# toypkg 0.1.0\n\n* old\n")
    hits = found(run(pkg), "release-news-heading")
    assert [(f["file"], f["severity"]) for f in hits] == [("NEWS.md", "warn")]


def test_news_with_heading_for_the_version_passes(tmp_path):
    assert not found(run(make_pkg(tmp_path, news=CLEAN_NEWS)), "release-news-heading")


def test_dev_version_with_development_heading_passes(tmp_path):
    pkg = make_pkg(tmp_path, version="0.2.0.9000", tags=(), news="# toypkg (development version)\n\n* wip\n")
    assert not found(run(pkg), "release-news-heading")


def test_missing_news_file_is_not_a_finding(tmp_path):
    assert not found(run(make_pkg(tmp_path)), "release-news-heading")


def test_news_heading_rule_needs_no_tag(tmp_path):
    pkg = make_pkg(tmp_path, tags=(), news="# toypkg 0.1.0\n\n* old\n")
    assert found(run(pkg), "release-news-heading")


# ───────────────────────── release-news-wording ─────────────────────────

SHIPPED_NEWS = "# toypkg 0.2.0\n\n* The adapter is unreleased.\n* Fixed a bug.\n\n# toypkg 0.1.0\n\n* old\n"


def test_unreleased_wording_in_the_current_entry_fails_with_its_line(tmp_path):
    hits = found(run(make_pkg(tmp_path, news=SHIPPED_NEWS)), "release-news-wording")
    assert [(f["file"], f["line"], f["severity"]) for f in hits] == [("NEWS.md", 3, "warn")]


def test_historical_entry_wording_is_never_flagged(tmp_path):
    news = ("# toypkg 0.2.0\n\n* Clean.\n\n# toypkg 0.1.0\n\n"
            "* Shipped within the development version.\n* unreleased at the time\n")
    assert not found(run(make_pkg(tmp_path, news=news)), "release-news-wording")


def test_news_wording_needs_a_tag(tmp_path):
    assert not found(run(make_pkg(tmp_path, news=SHIPPED_NEWS, tags=())), "release-news-wording")


@pytest.mark.parametrize("line", [
    '* The phrase "development version" is quoted.',
    "> unreleased in a blockquote",
    "    development version in an indented code block",
])
def test_news_wording_skips_quotes_and_code(tmp_path, line):
    news = f"# toypkg 0.2.0\n\n{line}\n\n# toypkg 0.1.0\n\n* old\n"
    assert not found(run(make_pkg(tmp_path, news=news)), "release-news-wording")


def test_news_wording_skips_fenced_code(tmp_path):
    news = "# toypkg 0.2.0\n\n```\nunreleased\n```\n\n# toypkg 0.1.0\n\n* old\n"
    assert not found(run(make_pkg(tmp_path, news=news)), "release-news-wording")


# ───────────────────────── release-prose-wording ─────────────────────────

def test_readme_development_version_after_a_tag_fails(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, readme="# toypkg\n\nThis is the development version.\n")
    hits = found(run(pkg), "release-prose-wording")
    assert [(f["file"], f["line"], f["severity"]) for f in hits] == [("README.md", 3, "warn")]


def test_vignette_unreleased_after_a_tag_fails(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, articles={"vignettes/a.Rmd": "---\ntitle: a\n---\n\nAn unreleased option.\n"})
    assert [f["file"] for f in found(run(pkg), "release-prose-wording")] == ["vignettes/a.Rmd"]


@pytest.mark.parametrize("line", [
    "Or install the development version from [GitHub](https://github.com/me/toypkg):",
    "You can install the development version of `toypkg` from GitHub:",
    "### Development version from GitHub",
    "The development version is also on r-universe.",
])
def test_install_instructions_naming_the_development_version_are_not_flagged(tmp_path, line):
    """Real READMEs (probmed, medrobust) keep this wording after a release, and it stays true."""
    readme = f"# toypkg\n\n{line}\n"
    assert not found(run(make_pkg(tmp_path, news=CLEAN_NEWS, readme=readme)), "release-prose-wording")


def test_install_context_exemption_does_not_hide_a_real_stale_claim(tmp_path):
    readme = "# toypkg\n\nThis feature is only in the development version.\n"
    assert found(run(make_pkg(tmp_path, news=CLEAN_NEWS, readme=readme)), "release-prose-wording")


def test_prose_wording_needs_a_tag(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, tags=(), readme="# toypkg\n\nThis is the development version.\n")
    assert not found(run(pkg), "release-prose-wording")


def test_prose_wording_skips_quotes_and_code(tmp_path):
    readme = ('# toypkg\n\nSay "development version" in quotes.\n\n> unreleased, quoted\n\n'
              "```r\n# unreleased comment\n```\n")
    assert not found(run(make_pkg(tmp_path, news=CLEAN_NEWS, readme=readme)), "release-prose-wording")


def test_allowlisted_file_check_pair_is_suppressed_and_counted(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, readme="# toypkg\n\nThis is the development version.\n",
                   allowlist=["README.md::release-prose-wording"])
    report = run(pkg)
    assert not found(report, "release-prose-wording")
    assert report["summary"]["suppressed"] >= 1


# ───────────────────────── release-status-version ─────────────────────────

def test_status_naming_a_stale_version_is_info(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, status="status: Active\nversion: 0.1.0 (released)\n")
    hits = found(run(pkg), "release-status-version")
    assert [(f["file"], f["line"], f["severity"]) for f in hits] == [(".STATUS", 2, "info")]


def test_claude_md_version_line_that_is_stale_is_info(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, claude="# toypkg\n\n**Version:** 0.1.0\n")
    assert [f["file"] for f in found(run(pkg), "release-status-version")] == ["CLAUDE.md"]


def test_status_naming_the_current_version_or_latest_tag_passes(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, status="version: 0.2.0\n", claude="**Version:** 0.2.0\n")
    assert not found(run(pkg), "release-status-version")


def test_status_naming_the_latest_tag_passes_even_in_a_dev_tree(tmp_path):
    pkg = make_pkg(tmp_path, version="0.2.0.9000", tags=("v0.2.0",), news="# toypkg (development version)\n",
                   status="version: 0.2.0 (released; dev ahead)\n")
    assert not found(run(pkg), "release-status-version")


def test_status_without_a_version_line_is_not_checked(tmp_path):
    pkg = make_pkg(tmp_path, news=CLEAN_NEWS, status="status: Active\nnext: ship it\n")
    assert not found(run(pkg), "release-status-version")


# ───────────────────────── unreadable tags, CLI ─────────────────────────

def test_without_git_the_wording_rules_are_skipped_and_the_run_is_incomplete(tmp_path):
    pkg = make_pkg(tmp_path, git=False, news=SHIPPED_NEWS, readme="# toypkg\n\nThe development version.\n")
    report = run(pkg)
    assert not found(report, "release-news-wording") and not found(report, "release-prose-wording")
    assert report["incomplete"] is True
    assert any("release-docs" in m and "tag" in m for m in report["messages"])


def test_cli_flag_enables_the_rules_and_json_carries_them(tmp_path, capsys):
    pkg = make_pkg(tmp_path, news=SHIPPED_NEWS)
    assert docaudit.main(["--path", str(pkg), "--release-docs", "--format", "json"]) == 0
    checks = {f["check"] for f in json.loads(capsys.readouterr().out)["findings"]}
    assert "release-news-wording" in checks


def test_cli_without_the_flag_is_unchanged(tmp_path, capsys):
    pkg = make_pkg(tmp_path, news=SHIPPED_NEWS)
    assert docaudit.main(["--path", str(pkg), "--format", "json"]) == 0
    assert not CHECKS & {f["check"] for f in json.loads(capsys.readouterr().out)["findings"]}


def test_fail_on_warn_exits_1_when_a_release_rule_fires(tmp_path):
    pkg = make_pkg(tmp_path, news=SHIPPED_NEWS)
    assert docaudit.main(["--path", str(pkg), "--release-docs", "--fail-on", "warn", "--format", "json"]) == 1
