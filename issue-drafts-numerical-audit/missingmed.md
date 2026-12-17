# DRAFT (not filed): missingmed numerical-conventions audit, 2026-12-16

Target: Data-Wise/missingmed. Title: `audit: tolerance pins and collation (medfit numerical ADR)`

Audit base: origin/dev at 2026-11-26 (local checkout was a feature branch 11 commits behind; cited lines spot-checked on origin/dev: all hold).

Source: medfit `planning/specs/ADR-numerical-conventions-2026-12.md` (status: proposed). Read-only grep audit, nothing run. Candidates, not confirmed defects.

## N-6

No parallel code in `R/`. 37 files call `set.seed`/RNG functions (mostly tests, not read). Nothing to do.

## N-9 / N-7 candidates (tolerance pins)

- 67 `tolerance =` values at 1e-8 or tighter (66 on the stale tree), most in `tests/testthat/test-e2e-pipeline.R` (15), then `test-pool-inference.R`, `test-mbco-df.R`, `test-ipw-sequential.R` (6 each).
- 7 absolute-bound `expect_lt`, among them `test-mbco-sem-provider.R:90,91` (1e-8) and `:221` (1e-7), `test-mbco-sem-acceptance.R:277,347`, `test-sensitivity-mnar.R:304`. These compare a route against a reference fit. Whether the pin is tighter than platforms agree (the ADR's 1e-6 for optimizer outputs) depends on how the reference is produced. Not classified.

## N-10 (locale and collation)

No `sort(method = "radix")` use and no locale test. 2 plain calls: `R/ipw_run.R:116` (`order(share, match(...))`, numeric) and `R/mbco_mi.R:350` (was :339 on the stale tree) (`sort(ks)` in message text, which the ADR exempts). Nothing to do.
