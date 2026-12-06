# GRILL: `/rforge:r:cran-status` (#160)

**Date:** 2026-12-06. **Targets:** `SPEC-cran-status-2026-12-06.md`, `PLAN-cran-status-2026-12-06.md`,
`TASKS-cran-status-2026-12-06.md`. Captured at the repo root (this repo keeps specs there; there is no `docs/specs/`).

## Decisions

| # | Branch | Decision | Applies to |
|---|---|---|---|
| D1 | Riskiest assumption: one unparsed row | Any row that does not parse makes the whole report `INCOMPLETE` (exit 2); a flavor is never silently dropped | Spec rule 8, T3, T8 |
| D2 | Blast radius: A2 manifest and the command-count bump | T11 gains an explicit step: unset `PYTEST_ADDOPTS`, run `scripts/refresh_a2_manifest.py --rehash-only` after the 45 to 46 bump, and run `scripts/local-ci.sh` before the PR (`.STATUS` 2026-11-30: the announce bump failed CI on exactly this) | T11, T12 |
| D3 | Silent failure: exit 0 read as green while flavors are pending | Report headline is one of `FAILING / PENDING (n flavors not rechecked) / CLEAN / INCOMPLETE`; JSON gains `pending: n` (later folded into `counts.pending`, codex finding 2, which also added a `WARNINGS` headline); exit codes stay as the issue says (not-rechecked never sets the exit status) | Spec rule 7 (new rule 9), criterion 2, T4, T10 |
| D4 | Silent failure: a poll that always saves forgets a regression after one alarm | `--save-baseline` does not advance past `new-failing`/`worsened`; new `--accept` advances on purpose; regression keeps exiting 1 until accepted | Spec interface and criterion 7, T9, T10, T11 |
| (sweep) | Spec Open Question 5 | Resolved by evidence, not a decision: 170 install-failure rows on CRAN today, check name `whether package can be installed`, output `Installation failed.` | Spec OQ5, T1, T5 |
| D5 | Silent failure: not-on-CRAN exits 0 | 404 gives headline `NOT-ON-CRAN` and exit 3; exit codes are 0 clean or no regression, 1 failing or regression, 2 incomplete, 3 not on CRAN | Spec interface, rule 9, criterion 6, T7, T8, T10 |
| D6 | Implementation regret: how the table is read | Stdlib `html.parser`, columns mapped by header text, empty cell is `None`, status from the link text; no regex over cells, no flatten-to-text (the fedora rows have only a total time, verified in raw HTML) | Spec data model, T2, T3 |
| D7 | Codex re-review finding 3: a failing baseline flavor disappears from a valid table | New diff outcomes `missing` and `retired`; unexplained `missing` is `INCOMPLETE` (exit 2), names the flavors, never writes the baseline; `retired` only when CRAN's flavors page also dropped it | Spec rules 6 and 8, criterion 11, T7 |

## Open Questions

None. Six branches resolved. D1, D3, D4 and D5 share one root: "a failing or pending state reads as clean".

## Handoff

Spec, plan and tasks are updated in place; implementation has not started. Next in the spine: review the updated tasks,
then T1 (fixtures) onward under TDD.
