"""Shared fixtures for the harness `review` tests (T5-T7): build, mutate and rehash rendered trees."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

from lib import harness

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
    "push_claude": "ask",
    "push_codex": "ask",
}

ORCH = ".claude/skills/mypkg-orchestrator/SKILL.md"
ORCH_CODEX = ".agents/skills/mypkg-orchestrator/SKILL.md"
IMPL = ".claude/agents/mypkg-implementer.md"
RISK = ".claude/skills/mypkg-risk-tier/SKILL.md"
RISK_CODEX = ".agents/skills/mypkg-risk-tier/SKILL.md"
ORACLE = ".claude/skills/mypkg-oracle-check/SKILL.md"
STALE = "Phase 5 refuses a stale report: a report is stale when a file in its staleness row changed after its `Source:` commit."


def block_text(profile="core", runtimes=("claude",), push_claude="ask", push_codex="ask") -> str:
    return (
        "site:\n  url: https://example.org\n"
        "harness:\n"
        f"  profile: {profile}\n"
        f"  runtimes: [{', '.join(runtimes)}]\n"
        "  push_authority:\n"
        f"    claude: {push_claude}\n"
        f"    codex: {push_codex}\n"
        "docs:\n  allowlist: []\n"
    )


def build(root: Path, profile="core", runtimes=("claude",), **override) -> dict[str, str]:
    """Write a clean rendered harness (files, ignore lines, block, DESCRIPTION) and return the rendered map."""
    params = dict(PARAMS)
    params.update(override)
    rendered = harness.render_harness(profile, runtimes, params)
    for rel, text in rendered.items():
        write(root, rel, text)
    (root / "DESCRIPTION").write_text("Package: mypkg\nVersion: 0.0.1\n", encoding="utf-8")
    (root / ".rforge.yaml").write_text(
        block_text(profile, runtimes, params["push_claude"], params["push_codex"]), encoding="utf-8")
    (root / ".gitignore").write_text("_agents_workspace/\n", encoding="utf-8")
    lines = ["^\\.claude$"] if "claude" in runtimes else []
    lines += ["^\\.agents$"] if "codex" in runtimes else []
    lines += ["^_agents_workspace$", "^CLAUDE\\.md$", "^planning$"]
    (root / ".Rbuildignore").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return rendered


def write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(text.encode("utf-8"))


def read(root: Path, rel: str) -> str:
    return (root / rel).read_text(encoding="utf-8")


def rehash(text: str) -> str:
    """Rewrite a generated file's header hash to match its current content."""
    header, error = harness.parse_header(text)
    assert error is None, error
    digest = harness.file_sha256(text)
    lines = text.split("\n")
    lines[header.line] = lines[header.line].replace(header.body_sha256, digest)
    return "\n".join(lines)


def edit(root: Path, rel: str, old: str, new: str, *, rehashed=True) -> None:
    text = read(root, rel)
    assert old in text, (rel, old)
    text = text.replace(old, new, 1)
    write(root, rel, rehash(text) if rehashed else text)


def keys(report: dict) -> list[tuple[str, str, str]]:
    return sorted((f["id"], f["severity"], f["path"]) for f in report["findings"])


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            full = Path(dirpath) / name
            digest.update(str(full.relative_to(root)).encode())
            digest.update(full.read_bytes() if not full.is_symlink() else os.readlink(full).encode())
    return digest.hexdigest()
