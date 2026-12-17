# DRAFT (FILED as Data-Wise/medsim#73): medsim numerical-conventions audit, 2026-12-16

Target: Data-Wise/medsim. Title: `audit: numerical conventions N-6 and N-10 (medfit ADR)`

Audit base: origin/dev at 2026-12-14 (local checkout was a feature branch 18 commits behind; every cited line re-checked on origin/dev).

Source: medfit `planning/specs/ADR-numerical-conventions-2026-12.md` (status: proposed). Read-only grep audit, nothing run. Counts and lines are candidates, not confirmed defects.

## N-6 (a seed gives the same result for any `ncores`)

- `medsim_run()` seeds each replication from its own id (`.medsim_det_seed(scenario, rep_id)`, `R/runner.R:462`). That is the rule's second form (a seed per task, not per worker). No change suggested.
- `medsim_parallel(seed = )` seeds per-worker L'Ecuyer streams with `clusterSetRNGStream` (`R/parallel.R:168-175`). The ADR rejects per-worker streams as not invariant to `ncores`. The help page already says `medsim_run()` does not use this path. Suggest: keep, and add one sentence to the help that a direct call with `seed` is not `ncores`-invariant.
- No test found that runs the same call at two `n_cores` values and compares results. Suggest: one equality test over `medsim_run()` at `n_cores` 1 and 2, with a planted defect (draw inside the worker) that must fail it.

## N-10 (locale and collation)

- No `sort(method = "radix")` use and no locale test in the package.
- `R/cluster.R:442` `sort(files)` sorts file names (character, so collation applies). `R/cluster.R:857` and `R/cache.R:472` look numeric. Not verified. Only matters if the order reaches a result.

## Not examined

N-2, N-4, N-5, N-7, N-8, N-9, N-11 (medfit-scoped). Tight tolerances (6 occurrences in 4 files at 1e-8 or tighter) were counted, not read.
