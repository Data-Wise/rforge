"""Tests for `lib.harness.review` (T5-T7): envelope, ownership, drift and contract checks.

Every planted row is one mutation of a clean rendered tree and asserts the FULL finding set
(clean baseline plus exactly the planted findings). Mutation rows run on a single-runtime
(`claude`) fixture unless the row needs both runtimes.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import (
    IMPL,
    ORACLE,
    ORCH,
    ORCH_CODEX,
    RISK,
    RISK_CODEX,
    STALE,
    build,
    edit,
    keys,
    read,
    rehash,
    tree_hash,
    write,
)

BOTH = ("claude", "codex")
SLOT = "slot-unfilled"


def clean(tmp_path, profile="core", runtimes=("claude",), **kw):
    build(tmp_path, profile, runtimes, **kw)
    report = harness.review(tmp_path)
    return report, keys(report)


def plus(base, *extra):
    return sorted(list(base) + list(extra))


def minus(base, *gone):
    out = list(base)
    for item in gone:
        out.remove(item)
    return sorted(out)


def legacy(root: Path, codex=False) -> None:
    """A hand-built legacy harness: no block, no headers, no region markers."""
    (root / "DESCRIPTION").write_text("Package: mypkg\n", encoding="utf-8")
    fm = "---\nname: {n}\ndescription: {n} does a thing.\n---\n\n# {n}\n\n"
    write(root, ".claude/agents/mypkg-implementer.md", fm.format(n="mypkg-implementer") + "Report ends with Source: and Verdict: lines.\n")
    write(root, ".claude/skills/mypkg-orchestrator/SKILL.md", fm.format(n="mypkg-orchestrator")
          + "Uses `mypkg-implementer`. Stale reports are refused. Leak scan before push. Source: Verdict:\n")
    write(root, ".claude/skills/mypkg-risk-tier/SKILL.md", fm.format(n="mypkg-risk-tier") + "Tiers.\n")
    (root / ".gitignore").write_text("_agents_workspace/\n", encoding="utf-8")
    lines = ["^\\.claude$", "^_agents_workspace$", "^CLAUDE\\.md$", "^planning$"] + (["^\\.agents$"] if codex else [])
    (root / ".Rbuildignore").write_text("\n".join(lines) + "\n", encoding="utf-8")
    if codex:
        write(root, ".agents/skills/mypkg-orchestrator/SKILL.md", fm.format(n="mypkg-orchestrator")
              + "Uses `mypkg-implementer`. Stale reports are refused. Leak scan before push. Source: Verdict:\n")


# ───────────────────────── baselines, V0, V5, NA1 ─────────────────────────


@pytest.mark.parametrize("profile,runtimes", [("core", ("claude",)), ("core", BOTH), ("stats", BOTH)])
def test_clean_render_has_only_slot_unfilled_warnings(tmp_path, profile, runtimes):
    report, _found = clean(tmp_path, profile, runtimes)
    assert report["kind"] == "harness" and report["mode"] == "headered" and report["status"] == "warn"
    assert not report["incomplete"] and report["audited"]
    assert {f["id"] for f in report["findings"]} == {SLOT}
    assert harness.exit_code(report, "error") == 0


def test_v0_review_writes_nothing(tmp_path):
    build(tmp_path, "stats", BOTH)
    before = tree_hash(tmp_path)
    harness.review(tmp_path, expect="stats")
    harness.main(["review", str(tmp_path), "--format", "json"])
    assert tree_hash(tmp_path) == before


def test_v5_no_harness_is_status_none_and_names_setup(tmp_path):
    (tmp_path / "DESCRIPTION").write_text("Package: mypkg\n", encoding="utf-8")
    report = harness.review(tmp_path)
    assert report["status"] == "none" and report["findings"] == [] and report["mode"] is None
    assert any("setup" in m for m in report["messages"])
    assert harness.exit_code(report, "warn") == 0 and harness.exit_code(report, "error") == 0
    assert "setup" in harness.format_text(report)


def test_na1_nothing_inspected_is_not_audited(tmp_path):
    report = harness.review(tmp_path)  # no DESCRIPTION
    assert report["audited"] is False and report["status"] == "not_audited"
    assert harness.format_text(report).endswith("is not a clean result")
    assert "NOT AUDITED" in harness.format_text(report)
    assert [harness.exit_code(report, t) for t in ("none", "warn", "error")] == [0, 2, 2]
    assert harness.review(tmp_path / "missing")["audited"] is False


def test_bad_arguments_raise_but_inputs_never_do(tmp_path):
    with pytest.raises(ValueError):
        harness.review(tmp_path, expect="fancy")
    with pytest.raises(ValueError):
        harness.review(tmp_path, fail_on="loud")


# ───────────────────────── structural, placeholder, home-path ─────────────────────────


def test_v1_deleted_agent_referenced_by_orchestrator(tmp_path):
    _, base = clean(tmp_path)
    (tmp_path / ".claude/agents/mypkg-gates.md").unlink()
    got = keys(harness.review(tmp_path))
    assert got == plus(base, ("artifact-missing", "error", ".claude/agents/mypkg-gates.md"), ("structural", "error", ORCH))


def test_v2_skill_without_description(tmp_path):
    _, base = clean(tmp_path)
    text = read(tmp_path, RISK)
    write(tmp_path, RISK, "\n".join(ln for ln in text.split("\n") if not ln.startswith("description:")))
    assert keys(harness.review(tmp_path)) == plus(base, ("structural", "error", RISK))


def test_structural_name_mismatch_and_commands_dir(tmp_path):
    _, base = clean(tmp_path)
    edit(tmp_path, IMPL, "name: mypkg-implementer", "name: other")
    (tmp_path / ".claude/commands").mkdir()
    got = keys(harness.review(tmp_path))
    assert got == plus(base, ("structural", "error", IMPL), ("structural", "error", ".claude/commands"))


def test_invalid_slug_is_structural(tmp_path):
    build(tmp_path)
    (tmp_path / "DESCRIPTION").write_text("Package: " + "a" * 41 + "\n", encoding="utf-8")
    report = harness.review(tmp_path)
    assert ("structural", "error", "DESCRIPTION") in keys(report)
    assert not any(f["id"] == "artifact-missing" for f in report["findings"])


def test_v3_placeholder(tmp_path):
    _, base = clean(tmp_path)
    edit(tmp_path, IMPL, "Do not push", "{{rforge:pkg}} Do not push")
    assert keys(harness.review(tmp_path)) == plus(base, ("placeholder", "error", IMPL))
    edit(tmp_path, IMPL, "{{rforge:pkg}} ", "{{x}} ")  # rlang curly-curly is not a placeholder
    assert keys(harness.review(tmp_path)) == base


def test_v4_home_path_headered_error_legacy_warn(tmp_path):
    _, base = clean(tmp_path)
    edit(tmp_path, IMPL, "Do not push", "See /Users/someone/x. Do not push")
    assert keys(harness.review(tmp_path)) == plus(base, ("home-path", "error", IMPL))


def test_l1_legacy_home_path_is_one_warning(tmp_path):
    legacy(tmp_path)
    base = keys(harness.review(tmp_path))
    path = ".claude/agents/mypkg-implementer.md"
    write(tmp_path, path, read(tmp_path, path) + "See /Users/someone/x\n")
    report = harness.review(tmp_path)
    assert report["mode"] == "legacy"
    assert keys(report) == plus(base, ("home-path", "warn", path))


# ───────────────────────── V6, symlinks, incomplete ─────────────────────────


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores file modes")
def test_v6_unreadable_file_is_incomplete(tmp_path):
    build(tmp_path)
    target = tmp_path / IMPL
    target.chmod(0)
    try:
        report = harness.review(tmp_path)
    finally:
        target.chmod(0o644)
    assert report["incomplete"] and report["status"] == "incomplete"
    assert any(f["id"] == "unreadable" and f["path"] == IMPL for f in report["findings"])
    assert harness.format_text(report).endswith("the findings listed are a lower bound")
    assert "INCOMPLETE" in harness.format_text(report)
    assert [harness.exit_code(report, t) for t in ("none", "warn", "error")] == [0, 2, 2]


def test_symlink_out_of_package_is_not_followed(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    outside = tmp_path / "outside.md"
    outside.write_text("---\nname: ext\ndescription: x\n---\n", encoding="utf-8")
    build(pkg)
    (pkg / ".claude/agents/ext.md").symlink_to(outside)
    report = harness.review(pkg)
    assert report["incomplete"]
    assert any(f["id"] == "unreadable" and f["path"].endswith("ext.md") for f in report["findings"])
    assert "outside.md" not in json.dumps(report)


def test_agents_md_symlinked_to_claude_md_is_read_once(tmp_path):
    build(tmp_path, "core", BOTH)
    (tmp_path / "AGENTS.md").unlink()
    (tmp_path / "AGENTS.md").symlink_to("CLAUDE.md")
    got = keys(harness.review(tmp_path))
    assert not [k for k in got if k[2] in ("AGENTS.md",) or k[0] in ("artifact-missing", "structural")]


def test_unexpected_internal_error_becomes_incomplete(tmp_path, monkeypatch):
    build(tmp_path)
    monkeypatch.setattr(harness, "load_manifest", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    report = harness.review(tmp_path)
    assert report["incomplete"] and "RuntimeError" in report["messages"][0]


# ───────────────────────── ownership: header-invalid, foreign, artifact-missing ─────────────────────────


def test_v7_hand_edit_is_template_drift(tmp_path):
    _, base = clean(tmp_path)
    edit(tmp_path, IMPL, "Do not push", "Never push", rehashed=False)
    assert keys(harness.review(tmp_path)) == plus(base, ("template-drift", "warn", IMPL))


def test_v8_headerless_agent_is_foreign(tmp_path):
    _, base = clean(tmp_path)
    write(tmp_path, ".claude/agents/other.md", "---\nname: other\ndescription: d\n---\n\nText.\n")
    before = read(tmp_path, ".claude/agents/other.md")
    assert keys(harness.review(tmp_path)) == plus(base, ("foreign", "info", ".claude/agents/other.md"))
    assert read(tmp_path, ".claude/agents/other.md") == before


def test_v8b_deleted_header_is_header_invalid_and_contract_stays_strict(tmp_path):
    _, base = clean(tmp_path)
    text = read(tmp_path, IMPL)
    write(tmp_path, IMPL, "\n".join(ln for ln in text.split("\n") if not ln.startswith("<!-- rforge-harness:")))
    report = harness.review(tmp_path)
    assert report["mode"] == "headered"
    assert keys(report) == plus(base, ("header-invalid", "error", IMPL))
    sentence = "A report with a missing, duplicated or reworded `Source:` or `Verdict:` line is a failed stage."
    write(tmp_path, IMPL, read(tmp_path, IMPL).replace(sentence + "\n", ""))
    assert keys(harness.review(tmp_path)) == plus(base, ("header-invalid", "error", IMPL), ("contract", "error", IMPL))


@pytest.mark.parametrize("name,mutate", [
    ("kind", lambda t: t.replace("kind=generated", "kind=slot", 1)),
    ("template", lambda t: t.replace("template=implementer", "template=gates", 1)),
    ("duplicate", lambda t: t.replace("---\n<!-- rforge-harness", "---\n<!-- rforge-harness: kind=slot template=x version=1 -->\n<!-- rforge-harness", 1)),
    ("misplaced", lambda t: "\n".join(
        [ln for ln in t.split("\n") if not ln.startswith("<!-- rforge-harness:")]
        + [next(ln for ln in t.split("\n") if ln.startswith("<!-- rforge-harness:"))])),
    ("bom", lambda t: "﻿" + t),
])
def test_h1_h3_header_invalid(tmp_path, name, mutate):
    _, base = clean(tmp_path)
    write(tmp_path, IMPL, mutate(read(tmp_path, IMPL)))
    got = keys(harness.review(tmp_path))
    assert ("header-invalid", "error", IMPL) in got, name
    assert [k for k in got if k not in base] == [("header-invalid", "error", IMPL)], name


def test_h4_expect_on_legacy_bare_and_rendered(tmp_path):
    legacy(tmp_path)
    report = harness.review(tmp_path, expect="core")
    assert ("block-missing", "error", ".rforge.yaml") in keys(report)
    assert report["fail_on"] == "error" and harness.exit_code(report) == 1
    assert harness.exit_code(harness.review(tmp_path, expect="core", fail_on="none")) == 0
    assert harness.exit_code(harness.review(tmp_path)) == 0
    bare = tmp_path / "bare"
    bare.mkdir()
    (bare / "DESCRIPTION").write_text("Package: mypkg\n", encoding="utf-8")
    report = harness.review(bare, expect="core")
    assert report["status"] == "none" and ("block-missing", "error", ".rforge.yaml") in keys(report)
    assert harness.exit_code(report) == 1
    ok = tmp_path / "ok"
    ok.mkdir()
    build(ok)
    report = harness.review(ok, expect="core")
    assert harness.exit_code(report) == 0 and not [f for f in report["findings"] if f["severity"] == "error"]


def test_pm1_expect_other_profile(tmp_path):
    _, base = clean(tmp_path)
    report = harness.review(tmp_path, expect="stats")
    assert keys(report) == plus(base, ("block-missing", "error", ".rforge.yaml"))
    assert harness.exit_code(report) == 1


def test_am1_missing_files_and_runtime_copy(tmp_path):
    _, base = clean(tmp_path)
    (tmp_path / IMPL).unlink()
    report = harness.review(tmp_path, expect="core")
    assert keys(report) == plus(base, ("artifact-missing", "error", IMPL), ("structural", "error", ORCH)) and harness.exit_code(report) == 1


def test_am1_whole_agents_copy_missing(tmp_path):
    import shutil
    _, base = clean(tmp_path, "core", BOTH)
    shutil.rmtree(tmp_path / ".agents")
    codex = [".agents/skills/mypkg-orchestrator/SKILL.md", ".agents/skills/mypkg-orchestrator/references/tools.md", RISK_CODEX]
    got = keys(harness.review(tmp_path))
    assert got == plus(minus(base, (SLOT, "warn", RISK_CODEX)), *[("artifact-missing", "error", p) for p in codex])


def test_missing_pointer_region_is_artifact_missing(tmp_path):
    _, base = clean(tmp_path)
    write(tmp_path, "CLAUDE.md", "# Notes\n")
    assert keys(harness.review(tmp_path)) == plus(base, ("artifact-missing", "error", "CLAUDE.md"))


def test_l3_block_alone_keeps_headered_mode_when_every_header_is_gone(tmp_path):
    _, base = clean(tmp_path)
    gone = [ORCH, ".claude/skills/mypkg-orchestrator/references/tools.md", IMPL, ".claude/agents/mypkg-gates.md",
            ".claude/agents/mypkg-docs.md", RISK]
    for rel in gone:
        write(tmp_path, rel, "\n".join(ln for ln in read(tmp_path, rel).split("\n") if not ln.startswith("<!-- rforge-harness:")))
    report = harness.review(tmp_path)
    assert report["mode"] == "headered"
    assert keys(report) == plus(base, *[("header-invalid", "error", p) for p in gone])


# ───────────────────────── contract ─────────────────────────


def test_co1_swapped_sentences(tmp_path):
    _, base = clean(tmp_path)
    one = "A report ends with exactly two lines: `Source: <git sha>`, then `Verdict: PASS` or `Verdict: FAIL`."
    two = "A report with a missing, duplicated or reworded `Source:` or `Verdict:` line is a failed stage."
    text = read(tmp_path, IMPL)
    write(tmp_path, IMPL, rehash(text.replace(one, "@@").replace(two, one).replace("@@", two)))
    assert keys(harness.review(tmp_path)) == plus(base, ("contract", "error", IMPL))


def test_x1_version_edit_and_rehash_does_not_weaken_contract(tmp_path):
    _, base = clean(tmp_path)
    write(tmp_path, ORCH, rehash(read(tmp_path, ORCH).replace("version=1", "version=0", 1)))
    edit(tmp_path, ORCH, STALE + "\n", "")
    report = harness.review(tmp_path)
    assert keys(report) == plus(base, ("template-drift", "warn", ORCH), ("contract", "error", ORCH))
    assert report["incomplete"]  # version 0 is below the supported minimum


def test_x1_version_above_shipped_is_incomplete(tmp_path):
    _, base = clean(tmp_path)
    write(tmp_path, ORCH, rehash(read(tmp_path, ORCH).replace("version=1", "version=2", 1)))
    report = harness.review(tmp_path)
    assert keys(report) == plus(base, ("template-drift", "warn", ORCH))
    assert report["incomplete"] and any("setup" in m for m in report["messages"])
    assert [harness.exit_code(report, t) for t in ("none", "warn", "error")] == [0, 2, 2]


def test_v11_deleted_stale_check(tmp_path):
    _, base = clean(tmp_path)
    edit(tmp_path, ORCH, STALE + "\n", "")
    assert keys(harness.review(tmp_path)) == plus(base, ("contract", "error", ORCH))


@pytest.mark.parametrize("name,new", [
    ("duplicate", STALE + "\n\n" + STALE + "\n"),
    ("comment", "<!--\n" + STALE + "\n-->\n"),
    ("fence", "```text\n" + STALE + "\n```\n"),
    ("negated", "Phase 5 does not refuse a stale report.\n"),
])
def test_v11b_d_stale_check_variants(tmp_path, name, new):
    _, base = clean(tmp_path)
    edit(tmp_path, ORCH, STALE + "\n", new)
    assert keys(harness.review(tmp_path)) == plus(base, ("contract", "error", ORCH)), name


def test_v12_v13_reworded_verdict_and_removed_leak_scan(tmp_path):
    _, base = clean(tmp_path)
    edit(tmp_path, IMPL, "then `Verdict: PASS`", "then a `Verdict: PASS`")
    assert keys(harness.review(tmp_path)) == plus(base, ("contract", "error", IMPL))
    tmp2 = tmp_path / "two"
    tmp2.mkdir()
    _, base2 = clean(tmp2)
    leak = next(ln for ln in read(tmp2, ORCH).split("\n") if ln.startswith("Before any push, scan"))
    edit(tmp2, ORCH, leak + "\n", "")
    assert keys(harness.review(tmp2)) == plus(base2, ("contract", "error", ORCH))


def test_v13b_region_sentence_deleted_with_fixed_hash(tmp_path):
    _, base = clean(tmp_path)
    text = read(tmp_path, "CLAUDE.md")
    line = next(ln for ln in text.split("\n") if ln.startswith("Entry point (advisory)"))
    write(tmp_path, "CLAUDE.md", harness.stamp_region(text.replace(line + "\n", "")))
    assert keys(harness.review(tmp_path)) == plus(base, ("contract", "error", "CLAUDE.md"))


def test_stats_oracle_rule_is_required(tmp_path):
    _, base = clean(tmp_path, "stats")
    path = ".claude/agents/mypkg-oracle-qa.md"
    line = next(ln for ln in read(tmp_path, path).split("\n") if ln.startswith("Refuse `Verdict: PASS`"))
    edit(tmp_path, path, line + "\n", "")
    assert keys(harness.review(tmp_path)) == plus(base, ("contract", "error", path))


# ───────────────────────── push authority, drift ─────────────────────────


def test_v14_push_rule_disagrees_with_config(tmp_path):
    build(tmp_path, push_claude="standing")
    (tmp_path / ".rforge.yaml").write_text("harness:\n  profile: core\n  runtimes: [claude]\n  push_authority:\n    claude: ask\n", encoding="utf-8")
    assert ("push-authority", "error", ORCH) in keys(harness.review(tmp_path))
    build(tmp_path, push_claude="standing")  # config says standing again: clean
    assert not [k for k in keys(harness.review(tmp_path)) if k[0] == "push-authority"]


def test_pa2_standing_claude_ask_codex_is_clean(tmp_path):
    _report, found = clean(tmp_path, "core", BOTH, push_claude="standing", push_codex="ask")
    assert {k[0] for k in found} == {SLOT}


def test_v15_codex_copy_omits_ask_rule(tmp_path):
    _, base = clean(tmp_path, "core", BOTH)
    rule = "Push rule: " + harness.PUSH_RULES["ask"]
    codex = read(tmp_path, ORCH_CODEX)
    assert codex.count(rule) == 1
    write(tmp_path, ORCH_CODEX, rehash(codex.replace(rule + "\n", "")))
    assert keys(harness.review(tmp_path)) == plus(base, ("push-authority", "error", ORCH_CODEX))


def test_v16_runtime_drift(tmp_path):
    _, base = clean(tmp_path, "core", BOTH)
    edit(tmp_path, ORCH_CODEX, "without the user's request", "without the user's explicit request")
    assert keys(harness.review(tmp_path)) == plus(base, ("runtime-drift", "error", ORCH_CODEX))


def test_v16b_slot_drift_only_warns(tmp_path):
    _, base = clean(tmp_path, "core", BOTH)
    text = read(tmp_path, RISK)
    write(tmp_path, RISK, "\n".join(ln for ln in text.split("\n") if SENTINEL_LINE not in ln))
    got = keys(harness.review(tmp_path))
    assert got == plus(minus(base, (SLOT, "warn", RISK)), ("slot-drift", "warn", RISK_CODEX))


SENTINEL_LINE = "TODO(rforge-harness): replace this stub"


def test_runtime_block_other_runtime_and_unbalanced(tmp_path):
    clean(tmp_path, "core", BOTH)
    text = read(tmp_path, ORCH_CODEX)
    write(tmp_path, ORCH_CODEX, rehash(text.replace("<!-- codex-only:end -->", "", 1)))
    got = keys(harness.review(tmp_path))
    assert ("runtime-block", "error", ORCH_CODEX) in got


def test_l2_legacy_pair_drift_is_a_warning(tmp_path):
    legacy(tmp_path, codex=True)
    base = keys(harness.review(tmp_path))
    path = ".agents/skills/mypkg-orchestrator/SKILL.md"
    write(tmp_path, path, read(tmp_path, path).replace("Leak scan before push.", "Leak scan, before pushing."))
    assert keys(harness.review(tmp_path)) == plus(base, ("runtime-drift", "warn", path))


# ───────────────────────── slots, ignore, size, legacy ─────────────────────────


def test_so1_sentinel_in_orchestrator_is_not_a_slot_finding(tmp_path):
    clean(tmp_path)
    assert harness.SENTINEL in read(tmp_path, ORCH)
    write(tmp_path, RISK, "\n".join(ln for ln in read(tmp_path, RISK).split("\n") if SENTINEL_LINE not in ln))
    assert not keys(harness.review(tmp_path))


def test_so2_oracle_check_without_declared_check(tmp_path):
    _, base = clean(tmp_path, "stats")
    text = read(tmp_path, ORACLE)
    assert harness.SENTINEL in text
    filled = "\n".join(ln for ln in text.split("\n") if harness.SENTINEL not in ln)
    write(tmp_path, ORACLE, filled)
    assert keys(harness.review(tmp_path)) == base  # still one slot-unfilled warning, now for the missing check
    write(tmp_path, ORACLE, filled.replace("## Checks\n", "## Checks\n\n- Compare mean() to the closed form within 1e-8.\n"))
    assert keys(harness.review(tmp_path)) == minus(base, (SLOT, "warn", ORACLE))


def test_v10_missing_ignore_entry(tmp_path):
    _, base = clean(tmp_path)
    (tmp_path / ".Rbuildignore").write_text("^\\.claude$\n^CLAUDE\\.md$\n^planning$\n", encoding="utf-8")
    assert keys(harness.review(tmp_path)) == plus(base, ("ignore-entries", "warn", ".Rbuildignore"))


def test_v21_agents_md_over_24_kib(tmp_path):
    _, base = clean(tmp_path, "core", BOTH)
    write(tmp_path, "AGENTS.md", read(tmp_path, "AGENTS.md") + "filler line\n" * 2200)
    assert keys(harness.review(tmp_path)) == plus(base, ("agents-size", "warn", "AGENTS.md"))


def test_region_rows_r5_r6_r11_r7(tmp_path):
    _, base = clean(tmp_path)
    text = read(tmp_path, "CLAUDE.md")
    write(tmp_path, "CLAUDE.md", text.replace("<!-- rforge-harness:table:end -->", "| a | b |\n<!-- rforge-harness:table:end -->"))
    assert keys(harness.review(tmp_path)) == base  # R5
    write(tmp_path, "CLAUDE.md", text.replace("Task state lives", "Task state sits"))
    assert keys(harness.review(tmp_path)) == plus(base, ("template-drift", "warn", "CLAUDE.md"))  # R6
    write(tmp_path, "CLAUDE.md", text.replace("version=1", "version=7", 1))
    assert ("template-drift", "warn", "CLAUDE.md") in keys(harness.review(tmp_path))  # R11
    write(tmp_path, "CLAUDE.md", text.replace("<!-- rforge-harness:table:end -->\n", ""))
    assert keys(harness.review(tmp_path)) == plus(base, ("structural", "error", "CLAUDE.md"))  # R7


def test_legacy_clean_and_s1_style_contract_warning(tmp_path):
    legacy(tmp_path)
    report = harness.review(tmp_path)
    assert report["mode"] == "legacy" and keys(report) == [("block-missing", "info", ".rforge.yaml")]
    assert harness.exit_code(report, "error") == 0
    path = ".claude/agents/mypkg-implementer.md"
    write(tmp_path, path, read(tmp_path, path).replace("Source:", ""))
    assert keys(harness.review(tmp_path)) == [("block-missing", "info", ".rforge.yaml"), ("contract", "warn", path)]


# ───────────────────────── exit codes, formatters, CLI ─────────────────────────


def test_exit_code_matrix(tmp_path):
    report, _ = clean(tmp_path)
    assert [harness.exit_code(report, t) for t in ("none", "warn", "error")] == [0, 1, 0]
    edit(tmp_path, ORCH, STALE + "\n", "")
    report = harness.review(tmp_path)
    assert [harness.exit_code(report, t) for t in ("none", "warn", "error")] == [0, 1, 1]


def test_formatters_and_cli(tmp_path, capsys):
    build(tmp_path)
    assert harness.main(["review", str(tmp_path), "--fail-on", "warn"]) == 1
    out = capsys.readouterr().out
    assert "slot-unfilled" in out and out.rstrip().splitlines()[0].startswith("harness review:")
    assert harness.main(["review", str(tmp_path), "--format", "json", "--expect", "core"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["kind"] == "harness" and data["mode"] == "headered"
    assert str(tmp_path) not in json.dumps(data)
    assert harness.main(["review", str(tmp_path / "nowhere"), "--fail-on", "error"]) == 2
    assert "NOT AUDITED" in capsys.readouterr().out
    assert harness.main(["setup", "--write", str(tmp_path)]) == 0  # the writer exists (T13); everything is already current
    assert "nothing to write" in capsys.readouterr().out
