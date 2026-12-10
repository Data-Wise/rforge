"""Tests for the shipped harness templates, the manifest and the render pipeline (T3, T4).

Rows T3a-T3c and T4a-T4d of PLAN-r-package-harness-2026-12-06.md, plus determinism,
runtime-copy hygiene, the contract sentence manifest (SPEC 3.6) and the profile
conditional-block helper.

Each planted defect is paired with a clean assertion in the same test.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from lib import harness

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "lib" / "harness_templates"

PARAMS = {
    "slug": "mypkg",
    "base_branch": "dev",
    "plan_dir": "planning",
    "workspace": "_agents_workspace",
    "command_test": "Rscript -e 'devtools::test()'",
    "command_check": "R CMD check --as-cran <tarball>",
    "command_lint": "Rscript -e 'lintr::lint_package()'",
    "stale_code": ["R/", "src/", "data/", "tests/", "DESCRIPTION", "NAMESPACE"],
    "ignore_roxygen_lines": True,
    "push_claude": "standing",
    "push_codex": "ask",
}

# The stats profile ships with T4; until its manifest entries exist only core is exercised.
STATS = "oracle-qa" in {entry["id"] for entry in harness.load_manifest()["files"]}
MATRIX = [("core", ("claude", "codex"))] + ([("stats", ("claude", "codex"))] if STATS else [])
PROFILES = [profile for profile, _runtimes in MATRIX]
needs_stats = pytest.mark.skipif(not STATS, reason="stats templates are not shipped yet")

FORBIDDEN = [
    re.compile(r"medfit", re.IGNORECASE),
    re.compile(r"lavaan", re.IGNORECASE),
    re.compile(r"openmx", re.IGNORECASE),
    re.compile(r"sem_mutate", re.IGNORECASE),
    re.compile(r"tests/sim"),
    re.compile(r"check-local\.sh"),
    re.compile(r"/Users/"),
    re.compile(r"/home/[A-Za-z]"),
    re.compile(r"(?<![\w.])~/"),
    re.compile(r"[A-Z]:\\Users\\"),
]

MARKDOWNLINT = shutil.which("markdownlint")
LINT_CONFIG = {
    "default": True,
    "MD013": False,
    "MD060": False,
    "MD041": False,
    "MD033": False,
    "MD024": False,
    "MD036": False,
    "MD025": False,
    "MD040": False,
}


def forbidden_hits(text: str) -> list[str]:
    return [pattern.pattern for pattern in FORBIDDEN if pattern.search(text)]


def render_all(profile: str, runtimes=("claude", "codex"), **override) -> dict[str, str]:
    params = dict(PARAMS)
    params.update(override)
    return harness.render_harness(profile, runtimes, params)


def template_files() -> list[Path]:
    return sorted(p for p in TEMPLATES.rglob("*") if p.is_file() and p.name != "manifest.json")


def frontmatter(text: str) -> dict[str, str]:
    lines = text.split("\n")
    assert lines[0] == "---"
    close = lines.index("---", 1)
    fields: dict[str, str] = {}
    for line in lines[1:close]:
        match = re.match(r"^([a-z-]+):\s*(.*)$", line)
        if match:
            fields[match.group(1)] = match.group(2)
    return fields


def is_markdown_skill(path: str) -> bool:
    return path.endswith("SKILL.md")


# ----- manifest -----


def test_manifest_versions_and_shape():
    manifest = harness.load_manifest()
    assert manifest["template_version"] == 1
    assert manifest["min_supported_version"] == 1
    assert manifest["contract"]
    ids = [entry["id"] for entry in manifest["files"]]
    assert len(ids) == len(set(ids))
    assert {"orchestrator", "tools", "implementer", "gates", "docs", "risk-tier", "pointer"} <= set(ids)


def test_every_template_file_is_in_the_manifest_and_back():
    manifest = harness.load_manifest()
    listed = {entry["source"] for entry in manifest["files"]}
    on_disk = {p.relative_to(TEMPLATES).as_posix() for p in template_files()}
    assert listed == on_disk
    # a template that nothing lists is caught
    assert (on_disk | {"core/stray.md"}) != listed


def test_expected_paths_core_both_runtimes():
    paths = harness.expected_paths("core", ("claude", "codex"), "mypkg")
    by_path = {p["path"]: p for p in paths}
    assert by_path[".claude/skills/mypkg-orchestrator/SKILL.md"]["kind"] == "generated"
    assert by_path[".claude/skills/mypkg-orchestrator/SKILL.md"]["template"] == "orchestrator"
    assert by_path[".claude/skills/mypkg-orchestrator/references/tools.md"]["template"] == "tools"
    assert by_path[".claude/agents/mypkg-gates.md"]["kind"] == "generated"
    assert by_path[".claude/skills/mypkg-risk-tier/SKILL.md"]["kind"] == "slot"
    assert by_path[".agents/skills/mypkg-risk-tier/SKILL.md"]["kind"] == "slot"
    assert by_path[".agents/skills/mypkg-orchestrator/SKILL.md"]["template"] == "orchestrator"
    assert by_path["CLAUDE.md"]["kind"] == "region"
    assert by_path["AGENTS.md"]["kind"] == "region"
    # agents are Claude-only files
    assert not any(path.startswith(".agents/") and "/agents/" in path for path in by_path)
    assert ".claude/agents/mypkg-oracle-qa.md" not in by_path
    assert not any("oracle" in path for path in by_path)
    ignore = [p for p in paths if p["kind"] == "ignore"]
    assert {p["path"] for p in ignore} == {".gitignore", ".Rbuildignore"}
    assert all("template" in p and p["template"] is None for p in ignore)


@needs_stats
def test_expected_paths_stats_adds_oracle_files():
    stats = {p["path"]: p for p in harness.expected_paths("stats", ("claude", "codex"), "mypkg")}
    assert stats[".claude/agents/mypkg-oracle-qa.md"]["kind"] == "generated"
    assert stats[".claude/skills/mypkg-oracle-check/SKILL.md"]["kind"] == "slot"
    assert stats[".agents/skills/mypkg-oracle-check/SKILL.md"]["kind"] == "slot"
    assert ".agents/agents/mypkg-oracle-qa.md" not in stats


def test_expected_paths_runtime_filter_and_ignore_entries():
    only_claude = {p["path"] for p in harness.expected_paths("core", ("claude",), "mypkg")}
    assert not any(path.startswith(".agents/") or path == "AGENTS.md" for path in only_claude)
    assert "CLAUDE.md" in only_claude
    ignore = [p for p in harness.expected_paths("core", ("claude",), "mypkg", workspace="ws", plan_dir="docs/plans") if p["kind"] == "ignore"]
    entries = {e for p in ignore for e in p["entries"]}
    assert "ws/" in entries and r"^ws$" in entries and r"^docs/plans$" in entries
    assert r"^\.claude$" in entries and r"^\.agents$" not in entries


def test_expected_paths_rejects_unknowns():
    with pytest.raises(ValueError):
        harness.expected_paths("nope", ("claude",), "mypkg")
    with pytest.raises(ValueError):
        harness.expected_paths("core", ("vim",), "mypkg")


# ----- render pipeline -----


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_render_covers_exactly_the_expected_files(profile, runtimes):
    rendered = render_all(profile, runtimes)
    expected = {p["path"] for p in harness.expected_paths(profile, runtimes, "mypkg") if p["kind"] != "ignore"}
    assert set(rendered) == expected
    assert all(text.endswith("\n") for text in rendered.values())


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_headers_and_hashes_are_valid(profile, runtimes):
    manifest_paths = {p["path"]: p for p in harness.expected_paths(profile, runtimes, "mypkg")}
    for path, text in render_all(profile, runtimes).items():
        entry = manifest_paths[path]
        if entry["kind"] == "region":
            region, error = harness.parse_region(text)
            assert error is None and region is not None, path
            assert region.template == entry["template"]
            assert region.version == 1
            assert region.stored_sha256 == harness.region_sha256(text)
            assert region.stored_sha256 != harness.ZERO_DIGEST
            continue
        header, error = harness.parse_header(text)
        assert error is None and header is not None, path
        assert header.kind == entry["kind"]
        assert header.template == entry["template"]
        assert header.version == 1
        if entry["kind"] == "generated":
            assert header.body_sha256 == harness.file_sha256(text), path
        else:
            assert header.body_sha256 is None


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_render_is_deterministic(profile, runtimes):
    first = render_all(profile, runtimes)
    second = render_all(profile, runtimes)
    assert first == second
    assert {k: v.encode() for k, v in first.items()} == {k: v.encode() for k, v in second.items()}
    # a different parameter changes the bytes (the comparison can fail)
    assert render_all(profile, runtimes, base_branch="trunk") != first


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_no_token_or_profile_marker_is_left(profile, runtimes):
    for path, text in render_all(profile, runtimes).items():
        assert harness.find_placeholders(text) == [], path
        assert "{{" not in text, path
        assert "stats-only" not in text, path


def test_templates_never_show_a_header_shaped_line():
    for path in template_files():
        for line in path.read_text(encoding="utf-8").split("\n"):
            assert not line.strip().startswith(harness.HEADER_PREFIX), path


# ----- T3a-T3c: hygiene -----


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_t3a_forbidden_terms_and_home_paths(profile, runtimes):
    for path, text in render_all(profile, runtimes).items():
        assert forbidden_hits(text) == [], path
    for path in template_files():
        assert forbidden_hits(path.read_text(encoding="utf-8")) == [], path


def test_t3a_t3b_planted_defects_are_caught():
    clean = render_all("core")[".claude/agents/mypkg-gates.md"]
    assert forbidden_hits(clean) == []
    assert forbidden_hits(clean + "\nUses lavaan for checks.\n") != []
    assert forbidden_hits(clean + "\nSee /Users/someone/project.\n") != []
    assert forbidden_hits(clean + "\nSee ~/projects/x.\n") != []
    assert forbidden_hits(clean + "\nRun scripts/check-local.sh now.\n") != []


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_t3c_skills_under_500_lines(profile, runtimes):
    for path, text in render_all(profile, runtimes).items():
        if is_markdown_skill(path):
            assert len(text.split("\n")) < 500, path


def test_t3c_size_check_can_fail():
    text = render_all("core")[".claude/skills/mypkg-orchestrator/SKILL.md"]
    assert len(text.split("\n")) < 500
    assert len((text + "x\n" * 500).split("\n")) >= 500


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_frontmatter_has_name_and_description(profile, runtimes):
    for path, text in render_all(profile, runtimes).items():
        if path in ("CLAUDE.md", "AGENTS.md") or path.endswith("tools.md"):
            continue
        fields = frontmatter(text)
        assert fields.get("name"), path
        assert fields.get("description"), path
        stem = path.removesuffix("/SKILL.md").rsplit("/", 1)[-1].removesuffix(".md")
        assert fields["name"] == stem, path


def test_tools_reference_has_no_frontmatter_and_header_on_line_one():
    for runtime, prefix in (("claude", ".claude"), ("codex", ".agents")):
        text = render_all("core")[f"{prefix}/skills/mypkg-orchestrator/references/tools.md"]
        assert text.split("\n")[0].startswith(harness.HEADER_PREFIX)
        assert not text.startswith("---")


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_orchestrator_description_is_an_entry_point_with_triggers(profile, runtimes):
    rendered = render_all(profile, runtimes)
    for path, text in rendered.items():
        if not path.endswith("-orchestrator/SKILL.md"):
            continue
        description = frontmatter(text)["description"]
        assert description.startswith("Entry point for"), path
        for phrase in ("next task", "re-run", "redo the gates", "improve the PR"):
            assert phrase in description, (path, phrase)
    # the check can fail
    assert not "Runs the pipeline for x".startswith("Entry point for")


# ----- runtime copies -----


@pytest.mark.parametrize("profile", PROFILES)
def test_runtime_copies_are_clean_and_do_not_drift(profile):
    rendered = render_all(profile)
    for path, text in rendered.items():
        runtime = "claude" if path.startswith(".claude/") or path == "CLAUDE.md" else "codex"
        assert harness.check_runtime_blocks(text, runtime) == [], path
        other = "codex" if runtime == "claude" else "claude"
        assert f"{other}-only:" not in text.replace(f"{runtime}-only:", ""), path
        if runtime == "codex":
            assert ".claude/" not in text, path
        else:
            assert ".agents/" not in text, path
            assert "Stage prompts (Codex)" not in text, path
    for suffix in ("-orchestrator/SKILL.md", "-orchestrator/references/tools.md"):
        claude = rendered[f".claude/skills/mypkg{suffix}"]
        codex = rendered[f".agents/skills/mypkg{suffix}"]
        assert harness.strip_blocks(claude) == harness.strip_blocks(codex), suffix
    # a planted drift is caught
    claude = rendered[".claude/skills/mypkg-orchestrator/SKILL.md"]
    drifted = claude.replace("Never merge", "Always merge")
    assert drifted != claude
    codex = rendered[".agents/skills/mypkg-orchestrator/SKILL.md"]
    assert harness.strip_blocks(drifted) != harness.strip_blocks(codex)


def test_codex_orchestrator_embeds_stage_prompts_and_claude_names_agents():
    rendered = render_all("core")
    claude = rendered[".claude/skills/mypkg-orchestrator/SKILL.md"]
    codex = rendered[".agents/skills/mypkg-orchestrator/SKILL.md"]
    assert "Stage prompts (Codex)" in codex
    assert "mypkg-implementer" in claude and "mypkg-gates" in claude and "mypkg-docs" in claude
    assert "mypkg-implementer" not in codex and "mypkg-gates" not in codex


def test_push_rule_follows_each_runtimes_authority():
    rendered = render_all("core", push_claude="standing", push_codex="ask")
    claude = rendered[".claude/skills/mypkg-orchestrator/SKILL.md"]
    codex = rendered[".agents/skills/mypkg-orchestrator/SKILL.md"]
    assert harness.PUSH_RULES["standing"].replace("{base_branch}", "dev") in claude
    assert harness.PUSH_RULES["ask"] in codex
    assert harness.PUSH_RULES["ask"] not in claude
    assert harness.PUSH_RULES["standing"].replace("{base_branch}", "dev") not in codex
    flipped = render_all("core", push_claude="ask", push_codex="standing")
    assert harness.PUSH_RULES["ask"] in flipped[".claude/skills/mypkg-orchestrator/SKILL.md"]


# ----- T4a-T4d: profiles and markdownlint -----


def test_t4a_core_has_no_oracle_files_or_qa_stage():
    rendered = render_all("core")
    assert not any("oracle" in path for path in rendered)
    for path, text in rendered.items():
        assert "qa.md" not in text, path
        assert "oracle" not in text.lower(), path
        assert "independent QA" not in text, path
    # the stats render does have them (the assertions can fail)
    if STATS:
        stats = render_all("stats")
        assert any("oracle" in path for path in stats)
        assert "qa.md" in stats[".claude/skills/mypkg-orchestrator/SKILL.md"]


@needs_stats
def test_t4b_stats_staleness_table_has_the_qa_row_and_core_does_not():
    row = re.compile(r"^\| `qa\.md` \|", re.MULTILINE)
    for runtime_path in (".claude/skills/mypkg-orchestrator/SKILL.md", ".agents/skills/mypkg-orchestrator/SKILL.md"):
        stats = render_all("stats")[runtime_path]
        core = render_all("core")[runtime_path]
        assert row.search(stats)
        assert not row.search(core)
        # a stats render with the row deleted is detected
        damaged = row.sub("| `removed.md` |", stats)
        assert not row.search(damaged)
    for name in ("implementer.md", "gates.md", "docs.md"):
        assert re.search(rf"^\| `{re.escape(name)}` \|", core, re.MULTILINE)


def test_stale_code_and_roxygen_rule_are_rendered():
    orchestrator = render_all("core", stale_code=["R/", "inst/extdata", "a|b"])[".claude/skills/mypkg-orchestrator/SKILL.md"]
    assert "`inst/extdata`" in orchestrator
    assert r"`a\|b`" in orchestrator
    assert "`#'`" in orchestrator
    off = render_all("core", ignore_roxygen_lines=False)[".claude/skills/mypkg-orchestrator/SKILL.md"]
    assert off != render_all("core")[".claude/skills/mypkg-orchestrator/SKILL.md"]


@needs_stats
def test_t4c_oracle_qa_refuses_pass_without_a_declared_check():
    sentence = next(
        s
        for entry in harness.load_manifest()["contract"]
        if entry["template"] == "oracle-qa"
        for section in entry["sections"]
        for s in section["sentences"]
        if "Refuse" in s
    ).replace("{slug}", "mypkg")
    text = render_all("stats")[".claude/agents/mypkg-oracle-qa.md"]
    assert text.count(sentence + "\n") == 1
    assert "`## Checks`" in text
    assert harness.SENTINEL in render_all("stats")[".claude/skills/mypkg-oracle-check/SKILL.md"]
    assert harness.check_contract(text, "oracle-qa", "stats", "mypkg") == []
    broken = text.replace(sentence + "\n", "")
    assert harness.check_contract(broken, "oracle-qa", "stats", "mypkg") != []


@needs_stats
def test_oracle_check_stub_declares_no_check_yet():
    slot = render_all("stats")[".claude/skills/mypkg-oracle-check/SKILL.md"]
    assert "\n## Checks\n" in slot
    items = [line for line in slot.split("## Checks", 1)[1].split("\n") if line.startswith("- ")]
    assert items and all(harness.SENTINEL in item for item in items)


def lint(tmp_path: Path, files: dict[str, str]) -> subprocess.CompletedProcess[str]:
    config = tmp_path / "lint.json"
    config.write_text(json.dumps(LINT_CONFIG), encoding="utf-8")
    paths = []
    for index, (name, text) in enumerate(sorted(files.items())):
        target = tmp_path / f"f{index}-{re.sub(r'[^A-Za-z0-9.]+', '-', name).strip('-')}"
        target.write_text(text, encoding="utf-8")
        paths.append(str(target))
    return subprocess.run(
        [MARKDOWNLINT, "--config", str(config), *paths], capture_output=True, text=True, check=False, cwd=tmp_path
    )


@pytest.mark.skipif(MARKDOWNLINT is None, reason="markdownlint binary not installed")
@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_t4d_every_render_is_markdownlint_clean(tmp_path, profile, runtimes):
    rendered = render_all(profile, runtimes)
    result = lint(tmp_path, rendered)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(MARKDOWNLINT is None, reason="markdownlint binary not installed")
def test_t4d_a_fence_without_blank_lines_fails_the_lint(tmp_path):
    clean = render_all("core")[".claude/agents/mypkg-gates.md"]
    assert lint(tmp_path, {"clean.md": clean}).returncode == 0
    broken = clean.rstrip("\n") + "\n\nText\n```\ncode\n```\nMore text\n"
    assert lint(tmp_path, {"broken.md": broken}).returncode != 0


# ----- contract sentence manifest -----


@pytest.mark.parametrize(("profile", "runtimes"), MATRIX)
def test_every_canonical_sentence_is_in_every_render(profile, runtimes):
    manifest = harness.load_manifest()
    by_path = {p["path"]: p for p in harness.expected_paths(profile, runtimes, "mypkg")}
    seen_templates = set()
    for path, text in render_all(profile, runtimes).items():
        entry = by_path[path]
        problems = harness.check_contract(text, entry["template"], profile, "mypkg")
        assert problems == [], (path, problems)
        if any(item["template"] == entry["template"] for item in manifest["contract"]):
            seen_templates.add(entry["template"])
    expected = {"orchestrator", "implementer", "gates", "docs", "pointer"} | ({"oracle-qa"} if profile == "stats" else set())
    assert seen_templates == expected


def test_manifest_sentences_are_whole_single_lines():
    for item in harness.load_manifest()["contract"]:
        for section in item["sections"]:
            assert section["sentences"], (item["template"], section["heading"])
            for sentence in section["sentences"]:
                assert sentence == sentence.strip() and "\n" not in sentence
                assert not sentence.startswith(("- ", "* ", "|", ">", "#"))


def _orchestrator(profile: str = "core") -> str:
    return render_all(profile)[".claude/skills/mypkg-orchestrator/SKILL.md"]


def _first_sentence(template: str, heading: str) -> str:
    for item in harness.load_manifest()["contract"]:
        if item["template"] == template:
            for section in item["sections"]:
                if section["heading"] == heading:
                    return section["sentences"][0].replace("{slug}", "mypkg")
    raise AssertionError((template, heading))


def _planted_defects(profile: str, heading: str) -> None:
    text = _orchestrator(profile)
    sentence = _first_sentence("orchestrator", heading)
    assert harness.check_contract(text, "orchestrator", profile, "mypkg") == []
    assert text.count(sentence + "\n") == 1
    variants = {
        "deleted": text.replace(sentence + "\n", ""),
        "reworded": text.replace(sentence, sentence.replace(" the ", " a ", 1) + " Not."),
        "duplicated": text.replace(sentence + "\n", sentence + "\n\n" + sentence + "\n"),
        "commented out": text.replace(sentence + "\n", f"<!--\n{sentence}\n-->\n"),
        "in a code fence": text.replace(sentence + "\n", f"```text\n{sentence}\n```\n"),
        "as a list item": text.replace(sentence + "\n", f"- {sentence}\n"),
    }
    for name, damaged in variants.items():
        assert damaged != text, name
        assert harness.check_contract(damaged, "orchestrator", profile, "mypkg"), name


@pytest.mark.parametrize("heading", ["Phase 0: intake and triage", "Report contract", "Phase 5: integrate"])
def test_contract_check_catches_planted_defects(heading):
    _planted_defects("core", heading)


@needs_stats
def test_contract_check_catches_planted_defects_in_the_qa_phase():
    _planted_defects("stats", "Phase 2b: independent QA")


def test_contract_check_catches_wrong_section_and_order():
    text = _orchestrator()
    contract = _first_sentence("orchestrator", "Report contract")
    assert harness.check_contract(text, "orchestrator", "core", "mypkg") == []
    # moving the sentence under another heading breaks both sections
    moved = text.replace(contract + "\n", "")
    moved = moved.replace("## Error handling\n", "## Error handling\n\n" + contract + "\n", 1)
    assert harness.check_contract(moved, "orchestrator", "core", "mypkg")
    # swapping the two Source/Verdict lines is an order error
    lines = text.split("\n")
    first = lines.index(contract)
    second = first + 1
    while lines[second] == "":
        second += 1
    lines[first], lines[second] = lines[second], lines[first]
    assert harness.check_contract("\n".join(lines), "orchestrator", "core", "mypkg")


def test_core_profile_does_not_require_stats_sections():
    core = _orchestrator("core")
    assert harness.check_contract(core, "orchestrator", "core", "mypkg") == []
    if STATS:
        assert any("Phase 2b" in problem for problem in harness.check_contract(core, "orchestrator", "stats", "mypkg"))


def test_check_contract_ignores_sentence_in_fence_and_comment_when_real_one_exists():
    text = _orchestrator()
    sentence = _first_sentence("orchestrator", "Report contract")
    extra = text.replace(sentence + "\n", sentence + "\n\n```text\n" + sentence + "\n```\n", 1)
    assert harness.check_contract(extra, "orchestrator", "core", "mypkg") == []


def test_pointer_region_has_directive_authority_and_table():
    rendered = render_all("core")
    for path in ("CLAUDE.md", "AGENTS.md"):
        text = rendered[path]
        region, error = harness.parse_region(text)
        assert error is None and region is not None
        assert "Entry point (advisory)" in text
        assert "mypkg-orchestrator" in text
        assert region.table_interior.strip() != ""
        assert region.table_interior.count("\n") <= 2


# ----- parameters -----


def test_render_harness_rejects_bad_parameters():
    assert render_all("core")
    missing = {k: v for k, v in PARAMS.items() if k != "workspace"}
    with pytest.raises(ValueError, match="workspace"):
        harness.render_harness("core", ("claude",), missing)
    with pytest.raises(ValueError):
        render_all("core", plan_dir="a{{rforge:slug}}")
    with pytest.raises(ValueError):
        render_all("core", command_test="echo `date`")
    with pytest.raises(ValueError):
        render_all("core", push_claude="always")
    with pytest.raises(ValueError):
        harness.render_harness("nope", ("claude",), PARAMS)
    with pytest.raises(ValueError):
        harness.render_harness("core", (), PARAMS)


@needs_stats
def test_params_from_config_round_trip():
    cfg, findings = harness.parse_harness_block("harness:\n  profile: stats\n  runtimes: [claude]\n  push_authority:\n    claude: standing\n")
    assert findings == [] and cfg is not None
    params = harness.params_from_config(cfg, "mypkg")
    rendered = harness.render_harness(cfg.profile, cfg.runtimes, params)
    assert ".claude/agents/mypkg-oracle-qa.md" in rendered
    assert not any(path.startswith(".agents/") for path in rendered)


# ----- conditional (profile) blocks -----


def test_profile_blocks_keep_for_stats_and_drop_for_core():
    text = "a\n\n<!-- stats-only:start -->\nS\n<!-- stats-only:end -->\n\nb\n"
    assert harness.render_profile_blocks(text, "stats") == "a\n\nS\n\nb\n"
    assert harness.render_profile_blocks(text, "core") == "a\n\nb\n"
    inline = "| a |\n<!-- stats-only:start -->\n| S |\n<!-- stats-only:end -->\n| b |\n"
    assert harness.render_profile_blocks(inline, "core") == "| a |\n| b |\n"
    assert harness.render_profile_blocks(inline, "stats") == "| a |\n| S |\n| b |\n"
    assert harness.render_profile_blocks("plain\n", "core") == "plain\n"


@pytest.mark.parametrize(
    "bad",
    [
        "<!-- stats-only:start -->\nx\n",
        "x\n<!-- stats-only:end -->\n",
        "<!-- stats-only:start -->\n<!-- stats-only:start -->\n<!-- stats-only:end -->\n<!-- stats-only:end -->\n",
    ],
)
def test_profile_blocks_reject_unbalanced_markers(bad):
    with pytest.raises(ValueError):
        harness.render_profile_blocks(bad, "core")
    assert harness.render_profile_blocks("<!-- stats-only:start -->\nx\n<!-- stats-only:end -->\n", "core") == ""


def test_profile_blocks_leave_runtime_blocks_alone():
    text = "<!-- claude-only:start -->\nc\n<!-- claude-only:end -->\n<!-- stats-only:start -->\nS\n<!-- stats-only:end -->\n"
    assert harness.render_profile_blocks(text, "stats") == "<!-- claude-only:start -->\nc\n<!-- claude-only:end -->\nS\n"
    with pytest.raises(ValueError):
        harness.render_profile_blocks("x", "other")


# ----- packaging -----


def test_templates_ship_with_the_package():
    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    assert "lib/" in package["files"]
    assert (TEMPLATES / "manifest.json").is_file()
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", "lib/harness_templates/manifest.json"], cwd=ROOT, check=False
    )
    assert ignored.returncode == 1  # exit 1 means "not ignored"


def test_stats_profile_is_shipped():
    assert STATS
    ids = {entry["id"] for entry in harness.load_manifest()["files"]}
    assert {"oracle-qa", "oracle-check"} <= ids
