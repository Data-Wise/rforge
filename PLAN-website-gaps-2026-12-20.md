# Plan: website gaps, 2026-12-20

Spec-driven, three PR-sized batches into `dev`, each from the worktree off `origin/dev`. All docs-only; no command-surface change. Gate per PR: `mkdocs build --strict`, `tests/_check_commands_doc.py`, `scripts/gen_lib_reference.py --check`, `python3 scripts/version_sync.py --check`, `bash tests/test-all.sh` (47), A2 tests (`tests/a2`, rehash `tests/a2/required.json` if a hashed file changes), `scripts/check_docs_adhd.py` before/after. Then CI, agy review of the exact head, squash-merge with `--match-head-commit`.

## Batch A: accuracy (G1-G8, G13, G14, G16)
- A1 G1+G2: index What's new for 2.33, 2.32 fold, site_description to 50. Verify: built index.html contains "docs:check --standard"; grep "45 self-contained" empty.
- A2 G3+G4+G5+G14+G15: cran tutorials and REFCARD box aligned to guides/cran-submission.md. Verify: grep `incomplete reverse-dependency` in tutorials empty; all Tier 4 stage names present in each of the three files.
- A3 G6+G16: REFCARD lib table and lib-modules internal list. Verify: every module in CLAUDE.md "Public modules" appears in the REFCARD table.
- A4 G7+G8+G13: `--standard` descriptions and TL;DR; fix `/rforge:check` line. Verify: `standard-mark` appears in commands.md, docs-audit.md, site-standard.md TL;DR.

## Batch B: structure and accessibility (G9-G11, G17-G19, G21, G22)
- B1 G9: text alternative for the two index diagrams (apply the same wrapper to workflows/index.md). Verify: built page has the summary adjacent to each diagram.
- B2 G10+G17: next-step blocks and time lines. Verify: `check_docs_adhd.py` next-step 52/60 to 59/60, time line 56/60 to 60/60.
- B3 G11+G18+G19+G21+G22: command card, paragraph splits (docs-audit, badges first), 404 title, tag 36 fences `text`, social-card color. Verify: grep untagged fences empty; strict build.

## Batch C: coverage (G12, G15, G24, G25), only after decisions
- C1 G12: cookbook recipes (badges, announce, harness) and troubleshooting symptom/fix pairs (cran-status, `--standard` INCOMPLETE, missing `site.profile`).
- C2 G25: verify orchestrator rows; add BADGES/ANNOUNCE if the agent should route them (touches an agent prompt: needs the prose-contract adversarial review).
- C3 G24: tutorials (`--standard` first) if Q1 says yes.

## Open questions (recommendation first)
- Q1: tutorials for announce, badges, harness, `--standard` (G24): recommend `--standard` only, now; the rest after demand.
- Q2: favicon and logo (G20): recommend defer; needs an asset, not a docs fix. Use the Yazd mark only if you supply the file.
- Q3: nav emoji consistency and guide placement (G23): recommend drop nothing; keep emoji, move Codex checks and Evidence guides to Reference.
- Q4: close #120 as superseded by the v2.23.1 redesign: recommend yes.

## Release
Docs-only; no tag unless asked (docs deploy on the next main push, or `gh workflow run docs.yml --ref dev`).
