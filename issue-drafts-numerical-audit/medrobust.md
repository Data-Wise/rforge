# DRAFT (FILED as Data-Wise/medrobust#61; this file now carries a correction not yet posted there): medrobust numerical-conventions audit, 2026-12-16

Target: Data-Wise/medrobust. Title: `audit: numerical conventions N-6, N-10 and a cores edge case (medfit ADR)`

Audit base: origin/dev at 2026-10-29 (local checkout was 4 commits behind; every cited line re-checked on origin/dev).

Source: medfit `planning/specs/ADR-numerical-conventions-2026-12.md` (status: proposed). Read-only grep audit, nothing run. Candidates, not confirmed defects.

## N-6 (a seed gives the same result for any `ncores`)

- **Likeliest violation: `R/bootstrap.R:108`.** The parallel bootstrap (`parallel && bootstrap_reps >= 100`, `:83`) runs `boot_iteration` in PSOCK workers via `parLapply`, and `boot_iteration` draws its resample with `sample(1:n, size = n, replace = TRUE)` at `:48`. No `set.seed`, `clusterSetRNGStream` or per-task seed appears in the file, so each worker draws from its own OS-seeded stream. Such a run would not be reproducible from a seed and would not be `ncores`-invariant (the ADR's N-6 verification found per-worker streams are not). Not run; the fix options are the ADR's two forms (draw the indices in the parent, or derive each task's seed from its id).
- Parallel code that looks fine: `parLapply` in `R/bound_ne_exposure.R:306` and `R/bound_ne_mediator.R:319`. `evaluate_param_set` and `compute_effects_from_joint_probs` call no RNG function, and the random grid is drawn in the parent (`R/advanced_grid_search.R:62-64`), so those results should not depend on `n_cores`, by construction. `R/power_analysis.R:325` runs `run_one_sim` through `parLapply` with a per-task seed (`seed + sim_idx * 1000`, `:235`), which is the ADR's second form.
- No test compares results at two `n_cores` values. Suggest: a bounded equality test (tiny grid, 2 workers) for `bound_ne()` at `parallel = FALSE` versus `parallel = TRUE`, plus one for the bootstrap path, each with a planted defect (draw inside the worker) that must fail it.
- `R/bound_ci.R:87,169` and `R/simulation.R:113` call `set.seed(seed)` on the caller's stream. The ADR treats that as a documentation question, not a violation. `R/advanced_grid_search.R:45` already saves the seed state, so the package has both patterns.

## Edge case (not in the ADR)

`parallel::detectCores() - 1` (`R/bound_ne_exposure.R:287`, `R/bound_ne_mediator.R:288`, `R/bootstrap.R:86`) is 0 on a one-core machine and `NA` when detection fails. `makeCluster(0)` would error. Not run.

## N-10 (locale and collation)

No `sort(method = "radix")` use and no locale test. `R/visualization.R:142` and `R/falsification_summary.R:117-118` sort values that look numeric (not verified), so collation likely does not apply.

## N-9 candidates

3 absolute-bound `expect_lt` and 1 tolerance at 1e-8 or tighter, in `tests/testthat/test-recovery.R:63,68` and `test-true-effects.R`. N-9 is medfit-only; the question is whether any pins a frozen optimizer output (probably not: a recovery error against known truth).
