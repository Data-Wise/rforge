"""Round 5 review fixes (Codex code review of PR A): regression tests, one group per finding."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import build

ROOT = Path(__file__).resolve().parent.parent


# ---- finding 1: the CI hardcoded-path grep ----


def test_ci_hardcoded_path_grep_is_clean():
    """Mirror `.github/workflows/ci.yml`: no `/Users/` or `/home/` under commands, agents, lib."""
    needles = ("/" + "Users" + "/", "/" + "home" + "/")
    hits = []
    for top in ("commands", "agents", "lib"):
        for path in sorted((ROOT / top).rglob("*")):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                if "CLAUDE_PLUGIN_ROOT" in line:
                    continue
                if any(needle in line for needle in needles):
                    hits.append(f"{path.relative_to(ROOT)}:{n}")
    assert hits == []


def test_home_detector_still_matches_home_paths():
    mac, linux = "/" + "Users" + "/bob/x", "/" + "home" + "/bob/x"
    for text in (mac, linux, "~/x", "C:\\" + "Users\\bob"):
        assert harness._HOME_RE.search(text), text


# ---- finding 4: strict CLI ----


def test_cli_misspelled_flag_exits_2(tmp_path):
    (tmp_path / "DESCRIPTION").write_text("Package: p\n", encoding="utf-8")
    proc = subprocess.run([sys.executable, "-m", "lib.harness", "review", str(tmp_path), "--fail-onn", "error"],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2 and "unrecognized" in proc.stderr


def test_cli_fail_on_none_still_works(tmp_path):
    build(tmp_path)
    assert harness.main(["review", str(tmp_path), "--fail-on", "none"]) == 0
    with pytest.raises(SystemExit) as exc:
        harness.main(["review", str(tmp_path), "--fail-onn", "error"])
    assert exc.value.code == 2


# ---- finding 7: the snapshot must be fully tracked (a global gitignore can hide AGENTS.md) ----


def test_snapshot_files_listed_in_source_md_are_tracked():
    snap = "tests/fixtures/harness/medfit-snapshot"
    tracked = set(subprocess.run(["git", "ls-files", snap], cwd=ROOT, capture_output=True, text=True,
                                 check=True).stdout.split("\n"))
    if len(tracked) <= 1:
        pytest.skip("not a git checkout")
    assert f"{snap}/AGENTS.md" in tracked
    source = (ROOT / snap / "SOURCE.md").read_text(encoding="utf-8")
    assert "`AGENTS.md`" in source
    on_disk = {str(p.relative_to(ROOT)) for p in (ROOT / snap).rglob("*") if p.is_file()}
    assert on_disk - tracked == set(), sorted(on_disk - tracked)


# ---- finding 8: rendered frontmatter must be valid YAML ----


def _frontmatter(text: str) -> str:
    assert text.startswith("---\n")
    return text.split("\n---\n", 1)[0][4:]


@pytest.mark.parametrize("profile", ["core", "stats"])
def test_rendered_frontmatter_parses_as_yaml(profile):
    yaml = pytest.importorskip("yaml")
    from tests.harness_review_helpers import PARAMS

    rendered = harness.render_harness(profile, ("claude", "codex"), dict(PARAMS))
    checked = 0
    for rel, text in rendered.items():
        if rel.endswith(".md") and "---\n" in text:
            data = yaml.safe_load(_frontmatter(text[text.index("---\n"):]))
            assert isinstance(data, dict) and data.get("description"), rel
            checked += 1
    assert checked >= 4


@pytest.mark.parametrize("bad", ["drafts: current", "a # b", 'a"b', "a'b", "[x]"])
def test_unsafe_plan_dir_is_rejected_at_config_and_render(bad):
    from tests.harness_review_helpers import PARAMS, block_text

    text = block_text().replace("  profile: core\n", f"  profile: core\n  plan_dir: {json_quote(bad)}\n")
    cfg, findings = harness.parse_harness_block(text)
    assert cfg is None and any("plan_dir" in f["message"] for f in findings)
    with pytest.raises(ValueError, match="plan_dir"):
        harness.render_harness("core", ("claude",), {**PARAMS, "plan_dir": bad})


def json_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


# ---- finding 6: the pointer table interior is opaque to every content check ----

from tests.harness_review_helpers import keys, read, write  # noqa: E402

TABLE_END = "<!-- rforge-harness:table:end -->"


@pytest.mark.parametrize("row", [
    "| <!-- rforge-harness: oops --> | x |",
    "| {{rforge:slug}} | x |",
    "| ~/notes | x |",
    "| <!-- rforge-harness:end --> | x |",
])
def test_r12_table_interior_is_not_inspected(tmp_path, row):
    build(tmp_path)
    base = keys(harness.review(tmp_path))
    text = read(tmp_path, "CLAUDE.md")
    write(tmp_path, "CLAUDE.md", text.replace(TABLE_END, row + "\n" + TABLE_END, 1))
    assert keys(harness.review(tmp_path)) == base
    assert harness.region_sha256(read(tmp_path, "CLAUDE.md")) == harness.region_sha256(text)


def test_placeholder_outside_the_table_is_still_an_error(tmp_path):
    build(tmp_path)
    text = read(tmp_path, "CLAUDE.md")
    write(tmp_path, "CLAUDE.md", harness.stamp_region(text.replace("Task state lives", "{{rforge:slug}} Task state lives", 1)))
    assert ("placeholder", "error", "CLAUDE.md") in keys(harness.review(tmp_path))


# ---- finding 3: one Markdown-aware parse for every content predicate ----

from tests.harness_review_helpers import ORCH, ORACLE, STALE, edit, rehash  # noqa: E402


def _contract_keys(root):
    return [k for k in keys(harness.review(root)) if k[0] in ("contract", "push-authority")]


def test_midline_comment_opener_hides_a_sentence(tmp_path):
    build(tmp_path)
    assert _contract_keys(tmp_path) == []
    edit(tmp_path, ORCH, STALE + "\n", "text <!--\n" + STALE + "\n-->\n")
    assert ("contract", "error", ORCH) in _contract_keys(tmp_path)


def test_duplicated_heading_cannot_pool_or_borrow_content(tmp_path):
    build(tmp_path)
    text = (tmp_path / ORCH).read_text(encoding="utf-8")
    head = next(ln for ln in text.split("\n") if ln.startswith("## Phase 5"))
    # a second, empty instance of the heading must not be satisfied by the first
    edit(tmp_path, ORCH, "\n" + head + "\n", "\n" + head + "\n\n" + head + "\n\nfiller\n\n" + head + "\n", )
    assert ("contract", "error", ORCH) in _contract_keys(tmp_path)


def test_fenced_push_rule_does_not_count(tmp_path):
    build(tmp_path)
    rule = next(ln for ln in (tmp_path / ORCH).read_text(encoding="utf-8").split("\n") if ln.startswith("Push rule: "))
    edit(tmp_path, ORCH, rule + "\n", "```\n" + rule + "\n```\n")
    assert ("push-authority", "error", ORCH) in _contract_keys(tmp_path)


def test_fenced_checks_list_is_not_a_declared_check(tmp_path):
    build(tmp_path, "stats")
    text = (tmp_path / ORACLE).read_text(encoding="utf-8")
    filled = "\n".join(ln for ln in text.split("\n") if harness.SENTINEL not in ln)
    write(tmp_path, ORACLE, filled.replace("## Checks\n", "## Checks\n\n```\n- Compare mean() to the closed form.\n```\n"))
    assert ("slot-unfilled", "warn", ORACLE) in keys(harness.review(tmp_path))
    write(tmp_path, ORACLE, filled.replace("## Checks\n", "## Checks\n\n<!--\n- Compare mean() to the closed form.\n-->\n"))
    assert ("slot-unfilled", "warn", ORACLE) in keys(harness.review(tmp_path))


# ---- finding 2: containment is checked before enumerating or opening ----


def _outside(tmp_path):
    out = tmp_path / "outside"
    (out / "skills").mkdir(parents=True)
    return out


def _pkg(tmp_path):
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "DESCRIPTION").write_text("Package: mypkg\n", encoding="utf-8")
    return pkg


def test_symlinked_skills_dir_to_outside_is_incomplete_not_none(tmp_path):
    out, pkg = _outside(tmp_path), _pkg(tmp_path)
    (pkg / ".claude").mkdir()
    (pkg / ".claude" / "skills").symlink_to(out / "skills")
    report = harness.review(pkg)
    assert report["status"] != "none" and report["incomplete"]
    assert ("unreadable", "error", ".claude/skills") in keys(report)


def test_symlinked_claude_dir_to_outside_is_incomplete_not_none(tmp_path):
    out, pkg = _outside(tmp_path), _pkg(tmp_path)
    (out / "agents").mkdir()
    (pkg / ".claude").symlink_to(out)
    report = harness.review(pkg)
    assert report["status"] != "none" and report["incomplete"]
    assert any(f["id"] == "unreadable" for f in report["findings"])


def test_eco_description_symlink_out_is_not_opened(tmp_path):
    root = tmp_path / "eco"
    child = root / "child"
    child.mkdir(parents=True)
    secret = tmp_path / "secret.txt"
    secret.write_text("Package: leaked\n", encoding="utf-8")
    (child / "DESCRIPTION").symlink_to(secret)
    packages, notes = harness.discover_packages(root)
    assert any("DESCRIPTION" in n and "outside the package" in n for n in notes)
    eco = harness.review_eco(root)
    assert eco["incomplete"] and eco["status"] == "incomplete"
