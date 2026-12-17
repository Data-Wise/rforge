# DRAFT (not filed): probmed numerical-conventions audit, 2026-12-16 (deep pass)

Target: Data-Wise/probmed. Title: `audit: medfit numerical ADR, mostly conforming; four questions`

Audit base: origin/dev at 2026-12-15 (local checkout matched origin/dev).

Source: medfit `planning/specs/ADR-numerical-conventions-2026-12.md` (status: proposed). Read-only: grep plus reading the cited lines. Nothing was run. Candidates, not confirmed defects.

## Result

probmed already follows most of the ADR in practice. There is nothing to fix on the evidence read; four items are questions for the maintainer.

## Conforming (read, with lines)

- **N-1 log scale / underflow:** `R/sensitivity-probability.R:645-651` falls back to `exp(log|a| + log|b| + log|Delta| - log(2 tau))` when a product would underflow `.Machine$double.xmin`; `:662-664` uses `pnorm(-x, log.p = TRUE)` for a width.
- **N-2 floors:** relative to scale, not absolute: `R/compute-parallel-mbco.R:200` (`1e-9` times the largest `|b_hat|`), `:241-242` (`1e-8` times the standard error). Optimization runs in unit-free coordinates (`:205-209`).
- **N-3 relative thresholds:** `R/compute-parallel.R:129` (`1e-4 * pmax(|given|, |refit|, 1e-3 * scale)`) and `R/sensitivity-probability.R:258` (`1e-6 * pmax(1, |want|)`).
- **N-6 RNG:** no multi-core code (the "parallel" in file names means parallel mediators). `.mbco_parallel_starts` (`R/compute-parallel-mbco.R:110-130`) saves and restores `.Random.seed` around a fixed seed, which is the ADR's restoration rule. Explicit `seed` resetting the caller's stream is stated in `R/methods-pmed.R:17-18` and `R/compute-core.R:45`, which is the documentation the ADR asks for.
- **N-7 tolerance derivation:** the interval endpoint test uses `tolerance = 1e-4` (`tests/testthat/test-mbco-null.R:66`), matching the root finder's `uniroot(tol = step / 100)` (`R/compute-mbco.R:25`).
- **N-9:** the 35 tight tolerances in `test-sensitivity-probability.R` compare against closed-form references (`ref_p1`, `lo == 1 - hi`), which the ADR excludes from the frozen-optimizer pin.

## Questions for the maintainer

1. `tests/testthat/test-pmed-parallel.R:139-140` pins the MBCO point estimate against the plug-in estimate at `1e-8`. If the MBCO estimate comes from an optimizer, that is tighter than platforms agree (ADR N-9 uses `1e-6`). If it is the closed form, no issue. Not checked.
2. `.mbco_parallel_starts` draws with `rnorm` under the caller's `RNGkind`/`normal.kind`, so the multistart points, and possibly the interval, can differ with the user's RNG kind. The ADR's N-6 covers kind restoration, not kind dependence. Not run.
3. `tests/testthat/test-repair-profile.R:55-56,83,174` and `test-mbco-null.R:63` use absolute bounds (`expect_lt(abs(...), 1e-6)`), the form a `tolerance =` scanner misses. The first set is divided by `nrow(d)`, so it is relative per observation.
4. N-10: 8 plain `sort()`/`order()` calls in `R/` and no locale test. All those seen sort numeric values (`compute-mbco.R:25`, `compute-parallel-mbco.R:338`, `compute-mbco-verified.R:110`, `sensitivity-probability.R:487,907,1035,1036,1097`), which are locale independent. Not verified for the other calls.

## Not examined

N-4 (accumulators and centering), N-5 (counts), N-8 (BLAS), N-11 (cancellation) beyond the grep for `1 - p...()`, which found none.
