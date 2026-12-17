# BRAINSTORM: numerical accuracy in rforge (2026-12-16)

Question: how does rforge include numerical accuracy in package development and in writing functions?

Mode: read-only, default depth, architecture focus. Every claim below comes from a grep or a read of this repository on `dev` at `d9146c9`. Nothing was run against a real package. Not verified: whether the harness `core` reviewer templates mention numerics beyond the tolerance rule (the grep found nothing, but not every template line was read).

## TL;DR

rforge has no numerical-accuracy check of its own. It has one numeric comparison, one workflow template and one platform preset that touch the subject. The medfit numerical-conventions ADR and the savant `numerical-review` skill live in other repositories, and rforge does not reference either.

## 1. What exists today

| Where | What it does for accuracy | Kind |
|---|---|---|
| `lib/_docexamples.py:222-233` (`docs:check --run-examples`) | Compares documented output at its displayed precision, tolerance 10^(exponent minus digits). Bare integers up to 6 digits, `NA`, `NaN` and `Inf` must match exactly. | Numeric, but it checks that docs match output, not that results are accurate |
| `lib/harness_templates/stats/` (`oracle-check` skill, `oracle-qa` agent) | Names an independent oracle, requires a value and a tolerance per check, requires a planted defect that the check must catch. The QA agent refuses `PASS` while the slot still holds the `TODO(rforge-harness)` marker. | The only accuracy discipline, but an empty template the package must fill |
| `lib/harness_templates/core/agents/implementer.md:17` | Never widen a tolerance to get green. | Rule, advisory |
| `lib/rhub.py:32` (`r:rhub` default preset) | The default preset includes `atlas`, so an alternate BLAS runs. `nold` (no long double), `mkl` and `clang-ubsan` are allowed tokens but in no preset. | Platform arithmetic, partial |
| `lib/scaffold.py:214,224` (`r:use-test`) | Generates `TODO` placeholders and says not to guess expected values. | Incidental guard |

## 2. Gaps (grep found no coverage)

- Nothing inspects test tolerances: absolute versus relative, or a bound that ignores the data's scale (the ADR's N-9 case).
- Nothing checks RNG seeding, `ncores` invariance or `mc.set.seed`, log-scale versus raw-scale decisions, or overflow and underflow.
- `lib/cranlint.py:603` (`check_test_config`) checks only the testthat edition.
- `docs/guides/dev-cycle.md:326,336` mentions a `test-numerical.R` file in a suggested layout. That is a convention, and nothing enforces it.

## 3. Connection to existing work

- medfit: `planning/specs/ADR-numerical-conventions-2026-12.md` (decisions N-1 to N-9, status proposed) and the checks plan.
- savant: the `numerical-review` skill (ordered range rules, fenced reviewer prompt).
- rforge reaches neither. The natural carrier is the harness: the `stats` profile already has an oracle slot and a QA agent; a numerics section there could point at the conventions without copying them.

## 4. Ideas, ranked

| # | Idea | Cost | Acts at | Would not catch |
|---|---|---|---|---|
| 1 | Add an optional numerics section to the `stats` `oracle-check` template (a pointer to the conventions, not a copy) | small: template and tests | writing, review | anything a package does not encode |
| 2 | An `r:rhub` `numerics` preset: `linux`, `atlas`, `nold`, `mkl`, `clang-ubsan` | tiny: one preset, docs, test | CI, pre-submission | algorithmic instability |
| 3 | An advisory test-tolerance lint (absolute bounds, missing `tolerance =`), the ADR's N-9 scanner, in the `r:test` pre-flight | medium; false-positive risk | writing | wrong algorithms |
| 4 | Point the harness reviewer at the savant `numerical-review` skill | small | review | Chat and Cowork do not share skills |
| 5 | A new numerical-accuracy command | high | none | Not recommended: the right check is domain-specific, so a generic command would duplicate the ADR |

Recommendation: start with 1, then 2. Both are small, use machinery rforge already has, and do not pretend to judge a package's numerics. Idea 3 is a later, separately reviewed item because of its false-positive risk.

## 5. Open questions

- Should the numerics pointer live in rforge (a template) or stay in the packages that need it?
- Is `nold` worth a default preset slot, given R-hub runtime and network cost?
- Who owns the tolerance policy across MediationVerse: the ADR (medfit) or a shared place?
