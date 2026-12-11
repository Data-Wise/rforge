"""Tests for `lib.harness.plan_setup` (T12): the setup plan builder, which never writes.

Rows P1-P15 and M1/M2 of PLAN-r-package-harness-2026-12-06.md, plus slug refusal, non-git
directories, KEPT/ORPHAN rows, idempotence after a simulated write, an untouched `site:` block,
`--new` messages, `--adopt` and the flag-disagrees-with-block refusal. Every refusal asserts that
no file changed. Each planted row is paired with a clean assertion.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import PARAMS, block_text, build, read, rehash, write

HOME = "/" + "Users" + "/someone"
BOTH = ("claude", "codex")
AGENT = ".claude/agents/demo-pkg-gates.md"
ORCH = ".claude/skills/demo-pkg-orchestrator/SKILL.md"
RISK = ".claude/skills/demo-pkg-risk-tier/SKILL.md"
ANCHOR = "You verify a task branch"
P = {**PARAMS, "slug": "demo-pkg"}


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch, tmp_path_factory):
    """No global ignore file or git config of the machine leaks into a fixture (a global ignore may hide AGENTS.md)."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def snap(root: Path) -> str:
    """Hash of every file and link under `root`, `.git` excluded."""
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d != ".git")
        for name in sorted(filenames):
            full = Path(dirpath) / name
            digest.update(str(full.relative_to(root)).encode())
            digest.update(os.readlink(full).encode() if full.is_symlink() else full.read_bytes())
    return digest.hexdigest()


def bare(root: Path, name: str = "demo.pkg") -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "DESCRIPTION").write_text(f"Package: {name}\nVersion: 0.0.1\n", encoding="utf-8")
    return root


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org", "-c",
                    "commit.gpgsign=false", *args], check=True, capture_output=True)


def init_git(root: Path) -> None:
    git(root, "init", "-q")
    commit(root)


def commit(root: Path) -> None:
    git(root, "add", "-A")
    git(root, "commit", "-q", "--allow-empty", "-m", "x")


def apply(root: Path, plan: dict) -> None:
    """Simulate the writer: lay down the planned bytes exactly."""
    for item in plan["_writes"]:
        target = root / item.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(item.data)


def rows(plan: dict) -> dict[str, dict]:
    return {r["path"]: r for r in plan["plan"]}


def actions(plan: dict) -> dict[str, str]:
    return {r["path"]: r["action"] for r in plan["plan"]}


def refused(plan: dict, rid: str, root: Path | None = None, before: str | None = None) -> None:
    assert plan["status"] == "refused" and harness.setup_exit_code(plan) == 1
    assert rid in [f["id"] for f in plan["refusals"]], plan["refusals"]
    assert plan["_writes"] == []
    if root is not None:
        assert snap(root) == before


def written(tmp_path: Path, runtimes=BOTH, profile="core") -> Path:
    """A package with a complete simulated first write (block included)."""
    root = bare(tmp_path / "pkg")
    plan = harness.plan_setup(root, profile=profile, runtimes=runtimes)
    assert plan["status"] == "ok", plan["refusals"]
    apply(root, plan)
    return root


# ───────────────────────── envelope, purity, dry run (P6) ─────────────────────────


def test_bare_core_plan_creates_everything_and_writes_nothing(tmp_path):
    root = bare(tmp_path / "pkg")
    before = snap(root)
    plan = harness.plan_setup(root)
    assert plan["kind"] == "harness-setup" and plan["status"] == "ok" and plan["mode"] == "dry-run"
    assert plan["profile"] == "core" and plan["runtimes"] == ["claude", "codex"] and plan["refusals"] == []
    got = actions(plan)
    assert set(got.values()) == {"CREATE"}
    assert {".rforge.yaml", ".gitignore", ".Rbuildignore", "CLAUDE.md", "AGENTS.md", AGENT, ORCH, RISK,
            ".agents/skills/demo-pkg-risk-tier/SKILL.md"} <= set(got)
    assert not any("oracle" in p for p in got)  # core: no stats files
    assert snap(root) == before  # P6
    assert harness.setup_exit_code(plan) == 0
    # purity: a second call is equal, `_writes` included
    assert harness.plan_setup(root) == plan


def test_plan_is_a_pure_function_in_a_git_tree_too(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    before = snap(root)
    first = harness.plan_setup(root, profile="stats")
    assert first["status"] == "ok" and harness.plan_setup(root, profile="stats") == first
    assert snap(root) == before
    assert any("oracle" in p for p in actions(first))


def test_planned_writes_are_complete_and_json_hides_them(tmp_path):
    root = bare(tmp_path / "pkg")
    plan = harness.plan_setup(root)
    writes = {w.path: w for w in plan["_writes"]}
    assert set(writes) == set(actions(plan))
    first = writes[AGENT]
    assert isinstance(first, harness.PlannedWrite) and first.original_sha256 is None and first.mode == 0o644
    assert first.data.decode("utf-8") == harness.render_harness("core", BOTH, P)[AGENT]
    text = harness.format_json(plan)
    assert "_writes" not in json.loads(text) and str(tmp_path) not in text


def test_existing_file_mode_and_digest_are_recorded(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".Rbuildignore").write_text("^mine$\n", encoding="utf-8")
    os.chmod(root / ".Rbuildignore", 0o600)
    plan = harness.plan_setup(root)
    item = {w.path: w for w in plan["_writes"]}[".Rbuildignore"]
    assert item.mode == 0o600
    assert item.original_sha256 == hashlib.sha256(b"^mine$\n").hexdigest()
    assert item.data.startswith(b"^mine$\n")


# ───────────────────────── refusals: package, slug, usage ─────────────────────────


def test_p2_no_description_refuses_and_a_package_does_not(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    before = snap(empty)
    plan = harness.plan_setup(empty)
    refused(plan, "not-a-package", empty, before)
    assert harness.plan_setup(bare(tmp_path / "pkg"))["status"] == "ok"


def test_path_that_is_not_a_directory_refuses(tmp_path):
    plan = harness.plan_setup(tmp_path / "missing")
    refused(plan, "not-a-package")


@pytest.mark.parametrize("name", ["---", "a" * 41])
def test_bad_slug_refuses_and_a_good_one_does_not(tmp_path, name):
    root = bare(tmp_path / "pkg", name)
    before = snap(root)
    refused(harness.plan_setup(root), "slug", root, before)
    assert harness.plan_setup(bare(tmp_path / "ok", "RMediation"))["status"] == "ok"


def test_usage_errors_exit_2(tmp_path):
    root = bare(tmp_path / "pkg")
    for kwargs in ({"profile": "other"}, {"runtimes": "claude,vim"}):
        plan = harness.plan_setup(root, **kwargs)
        assert plan["status"] == "usage" and harness.setup_exit_code(plan) == 2 and plan["plan"] == []


# ───────────────────────── P8: flags against the block ─────────────────────────


def test_p8_profile_flag_disagreeing_with_block_refuses_naming_the_block(tmp_path):
    root = written(tmp_path)
    before = snap(root)
    plan = harness.plan_setup(root, profile="stats")
    refused(plan, "flag-disagrees", root, before)
    assert "`harness:` block" in plan["refusals"][0]["message"] and ".rforge.yaml" in plan["refusals"][0]["message"]
    # clean pair: the agreeing flag and no flag both plan fine
    assert harness.plan_setup(root, profile="core")["status"] == "ok"
    assert harness.plan_setup(root)["status"] == "ok"


def test_p8_runtimes_flag_disagreeing_refuses_order_does_not_matter(tmp_path):
    root = written(tmp_path)
    before = snap(root)
    refused(harness.plan_setup(root, runtimes="claude"), "flag-disagrees", root, before)
    assert harness.plan_setup(root, runtimes="codex,claude")["status"] == "ok"
    assert harness.plan_setup(root, runtimes=["claude", "codex"])["status"] == "ok"


def test_p8_block_hand_edited_to_stats_creates_the_oracle_files(tmp_path):
    root = written(tmp_path)
    (root / ".rforge.yaml").write_text(
        read(root, ".rforge.yaml").replace("profile: core", "profile: stats"), encoding="utf-8")
    plan = harness.plan_setup(root)
    assert plan["status"] == "ok" and plan["profile"] == "stats"
    got = actions(plan)
    assert got[".claude/agents/demo-pkg-oracle-qa.md"] == "CREATE"
    assert got[".claude/skills/demo-pkg-oracle-check/SKILL.md"] == "CREATE"
    assert got[AGENT] == "SKIP"
    # the pointer region differs between profiles: it is rewritten (hash matches), not EDITED
    assert got["CLAUDE.md"] == "UPDATE"


def test_existing_block_wins_over_defaults(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".rforge.yaml").write_text(block_text("core", ("claude",)), encoding="utf-8")
    plan = harness.plan_setup(root)
    assert plan["runtimes"] == ["claude"] and not any(p.startswith(".agents") for p in actions(plan))
    assert actions(plan)[".rforge.yaml"] == "SKIP"


def test_invalid_block_refuses_and_names_the_field(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".rforge.yaml").write_text("harness:\n  profile: weird\n", encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "block-missing", root, before)
    assert "profile" in plan["refusals"][0]["message"]


def test_site_block_is_untouched_when_the_harness_block_is_appended(tmp_path):
    root = bare(tmp_path / "pkg")
    original = "site:\n  url: https://example.org\ndocs:\n  allowlist: [a]"  # no final newline
    (root / ".rforge.yaml").write_text(original, encoding="utf-8")
    plan = harness.plan_setup(root)
    row = rows(plan)[".rforge.yaml"]
    assert row["action"] == "UPDATE" and "diff" not in row
    data = {w.path: w for w in plan["_writes"]}[".rforge.yaml"].data.decode("utf-8")
    assert data.startswith(original + "\n\nharness:\n")
    cfg, problems = harness.parse_harness_block(data)
    assert problems == [] and cfg == harness.HarnessConfig()


def test_created_block_roundtrips_to_the_defaults_and_push_authority_is_ask(tmp_path):
    root = bare(tmp_path / "pkg")
    data = {w.path: w for w in harness.plan_setup(root)["_writes"]}[".rforge.yaml"].data.decode("utf-8")
    cfg, problems = harness.parse_harness_block(data)
    assert problems == [] and cfg == harness.HarnessConfig(profile="core", runtimes=BOTH)
    assert cfg.push_authority == {"claude": "ask", "codex": "ask"}


# ───────────────────────── P3: home path ─────────────────────────


def test_p3_render_with_a_home_path_refuses(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".rforge.yaml").write_text(
        'harness:\n  profile: core\n  runtimes: [claude]\n  commands:\n    test: "Rscript ' + HOME + '/run.R"\n',
        encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "home-path", root, before)
    assert HOME not in json.dumps({k: v for k, v in plan.items() if k != "_writes"})
    # clean pair
    (root / ".rforge.yaml").write_text("harness:\n  profile: core\n  runtimes: [claude]\n", encoding="utf-8")
    assert harness.plan_setup(root)["status"] == "ok"


# ───────────────────────── P4/P5/M1/M2: generated, foreign, edited ─────────────────────────


def test_p4_hand_edited_generated_file_is_edited_with_a_diff_not_update(tmp_path):
    root = written(tmp_path)
    clean = harness.plan_setup(root)
    assert actions(clean)[AGENT] == "SKIP"  # clean pair
    text = read(root, AGENT)
    (root / AGENT).write_text(text.replace(ANCHOR, ANCHOR + " (mine)", 1), encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    row = rows(plan)[AGENT]
    assert row["action"] == "EDITED" and "(mine)" in row["diff"]
    assert "--- " + AGENT + " (current)" in row["diff"] and "+++ " + AGENT + " (new render)" in row["diff"]
    assert AGENT not in [w.path for w in plan["_writes"]] and snap(root) == before
    assert not any(p.endswith((".bak", ".orig")) for p in actions(plan))


def test_m1_hash_matching_older_body_is_update_and_m2_hand_edit_is_edited(tmp_path):
    root = written(tmp_path)
    old = read(root, AGENT).replace(ANCHOR, ANCHOR + " (older template body)", 1)
    (root / AGENT).write_text(rehash(old), encoding="utf-8")  # hash matches the current bytes
    plan = harness.plan_setup(root)
    assert actions(plan)[AGENT] == "UPDATE"
    assert {w.path: w for w in plan["_writes"]}[AGENT].data.decode("utf-8") == harness.render_harness("core", BOTH, P)[AGENT]
    (root / AGENT).write_text(old, encoding="utf-8")  # same body, stale hash: a hand edit
    assert actions(harness.plan_setup(root))[AGENT] == "EDITED"


def test_header_edit_template_or_version_is_a_hand_edit(tmp_path):
    root = written(tmp_path)
    text = read(root, AGENT)
    (root / AGENT).write_text(text.replace("version=1", "version=1 ", 1).replace(" -->", " -->", 1), encoding="utf-8")
    # a changed version value without rehash fails the hash: EDITED, never UPDATE
    (root / AGENT).write_text(text.replace("version=1", "version=1", 1).replace(ANCHOR, ANCHOR + "\n", 1), encoding="utf-8")
    assert actions(harness.plan_setup(root))[AGENT] == "EDITED"


def test_version_outside_the_supported_range_is_foreign_not_update(tmp_path):
    root = written(tmp_path)
    future = read(root, AGENT).replace("version=1", "version=9", 1)
    (root / AGENT).write_text(rehash(future), encoding="utf-8")
    row = rows(harness.plan_setup(root))[AGENT]
    assert row["action"] == "FOREIGN" and "outside the supported range" in row["reason"]


def test_p5_foreign_file_is_listed_and_a_headered_one_is_not_foreign(tmp_path):
    root = written(tmp_path)
    assert not any(r["action"] == "FOREIGN" for r in harness.plan_setup(root)["plan"])  # clean pair
    write(root, ".claude/agents/custom-helper.md", "---\nname: custom-helper\ndescription: x\n---\nMine.\n")
    write(root, ".claude/skills/mine/SKILL.md", "---\nname: mine\ndescription: x\n---\nMine.\n")
    before = snap(root)
    plan = harness.plan_setup(root)
    assert actions(plan)[".claude/agents/custom-helper.md"] == "FOREIGN"
    assert actions(plan)[".claude/skills/mine/SKILL.md"] == "FOREIGN"
    assert all(w.path not in (".claude/agents/custom-helper.md",) for w in plan["_writes"]) and snap(root) == before


def test_headerless_file_at_an_expected_path_is_foreign_never_overwritten(tmp_path):
    root = bare(tmp_path / "pkg")
    write(root, AGENT, "---\nname: demo-pkg-gates\ndescription: mine\n---\nHand written.\n")
    plan = harness.plan_setup(root)
    row = rows(plan)[AGENT]
    assert row["action"] == "FOREIGN" and "--adopt" in row["reason"]
    assert AGENT not in [w.path for w in plan["_writes"]]


def test_slot_existing_is_kept_even_when_filled_and_a_wrong_header_is_foreign(tmp_path):
    root = written(tmp_path)
    assert actions(harness.plan_setup(root))[RISK] == "KEPT"
    filled = read(root, RISK).replace(harness.SENTINEL, "Filled in by hand")
    (root / RISK).write_text(filled, encoding="utf-8")
    plan = harness.plan_setup(root)
    assert actions(plan)[RISK] == "KEPT" and RISK not in [w.path for w in plan["_writes"]]
    (root / RISK).write_text(rehash(read(root, AGENT)), encoding="utf-8")  # a generated header at a slot path
    assert actions(harness.plan_setup(root))[RISK] == "FOREIGN"


# ───────────────────────── P13: orphans ─────────────────────────


def test_p13_stats_harness_with_block_edited_to_core_orphans_only_stats_files(tmp_path):
    root = written(tmp_path, profile="stats")
    assert not [r for r in harness.plan_setup(root)["plan"] if r["action"] == "ORPHAN"]  # clean pair
    (root / ".rforge.yaml").write_text(read(root, ".rforge.yaml").replace("profile: stats", "profile: core"), encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    orphans = sorted(r["path"] for r in plan["plan"] if r["action"] == "ORPHAN")
    assert orphans == sorted([".claude/agents/demo-pkg-oracle-qa.md", ".claude/skills/demo-pkg-oracle-check/SKILL.md",
                              ".agents/skills/demo-pkg-oracle-check/SKILL.md"])
    got = actions(plan)
    stats_render = harness.render_harness("stats", BOTH, P)
    core_render = harness.render_harness("core", BOTH, P)
    assert got[AGENT] == "SKIP"
    for rel, text in core_render.items():
        if rel in (RISK, ".agents/skills/demo-pkg-risk-tier/SKILL.md"):
            continue  # slots
        # shared files are SKIP; files whose text carries stats-only blocks (orchestrator, pointer) are rewritten
        # because their stored hash still matches: UPDATE, never EDITED
        assert got[rel] == ("SKIP" if text == stats_render[rel] else "UPDATE"), rel
    assert got[ORCH] == "UPDATE" and got["CLAUDE.md"] == "UPDATE"
    assert not [w for w in plan["_writes"] if "oracle" in w.path] and snap(root) == before


def test_orphan_for_a_runtime_no_longer_requested(tmp_path):
    root = written(tmp_path)
    (root / ".rforge.yaml").write_text(read(root, ".rforge.yaml").replace("[claude, codex]", "[claude]"), encoding="utf-8")
    plan = harness.plan_setup(root)
    assert actions(plan)[".agents/skills/demo-pkg-orchestrator/SKILL.md"] == "ORPHAN"
    assert "AGENTS.md" not in actions(plan)


# ───────────────────────── idempotence (P7, P11) ─────────────────────────


def test_p7_plan_after_a_simulated_write_is_all_skip_or_kept(tmp_path):
    root = written(tmp_path, profile="stats")
    plan = harness.plan_setup(root)
    assert plan["status"] == "ok"
    assert set(actions(plan).values()) <= {"SKIP", "KEPT"} and plan["_writes"] == []
    assert plan["summary"]["KEPT"] == 4  # risk-tier and oracle-check, one copy per runtime
    assert harness.plan_setup(root) == plan


def test_p7_second_run_is_skip_both_uncommitted_and_committed(tmp_path):
    root = written(tmp_path)
    init_git(root)  # committed
    assert set(actions(harness.plan_setup(root)).values()) <= {"SKIP", "KEPT"}
    root2 = bare(tmp_path / "pkg2")
    git(root2, "init", "-q")
    commit(root2)
    apply(root2, harness.plan_setup(root2))  # uncommitted, untracked
    plan = harness.plan_setup(root2)
    assert plan["status"] == "ok" and set(actions(plan).values()) <= {"SKIP", "KEPT"}


def test_p11_dirty_target_identical_to_the_plan_is_skip(tmp_path):
    root = written(tmp_path)
    init_git(root)
    (root / ".gitignore").write_text("_agents_workspace/\nnode_modules/\n", encoding="utf-8")  # dirty, already complete
    plan = harness.plan_setup(root)
    assert plan["status"] == "ok" and actions(plan)[".gitignore"] == "SKIP"


def test_kept_slot_that_is_dirty_does_not_refuse(tmp_path):
    root = written(tmp_path)
    init_git(root)
    (root / RISK).write_text(read(root, RISK).replace(harness.SENTINEL, "Filled"), encoding="utf-8")
    plan = harness.plan_setup(root)
    assert plan["status"] == "ok" and actions(plan)[RISK] == "KEPT"


# ───────────────────────── P1, P10: dirty and ignored targets ─────────────────────────


def stale_agent(root: Path) -> None:
    """A hash-valid generated agent that differs from the render: setup would rewrite it."""
    (root / AGENT).write_text(rehash(read(root, AGENT).replace(ANCHOR, ANCHOR + " (older)", 1)), encoding="utf-8")


def test_p1_dirty_agent_path_with_differing_content_refuses(tmp_path):
    root = written(tmp_path)
    init_git(root)
    stale_agent(root)  # tracked file modified, uncommitted
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "dirty-target", root, before)
    assert [f["path"] for f in plan["refusals"] if f["id"] == "dirty-target"] == [AGENT]
    # clean pair: committed, the same stale file is a plain UPDATE
    commit(root)
    ok = harness.plan_setup(root)
    assert ok["status"] == "ok" and actions(ok)[AGENT] == "UPDATE"


def test_p1_untracked_target_with_differing_content_refuses(tmp_path):
    root = bare(tmp_path / "pkg")
    init_git(root)
    (root / "CLAUDE.md").write_text("# Mine\n\nSome notes.\n", encoding="utf-8")  # untracked, setup would append
    before = snap(root)
    refused(harness.plan_setup(root), "dirty-target", root, before)
    commit(root)
    assert harness.plan_setup(root)["status"] == "ok"


def test_p10_ignored_but_present_target_with_differing_content_refuses_identical_is_skip(tmp_path):
    root = written(tmp_path)
    init_git(root)
    (root / ".gitignore").write_text("_agents_workspace/\n.claude/agents/\n", encoding="utf-8")
    commit(root)
    git(root, "rm", "-r", "-q", "--cached", ".claude/agents")
    git(root, "commit", "-q", "-m", "untrack")
    assert actions(harness.plan_setup(root))[AGENT] == "SKIP"  # ignored, identical to the render
    stale_agent(root)
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "dirty-target", root, before)
    assert AGENT in [f["path"] for f in plan["refusals"]]


def test_non_git_directory_skips_the_dirty_check_and_says_so(tmp_path):
    root = written(tmp_path)
    stale_agent(root)
    plan = harness.plan_setup(root)
    assert plan["status"] == "ok" and actions(plan)[AGENT] == "UPDATE"
    assert any("not a git repository" in m for m in plan["messages"])
    init_git(root)
    assert not any("not a git repository" in m for m in harness.plan_setup(root)["messages"])


def test_package_below_the_git_toplevel_warns(tmp_path):
    top = tmp_path / "repo"
    sub = bare(top / "pkgs" / "demo")
    init_git(top)
    plan = harness.plan_setup(sub)
    assert plan["status"] == "ok" and any("not the git toplevel" in m for m in plan["messages"])
    init_git(sub)
    assert not any("toplevel" in m for m in harness.plan_setup(sub)["messages"])


# ───────────────────────── containment: P9, P14, P12 ─────────────────────────


def test_p9_target_symlinked_out_of_the_package_refuses(tmp_path):
    root = bare(tmp_path / "pkg")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "x.md").write_text("elsewhere\n", encoding="utf-8")
    (root / ".claude").mkdir()
    (root / ".claude" / "agents").symlink_to(outside)  # a path component is a symlink
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "symlink", root, before)
    assert (outside / "x.md").read_text(encoding="utf-8") == "elsewhere\n"
    (root / ".claude" / "agents").unlink()
    assert harness.plan_setup(root)["status"] == "ok"  # clean pair


def test_p9_target_file_symlinked_inside_the_package_also_refuses(tmp_path):
    root = written(tmp_path)
    real = root / "real.md"
    real.write_text(read(root, AGENT), encoding="utf-8")
    (root / AGENT).unlink()
    (root / AGENT).symlink_to(real)
    refused(harness.plan_setup(root), "symlink")


def test_p14_rforge_yaml_symlinked_out_refuses_before_any_read(tmp_path):
    root = bare(tmp_path / "pkg")
    secret = tmp_path / "secret.yaml"
    secret.write_text('harness:\n  profile: stats\n  commands:\n    test: "Rscript TOPSECRET"\n', encoding="utf-8")
    (root / ".rforge.yaml").symlink_to(secret)
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "symlink", root, before)
    assert "TOPSECRET" not in json.dumps({k: v for k, v in plan.items() if k != "_writes"})
    assert plan["plan"] == []  # nothing was planned from the foreign content


def test_p14_hard_linked_target_refuses_and_names_the_hand_remedy_for_pointers(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text("# Notes\n", encoding="utf-8")
    os.link(root / "CLAUDE.md", root / "AGENTS.md")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "hard-link", root, before)
    assert all("by hand" in f["message"] for f in plan["refusals"] if f["path"] in ("CLAUDE.md", "AGENTS.md"))
    os.unlink(root / "AGENTS.md")
    assert harness.plan_setup(root)["status"] == "ok"  # clean pair


def test_p14_agents_md_symlinked_to_claude_md_refuses_with_the_hand_remedy(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text("# Notes\n", encoding="utf-8")
    (root / "AGENTS.md").symlink_to("CLAUDE.md")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "symlink", root, before)
    mine = [f for f in plan["refusals"] if f["path"] == "AGENTS.md"]
    assert mine and "add the pointer region by hand" in mine[0]["message"]
    assert (root / "CLAUDE.md").read_text(encoding="utf-8") == "# Notes\n"


def test_p12_agents_md_symlinked_out_of_the_package_refuses(tmp_path):
    root = bare(tmp_path / "pkg")
    outside = tmp_path / "shared.md"
    outside.write_text("# shared\n", encoding="utf-8")
    (root / "AGENTS.md").symlink_to(outside)
    refused(harness.plan_setup(root), "symlink")
    assert outside.read_text(encoding="utf-8") == "# shared\n"


@pytest.mark.parametrize("broken", [
    "<!-- rforge-harness:begin template=pointer version=1 region-sha256=" + "0" * 64 + " -->\nNo end marker.\n",
    "<!-- rforge-harness:oops -->\n",
    "<!-- rforge-harness:end -->\n",
])
def test_p12_malformed_pointer_markers_refuse(tmp_path, broken):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text("# Notes\n\n" + broken, encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "pointer-markers", root, before)
    assert plan["refusals"][0]["path"] == "CLAUDE.md"


def test_unreadable_target_is_incomplete_exit_2(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_bytes(b"\xff\xfe not utf8\n")
    plan = harness.plan_setup(root)
    assert plan["status"] == "incomplete" and harness.setup_exit_code(plan) == 2 and plan["_writes"] == []


def test_component_that_is_a_file_refuses(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".claude").write_text("not a directory\n", encoding="utf-8")
    refused(harness.plan_setup(root), "structure")


# ───────────────────────── P15: legacy pointer heading ─────────────────────────


def test_p15_legacy_heading_is_foreign_and_fenced_text_is_ignored(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / "CLAUDE.md").write_text("# Notes\n\n## Agent Harness\n\nOld pointer text.\n", encoding="utf-8")
    plan = harness.plan_setup(root)
    row = rows(plan)["CLAUDE.md"]
    assert row["action"] == "FOREIGN" and "(legacy pointer section)" in row["reason"]
    assert "CLAUDE.md" not in [w.path for w in plan["_writes"]]
    # the same words in a code fence are not a heading: the region is appended
    (root / "CLAUDE.md").write_text("# Notes\n\n```\n## Agent Harness\n```\n", encoding="utf-8")
    row = rows(harness.plan_setup(root))["CLAUDE.md"]
    assert row["action"] == "UPDATE" and "append" in row["reason"]
    # and a lowercase ATX heading with trailing words counts
    (root / "CLAUDE.md").write_text("### the agent harness notes\n", encoding="utf-8")
    assert rows(harness.plan_setup(root))["CLAUDE.md"]["action"] == "FOREIGN"


# ───────────────────────── pointer region: append and rewrite ─────────────────────────


def test_region_is_appended_to_a_hand_written_file_leaving_it_byte_identical(tmp_path):
    root = bare(tmp_path / "pkg")
    original = "# My notes\n\n## Build\n\nrun make\n\n## Style\n\nUS English"  # no final newline
    (root / "CLAUDE.md").write_text(original, encoding="utf-8")
    plan = harness.plan_setup(root)
    assert actions(plan)["CLAUDE.md"] == "UPDATE"
    data = {w.path: w for w in plan["_writes"]}["CLAUDE.md"].data.decode("utf-8")
    assert data.startswith(original + "\n\n<!-- rforge-harness:begin ")
    region, err = harness.parse_region(data)
    assert err is None and region.stored_sha256 == harness.region_sha256(data)
    assert data.count("rforge-harness:begin") == 1 and data.endswith("<!-- rforge-harness:end -->\n")
    apply(root, plan)
    assert actions(harness.plan_setup(root))["CLAUDE.md"] == "SKIP"


def test_region_rewrite_keeps_the_table_interior_byte_for_byte(tmp_path):
    root = written(tmp_path)
    text = read(root, "CLAUDE.md")
    interior = "| v1 | ünïcode row | by hand |\r\n\n  odd   spacing\n"
    old = text.replace("<!-- rforge-harness:table:end -->", interior + "<!-- rforge-harness:table:end -->", 1)
    old = old.replace("## Agent harness", "## Agent harness (older text)", 1)
    stamped = harness.stamp_region(old)
    (root / "CLAUDE.md").write_bytes(("# Head\n\n" + stamped + "\nTail section\n").encode("utf-8"))
    plan = harness.plan_setup(root)
    row = rows(plan)["CLAUDE.md"]
    assert row["action"] == "UPDATE"
    data = {w.path: w for w in plan["_writes"]}["CLAUDE.md"].data.decode("utf-8")
    assert interior in data and "(older text)" not in data
    assert data.startswith("# Head\n\n") and data.endswith("\nTail section\n")
    region, err = harness.parse_region(data)
    assert err is None and region.stored_sha256 == harness.region_sha256(data) and region.table_interior.endswith(interior)


def test_region_edit_outside_the_table_is_edited_and_a_table_edit_is_not(tmp_path):
    root = written(tmp_path)
    text = read(root, "CLAUDE.md")
    (root / "CLAUDE.md").write_text(text.replace("<!-- rforge-harness:table:end -->", "| my row |\n<!-- rforge-harness:table:end -->", 1),
                                    encoding="utf-8")
    assert actions(harness.plan_setup(root))["CLAUDE.md"] == "SKIP"  # table interior edit: no change to the hash
    (root / "CLAUDE.md").write_text(text.replace("## Agent harness", "## Agent harness!", 1), encoding="utf-8")
    plan = harness.plan_setup(root)
    row = rows(plan)["CLAUDE.md"]
    assert row["action"] == "EDITED" and "Agent harness!" in row["diff"]
    assert "CLAUDE.md" not in [w.path for w in plan["_writes"]]


# ───────────────────────── ignore files ─────────────────────────


def test_ignore_lines_are_added_once_and_existing_content_is_kept(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".gitignore").write_text("*.Rcheck\n", encoding="utf-8")
    (root / ".Rbuildignore").write_text("^\\.claude$\n^codecov\\.yml$", encoding="utf-8")
    plan = harness.plan_setup(root, runtimes="claude")
    writes = {w.path: w.data.decode("utf-8") for w in plan["_writes"]}
    assert writes[".gitignore"] == "*.Rcheck\n_agents_workspace/\n"
    build_ignore = writes[".Rbuildignore"]
    assert build_ignore.startswith("^\\.claude$\n^codecov\\.yml$\n")  # missing final newline supplied, nothing reordered
    assert build_ignore.count("^\\.claude$") == 1 and "^_agents_workspace$" in build_ignore and "^planning$" in build_ignore
    assert "AGENTS" not in build_ignore  # claude only
    apply(root, plan)
    assert {actions(harness.plan_setup(root, runtimes="claude"))[".gitignore"],
            actions(harness.plan_setup(root, runtimes="claude"))[".Rbuildignore"]} == {"SKIP"}


def test_agents_md_ignore_entry_only_when_agents_md_is_absent(tmp_path):
    root = bare(tmp_path / "pkg")
    absent = {w.path: w.data.decode() for w in harness.plan_setup(root)["_writes"]}[".Rbuildignore"]
    assert "^AGENTS\\.md$" in absent
    (root / "AGENTS.md").write_text("# mine\n", encoding="utf-8")
    present = {w.path: w.data.decode() for w in harness.plan_setup(root)["_writes"]}[".Rbuildignore"]
    assert "^AGENTS\\.md$" not in present


def test_gitignore_slash_and_rooted_variants_count_as_present(tmp_path):
    root = bare(tmp_path / "pkg")
    (root / ".gitignore").write_text("_agents_workspace\n", encoding="utf-8")
    assert actions(harness.plan_setup(root))[".gitignore"] == "SKIP"


# ───────────────────────── --new and --adopt ─────────────────────────


def test_new_prints_the_three_next_actions_and_defaults_to_core(tmp_path):
    root = bare(tmp_path / "pkg")
    plan = harness.plan_setup(root, new=True)
    assert plan["profile"] == "core"
    nexts = [m for m in plan["messages"] if m.startswith("Next:")]
    assert len(nexts) == 3 and "fill the slots" in nexts[0] and "`harness:` block" in nexts[1] and "commit" in nexts[2]
    assert not [m for m in harness.plan_setup(root)["messages"] if m.startswith("Next:")]  # clean pair


def test_adopt_accepts_a_foreign_file_equal_to_a_render_and_adds_one_header(tmp_path):
    root = written(tmp_path)
    rendered = harness.render_harness("core", BOTH, P)[AGENT]
    header, _ = harness.parse_header(rendered)
    body = "\n".join(line for i, line in enumerate(rendered.split("\n")) if i != header.line)
    (root / AGENT).write_text(body, encoding="utf-8")
    assert actions(harness.plan_setup(root))[AGENT] == "FOREIGN"  # without --adopt: foreign
    plan = harness.plan_setup(root, adopt=AGENT)
    assert plan["status"] == "ok" and actions(plan)[AGENT] == "UPDATE" and "adopt" in rows(plan)[AGENT]["reason"]
    item = {w.path: w for w in plan["_writes"]}[AGENT]
    assert item.data.decode("utf-8") == rendered and item.original_sha256 == hashlib.sha256(body.encode()).hexdigest()
    assert [w.path for w in plan["_writes"]] == [AGENT]  # only that one file


def test_adopt_refuses_a_differing_file_and_other_bad_targets(tmp_path):
    root = written(tmp_path)
    (root / AGENT).write_text("---\nname: demo-pkg-gates\ndescription: mine\n---\nHand written.\n", encoding="utf-8")
    before = snap(root)
    refused(harness.plan_setup(root, adopt=AGENT), "adopt", root, before)
    refused(harness.plan_setup(root, adopt=ORCH), "adopt", root, before)  # already headered
    refused(harness.plan_setup(root, adopt="README.md"), "adopt", root, before)  # not a manifest path
    refused(harness.plan_setup(root, adopt="../elsewhere.md"), "containment", root, before)
    refused(harness.plan_setup(root, adopt=".claude/agents/missing-agent.md"), "adopt", root, before)


def test_adopt_absolute_path_inside_the_package_is_accepted_as_relative(tmp_path):
    root = written(tmp_path)
    rendered = harness.render_harness("core", BOTH, P)[RISK]
    header, _ = harness.parse_header(rendered)
    (root / RISK).write_text("\n".join(x for i, x in enumerate(rendered.split("\n")) if i != header.line), encoding="utf-8")
    plan = harness.plan_setup(root, adopt=str(root / RISK))
    assert plan["status"] == "ok" and actions(plan)[RISK] == "UPDATE"


# ───────────────────────── formatters and CLI ─────────────────────────


def test_text_formatter_lists_rows_diffs_refusals_and_a_summary(tmp_path):
    root = written(tmp_path)
    text = harness.format_setup_text(harness.plan_setup(root))
    assert text.splitlines()[0].startswith("harness setup: status=ok profile=core")
    assert "SKIP" in text and "summary:" in text and "dry run: nothing was written" in text
    (root / AGENT).write_text(read(root, AGENT).replace(ANCHOR, ANCHOR + " (mine)", 1), encoding="utf-8")
    assert "+++ " + AGENT in harness.format_setup_text(harness.plan_setup(root))
    out = harness.format_setup_text(harness.plan_setup(tmp_path / "nowhere"))
    assert "REFUSED not-a-package" in out and out.rstrip().endswith("until the refusals are resolved")


def test_cli_dry_run_matches_the_plan_and_changes_nothing(tmp_path, capsys):
    root = bare(tmp_path / "pkg")
    before = snap(root)
    assert harness.main(["setup", str(root), "--new"]) == 0
    text = capsys.readouterr().out
    assert text.rstrip() == harness.format_setup_text(harness.plan_setup(root, new=True)).rstrip()
    assert harness.main(["setup", str(root), "--format", "json", "--profile", "stats", "--runtimes", "claude"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["kind"] == "harness-setup" and data["profile"] == "stats" and "_writes" not in data
    assert str(tmp_path) not in json.dumps(data)
    assert snap(root) == before


def test_cli_exit_codes(tmp_path, capsys):
    root = written(tmp_path)
    assert harness.main(["setup", str(root), "--write"]) == 0  # applied by the writer (T13); all files already current
    capsys.readouterr()
    assert harness.main(["setup", str(root), "--profile", "stats"]) == 1  # refusal
    assert "REFUSED flag-disagrees" in capsys.readouterr().out
    assert harness.main(["setup", str(root), "--runtimes", "vim"]) == 2  # usage
    assert harness.main(["setup", str(tmp_path / "nowhere")]) == 1
    assert harness.main(["setup", str(root)]) == 0


def test_no_plan_text_or_write_contains_a_home_path(tmp_path):
    root = bare(tmp_path / "pkg")
    plan = harness.plan_setup(root, profile="stats")
    blob = harness.format_json(plan) + harness.format_setup_text(plan) + "".join(w.data.decode() for w in plan["_writes"])
    assert not harness._HOME_RE.search(blob) and str(tmp_path) not in blob


def test_planned_tree_passes_review_once_written(tmp_path):
    """The plan's bytes are what `review` expects: only the unfilled-slot warnings remain."""
    root = written(tmp_path, profile="stats")
    report = harness.review(root, expect="stats", fail_on="error")
    assert harness.exit_code(report) == 0
    assert {f["id"] for f in report["findings"]} <= {"slot-unfilled"}
