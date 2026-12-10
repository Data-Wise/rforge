"""Medfit snapshot acceptance (T9): AC1, rows S1, C5, L1, L2 and the fixture leak scan.

The snapshot is a copy of medfit's real harness files (see the fixture's SOURCE.md). It is a
legacy harness: no `harness:` block, no rforge headers, no region markers.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import build, edit, keys, read, write

SNAPSHOT = Path(__file__).parent / "fixtures" / "harness" / "medfit-snapshot"
GATES = ".claude/agents/medfit-gates.md"
DOCS = ".claude/agents/medfit-docs.md"
ORCH = ".claude/skills/medfit-orchestrator/SKILL.md"
ORCH_CODEX = ".agents/skills/medfit-orchestrator/SKILL.md"

# Recorded baseline (SPIKE.md): the finding set of the unmodified snapshot.
HOME_NOTE = "an absolute home path"
BASELINE = sorted([
    ("block-missing", "info", ".rforge.yaml"),
    ("home-path", "warn", ".agents/skills/medfit-orchestrator/SKILL.md"),
    ("home-path", "warn", ".claude/agents/medfit-implementer.md"),
    ("home-path", "warn", ".claude/skills/medfit-orchestrator/SKILL.md"),
    ("runtime-drift", "warn", ORCH_CODEX),
])


@pytest.fixture()
def snap(tmp_path):
    root = tmp_path / "medfit"
    shutil.copytree(SNAPSHOT, root)
    return root


def test_ac1_snapshot_exits_zero_with_only_info_and_warn(snap):
    result = subprocess.run([sys.executable, "-m", "lib.harness", "review", str(snap), "--fail-on", "error", "--format", "json"],
                            capture_output=True, text=True, cwd=Path(__file__).resolve().parents[1])
    assert result.returncode == 0, result.stdout + result.stderr
    report = harness.review(snap, fail_on="error")
    assert report["mode"] == "legacy" and report["audited"] and not report["incomplete"]
    assert {f["severity"] for f in report["findings"]} <= {"info", "warn"}
    assert keys(report) == BASELINE
    assert harness.exit_code(report) == 0


def test_snapshot_is_legacy_without_block_headers_or_region_markers():
    texts = {p: p.read_text(encoding="utf-8") for p in SNAPSHOT.rglob("*") if p.is_file() and p.suffix in (".md", ".yaml")}
    assert "harness:" not in (SNAPSHOT / ".rforge.yaml").read_text(encoding="utf-8").replace("# ", "")
    for path, text in texts.items():
        assert "rforge-harness" not in text.replace("TODO(rforge-harness)", ""), path
        assert "rforge:begin" not in text and "rforge:region" not in text, path
    assert "codex-only:start" in (SNAPSHOT / ORCH_CODEX).read_text(encoding="utf-8")
    assert "codex-only:end" in (SNAPSHOT / ORCH_CODEX).read_text(encoding="utf-8")


def test_c5_block_missing_is_info_legacy_not_error(snap):
    report = harness.review(snap)
    found = [f for f in report["findings"] if f["id"] == "block-missing"]
    assert len(found) == 1 and found[0]["severity"] == "info"
    assert found[0]["message"].startswith("legacy-harness")
    assert report["mode"] == "legacy"


def test_s1_removing_source_text_adds_one_contract_warning(snap):
    assert [k for k in keys(harness.review(snap)) if k[0] == "contract"] == []  # clean: none
    text = read(snap, GATES)
    write(snap, GATES, re.sub(r"(?i)source:", "Source", text))
    assert keys(harness.review(snap)) == sorted(BASELINE + [("contract", "warn", GATES)])


@pytest.mark.parametrize("role_file", [GATES, DOCS, ".claude/agents/medfit-oracle-qa.md", ".claude/agents/medfit-implementer.md"])
def test_s1_each_agent_is_checked(snap, role_file):
    write(snap, role_file, re.sub(r"(?i)verdict:", "Verdict", read(snap, role_file)))
    got = [k for k in keys(harness.review(snap)) if k[0] == "contract"]
    assert got == [("contract", "warn", role_file)]


def test_l1_legacy_home_path_adds_one_warning_headered_adds_error(snap, tmp_path):
    assert ("home-path", "warn", DOCS) not in BASELINE
    write(snap, DOCS, read(snap, DOCS) + "\nSee /Users/someone/x\n")
    report = harness.review(snap)
    assert report["mode"] == "legacy"
    assert keys(report) == sorted(BASELINE + [("home-path", "warn", DOCS)])
    # the same defect in a headered harness is an error on top of its own clean baseline
    head = tmp_path / "headered"
    build(head)
    base = keys(harness.review(head))
    impl = ".claude/agents/mypkg-implementer.md"
    edit(head, impl, "Do not push", "See /Users/someone/x. Do not push")
    assert keys(harness.review(head)) == sorted(base + [("home-path", "error", impl)])


def test_l2_divergent_pair_in_legacy_mode_is_a_warning(snap):
    # medfit's two orchestrators already differ by design (the baseline's runtime-drift); make them identical first
    write(snap, ORCH_CODEX, read(snap, ORCH))
    clean = keys(harness.review(snap))
    assert clean == sorted(k for k in BASELINE if k[0] != "runtime-drift")
    write(snap, ORCH_CODEX, read(snap, ORCH_CODEX) + "\nAn extra shared sentence.\n")
    assert keys(harness.review(snap)) == sorted(clean + [("runtime-drift", "warn", ORCH_CODEX)])


# ───────────────────────── leak scan of the fixture ─────────────────────────

LEAKS = re.compile(r"/Users/|/home/[A-Za-z]|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z]{2,}|ghp_[A-Za-z0-9]{10}|github_pat_|sk-[A-Za-z0-9]{10}|AKIA[A-Z0-9]{8}")


def test_fixture_has_no_home_path_email_or_token():
    # SOURCE.md quotes the scan command itself, so it is the one file left out
    files = [p for p in SNAPSHOT.rglob("*") if p.is_file() and p.name != "SOURCE.md"]
    assert len(files) >= 15
    for path in files:
        match = LEAKS.search(path.read_text(encoding="utf-8"))
        assert match is None, f"{path.relative_to(SNAPSHOT)}: {match.group(0) if match else ''}"
