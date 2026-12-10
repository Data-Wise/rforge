# Recorded spike: review on the medfit harness files (T9)

Run on 2026-12-10 with `python -m lib.harness review <dir> --fail-on error`. The unsanitized copy lived outside the
repository (scratch directory) and is not committed; it held the same files at the commit in SOURCE.md plus the full
`CLAUDE.md`. Paths in the reports are relative to the package root.

## Sanitized snapshot (this directory)

```text
harness review: status=warn mode=legacy
info  block-missing    .rforge.yaml  legacy-harness: no harness: block, headers or region markers
warn  home-path        .agents/skills/medfit-orchestrator/SKILL.md  an absolute home path
warn  home-path        .claude/agents/medfit-implementer.md  an absolute home path
warn  home-path        .claude/skills/medfit-orchestrator/SKILL.md  an absolute home path
warn  runtime-drift    .agents/skills/medfit-orchestrator/SKILL.md  differs from .claude/skills/medfit-orchestrator/SKILL.md outside the allowed blocks, the description and the header
```

## Unsanitized copy

```text
harness review: status=warn mode=legacy
info  block-missing    .rforge.yaml  legacy-harness: no harness: block, headers or region markers
warn  home-path        .agents/skills/medfit-orchestrator/SKILL.md  an absolute home path
warn  home-path        .claude/agents/medfit-implementer.md  an absolute home path
warn  home-path        .claude/skills/medfit-orchestrator/SKILL.md  an absolute home path
warn  runtime-drift    .agents/skills/medfit-orchestrator/SKILL.md  differs from .claude/skills/medfit-orchestrator/SKILL.md outside the allowed blocks, the description and the header
```

## Reading

- Both runs: mode legacy, 0 errors, 4 warnings, 1 info; the finding sets are identical.
- The three `home-path` warnings come from `~/` paths in medfit text (the detector counts a leading `~/` as a home path);
  the only literal absolute home path, in `AGENTS.md`, is not a harness file for this check, so the sanitized snapshot hides no
  extra `home-path` finding.
- `runtime-drift` (warn) is the documented, by-design difference between the Claude and Codex orchestrator copies.
- `structural` raised a false error on the stage name `pre-docs` before the reference check was limited to names under the
  package slug; the spike found it, and the check now skips non-slug names.
