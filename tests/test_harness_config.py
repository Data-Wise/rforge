"""Tests for the strict `harness:` block reader in lib/harness.py (T1).

Rows C1-C9 of PLAN-r-package-harness-2026-12-06.md. Every planted-defect case is
paired with a clean-input assertion in the same test, so a reader that rejects
everything (or accepts everything) fails.
"""

from __future__ import annotations

import dataclasses
import os
import sys
from pathlib import Path

import pytest

from lib import harness

FIXTURES = Path(__file__).parent / "fixtures" / "harness" / "rforge-yaml"

VALID = """\
harness:
  profile: core
  runtimes: [claude, codex]
  base_branch: dev
  plan_dir: planning
  workspace: _agents_workspace
  commands:
    test: "Rscript -e 'devtools::test()'"
    check: "R CMD check --as-cran <tarball>"
    lint: "Rscript -e 'lintr::lint_package()'"
  stale:
    code: [R/, src/, data/, tests/, DESCRIPTION, NAMESPACE]
    ignore_roxygen_lines: true
  push_authority:
    claude: ask
    codex: ask
"""


def _parse(text: str):
    return harness.parse_harness_block(text)


def _ids(findings: list[dict]) -> list[str]:
    return [f["id"] for f in findings]


def _only_error(text: str) -> dict:
    cfg, findings = _parse(text)
    assert cfg is None, "a defective block must not yield a config"
    assert len(findings) == 1, findings
    finding = findings[0]
    assert finding["id"] == "block-missing"
    assert finding["severity"] == "error"
    assert finding["path"] == ".rforge.yaml"
    return finding


def _replace(old: str, new: str, text: str = VALID) -> str:
    assert old in text, f"fixture drift: {old!r} not in the clean block"
    return text.replace(old, new, 1)


# ───────────────────────── clean input and defaults ─────────────────────────


def test_clean_block_parses_to_typed_config():
    cfg, findings = _parse(VALID)
    assert findings == []
    assert isinstance(cfg, harness.HarnessConfig)
    assert cfg.profile == "core"
    assert cfg.runtimes == ("claude", "codex")
    assert cfg.base_branch == "dev"
    assert cfg.plan_dir == "planning"
    assert cfg.workspace == "_agents_workspace"
    assert cfg.command_test == "Rscript -e 'devtools::test()'"
    assert cfg.command_check == "R CMD check --as-cran <tarball>"
    assert cfg.command_lint == "Rscript -e 'lintr::lint_package()'"
    assert cfg.stale_code == ("R/", "src/", "data/", "tests/", "DESCRIPTION", "NAMESPACE")
    assert cfg.ignore_roxygen_lines is True
    assert cfg.push_authority == {"claude": "ask", "codex": "ask"}


def test_config_is_frozen_and_hashable():
    cfg, _ = _parse(VALID)
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.profile = "stats"  # type: ignore[misc]
    assert isinstance(hash(cfg), int)


def test_missing_keys_take_the_spec_defaults():
    cfg, findings = _parse("harness:\n  profile: stats\n")
    assert findings == []
    assert cfg is not None
    assert cfg.profile == "stats"
    assert cfg.runtimes == ("claude", "codex")
    assert cfg.base_branch == "dev"
    assert cfg.plan_dir == "planning"
    assert cfg.workspace == "_agents_workspace"
    assert cfg.command_test == "Rscript -e 'devtools::test()'"
    assert cfg.stale_code == ("R/", "src/", "data/", "tests/", "DESCRIPTION", "NAMESPACE")
    assert cfg.ignore_roxygen_lines is True
    assert cfg.push_authority == {"claude": "ask", "codex": "ask"}


def test_default_config_matches_spec_defaults():
    cfg = harness.HarnessConfig()
    assert cfg.profile == "core"
    assert cfg.push_authority == {"claude": "ask", "codex": "ask"}
    nested = cfg.to_dict()
    assert nested["commands"]["lint"] == "Rscript -e 'lintr::lint_package()'"
    assert nested["stale"]["ignore_roxygen_lines"] is True


def test_empty_block_is_an_error_not_defaults():
    finding = _only_error("harness:\n")
    assert "harness" in finding["message"]


# ───────────────────────── C1, C2, C4: value validation ─────────────────────────


def test_c1_unknown_profile():
    assert _parse(_replace("profile: core", "profile: stats"))[1] == []
    finding = _only_error(_replace("profile: core", "profile: fancy"))
    assert "harness.profile" in finding["message"]


def test_c2_block_style_push_authority_enum_is_not_a_syntax_error():
    clean = _parse(_replace("    claude: ask", "    claude: standing"))
    assert clean[1] == []
    assert clean[0].push_authority["claude"] == "standing"
    finding = _only_error(_replace("    claude: ask", "    claude: always"))
    assert "harness.push_authority.claude" in finding["message"]
    assert "syntax" not in finding["message"].lower()


def test_c4_unknown_runtime():
    assert _parse(_replace("[claude, codex]", "[codex]"))[1] == []
    finding = _only_error(_replace("[claude, codex]", "[claude, gemini]"))
    assert "harness.runtimes" in finding["message"]


@pytest.mark.parametrize("value", ["[]", "[claude, claude]"])
def test_runtimes_must_be_nonempty_and_unique(value):
    finding = _only_error(_replace("[claude, codex]", value))
    assert "harness.runtimes" in finding["message"]


def test_unknown_key_in_block_is_rejected_not_ignored():
    finding = _only_error(_replace("  profile: core", "  profiel: core"))
    assert "profiel" in finding["message"]
    nested = _only_error(_replace("    test:", "    tset:"))
    assert "tset" in nested["message"]


def test_several_validation_errors_are_all_reported():
    text = _replace("profile: core", "profile: fancy")
    text = _replace("    claude: ask", "    claude: always", text)
    cfg, findings = _parse(text)
    assert cfg is None
    assert len(findings) == 2
    joined = " ".join(f["message"] for f in findings)
    assert "harness.profile" in joined and "harness.push_authority.claude" in joined


def test_wrong_shape_values_name_the_field():
    finding = _only_error(_replace("  base_branch: dev", "  base_branch: [dev]"))
    assert "harness.base_branch" in finding["message"]
    finding = _only_error(_replace("    ignore_roxygen_lines: true", "    ignore_roxygen_lines: maybe"))
    assert "harness.stale.ignore_roxygen_lines" in finding["message"]
    finding = _only_error(_replace("  runtimes: [claude, codex]", "  runtimes: claude"))
    assert "harness.runtimes" in finding["message"]
    finding = _only_error(_replace('    test: "Rscript -e \'devtools::test()\'"', '    test: ""'))
    assert "harness.commands.test" in finding["message"]


# ───────────────────────── C3: path validation ─────────────────────────


@pytest.mark.parametrize(
    "old,new,field",
    [
        ("plan_dir: planning", "plan_dir: /abs/path", "harness.plan_dir"),
        ("plan_dir: planning", "plan_dir: ../x", "harness.plan_dir"),
        ("plan_dir: planning", "plan_dir: a/../../x", "harness.plan_dir"),
        ("plan_dir: planning", 'plan_dir: "~/plans"', "harness.plan_dir"),
        ("plan_dir: planning", 'plan_dir: "C:\\\\plans"', "harness.plan_dir"),
        ("workspace: _agents_workspace", "workspace: /var/tmp/ws", "harness.workspace"),
        ("workspace: _agents_workspace", "workspace: ..", "harness.workspace"),
        ("[R/, src/, data/, tests/, DESCRIPTION, NAMESPACE]", "[R/, ../outside]", "harness.stale.code"),
        ("[R/, src/, data/, tests/, DESCRIPTION, NAMESPACE]", "[/etc]", "harness.stale.code"),
    ],
)
def test_c3_paths_that_escape_the_package_are_rejected(old, new, field):
    finding = _only_error(_replace(old, new))
    assert field in finding["message"]


def test_c3_clean_paths_including_dotdot_inside_a_name():
    cfg, findings = _parse(_replace("plan_dir: planning", "plan_dir: a..b/plans"))
    assert findings == []
    assert cfg.plan_dir == "a..b/plans"
    cfg, findings = _parse(_replace("plan_dir: planning", "plan_dir: docs/plans"))
    assert findings == [] and cfg.plan_dir == "docs/plans"


# ───────────────────────── C5: absent block, legacy ─────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        "",
        "site:\n  url: https://example.org\n",
        "# harness: commented out\nsite:\n  harness:\n    profile: fancy\n",
        "manifest:\n  - pkg\n",
    ],
)
def test_c5_absent_block_is_none_and_not_an_error(text):
    assert _parse(text) == (None, [])


def test_c5_read_config_absent_file_and_absent_block(tmp_path):
    assert harness.read_harness_config(tmp_path) == (None, [])
    (tmp_path / ".rforge.yaml").write_text("site:\n  url: x\n", encoding="utf-8")
    assert harness.read_harness_config(tmp_path) == (None, [])
    (tmp_path / ".rforge.yaml").write_text(VALID, encoding="utf-8")
    cfg, findings = harness.read_harness_config(str(tmp_path))
    assert findings == [] and cfg is not None and cfg.profile == "core"


# ───────────────────────── C6: reader against PyYAML ─────────────────────────


def _config_from_yaml(data: dict) -> dict:
    """Merge a PyYAML `harness:` mapping over the defaults, in the nested block shape."""
    base = harness.HarnessConfig().to_dict()
    merged: dict = {}
    for key, default in base.items():
        value = data.get(key, default)
        if isinstance(default, dict):
            value = {k: data.get(key, {}).get(k, v) for k, v in default.items()}
        merged[key] = value
    return merged


@pytest.mark.parametrize("name", ["full.yaml", "quoted-and-block-lists.yaml", "minimal.yaml"])
def test_c6_reader_agrees_with_pyyaml(name):
    yaml = pytest.importorskip("yaml")
    text = (FIXTURES / name).read_text(encoding="utf-8")
    cfg, findings = _parse(text)
    assert findings == [] and cfg is not None
    expected = _config_from_yaml(yaml.safe_load(text)["harness"])
    assert cfg.to_dict() == expected


def test_c6_fixtures_cover_the_three_syntaxes():
    full = _parse((FIXTURES / "full.yaml").read_text(encoding="utf-8"))[0]
    quoted = _parse((FIXTURES / "quoted-and-block-lists.yaml").read_text(encoding="utf-8"))[0]
    assert full.stale_code[0] == "R/"  # flow list
    assert quoted.runtimes == ("claude",)  # block list under an indented dash
    assert quoted.stale_code == ("R/", "src/", "DESCRIPTION")  # same-indent block list
    assert quoted.base_branch == "release: next # not a comment"  # quoted colon-space and hash
    assert quoted.command_test.endswith("# still: inside quotes")
    assert quoted.ignore_roxygen_lines is False


def test_c6_comments_blank_lines_and_crlf():
    text = VALID.replace("  profile: core", "\n  # a comment\n  profile: core  # trailing\n")
    cfg, findings = _parse(text)
    assert findings == [] and cfg.profile == "core"
    cfg, findings = _parse(VALID.replace("\n", "\r\n"))
    assert findings == [] and cfg.profile == "core"


def test_c6_bare_scalar_with_hash_but_no_space_is_kept():
    cfg, findings = _parse(_replace("base_branch: dev", "base_branch: feat#1"))
    assert findings == [] and cfg.base_branch == "feat#1"


def test_c6_double_quoted_escapes_are_decoded():
    text = _replace('"R CMD check --as-cran <tarball>"', '"R CMD \\"check\\" \\\\ \\u0041"')
    cfg, findings = _parse(text)
    assert findings == []
    assert cfg.command_check == 'R CMD "check" \\ A'


# ───────────────────────── C7: unsupported syntax ─────────────────────────


@pytest.mark.parametrize(
    "mutate,keyword",
    [
        (lambda t: t.replace("  base_branch: dev", "\tbase_branch: dev"), "tab"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: &b dev"), "anchor"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: *b"), "alias"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: !!str dev"), "tag"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: dev\n  base_branch: main"), "duplicate"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: dev\n    continued"), "indent"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: |\n    dev"), "block scalar"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: 'dev'"), "single"),
        (lambda t: t.replace("  base_branch: dev", '  base_branch: "dev'), "unterminated"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: a: b"), "colon"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: {a: b}"), "flow"),
        (lambda t: t.replace("  base_branch: dev", "  base_branch: null"), "null"),
        (lambda t: t.replace("  base_branch: dev", "  <<: *defaults"), "key"),
        (lambda t: t + "harness:\n  profile: stats\n", "duplicate"),
        (lambda t: t.replace("harness:", "harness: {profile: core}", 1), "inline"),
        (lambda t: t.replace("harness:", '"harness":', 1), "quoted"),
        (lambda t: t.replace("    test:", "    - test:"), "colon"),
        (lambda t: t.replace("  profile: core", "  - core"), "list"),
        (lambda t: t.replace("[claude, codex]", "[claude, [codex]]"), "flow"),
        (lambda t: t.replace("[claude, codex]", "[claude, codex"), "flow"),
        (lambda t: t.replace("[claude, codex]", "[claude, &x codex]"), "anchor"),
        (lambda t: "\ufeff" + t, "byte-order mark"),
    ],
)
def test_c7_unsupported_syntax_is_an_error_never_a_silent_skip(mutate, keyword):
    assert _parse(VALID)[1] == []
    finding = _only_error(mutate(VALID))
    assert keyword in finding["message"].lower(), finding["message"]


def test_c7_odd_indentation_and_key_nesting_errors():
    finding = _only_error(_replace("  base_branch: dev", "   base_branch: dev"))
    assert "indent" in finding["message"].lower()
    finding = _only_error("harness:\nprofile: core\n")
    assert finding["id"] == "block-missing"


def test_c7_tabs_and_anchors_outside_the_block_are_opaque():
    text = "site:\n\turl: x\n  anchor: &a 1\n  ref: *a\n  dup: 1\n  dup: 2\n" + VALID
    cfg, findings = _parse(text)
    assert findings == [] and cfg.profile == "core"


def test_c7_bom_without_a_harness_block_is_not_ours_to_reject():
    assert _parse("\ufeffsite:\n  url: x\n") == (None, [])


def test_c7_anchor_chars_inside_quotes_are_literal():
    cfg, findings = _parse(_replace('"R CMD check --as-cran <tarball>"', '"a && b | !c *d &e"'))
    assert findings == [] and cfg.command_check == "a && b | !c *d &e"


# ───────────────────────── C8: values rendered into prompts ─────────────────────────


@pytest.mark.parametrize(
    "bad",
    [
        '"x <!-- y"',
        '"x --> y"',
        '"{{x}}"',
        '"{{rforge:pkg}}"',
        '"a\\nb"',
        '"a\\tb"',
        '"a\\x07b"',
        '"a\\u2028b"',
        '"a\\u202eb"',
        '"a\\ud800b"',
        "{{x}}",
        "a<!--b",
    ],
)
def test_c8_values_with_prompt_hazards_are_rejected(bad):
    clean = _parse(_replace('"R CMD check --as-cran <tarball>"', '"x y"'))
    assert clean[1] == []
    finding = _only_error(_replace('"R CMD check --as-cran <tarball>"', bad))
    assert "harness.commands.check" in finding["message"]


def test_c8_hazards_in_list_items_and_every_scalar():
    finding = _only_error(_replace("[claude, codex]", '["claude", "co{{dex"]'))
    assert "harness.runtimes" in finding["message"]
    finding = _only_error(_replace("DESCRIPTION", '"a\\nb"'))
    assert "harness.stale.code" in finding["message"]
    finding = _only_error(_replace("  workspace: _agents_workspace", "  workspace: a<!--b"))
    assert "harness.workspace" in finding["message"]


def test_c8_literal_control_character_is_rejected():
    finding = _only_error(_replace("base_branch: dev", "base_branch: de\x07v"))
    assert "harness.base_branch" in finding["message"] or "control" in finding["message"].lower()


# ───────────────────────── C9: other blocks untouched ─────────────────────────


def test_c9_other_top_level_blocks_are_skipped_around_the_harness_block():
    text = (
        "site:\n  url: https://x.example\n  allowlist: [a, b]\n"
        "docs:\n  allowlist: [NEWS.md]\n"
        + VALID
        + "manifest:\n  - pkgA\n  - pkgB\n"
    )
    cfg, findings = _parse(text)
    assert findings == []
    assert cfg == _parse(VALID)[0]


def test_c9_nested_harness_key_under_another_block_is_not_the_block():
    cfg, findings = _parse("site:\n  harness:\n    profile: fancy\n")
    assert (cfg, findings) == (None, [])


def test_c9_fixture_with_surrounding_blocks_parses_and_reads_from_disk(tmp_path):
    (tmp_path / ".rforge.yaml").write_bytes((FIXTURES / "full.yaml").read_bytes())
    cfg, findings = harness.read_harness_config(tmp_path)
    assert findings == []
    assert cfg.profile == "stats"
    assert cfg.push_authority == {"claude": "ask", "codex": "standing"}


# ───────────────────────── never raises, never leaks paths ─────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        "harness:\n  :\n",
        "harness:\n  - a\n",
        "harness:\n  profile\n",
        "harness:\n  profile:\n",
        "harness:\n  commands:\n    test:\n",
        "harness:\n  runtimes: [\n",
        'harness:\n  profile: "\\q"\n',
        "harness:\n  profile: core\n  stale:\n    code: {a}\n",
        "harness:\n\x00\n",
        "harness:\n  profile: core\n  profile: core\n",
    ],
)
def test_garbage_never_raises_and_yields_errors(text):
    cfg, findings = _parse(text)
    assert cfg is None
    assert findings and all(f["id"] == "block-missing" for f in findings)
    assert all(f["path"] == ".rforge.yaml" for f in findings)


def test_findings_never_contain_absolute_paths(tmp_path):
    (tmp_path / ".rforge.yaml").write_text("harness:\n  profile: fancy\n", encoding="utf-8")
    _, findings = harness.read_harness_config(tmp_path)
    assert findings and str(tmp_path) not in " ".join(f["message"] + f["path"] for f in findings)


# ───────────────────────── read_harness_config I/O ─────────────────────────


def test_read_config_non_utf8_is_a_finding_not_a_crash(tmp_path):
    (tmp_path / ".rforge.yaml").write_bytes(b"harness:\n  profile: \xff\xfe\n")
    cfg, findings = harness.read_harness_config(tmp_path)
    assert cfg is None
    assert [f["id"] for f in findings] == ["config-unreadable"]
    assert findings[0]["path"] == ".rforge.yaml"


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0), reason="needs mode bits")
def test_read_config_unreadable_file_is_a_finding(tmp_path):
    target = tmp_path / ".rforge.yaml"
    target.write_text(VALID, encoding="utf-8")
    target.chmod(0)
    try:
        cfg, findings = harness.read_harness_config(tmp_path)
    finally:
        target.chmod(0o644)
    assert cfg is None
    assert [f["id"] for f in findings] == ["config-unreadable"]


def test_read_config_directory_in_place_of_file(tmp_path):
    (tmp_path / ".rforge.yaml").mkdir()
    cfg, findings = harness.read_harness_config(tmp_path)
    assert cfg is None and [f["id"] for f in findings] == ["config-unreadable"]


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_read_config_refuses_a_symlink_that_escapes_the_package(tmp_path):
    outside = tmp_path / "outside.yaml"
    outside.write_text(VALID, encoding="utf-8")
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / ".rforge.yaml").symlink_to(outside)
    cfg, findings = harness.read_harness_config(pkg)
    assert cfg is None
    assert [f["id"] for f in findings] == ["config-unreadable"]
    assert str(tmp_path) not in findings[0]["message"]


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks")
def test_read_config_follows_a_symlink_that_stays_inside_the_package(tmp_path):
    (tmp_path / "real.yaml").write_text(VALID, encoding="utf-8")
    (tmp_path / ".rforge.yaml").symlink_to(tmp_path / "real.yaml")
    cfg, findings = harness.read_harness_config(tmp_path)
    assert findings == [] and cfg.profile == "core"


# ───────────────────────── round 5: tab-separated key and tabs on blank/comment lines ─────────────────────────


def test_tab_before_colon_is_a_malformed_harness_key():
    cfg, findings = _parse("harness\t:\n  profile: core\n")
    assert cfg is None and [f["id"] for f in findings] == ["block-missing"]
    assert "tab" in findings[0]["message"].lower()


@pytest.mark.parametrize("filler", ["\t", "  \t", "\t# note"])
def test_tabs_on_blank_or_comment_lines_inside_the_block_are_rejected(filler):
    text = VALID.replace("  base_branch: dev", f"{filler}\n  base_branch: dev", 1)
    assert text != VALID
    cfg, findings = _parse(text)
    assert cfg is None and "tab" in findings[0]["message"].lower()
