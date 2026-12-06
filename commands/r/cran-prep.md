---
name: rforge:r:cran-prep
description: Per-package CRAN gate — document→lint→spell→urlcheck→test→coverage→check (+strict noSuggests/suggests-only passes)→Tier 4 advisory→revdep, writes cran-comments.md
argument-hint: "[package] [--goodpractice] [--multi-platform] [--no-revdep] [--incoming]"
arguments:
  - name: package
    description: Package path (defaults to current directory)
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

## Process
```bash
python3 -m lib.rcmd --kind cran-prep --path "<path>"   # + --goodpractice / --multi-platform / --no-revdep / --incoming
```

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
| `revdep` | reverse-dependency check (skip with `--no-revdep`) | yes |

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
  incomplete outcomes, not passes. The run has a 15-minute timeout.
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
