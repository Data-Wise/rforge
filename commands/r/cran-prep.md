---
name: rforge:r:cran-prep
description: Per-package CRAN gate — document→lint→spell→urlcheck→test→coverage→check (+strict noSuggests/suggests-only passes)→Tier 4 advisory→revdep, writes cran-comments.md
argument-hint: "[package] [--tag TAG] [--check [--check-log FILE]] [--goodpractice] [--multi-platform] [--no-revdep] [--no-cran-tests] [--submission-holds] [--incoming]"
arguments:
  - name: package
    description: Package path (defaults to current directory)
    required: false
    type: string
  - name: tag
    description: Use an exact local release tag at the package repository root
    required: false
    type: string
  - name: check
    description: Audit existing comments (freshness, source, day counts, declared platform gaps) using CRAN flavor data over the network
    required: false
    type: boolean
    default: false
  - name: check-log
    description: Additional check log path for --check
    required: false
    type: string
  - name: goodpractice
    description: Also run the advisory goodpractice bundle
    required: false
    type: boolean
    default: false
  - name: multi-platform
    description: Dispatch win-builder + R-hub (async)
    required: false
    type: boolean
    default: false
  - name: no-revdep
    description: Skip the reverse-dependency check
    required: false
    type: boolean
    default: false
  - name: no-cran-tests
    description: Skip the advisory CRAN-mode test report (the stage runs the package tests once more)
    required: false
    type: boolean
    default: false
  - name: submission-holds
    description: Add the opt-in network check of CRAN's submission holds (incoming queue, settle time, spacing, version increase); advisory
    required: false
    type: boolean
    default: false
  - name: incoming
    description: Add the opt-in CRAN-incoming check pass (check (incoming)) on top of the default strict flavor passes
    required: false
    type: boolean
    default: false
---

# R Package CRAN-Prep Gate

Run the full per-package CRAN-readiness sequence and generate `cran-comments.md`.
Composes with `/rforge:release` (this = single-package gate; release = cross-package
submission ordering).

## Usage

```text
/rforge:r:cran-prep [package] [--tag TAG] [--goodpractice] [--multi-platform] [--no-revdep] [--no-cran-tests] [--submission-holds] [--incoming]
/rforge:r:cran-prep [package] --check [--tag TAG] [--check-log FILE]
```

## Process
```bash
python3 -m lib.rcmd --kind cran-prep --path "<path>"   # + --goodpractice / --multi-platform / --no-revdep / --no-cran-tests / --submission-holds / --incoming
```

Pass the selected flags through to the module. With `--tag TAG`, use only a
trusted local tag. This runs package code from an isolated archive, skips
documentation regeneration and rejects `--multi-platform`. Show the source
commit, measured test counts, warnings and exact `cran_comments_path`.
If the file already exists, show the separate draft path and leave merging to the user.

With `--check`, run only the read-only audit. It contacts CRAN. Report
`findings` with line numbers, the latest available check log and the `not_run`
flavors (`null` when no `rforge-cran` block was read). Exit 0 means no detected findings, 1 means review and 2 means incomplete
or invalid input. Never interpret this audit as a submission verdict. Pass
`--check-log FILE` for an external check log and `--tag TAG` to verify the recorded
commit. Do not add preparation or dispatch flags in audit mode.

## Stage sequence

By default the gate runs (in order):

| Stage | What it does | Blocks `ready`? |
|-------|--------------|-----------------|
| `document` → `lint` → `spell` → `urlcheck` → `test` → `coverage` | dev-cycle + quality stages | per their existing semantics |
| `check` | `R CMD check --as-cran` + NOTE classifier | yes (errors / real NOTEs) |
| `check (noSuggests)` | strict flavor pass — `_R_CHECK_DEPENDS_ONLY_=true` + `--run-donttest` | **yes** |
| `check (suggests-only)` | strict flavor pass — `_R_CHECK_SUGGESTS_ONLY_=true` + `--run-donttest` | **yes** |
| `check (incoming)` | **opt-in (`--incoming`)** — CRAN-incoming `_R_CHECK_*` bundle | yes (only when requested) |
| `tarball-check` | `devtools::build()` → `tar -tzf` inspect → `rcmdcheck(tarball, --as-cran)` | **yes** |
| `description` | Tier 4 — DESCRIPTION incoming nits (non-`Authors@R`/no `cph`, weak/echoed `Title`, `Description` not a complete sentence, stale `Date`) | **no — advisory** |
| `build-hygiene` | Tier 4 — planning/dev docs that would ship in the tarball; emits the exact `.Rbuildignore` regex to add | **no — advisory** |
| `docs-consistency` | Tier 4 — lightweight advisory staleness/dangling-ref check | **no — advisory** |
| `test_config` | Tier 4 — warns if `Config/testthat/edition` is absent or set to `"2"` (CI snapshot failures) | **no — advisory** |
| `site-leaks` | Tier 4 — flags stray scratch files pkgdown would render + publish (root `*.md` + non-`.Rd` `man/` + non-vignette `vignettes/`), minus the allowlist | **no — advisory** |
| `locale-use` | scan testthat files for locale setters, guards, exemptions and possible collation-sensitive operations | **no — advisory** |
| `locale-emul` | run testthat under C collation with accepted-but-ignored locale changes and UTF-8 character handling | **no — advisory** |
| `cran-tests` | Tier 4 — builds the tarball and runs `tests/testthat.R` the way CRAN does (`NOT_CRAN` and `CI` removed), then reports files present, run and filtered out, and tests skipped (skip with `--no-cran-tests`) | **no — advisory** |
| `submission-holds` | **opt-in (`--submission-holds`), network** — reads CRAN's public pages for your package: in an incoming queue, published under 48 hours or 30 days ago, version not above CRAN's | **no — advisory** |
| `revdep` | reverse-dependency check (skip with `--no-revdep`) | yes |

When reporting `cran-comments.md`, preserve the reverse-dependency result.
`--no-revdep` means the check was skipped. Missing or failed checks are incomplete. A failed or incomplete reverse-dependency check makes the verdict `blocked`
and the command exits 1; a `--no-revdep` skip does not.
List broken packages and leave maintainer contact to the user. Never infer that
there are no dependents or that anyone has been notified.

Also runs by default: **Tier 1b** — verify the PDF reference manual builds; `warn` (never
block) if no LaTeX is available.

**Strict passes (Tier 2) run BY DEFAULT.** A strict-pass **ERROR blocks the `ready`
verdict** and appends the blocker `noSuggests/donttest check failed (Suggests used
unconditionally?)`. Mechanism: `rcmdcheck`'s `env=` named vector — no `devtools`, no
subprocess-layer change. These are the same passes `/rforge:r:check --strict` runs.

**Tier 4 stages (`description`, `build-hygiene`, `docs-consistency`, `test_config`,
`site-leaks`) are pure-Python, advisory, and NEVER block `ready`** — they surface as `warn`
only. (A build-hygiene finding can still block *indirectly* once R's own "non-standard
top-level files" NOTE fires in the `check` stage.) Backed by the pure-stdlib `lib/cranlint.py`
and `lib/sitelint.py` modules.

!!! warning "Behavior change — a package that is `ready` today can turn `blocked`"
    Because the strict flavor passes now run by default, a package that reports 🟢 `ready`
    under `--as-cran` alone can turn 🔴 once the `check (noSuggests)` pass detects a
    `Suggests` package used unconditionally. This is intended.

    **Fix:** A `Suggests` package is used unconditionally. Move it to `Imports`, or guard with
    `requireNamespace()` in code **and** `skip_if_not_installed()` in tests.

### CRAN-mode test report (#163)

`cran-tests` runs by default after `locale-emul` and before `revdep`. It never blocks
`ready`: a finding makes the stage `warn` only. It builds the tarball and uses the `tests/`
inside it (so `.Rbuildignore`d test files are not counted), installs the tarball to a
temporary library, and runs `tests/testthat.R` under `Rscript --vanilla` with `NOT_CRAN` and
`CI` removed from the child environment. A JUnit reporter is injected through
`options(testthat.default_check_reporter = ...)`.

- It reports `files_present`, `files_run`, `files_filtered` (names, capped at 20 plus a
  count), `files_all_skipped`, `tests_run`, `tests_skipped` and `elapsed_seconds`, and one
  line: `CRAN-mode tests: N of M files ran (K filtered out by tests/testthat.R), S of T
  tests skipped, X.X s`.
- It warns when files are filtered out, when any file is all-skipped, when no file ran, or
  when `tests/testthat/` has files but `tests/testthat.R` never calls `test_check()`, or
  when `tests/testthat.R` exits with an error although no test failed (`driver_error`), or
  when any test fails (`tests_failed`; the run drops `NOT_CRAN` and `CI`, so earlier stages that ran
  with `NOT_CRAN=true` can pass while a CRAN-only test fails).
- It fails closed: no or unparsable XML, an install failure, a timeout (15 minutes), a
  missing engine (testthat, pkgbuild, jsonlite, xml2, R), or a package that overrides the reporter
  is `incomplete` with a reason, never a pass. A failing test is a `tests_failed`
  warning; the `check` stage still decides `ready`.
- The stage executes package code, so it is recommend-only for the orchestrator. Direct use:
  `python3 -m lib.rcmd --kind cran-tests --path <path>`.
- The elapsed time is local. It says little about CRAN's builders.

### CRAN submission holds (advisory, opt-in)

`--submission-holds` adds a `submission-holds` row after `cran-tests`. It makes read-only requests to
`cran.r-project.org` (the `incoming/` queue listings, the package page and the `Archive/` listing),
never submits anything and never blocks `ready`. Findings:

- `queued`: the tarball is in an incoming queue; CRAN asks for no further submission of a package
  while an upload is pending and you have no reply.
- `settling`: published two days ago or less (the page has a date, not a time); CRAN asks you to wait
  at least 48 hours for the check page to update before submitting corrections.
- `too_soon`: published under 30 days ago. `within_guidance` (info, no warning): 30 to 59 days. CRAN's
  "no more than every 1-2 months" is guidance for established packages, not a block, and fixes for
  CRAN-reported problems are the usual exception.
- `version_not_increased`: the DESCRIPTION version is not above CRAN's or the archive's.

An unreachable or unparsable page is `incomplete`, never a pass. A package not yet on CRAN skips the
date and version checks and says so. The reviewer-named folders under `/incoming/` are not scanned and
the listings can lag a fresh upload, so an empty result is not proof that nothing is pending. Direct
use: `python3 -m lib.rcmd --kind submission-holds --path <path>`. To see whether CRAN's wording has
changed: `python3 -m lib._cransubmit policy` (add `--save` to keep the snapshot).

### Locale-collation advisory tier (#162)

Both rows run by default before revdep. They report `warn` on a failed or
incomplete check without adding a release blocker. Review the row's
`outcome`, findings and messages even when the overall verdict is `ready`.

- `locale-use` classifies relevant `tests/testthat/test*.R` files as
  guarded, exempt or unguarded. It recognizes an executable
  `skip_if(collation_is_c())` or `skip_if_not(!collation_is_c())` guard
  (define the helper using actual sorting, not the requested locale).
  Comments and quoted examples cannot satisfy the guard. A deliberate
  locale-invariant test may use a standalone
  `# rforge: locale-exempt: reason for invariance` comment in that file.
  Sorting/ranking calls are heuristic candidates even without a setter;
  numeric sorting may be a false positive. File-level recognition is not
  proof of control flow or the correctness of a guard.
- `locale-emul` runs the source testthat suite in a separate R process
  with `LC_COLLATE=C`, verifies UTF-8 character handling, and masks
  `Sys.setlocale` for LC_COLLATE and LC_ALL only. Other locale categories
  retain their normal behavior. It reports failed tests, skips and passes.
  No R, missing engines, timeout, or unavailable UTF-8 locale are explicit
  incomplete outcomes, not passes, and so is a run where every test skips (no
  passing test means the emulation exercised nothing). The run has a 15-minute timeout.
  This reproduces the accepted-but-not-honored failure mode, not the
  complete CRAN macOS environment. Historical smoke tests target the original
  medfit v0.21.3 and corrected v0.22.2 test file, pinned by commit; the normal
  CRAN-prep stage always runs the full suite. It does not emulate ICU/stringi
  collation or environment-variable changes in other processes.

CRAN flavors use several locales (e.g. en_US.UTF-8, en_GB.UTF-8, C.UTF-8
and German_Germany.utf8). Repeated testthat runs with only LC_ALL changed
are insufficient because testthat pins collation to C. Do not use
LC_ALL=C for the emulator: that can break unrelated UTF-8 tests.

`--incoming` adds the opt-in `check (incoming)` row on top of the default strict passes.

## Output Format
```markdown
## CRAN-Prep: {package} v{version}
### Status: {🟢 ready / 🟡 warn (open notes) / 🔴 blocked}
| Stage | Result |
|-------|--------|
{one row per stages[] with its status dot}
{If blockers: "### Blockers" list}
{If dispatched: "### Dispatched (async)" — winbuilder/rhub + where to check}
- cran-comments.md: {cran_comments_path}
### Next
{If ready: "→ hand off to /rforge:release for submission ordering"}
{else: fix blockers and re-run}
```

## Related Commands
- `/rforge:release` — ecosystem-level submission ordering (consumes this verdict)
- `/rforge:r:revdep`, `/rforge:r:check`, `/rforge:r:winbuilder`, `/rforge:r:rhub` — individual stages
- `/rforge:r:cycle` — quick dev loop (doc→test→check); cran-prep is the submission gate
