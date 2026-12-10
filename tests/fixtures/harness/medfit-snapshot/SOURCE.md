# Source of the medfit snapshot

- Repository: medfit (read-only; nothing was written to it)
- Ref: `origin/dev`
- Commit: `909b30bcd972c20002266288de5c300f75cd8df6` (2026-12-09)
- Files copied verbatim with `git show origin/dev:<path>`: `.claude/agents/*`, `.claude/skills/*`, `.agents/skills/*`,
  `AGENTS.md`, `.rforge.yaml`, `.gitignore`, `.Rbuildignore`.
- `CLAUDE.md` holds only the `## Agent Harness` section (the rest of the file is not part of the harness).
- `DESCRIPTION` is a minimal stand-in (Package, Type, Title, Version, License) so `review` treats the tree as an R package.
- Sanitizing: the one absolute home path (`AGENTS.md`, line 12) was rewritten to start with `~/`. Package text is otherwise unchanged.
- Leak scan, run from the repository root:
  `grep -rnE "/Users/|@[A-Za-z0-9-]+\.[a-z]{2,}|ghp_|github_pat|sk-[A-Za-z0-9]{10}|AKIA" tests/fixtures/harness/medfit-snapshot`
  returned no match (`tests/test_harness_snapshot.py` repeats it).
- The snapshot is legacy: no `harness:` block, no rforge headers, no region markers, `codex-only:start/end` markers in the
  Codex copy of the orchestrator.
