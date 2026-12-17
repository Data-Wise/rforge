# GRILL: rolling out the medfit numerical-conventions ADR (2026-12-16)

Target: roll out the medfit ADR (`planning/specs/ADR-numerical-conventions-2026-12.md`, status proposed) to medsim, medrobust, probmed, rmediation and missingmed, with rforge as the carrier. Companion files: `BRAINSTORM-numerical-accuracy-2026-12-16.md`, `issue-drafts-numerical-audit/`.

## Decisions

### D1. The gate (weakest recommendation)

Decision: gate by scope. Send MediationVerse-scoped rules (N-6 invariance tests in medsim and medrobust, N-10) now; hold medfit-only rules (N-8, N-9) until the ADR is accepted.
Why: N-6 was verified 2026-12-15 and medfit's C1 test is merged; N-8's open protocol question does not touch the sibling invariance tests; the ADR tags N-9 medfit-only.
Cost accepted: a sibling cites a rule whose ADR is still `proposed`.
Correction (Fable review): the ADR (line 45) defines MediationVerse as probmed, RMediation and medsim. It never names medrobust or missingmed. So exporting N-6 and N-10 to medsim is in the ADR's stated scope; to medrobust it is an optional alignment the ADR does not claim. Filed issue medrobust#61 does not say so.

### D2. Carrier order (benefit honesty)

Decision: build the `r:rhub` numerics preset first; add the `stats` oracle-check numerics section later, when a package adopts the stats harness.
Evidence: none of medsim, medrobust, probmed, rmediation or missingmed has an oracle-check skill or oracle-qa agent; medfit has hand-written ones (`medfit-oracle-check`, `medfit-oracle-qa`, not installed by `/rforge:harness:setup`, though `lib/harness.py` would infer the `stats` profile from them). Only medfit's `CLAUDE.md` mentions the ADR. The template section would reach no package until each runs `/rforge:harness:setup`.
Cost accepted: rforge gives no writing-time numerics guidance until then; the `CLAUDE.md` pointers carry it.

### D3. Preset contents (riskiest assumption)

Decision: `numerics` preset = `linux`, `atlas`, `nold`, `mkl`. Drop `clang-ubsan`. Correction (Fable review): no preset contains it (`sanitizers` is `clang-asan` and `atlas`), so it stays reachable only through `--platforms`.
Check done (2026-12-16, rhub 2.0.1): `linux`, `atlas`, `nold`, `mkl` and `clang-ubsan` all appear in a live `rhub::rhub_platforms()`. The list in `lib/rhub.py` was last reconciled 2026-06-21; no allowed token has gone missing, but the live list has one the allow-list lacks (`clang23`), so a valid new platform would be rejected by validation.
Why `nold`: the ADR records that `noLD` (N-4, N-8) has never been run, so this platform closes a named gap.
Cost accepted: the MKL result is weak evidence until the N-8 protocol is settled; say so in the preset's docs.

### D4. Where the N-6 invariance tests run (implementation regret)

Decision: `skip_on_cran()` plus the repo's own CI, `n_cores` 1 versus 2, with a planted-defect companion built from a stand-in worker that draws.
Check done (2026-12-16): `check-r-package@v2` does not set `NOT_CRAN`, but `setup-r@v2` does (`setup-r/src/installer.ts:856` at the `v2` tag, `NOT_CRAN=true` unless already set). medsim's workflow does not override it, so `skip_on_cran()` runs there in CI.
Correction (Fable review): medrobust's `origin/dev` `.github/workflows/R-CMD-check.yaml:64` sets `NOT_CRAN: ${{ github.event_name == 'pull_request' && 'false' || 'true' }}`. A `skip_on_cran()` invariance test therefore runs in medrobust only on pushes to main/dev and the weekly run, never on a PR. The decision stands for medsim; for medrobust it gives post-merge coverage only, so the user chose a bounded test not gated on `NOT_CRAN` there (see Open Questions).
Cost accepted: needs a CI that runs non-CRAN tests; CRAN never runs it.

### D5. Who does the sibling-repo work (workflow discipline)

Decision: file the issues from this session (user's yes per repo); build each test in that repo's own session or worktree. This session carries only the rforge pieces (the `numerics` preset).
Why: every write outside this repo needs a per-action yes, and each repo has its own conventions and `CLAUDE.md`.
Cost accepted: a session has to be started per repo.

### D6. How siblings cite the ADR (reversibility)

Decision: cite by id, name and ADR commit, e.g. "N-6 RNG streams and `ncores`, medfit ADR at <commit>". Use the ADR file's actual commit at citation time (read it with `git log -1 -- planning/specs/ADR-numerical-conventions-2026-12.md` in medfit; the PR #662 merge SHA from memory may be stale). Ask medfit to declare the ids stable when it marks the ADR accepted.
Why: a renumber after review would otherwise leave sibling citations pointing at a different rule with no error.
Cost accepted: longer pointers; a renumber still needs a manual refresh.

## Open Questions

- Resolved for medsim only: `setup-r@v2` sets `NOT_CRAN=true` in its CI (D4). For medrobust, PRs set it to `false` (workflow line 64).
- Decided (user, 2026-12-16), medrobust: a bounded `n_cores` invariance test that is not gated on `NOT_CRAN`, so it runs on PRs. Related: medrobust#60 (bounded fast test mode), medrobust#61. The test must keep PSOCK cluster cost small (tiny grid, 2 workers) and still include the planted draw-in-worker defect.
- Resolved: all four preset tokens exist in a live `rhub::rhub_platforms()` (D3).
- Does the MBCO point estimate in probmed come from an optimizer (tolerance `1e-8` in `test-pmed-parallel.R:139-140`)? (probmed draft, question 1)
- N-9 and N-10 hits in rmediation, probmed and missingmed are classified by sampling, not fully read.

## Handoff

`/craft:plan` from this ledger when ready. Nothing here executes anything.

## Review record (Fable adversarial review, 2026-12-16)

Verdict: needs-attention. Findings checked against source before applying:

| Finding | Result | Disposition |
|---|---|---|
| D4 false for medrobust (PRs set `NOT_CRAN=false`) | Confirmed, `origin/dev` workflow line 64 | D4 corrected, open decision added |
| D1: ADR scope never names medrobust or missingmed | Confirmed, ADR line 45 | D1 corrected |
| `sanitizers` has no `clang-ubsan` | Confirmed, `lib/rhub.py:34` | D3 and spec corrected |
| Preset advisory is new code, not the existing mechanism | Confirmed, `lib/rhub.py:229` builds `advisories` from rhub.yaml preflight only | Spec rewritten |
| File table gaps (`lib/rcmd.py:1350`, `commands/r/rhub.md` Presets table, `docs/guides/cran-submission.md:186`) | Confirmed | Spec table extended |
| D2 wording (medfit has hand-written oracle files) | Confirmed | D2 reworded |
| Audit read stale local trees | Confirmed: medsim was on a feature branch 18 commits behind `origin/dev` with 7 modified files; medrobust 4 behind; missingmed on a feature branch. Every line cited in filed issues medsim#73 and medrobust#61 was re-checked on `origin/dev` and holds. One draft line was stale: missingmed `R/mbco_mi.R:339` is now `:350` | Drafts now name their base |
| `installer.ts:856` not 878; `clang23` missing from the allow-list; test 5 near-vacuous; atlas is in three presets | Confirmed | Applied in spec |

### Opus review of PR 227 (2026-12-16), checked against source

| Finding | Result | Disposition |
|---|---|---|
| medrobust parallel-code list incomplete: `R/bootstrap.R:108` runs `boot_iteration` in PSOCK workers and `:48` calls `sample()` with no seeding; `power_analysis.R:325` seeds per task | Confirmed on `origin/dev` | Draft rewritten. Filed issue medrobust#61 carries the old text; a correcting comment needs the user's yes |
| `--rc-mode` drops the preset silently (`lib/rsnippets.py:360-366`) | Confirmed | Spec section and test 7 added |
| Ledger cites medsim#73 and medrobust#61 as filed; their drafts said "not filed" | Confirmed | Draft headers corrected |
| Minor: e2e step cannot stub R from the CLI; missingmed has no `rhub.yaml`; count drift (medsim 6 occurrences in 4 files, missingmed 67); test 5 had no planted defect | Confirmed | Applied |
