# DRAFT (not filed): rmediation numerical-conventions audit, 2026-12-16

Target: Data-Wise/rmediation. Title: `audit: tolerance pins and collation (medfit numerical ADR)`

Audit base: origin/dev at 2026-11-30 (local checkout matched origin/dev).

Source: medfit `planning/specs/ADR-numerical-conventions-2026-12.md` (status: proposed). Read-only grep audit, nothing run. Candidates, not confirmed defects.

## N-6

No parallel code in `R/`. Four files mention `RNGkind` or L'Ecuyer (not read). Nothing to do unless one of them is parallel.

## N-9 / N-7 candidates (tolerance pins)

- Largest tolerance surface of the five repos: 85 `tolerance =` values at 1e-8 or tighter (most in `tests/testthat/test-ml-omitted-confounder.R` (11), `test-s7-prototype.R` (8), `test-zero-se-cdf.R` (7), `test-dprodnormal.R` (7)) and 15 absolute-bound `expect_lt` (for example `test-mbco-semfit.R:8,142,167,186` and `test-mbco-routing.R:96`, pinned at 1e-6; `test-product-normal3.R:173` at 1e-12).
- Distribution functions compared with closed forms can legitimately pin tightly. The MBCO statistic pins against `0.083100` read as a frozen constant; check whether that came from an optimizer run, and whether the platform (BLAS) was recorded.
- ADR N-7 asks that a tolerance be derived, with a planted defect that fails it. Not assessed.

## N-10 (locale and collation)

No `sort(method = "radix")` use and no locale test. 7 plain `sort()`/`order()` calls; the ones seen (`dprodnormal3.R:83`, `pprodnormalMeeker.R:56,77`, `dprodnormal.R:114`, `MLOmittedConfounder_methods.R:98,99`, `prod3_core.R:116`) sort numeric values. Not verified.
