"""Round 5 review findings for `lib.harness` setup (Codex static review of PR B): one test group per finding."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import read
from tests.test_harness_setup_plan import AGENT, BOTH, ORCH, RISK, actions, bare, commit, git, init_git, refused, rows, snap
from tests.test_harness_setup_write import HOME_RE, junk, ok, tree

HOME = "/" + "Users" + "/someone"
REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


# ───────────────────────── 1: config-append only onto a block-style document ─────────────────────────


@pytest.mark.parametrize("content", [
    "{site: {theme: dark}}\n",
    "{site: {theme: dark}}",
    "[a, b]\n",
    "just a scalar\n",
    "---\nsite:\n  url: x\n",
    "site:\n  url: x\n...\n",
    "site:\n\turl: x\n",
    "- a\n- b\n",
    "site: &a\n  url: x\n}\n",
    "﻿site:\n  url: x\n",
])
def test_f1_non_block_documents_refuse_config_append_with_the_block_text(tmp_path, content):
    root = bare(tmp_path / "pkg")
    (root / ".rforge.yaml").write_bytes(content.encode("utf-8"))
    before = snap(root)
    for plan in (harness.plan_setup(root), harness.apply_setup(root)):
        refused(plan, "config-append")
        message = [f for f in plan["refusals"] if f["id"] == "config-append"][0]["message"]
        assert "add this block by hand" in message and "harness:\n  profile: core" in message
    assert snap(root) == before and harness.main(["setup", str(root), "--write"]) == 1


def test_f1_flow_mapping_was_corrupted_before_the_fix(tmp_path):
    yaml = pytest.importorskip("yaml")
    merged = harness._append("{site: {theme: dark}}\n", harness._block_text(harness.HarnessConfig(profile="core", runtimes=BOTH)))
    with pytest.raises(yaml.YAMLError):
        yaml.safe_load(merged)  # the reproduction: an append would have written this
    assert harness._block_append_problem("{site: {theme: dark}}\n") is not None


@pytest.mark.parametrize("content", [
    "# top comment\nsite:\n  url: https://example.org   # keep\n\ndocs:\n  allowlist: []",  # no final newline
    "site:\n  url: x\n",
    "site: {theme: dark}\n",  # a flow VALUE under a plain top-level key is still a block document
    "",
    "   \n\n",
    "# only a comment\n",
    "site:\r\n  url: x\r\n",
])
def test_f1_block_style_documents_still_append_and_keep_every_byte_above(tmp_path, content):
    root = bare(tmp_path / "pkg")
    (root / ".rforge.yaml").write_bytes(content.encode("utf-8"))
    ok(harness.apply_setup(root))
    text = (root / ".rforge.yaml").read_bytes().decode("utf-8")
    assert text.startswith(content) and text.count("harness:") == 1
    assert harness.read_harness_config(root)[0] is not None
    if content.strip() and not content.endswith("\n"):
        assert "\nharness:\n" in text  # the block starts on a new line
    yaml = pytest.importorskip("yaml")
    parsed = yaml.safe_load(text)
    assert parsed["harness"]["profile"] == "core"
    if "site" in content:
        assert "site" in parsed


# ───────────────────────── 2: dirty check in a package below the git toplevel ─────────────────────────


def _nested(tmp_path: Path) -> tuple[Path, Path]:
    top = tmp_path / "repo"
    sub = bare(top / "pkgs" / "demo")
    (sub / "CLAUDE.md").write_text("# Notes\n\nHand written.\n", encoding="utf-8")
    (top / "CLAUDE.md").write_text("top\n", encoding="utf-8")
    init_git(top)
    return top, sub


def test_f2_dirty_pointer_in_a_nested_package_is_refused(tmp_path):
    top, sub = _nested(tmp_path)
    assert harness.plan_setup(sub)["status"] == "ok"  # clean pair: committed and clean
    (sub / "CLAUDE.md").write_text("# Notes\n\nHand written.\n\nuncommitted\n", encoding="utf-8")
    before = snap(top)
    plan = harness.plan_setup(sub)
    refused(plan, "dirty-target")
    assert [f["path"] for f in plan["refusals"]] == ["CLAUDE.md"] and harness.apply_setup(sub)["written"] == []
    assert snap(top) == before


def test_f2_dirty_files_outside_the_package_are_ignored(tmp_path):
    top, sub = _nested(tmp_path)
    (top / "CLAUDE.md").write_text("top, dirty\n", encoding="utf-8")  # same name, other directory
    (top / "pkgs" / "other").mkdir()
    (top / "pkgs" / "other" / "CLAUDE.md").write_text("elsewhere\n", encoding="utf-8")
    plan = harness.plan_setup(sub)
    assert plan["status"] == "ok" and actions(plan)["CLAUDE.md"] == "UPDATE", plan["refusals"]


# ───────────────────────── 3: gitlink for every destination; tracked deletion ─────────────────────────


def test_f3_create_inside_a_gitlink_is_refused_even_when_the_files_are_absent(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    sha = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    git(root, "update-index", "--add", "--cacheinfo", f"160000,{sha},.claude/agents")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "untrusted-git-config", root, before)
    assert ".claude/agents" in [f["path"] for f in plan["refusals"]]
    assert harness.apply_setup(root)["written"] == [] and snap(root) == before and not (root / ".claude").exists()


def test_f3_locally_deleted_tracked_file_is_not_silently_recreated(tmp_path):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    init_git(root)
    (root / AGENT).unlink()
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "tracked-deletion", root, before)
    assert [f["path"] for f in plan["refusals"]] == [AGENT]
    assert harness.apply_setup(root)["written"] == [] and snap(root) == before
    # clean pair: once the deletion is staged (git no longer tracks it) setup may create it again
    git(root, "rm", "-q", "--cached", AGENT)
    assert actions(ok(harness.plan_setup(root)))[AGENT] == "CREATE"


# ───────────────────────── 4: git discovery failure is not "no git" ─────────────────────────


def test_f4_discovery_timeout_refuses_and_a_plain_directory_still_skips(tmp_path, monkeypatch):
    root = bare(tmp_path / "pkg")
    init_git(root)
    real = harness._git

    def flaky(r, *args, **kw):
        if "rev-parse" in args:
            raise subprocess.TimeoutExpired("git", 1)
        return real(r, *args, **kw)

    monkeypatch.setattr(harness, "_git", flaky)
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "git-unavailable", root, before)
    assert plan["plan"] and harness.setup_exit_code(plan) == 1 and harness.apply_setup(root)["written"] == []
    assert harness.main(["setup", str(root)]) == 1
    monkeypatch.setattr(harness, "_git", real)
    assert harness.plan_setup(root)["status"] == "ok"  # clean pair
    plain = bare(tmp_path / "plain")
    result = harness.plan_setup(plain)
    assert result["status"] == "ok" and any("uncommitted-change check was skipped" in m for m in result["messages"])


def test_f4_core_bare_true_refuses(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    git(root, "config", "core.bare", "true")
    before = snap(root)
    refused(harness.plan_setup(root), "git-unavailable", root, before)
    assert harness.apply_setup(root)["written"] == []
    git(root, "config", "core.bare", "false")
    assert harness.plan_setup(root)["status"] == "ok"


# ───────────────────────── 5: an interrupted first write converges to the same bytes ─────────────────────────


def _bytes(root: Path) -> dict[str, bytes]:
    return {rel: (root / rel).read_bytes() for rel in sorted(tree(root))}


def test_f5_every_interruption_prefix_converges_to_the_uninterrupted_bytes(tmp_path):
    reference = bare(tmp_path / "ref")
    plan = harness.plan_setup(reference)
    order = [w.path for w in plan["_writes"]]
    assert order.index(".Rbuildignore") < order.index("AGENTS.md") and order.index(".Rbuildignore") < order.index("CLAUDE.md")
    ok(harness.apply_setup(reference))
    expected = _bytes(reference)
    assert "^AGENTS\\.md$" in read(reference, ".Rbuildignore").split("\n")
    for stop in range(len(order)):
        root = bare(tmp_path / f"run{stop}")

        def seam(rel: str, stop=stop) -> None:
            if rel == order[stop]:
                raise OSError("interrupted")

        partial = harness.apply_setup(root, _before_replace=seam)
        assert partial["status"] in ("partial", "incomplete") and partial["written"] == order[:stop]
        again = ok(harness.apply_setup(root))
        assert _bytes(root) == expected, (stop, order[stop])
        assert set(again["written"]) == set(order[stop:]) and junk(root) == []


# ───────────────────────── 6: FIFOs are never opened ─────────────────────────


def _run(code: str, timeout: int = 20) -> str:
    done = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r)\n%s" % (str(REPO), code)],
                          capture_output=True, text=True, timeout=timeout, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout


def _fifo(root: Path, rel: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    os.mkfifo(root / rel)


@pytest.mark.parametrize("rel", ["CLAUDE.md", "AGENTS.md", RISK, ".rforge.yaml", ".gitignore"])
def test_f6_fifo_target_is_refused_not_opened(tmp_path, rel):
    root = bare(tmp_path / "pkg")
    _fifo(root, rel)
    out = _run(f"from lib import harness\np = harness.plan_setup({str(root)!r})\n"
               "print(p['status'], [f['id'] for f in p['refusals']])")
    assert out.split(" ", 1)[0] == "refused" and "non-regular-file" in out
    out = _run(f"from lib import harness\nr = harness.apply_setup({str(root)!r})\nprint(r['status'], r['written'])")
    assert out.strip() == "refused []"


def test_f6_fifo_among_the_scanned_agent_files_is_incomplete_and_review_reports_it(tmp_path):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    _fifo(root, ".claude/agents/extra.md")
    out = _run(f"from lib import harness\np = harness.plan_setup({str(root)!r})\nprint(p['status'], [f['id'] for f in p['refusals']])\n"
               f"r = harness.review({str(root)!r})\nprint(r['incomplete'], sorted({{f['id'] for f in r['findings']}}))")
    first, second = out.strip().split("\n")
    assert first.startswith("incomplete") and "unreadable" in first
    assert second.startswith("True") and "unreadable" in second


def test_f6_review_of_a_fifo_pointer_file_is_incomplete_not_a_hang(tmp_path):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    (root / "CLAUDE.md").unlink()
    _fifo(root, "CLAUDE.md")
    out = _run(f"from lib import harness\nr = harness.review({str(root)!r})\nprint(r['incomplete'])")
    assert out.strip() == "True"


# ───────────────────────── 7: adopt never rewrites line endings ─────────────────────────


def test_f7_headerless_crlf_file_equal_to_the_render_is_not_adopted(tmp_path):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    rendered = harness.render_harness("core", BOTH, {**harness_params()})[AGENT]
    header, _ = harness.parse_header(rendered)
    body = "\n".join(line for i, line in enumerate(rendered.split("\n")) if i != header.line)
    (root / AGENT).write_bytes(body.replace("\n", "\r\n").encode("utf-8"))
    before = snap(root)
    result = harness.apply_setup(root, adopt=AGENT)
    refused(result, "adopt", root, before)
    assert "line endings" in [f for f in result["refusals"] if f["id"] == "adopt"][0]["message"]
    # clean pair: the same content with LF endings is adopted
    (root / AGENT).write_bytes(body.encode("utf-8"))
    assert ok(harness.apply_setup(root, adopt=AGENT))["written"] == [AGENT]


def harness_params() -> dict:
    from tests.harness_review_helpers import PARAMS
    return {**PARAMS, "slug": "demo-pkg"}


# ───────────────────────── 8: home paths in what setup adds or reports ─────────────────────────


def test_f8_existing_home_path_outside_the_region_is_kept_and_never_reported(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text(f"# Notes\n\nMy checkout lives at {HOME}/proj and ~/scratch.\n", encoding="utf-8")
    plan = ok(harness.apply_setup(root))
    assert "Hand" not in read(root, "CLAUDE.md") and HOME in read(root, "CLAUDE.md")  # untouched hand-written bytes
    assert not HOME_RE.search(str(plan["plan"]) + str(plan["messages"]) + str(plan["refusals"]))


def test_f8_edited_diff_is_redacted(tmp_path):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    anchor = "You verify a task branch"
    (root / AGENT).write_text(read(root, AGENT).replace(anchor, f"{anchor} (see {HOME}/notes and ~/x)", 1), encoding="utf-8")
    plan = harness.plan_setup(root)
    row = rows(plan)[AGENT]
    assert row["action"] == "EDITED" and row["diff"]
    assert "<home>" in row["diff"] and not HOME_RE.search(row["diff"]) and "~/" not in row["diff"]
    assert not HOME_RE.search(harness.format_setup_text(plan))


def test_f8_added_bytes_with_a_home_path_are_refused(tmp_path, monkeypatch):
    root = bare(tmp_path / "pkg")
    real = harness._block_text
    monkeypatch.setattr(harness, "_block_text", lambda cfg: real(cfg) + f"# {HOME}/x\n")
    (root / ".rforge.yaml").write_text("site:\n  url: x\n", encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "home-path", root, before)
    assert ".rforge.yaml" in [f["path"] for f in plan["refusals"] if f["id"] == "home-path"]
    monkeypatch.setattr(harness, "_block_text", real)
    assert harness.plan_setup(root)["status"] == "ok"  # clean pair


# ───────────────────────── 9: ATX headings with up to three leading spaces ─────────────────────────


@pytest.mark.parametrize("text, expected", [
    ("## Agent Harness\n", True),
    ("  ## Agent Harness\n", True),
    ("   # Agent harness\n", True),
    ("## Agent harness ##\n", True),
    ("    ## Agent Harness\n", False),  # four spaces: an indented code block
    ("\t## Agent Harness\n", False),
    ("```\n## Agent Harness\n```\n", False),
    ("Agent Harness\n=============\n", False),  # Setext is not matched
    ("Agent Harness\n-------------\n", False),
    ("## Something else\n", False),
])
def test_f9_legacy_heading_follows_commonmark_atx_rules(text, expected):
    assert harness._has_legacy_heading(text) is expected


def test_f9_indented_legacy_heading_makes_the_pointer_file_foreign(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text("  ## Agent Harness\n\nmine\n", encoding="utf-8")
    assert rows(harness.plan_setup(root))["CLAUDE.md"]["action"] == "FOREIGN"


# ───────────────────────── 10: the file set is pinned independently of the manifest ─────────────────────────

_COMMON_CLAUDE = {
    ".claude/skills/demo-pkg-orchestrator/SKILL.md", ".claude/skills/demo-pkg-orchestrator/references/tools.md",
    ".claude/agents/demo-pkg-implementer.md", ".claude/agents/demo-pkg-gates.md", ".claude/agents/demo-pkg-docs.md",
    ".claude/skills/demo-pkg-risk-tier/SKILL.md", "CLAUDE.md",
}
_CODEX = {".agents/skills/demo-pkg-orchestrator/SKILL.md", ".agents/skills/demo-pkg-orchestrator/references/tools.md",
          ".agents/skills/demo-pkg-risk-tier/SKILL.md", "AGENTS.md"}
_IGNORES = {".rforge.yaml", ".gitignore", ".Rbuildignore"}
_STATS_ONLY = {".claude/agents/demo-pkg-oracle-qa.md", ".claude/skills/demo-pkg-oracle-check/SKILL.md",
               ".agents/skills/demo-pkg-oracle-check/SKILL.md"}


@pytest.mark.parametrize("profile, runtimes, literal", [
    ("core", BOTH, _COMMON_CLAUDE | _CODEX | _IGNORES),
    ("core", ("claude",), _COMMON_CLAUDE | _IGNORES),
    ("stats", BOTH, _COMMON_CLAUDE | _CODEX | _STATS_ONLY | _IGNORES),
    ("stats", ("claude",), _COMMON_CLAUDE | {".claude/agents/demo-pkg-oracle-qa.md", ".claude/skills/demo-pkg-oracle-check/SKILL.md"} | _IGNORES),
])
def test_f10_written_file_set_equals_a_literal_list(tmp_path, profile, runtimes, literal):
    root = bare(tmp_path / "pkg", "demo.pkg")
    result = ok(harness.apply_setup(root, profile=profile, runtimes=list(runtimes)))
    assert set(result["written"]) == literal and tree(root) == literal | {"DESCRIPTION"}
