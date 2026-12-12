"""Tests for `lib.harness.apply_setup` and `setup --write` (T13, T14).

Rows W1-W16 of PLAN-r-package-harness-2026-12-06.md, plus E1/E2, `--new`, `--adopt`, exit codes
and the write-time symlink check. Every planted row is paired with a clean assertion.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import PARAMS, read
from tests.test_harness_setup_plan import AGENT, BOTH, ORCH, RISK, actions, bare, commit, git, init_git, rows, snap

P = {**PARAMS, "slug": "demo-pkg"}
HOME_RE = re.compile("/" + "Users" + "/|/" + "home" + "/")


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def tree(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file() and ".git" not in p.relative_to(root).parts}


def junk(root: Path) -> list[str]:
    return [t for t in tree(root) if t.endswith((".bak", ".orig", ".tmp", "~"))]


def ok(result: dict) -> dict:
    assert result["status"] == "ok", (result["status"], result["refusals"], result["messages"])
    return result


# ───────────────────────── W1-W3, W5: a first write ─────────────────────────


def test_w1_bare_core_write_creates_exactly_the_planned_files_and_review_is_clean(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    plan = harness.plan_setup(root)
    result = ok(harness.apply_setup(root))
    planned = set(actions(plan))
    assert planned == {  # pinned independently of the manifest: an omission there fails here
        ".rforge.yaml", ".gitignore", ".Rbuildignore", "CLAUDE.md", "AGENTS.md",
        ".claude/skills/demo-pkg-orchestrator/SKILL.md", ".claude/skills/demo-pkg-orchestrator/references/tools.md",
        ".agents/skills/demo-pkg-orchestrator/SKILL.md", ".agents/skills/demo-pkg-orchestrator/references/tools.md",
        ".claude/agents/demo-pkg-implementer.md", ".claude/agents/demo-pkg-gates.md", ".claude/agents/demo-pkg-docs.md",
        ".claude/skills/demo-pkg-risk-tier/SKILL.md", ".agents/skills/demo-pkg-risk-tier/SKILL.md",
    }
    assert result["mode"] == "write" and result["written"] == [w.path for w in plan["_writes"]]
    assert tree(root) == planned | {"DESCRIPTION"} and junk(root) == []
    assert {".rforge.yaml", ".gitignore", ".Rbuildignore", "CLAUDE.md", "AGENTS.md", AGENT, ORCH, RISK} <= planned
    cfg, problems = harness.read_harness_config(root)
    assert problems == [] and cfg.profile == "core" and cfg.push_claude == "ask"
    assert "_agents_workspace/" in read(root, ".gitignore").split("\n") and "^\\.claude$" in read(root, ".Rbuildignore")
    findings = result["review"]["findings"]
    assert findings and {f["id"] for f in findings} == {"slot-unfilled"} and {f["severity"] for f in findings} == {"warn"}
    assert harness.write_exit_code(result) == 0
    assert harness.main(["review", str(root), "--fail-on", "error"]) == 0  # the immediate review, from the CLI
    capsys.readouterr()


def test_w2_second_run_changes_nothing_committed_or_not(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    ok(harness.apply_setup(root, profile="stats"))
    before = snap(root)
    again = ok(harness.apply_setup(root, profile="stats"))  # uncommitted
    assert again["written"] == [] and set(actions(again).values()) <= {"SKIP", "KEPT"} and snap(root) == before
    commit(root)
    again = ok(harness.apply_setup(root, profile="stats"))
    assert again["written"] == [] and set(actions(again).values()) <= {"SKIP", "KEPT"} and snap(root) == before


def test_w3_existing_rforge_yaml_keeps_site_and_every_other_byte(tmp_path):
    root = bare(tmp_path / "pkg")
    original = "# top comment\nsite:\n  url: https://example.org   # keep\n\ndocs:\n  allowlist: []"  # no final newline
    (root / ".rforge.yaml").write_text(original, encoding="utf-8")
    ok(harness.apply_setup(root))
    text = read(root, ".rforge.yaml")
    assert text.startswith(original + "\n\nharness:\n") and text.count("harness:") == 1
    block_only = text[len(original) + 2 :]
    assert block_only == harness._block_text(harness.read_harness_config(root)[0])
    # clean pair: with the block already present nothing is rewritten
    before = snap(root)
    ok(harness.apply_setup(root))
    assert snap(root) == before


def test_w3_existing_block_is_never_rewritten(tmp_path):
    root = bare(tmp_path / "pkg")
    custom = "harness:\n  profile: core\n  runtimes: [claude]\n  push_authority:\n    claude: ask\n    codex: ask\n"
    (root / ".rforge.yaml").write_text(custom, encoding="utf-8")
    ok(harness.apply_setup(root))
    assert read(root, ".rforge.yaml") == custom
    assert not any(p.startswith(".agents/") for p in tree(root))  # runtimes: [claude] honored


def test_w5_gitignore_and_rbuildignore_lines_added_once_existing_bytes_kept(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".gitignore").write_text("*.Rproj\n.Rhistory", encoding="utf-8")  # no final newline
    (root / ".Rbuildignore").write_text("^README\\.Rmd$\n", encoding="utf-8")
    ok(harness.apply_setup(root))
    gi, rb = read(root, ".gitignore"), read(root, ".Rbuildignore")
    assert gi.startswith("*.Rproj\n.Rhistory\n") and rb.startswith("^README\\.Rmd$\n")
    for text in (gi, rb):
        lines = [ln for ln in text.split("\n") if ln]
        assert len(lines) == len(set(lines))
    assert gi.split("\n").count("_agents_workspace/") == 1 and rb.split("\n").count("^\\.claude$") == 1
    before = snap(root)
    ok(harness.apply_setup(root))
    assert snap(root) == before  # clean pair: idempotent


# ───────────────────────── W6, W15, W16: failure and races ─────────────────────────


@pytest.mark.skipif(os.geteuid() == 0, reason="a read-only directory does not stop root")
def test_w6_w15_read_only_directory_stops_reports_exactly_and_a_rerun_converges(tmp_path):
    root = bare(tmp_path / "pkg")
    locked = root / ".claude" / "agents"
    locked.mkdir(parents=True)
    locked.chmod(0o555)
    before = tree(root)
    try:
        result = harness.apply_setup(root)
        assert result["status"] == "partial" and harness.write_exit_code(result) == 2
        written, not_written = result["written"], result["not_written"]
        assert written and not_written and not set(written) & set(not_written)
        assert set(written) | set(not_written) == {r["path"] for r in result["plan"] if r["action"] in ("CREATE", "UPDATE")}
        assert AGENT in not_written
        assert tree(root) == before | set(written) and junk(root) == []
        assert not [p for p in os.listdir(locked)]  # no temp leftover in the failing directory
        assert any(m.startswith("STOPPED at") for m in result["messages"])
        assert harness.format_write_text(result).count("not written:") == 1
    finally:
        locked.chmod(0o755)
    for rel in written:
        assert rows(harness.plan_setup(root))[rel]["action"] in ("SKIP", "KEPT")
    assert rows(harness.plan_setup(root))[AGENT]["action"] == "CREATE"  # the rest is still CREATE
    result = ok(harness.apply_setup(root))
    assert set(result["written"]) == set(not_written) and junk(root) == []
    assert set(actions(harness.plan_setup(root)).values()) <= {"SKIP", "KEPT"}


def test_w15_failure_after_the_first_file_then_rerun_converges(tmp_path):
    root = bare(tmp_path / "pkg")
    order = [w.path for w in harness.plan_setup(root)["_writes"]]
    assert len(order) > 3

    def boom(rel: str) -> None:
        if rel == order[2]:
            raise OSError(28, "No space left on device")

    result = harness.apply_setup(root, _before_replace=boom)
    assert result["status"] == "partial" and result["written"] == order[:2] and result["not_written"] == order[2:]
    assert tree(root) == {"DESCRIPTION", *order[:2]} and junk(root) == []
    again = ok(harness.apply_setup(root))
    assert again["written"] == order[2:]
    assert [r["action"] for r in again["plan"] if r["path"] in order[:2]] == ["SKIP", "SKIP"]
    assert junk(root) == [] and set(actions(harness.plan_setup(root)).values()) <= {"SKIP", "KEPT"}


def test_w16_file_changing_between_plan_and_rename_stops_and_replaces_nothing_further(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".gitignore").write_text("*.Rproj\n", encoding="utf-8")
    order = [w.path for w in harness.plan_setup(root)["_writes"]]
    victim = ".gitignore"
    assert victim in order and order.index(victim) > 0
    mutated = "*.Rproj\nsomeone-else-was-here\n"

    def mutate(rel: str) -> None:
        if rel == victim:
            (root / victim).write_text(mutated, encoding="utf-8")

    result = harness.apply_setup(root, _before_replace=mutate)
    index = order.index(victim)
    assert result["status"] == "partial" and result["written"] == order[:index] and result["not_written"] == order[index:]
    assert read(root, victim) == mutated  # the concurrent edit survives
    assert not (tree(root) & set(order[index + 1 :])) and junk(root) == []
    assert any("changed after the plan was made" in m for m in result["messages"])
    # clean pair: no mutation, the same file is written
    root2 = bare(tmp_path / "pkg2")
    (root2 / ".gitignore").write_text("*.Rproj\n", encoding="utf-8")
    ok(harness.apply_setup(root2, _before_replace=lambda rel: None))
    assert "_agents_workspace/" in read(root2, ".gitignore")


def test_w16_a_planned_new_file_that_appears_in_the_meantime_is_not_overwritten(tmp_path):
    root = bare(tmp_path / "pkg")
    order = [w.path for w in harness.plan_setup(root)["_writes"]]
    victim = order[-1]

    def appear(rel: str) -> None:
        if rel == victim:
            (root / victim).parent.mkdir(parents=True, exist_ok=True)
            (root / victim).write_text("mine\n", encoding="utf-8")

    result = harness.apply_setup(root, _before_replace=appear)
    assert result["status"] == "partial" and read(root, victim) == "mine\n" and result["not_written"] == [victim]


def test_write_time_symlink_is_refused_and_nothing_further_is_written(tmp_path):
    root = bare(tmp_path / "pkg")
    order = [w.path for w in harness.plan_setup(root)["_writes"]]
    elsewhere = tmp_path / "elsewhere.md"
    elsewhere.write_text("outside\n", encoding="utf-8")

    def swap(rel: str) -> None:
        if rel == "CLAUDE.md":
            os.symlink(elsewhere, root / "CLAUDE.md")

    result = harness.apply_setup(root, _before_replace=swap)
    assert result["status"] == "partial" and "CLAUDE.md" in result["not_written"]
    assert elsewhere.read_text(encoding="utf-8") == "outside\n" and (root / "CLAUDE.md").is_symlink()
    assert not (tree(root) & set(order[order.index("CLAUDE.md") + 1 :])) and junk(root) == []


@pytest.mark.parametrize("name", ["CLAUDE.md", "AGENTS.md"])
def test_symlinked_pointer_file_is_refused_with_nothing_written(tmp_path, name):
    root = bare(tmp_path / "pkg")
    target = tmp_path / "real.md"
    target.write_text("# real\n", encoding="utf-8")
    os.symlink(target, root / name)
    before = snap(root)
    result = harness.apply_setup(root)
    assert result["status"] == "refused" and harness.write_exit_code(result) == 1
    assert "symlink" in [f["id"] for f in result["refusals"]] and result["written"] == []
    assert snap(root) == before and target.read_text(encoding="utf-8") == "# real\n"
    clean = bare(tmp_path / "clean")  # clean pair
    ok(harness.apply_setup(clean))


def test_hard_linked_target_is_refused_with_nothing_written(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text("# mine\n", encoding="utf-8")
    os.link(root / "CLAUDE.md", tmp_path / "other-link.md")
    before = snap(root)
    result = harness.apply_setup(root)
    assert result["status"] == "refused" and "hard-link" in [f["id"] for f in result["refusals"]]
    assert snap(root) == before


# ───────────────────────── W7, W12, W13, W14: ownership rules ─────────────────────────


def test_w7_edited_file_stays_byte_identical_and_a_clean_file_is_written(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    ok(harness.apply_setup(root))
    commit(root)
    path = root / AGENT
    path.write_text(path.read_text(encoding="utf-8") + "\nHand-added rule.\n", encoding="utf-8")
    commit(root)
    edited = path.read_bytes()
    result = ok(harness.apply_setup(root))
    assert rows(result)[AGENT]["action"] == "EDITED" and rows(result)[AGENT]["diff"]
    assert path.read_bytes() == edited and AGENT not in result["written"]
    assert harness.write_exit_code(result) in (0, 1)
    # clean pair: an untouched generated file is SKIP, not EDITED
    assert rows(result)[ORCH]["action"] == "SKIP"


def test_w12_filled_slot_is_kept_byte_identical(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    ok(harness.apply_setup(root))
    commit(root)
    slot = root / RISK
    slot.write_bytes(slot.read_bytes().replace(b"TODO", b"Filled by hand") + b"\n| extra | row |\n")
    commit(root)
    filled = slot.read_bytes()
    result = ok(harness.apply_setup(root))
    assert rows(result)[RISK]["action"] == "KEPT" and slot.read_bytes() == filled and RISK not in result["written"]
    assert b"Filled by hand" in slot.read_bytes()


def test_w13_region_rewrite_keeps_the_table_interior_byte_for_byte(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    ok(harness.apply_setup(root))
    text = read(root, "CLAUDE.md")
    interior = "| v1 | ünïcode row | by hand |\r\n\n  odd   spacing\n"
    old = text.replace("<!-- rforge-harness:table:end -->", interior + "<!-- rforge-harness:table:end -->", 1)
    old = old.replace("## Agent harness", "## Agent harness (older text)", 1)
    stamped = harness.stamp_region(old)
    (root / "CLAUDE.md").write_bytes(("# Head\n\n" + stamped + "\nTail section\n").encode("utf-8"))
    commit(root)
    result = ok(harness.apply_setup(root))
    assert rows(result)["CLAUDE.md"]["action"] == "UPDATE" and "CLAUDE.md" in result["written"]
    data = (root / "CLAUDE.md").read_bytes().decode("utf-8")
    assert interior in data and "(older text)" not in data
    assert data.startswith("# Head\n\n") and data.endswith("\nTail section\n") and data.count("rforge-harness:begin") == 1
    region, err = harness.parse_region(data)
    assert err is None and region.stored_sha256 == harness.region_sha256(data) and region.table_interior.endswith(interior)
    assert not [f for f in result["review"]["findings"] if f["severity"] == "error"]
    # clean pair: the rewritten region is then SKIP
    assert rows(harness.plan_setup(root))["CLAUDE.md"]["action"] == "SKIP"


def test_w14_region_appended_to_a_hand_written_claude_md(tmp_path):
    root = bare(tmp_path / "pkg")
    original = "# My notes\n\n## Build\n\nrun make\n\n## Style\n\nUS English"
    (root / "CLAUDE.md").write_text(original, encoding="utf-8")
    result = ok(harness.apply_setup(root))
    data = read(root, "CLAUDE.md")
    assert rows(result)["CLAUDE.md"]["action"] == "UPDATE" and data.startswith(original + "\n\n<!-- rforge-harness:begin ")
    assert data.count("rforge-harness:begin") == 1 and data.endswith("<!-- rforge-harness:end -->\n")
    again = ok(harness.apply_setup(root))
    assert read(root, "CLAUDE.md") == data and again["written"] == []  # present once, still once


def test_a_foreign_file_at_an_expected_path_is_never_written_and_review_exit_is_1(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    (root / AGENT).parent.mkdir(parents=True)
    (root / AGENT).write_text("---\nname: demo-pkg-gates\ndescription: mine\n---\nHand written.\n", encoding="utf-8")
    mine = (root / AGENT).read_bytes()
    result = ok(harness.apply_setup(root))
    assert rows(result)[AGENT]["action"] == "FOREIGN" and (root / AGENT).read_bytes() == mine
    assert harness.write_exit_code(result) == 1  # review reports the missing header as an error
    assert harness.main(["setup", str(root), "--write"]) == 1
    assert "FOREIGN" in capsys.readouterr().out


# ───────────────────────── W8: no home path ─────────────────────────


def test_w8_no_written_file_and_no_report_contains_a_home_path(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    result = ok(harness.apply_setup(root, profile="stats"))
    blob = harness.format_json(result) + harness.format_write_text(result)
    assert not HOME_RE.search(blob) and str(tmp_path) not in blob
    for rel in tree(root):
        assert not HOME_RE.search(read(root, rel)), rel
    assert harness.main(["setup", str(root), "--write", "--format", "json"]) == 0
    assert not HOME_RE.search(capsys.readouterr().out)


# ───────────────────────── W9-W11: --new and --adopt ─────────────────────────


def test_w9_new_defaults_to_core_and_prints_the_three_next_actions(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    assert harness.main(["setup", str(root), "--write", "--new"]) == 0
    out = capsys.readouterr().out
    assert [ln for ln in out.split("\n") if ln.startswith("Next:")].__len__() == 3
    assert harness.read_harness_config(root)[0].profile == "core" and not any("oracle" in t for t in tree(root))
    # clean pair: without --new there are no next actions
    other = bare(tmp_path / "other")
    assert harness.main(["setup", str(other), "--write"]) == 0
    assert "Next:" not in capsys.readouterr().out


def test_w9_new_is_refused_on_a_package_that_already_has_a_harness(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    before = snap(root)
    result = harness.apply_setup(root, new=True)
    assert result["status"] == "refused" and [f["id"] for f in result["refusals"]] == ["new-on-harness"]
    assert snap(root) == before and not [m for m in result["messages"] if m.startswith("Next:")]
    assert harness.main(["setup", str(root), "--write", "--new"]) == 1
    assert harness.main(["setup", str(root), "--new"]) == 1  # the dry run refuses too
    assert "--new is for a package without a harness" in capsys.readouterr().out
    assert snap(root) == before


def _headerless(root: Path, rel: str) -> str:
    rendered = harness.render_harness("core", BOTH, P)[rel]
    header, _ = harness.parse_header(rendered)
    body = "\n".join(line for i, line in enumerate(rendered.split("\n")) if i != header.line)
    (root / rel).write_text(body, encoding="utf-8")
    return rendered


def test_w10_adopt_adds_one_header_and_touches_nothing_else(tmp_path):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    rendered = _headerless(root, AGENT)
    others = {rel: (root / rel).read_bytes() for rel in tree(root) if rel != AGENT}
    assert rows(ok(harness.apply_setup(root)))[AGENT]["action"] == "FOREIGN"  # without --adopt
    result = ok(harness.apply_setup(root, adopt=AGENT))
    assert result["written"] == [AGENT] and read(root, AGENT) == rendered
    assert {rel: (root / rel).read_bytes() for rel in tree(root) if rel != AGENT} == others
    assert junk(root) == []


def test_w11_adopt_refuses_a_differing_file_with_a_diff_summary_and_writes_nothing(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    (root / AGENT).write_text("---\nname: demo-pkg-gates\ndescription: mine\n---\nHand written.\n", encoding="utf-8")
    before = snap(root)
    result = harness.apply_setup(root, adopt=AGENT)
    assert result["status"] == "refused" and harness.write_exit_code(result) == 1 and result["written"] == []
    message = [f for f in result["refusals"] if f["id"] == "adopt"][0]["message"]
    assert "line(s)" in message and "(new render)" in message
    assert snap(root) == before
    assert harness.main(["setup", str(root), "--write", "--adopt", AGENT]) == 1
    assert "not adopted" in capsys.readouterr().out and snap(root) == before


# ───────────────────────── exit codes, JSON, flags ─────────────────────────


def test_write_is_off_by_default_and_json_has_no_internal_keys(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    before = snap(root)
    assert harness.main(["setup", str(root)]) == 0 and snap(root) == before
    capsys.readouterr()
    assert harness.main(["setup", str(root), "--write", "--format", "json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert not [k for k in data if k.startswith("_")] and data["mode"] == "write" and data["status"] == "ok"
    assert data["written"] and data["not_written"] == [] and data["review"]["findings"]


def test_cli_exit_codes_for_write(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    ok(harness.apply_setup(root))
    assert harness.main(["setup", str(root), "--write", "--profile", "stats"]) == 1  # flag disagrees with the block
    assert harness.main(["setup", str(root), "--write", "--runtimes", "vim"]) == 2  # usage
    assert harness.main(["setup", str(tmp_path / "nowhere"), "--write"]) == 1
    assert harness.main(["setup", str(root), "--write"]) == 0
    capsys.readouterr()


def test_dirty_target_is_refused_on_write_and_the_tree_is_unchanged(tmp_path):
    """E2."""
    root = bare(tmp_path / "pkg")
    init_git(root)
    ok(harness.apply_setup(root))
    commit(root)
    (root / "CLAUDE.md").write_text("# hand\n", encoding="utf-8")  # dirty, differs from what setup would write
    before = snap(root)
    result = harness.apply_setup(root)
    assert result["status"] == "refused" and "dirty-target" in [f["id"] for f in result["refusals"]]
    assert result["written"] == [] and snap(root) == before
    commit(root)  # clean pair: committed, the same file no longer refuses
    assert "dirty-target" not in [f["id"] for f in harness.apply_setup(root)["refusals"]]


def test_there_is_no_reason_flag(tmp_path):
    root = bare(tmp_path / "pkg")
    with pytest.raises(SystemExit):
        harness.main(["setup", str(root), "--write", "--reason", "x"])
    assert "reason" not in harness.format_write_text(harness.apply_setup(root))


def test_written_files_keep_the_mode_of_an_existing_file(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".gitignore").write_text("*.Rproj\n", encoding="utf-8")
    os.chmod(root / ".gitignore", 0o600)
    ok(harness.apply_setup(root))
    assert (root / ".gitignore").stat().st_mode & 0o777 == 0o600
    assert (root / "CLAUDE.md").stat().st_mode & 0o777 == 0o644


# ───────────────────────── E1: the staleness rule, with real git ─────────────────────────


def test_e1_rendered_stale_rule_names_qa_md_after_a_real_tracked_change(tmp_path):
    """The orchestrator text only *describes* the check (a table of paths per report), so this test extracts the
    path list for `qa.md` from the rendered text and runs the described comparison with real git."""
    root = bare(tmp_path / "pkg")
    (root / "R").mkdir()
    (root / "R" / "f.R").write_text("f <- function() 1\n", encoding="utf-8")
    (root / "README.md").write_text("hello\n", encoding="utf-8")
    init_git(root)
    ok(harness.apply_setup(root, profile="stats"))
    commit(root)
    source = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
    orch = next(rel for rel in tree(root) if rel.endswith("-orchestrator/SKILL.md") and rel.startswith(".claude/"))
    text = read(root, orch)
    row = next(ln for ln in text.split("\n") if ln.startswith("| `qa.md` |"))
    watched = re.findall(r"`([^`]+)`", row.split("|")[2])
    assert "R/" in watched and "DESCRIPTION" in watched
    assert not [ln for ln in text.split("\n") if ln.startswith("| `qa.md` |") and "{{" in ln]

    def changed_since_source() -> list[str]:
        out = subprocess.run(["git", "-C", str(root), "diff", "--name-only", f"{source}..HEAD", "--", *watched],
                             capture_output=True, text=True, check=True).stdout
        return [ln for ln in out.split("\n") if ln]

    # clean pair: nothing changed after the report's Source: -> not stale
    assert changed_since_source() == []
    # a change to a path outside the row (README.md) does not stale qa.md
    (root / "README.md").write_text("hello again\n", encoding="utf-8")
    commit(root)
    assert changed_since_source() == []
    # a tracked R/ change after the report's Source: makes qa.md stale
    (root / "R" / "f.R").write_text("f <- function() 2\n", encoding="utf-8")
    commit(root)
    assert changed_since_source() == ["R/f.R"]
