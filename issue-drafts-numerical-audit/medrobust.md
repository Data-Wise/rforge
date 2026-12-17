# DRAFT (not filed): medrobust numerical-conventions audit, 2026-12-16

Target: Data-Wise/medrobust. Title: `audit: numerical conventions N-6, N-10 and a cores edge case (medfit ADR)`

Audit base: origin/dev at 2026-10-29 (local checkout was 4 commits behind; every cited line re-checked on origin/dev).

Source: medfit `planning/specs/ADR-numerical-conventions-2026-12.md` (status: proposed). Read-only grep audit, nothing run. Candidates, not confirmed defects.

## N-6 (a seed gives the same result for any `ncores`)

- Parallel code: `parLapply` in `R/bound_ne_exposure.R:306` and `R/bound_ne_mediator.R:319`. `evaluate_param_set` and `compute_effects_from_joint_probs` call no RNG function, and the random grid is drawn in the parent (`R/advanced_grid_search.R:62-64`). The result should therefore not depend on `n_cores`, but only by construction.
- No test compares results at two `n_cores` values. Suggest: one equality test for `bound_ne()` at `parallel = FALSE` and `n_cores` 2, plus a planted defect (draw inside the worker) that must fail it.
- `R/bound_ci.R:87,169` and `R/simulation.R:113` call `set.seed(seed)` on the caller's stream. The ADR treats that as a documentation question, not a violation. `R/advanced_grid_search.R:45` already saves the seed state, so the package has both patterns.

## Edge case (not in the ADR)

`parallel::detectCores() - 1` (`R/bound_ne_exposure.R:287`, `R/bound_ne_mediator.R:288`) is 0 on a one-core machine and `NA` when detection fails. `makeCluster(0)` would error. Not run.

## N-10 (locale and collation)

No `sort(method = "radix")` use and no locale test. `R/visualization.R:142` and `R/falsification_summary.R:117-118` sort values that look numeric (not verified), so collation likely does not apply.

## N-9 candidates

3 absolute-bound `expect_lt` and 1 tolerance at 1e-8 or tighter, in `tests/testthat/test-recovery.R:63,68` and `test-true-effects.R`. N-9 is medfit-only; the question is whether any pins a frozen optimizer output (probably not: a recovery error against known truth).
