# 📦 CRAN release prep: thorough, r:check, release

⏱️ 15 minutes • 🟡 Intermediate • ✓ 4 steps

!!! tip "TL;DR (30 seconds)"
    - **What:** Take one or more packages from "code complete" to "submitted to CRAN."
    - **Why:** rforge can now run the full per-package gate (`r:cran-prep`) **and** plan ecosystem submission order (`release`).
    - **How (single package):** `/rforge:r:cran-prep` → fix blockers → repeat → `/rforge:release`.
    - **How (ecosystem):** `/rforge:docs:check` → `/rforge:r:cran-prep` per package → `/rforge:thorough` → `/rforge:release`.
    - **Next:** Submit via CRAN's web form (rforge plans the order; it doesn't upload).

> **For whom:** Maintainer preparing a CRAN submission (single package or
> ecosystem).
> **Prior knowledge:** You've built the package and want to ship it.

!!! note "Reading time vs. run time"
    The 15 minutes covers reading only. The actual checks take longer
    because `R CMD check --as-cran` and `revdepcheck` are slow.

!!! note "What rforge runs vs. what you run (v2.2.0+)"
    As of v2.2.0, `/rforge:r:cran-prep` **does** run the heavy checks
    (document → lint → spell → urlcheck → test → coverage → `R CMD check
    --as-cran` → revdepcheck) and writes `cran-comments.md`. It still does
    **not** upload to CRAN — submission is via the CRAN web form.
    For ecosystem-level planning (submission order, cross-package deps),
    `/rforge:thorough` and `/rforge:release` remain orchestration-only.

## The release pipeline at a glance

```mermaid
flowchart TD
    A["/rforge:docs:check<br/>docs vs API audit"] --> B

    subgraph "Per-package gate (v2.2.0+)"
        B["/rforge:r:cran-prep<br/>document→lint→spell→urlcheck<br/>test→coverage→check(--as-cran)→revdep<br/>writes cran-comments.md"]
    end

    B --> C{"ready / warn / blocked?"}
    C -- "blocked" --> D["Fix blockers<br/>(loop back)"]
    D --> A
    C -- "ready or warn" --> E["/rforge:thorough<br/>ecosystem rollup"]
    E --> F["/rforge:release<br/>CRAN submission order"]
    F --> G["Submit via<br/>CRAN web form"]
```

## Step 1: Catch documentation drift early

Documentation problems are the most common avoidable CRAN rejection. Audit
the docs against the API first, while fixes are cheap:

```text
/rforge:docs:check
```

```text
scope: package medfit at /path/to/medfit
error signature-named-arg    vignettes/intro.qmd:154  `BootstrapResult()` has no argument `converged` (formals: estimate, ci_lower, ...)
warn  signature-names        vignettes/refcard.qmd:13  listing of `joint_effects()` names `theta`, which is not a formal (formals: object, estimates)
checked 18 of 22 exported functions (3 no-usage, 1 variadic not checked)
```

An `error` is a call that would fail as written; a `warn` is a candidate to check by hand.
It does not check NEWS.md or run examples. See [Docs audit](../guides/docs-audit.md).

!!! note "The description-sync skill backs this up automatically"
    rforge ships a `description-sync` validation skill that checks your
    `DESCRIPTION` `Version:` matches the top entry in `NEWS.md` /
    `CHANGELOG.md` — the single most common pre-CRAN slip. It's pure shell,
    needs no R, and runs autonomously. See [Hooks & Skills](../hooks-and-skills.md).

## Step 2: Run the full CRAN-prep gate (v2.2.0+)

### 2a. Run the gate and read the verdict

For most submissions, use the orchestrating command:

```text
/rforge:r:cran-prep
```

This sequences document → lint → spell → urlcheck → test → coverage →
`R CMD check --as-cran` → revdep and writes `cran-comments.md`. It returns
one of three verdicts:

| Verdict | Meaning |
|---------|---------|
| `ready` | No blockers recorded. Review skipped or incomplete checks before submission |
| `warn` | Review real NOTEs and skipped or incomplete checks |
| `blocked` | A stage errored, or the reverse-dependency check failed or was incomplete (`--no-revdep` does not block) — fix and re-run |

```text
✅ CRAN PREP — medfit v2.0.0

document   ok    ✅
lint       ok    ✅
spell      ok    ✅
urlcheck   ok    ✅
test       ok    ✅  (187 passed)
coverage   ok    ✅  (92%)
check      ok    ✅  1 NOTE (classified spurious — "New submission")
revdep     ok    ✅  no broken packages

Verdict: ready
cran-comments.md written → review before submitting
```

!!! tip "NOTEs are classified automatically"
    `r:cran-prep` tags each NOTE as `spurious` (expected on first submission,
    e.g. "New submission" or "checking CRAN incoming feasibility") or `real`
    (needs attention).

    - Spurious NOTEs do not block `ready`.
    - Real NOTEs downgrade the verdict to `warn`.

### 2b. Know what runs by default

!!! note "Strict flavor passes run by default"
    The gate runs the `check` stage **plus two strict flavor passes**:

    - `check (noSuggests)` (`_R_CHECK_DEPENDS_ONLY_=true`)
    - `check (suggests-only)` (`_R_CHECK_SUGGESTS_ONLY_=true`)

    Each runs with `--run-donttest`. These emulate CRAN's post-acceptance
    flavors and catch a `Suggests` package used unconditionally (which plain
    `--as-cran` misses). A strict-pass **ERROR blocks `ready`**.

    It also adds **advisory** Tier 4 stages:

    - `description` (DESCRIPTION incoming nits)
    - `build-hygiene` (planning/dev docs that would ship in the tarball, with
      the exact `.Rbuildignore` fix)
    - `docs-consistency`
    - `site-leaks` (files the pkgdown site would publish)
    - `cran-tests` (runs the tests the way CRAN does; skip with `--no-cran-tests`)
    - `submission-holds` (opt-in with `--submission-holds`; reads CRAN's public queue pages)

    Tier 4 stages surface as `warn` and **never block** `ready`. The stage list and
    flags are in the [CRAN submission guide](../guides/cran-submission.md).

!!! warning "Behavior change — a package green today can turn red"
    Because the strict passes are on by default, a package that reports 🟢
    `ready` under `--as-cran` alone can turn 🔴 once `check (noSuggests)`
    detects a `Suggests` package used unconditionally. This is intended.
    **Fix:** move the package to `Imports`, or guard with
    `requireNamespace()` in code **and** `skip_if_not_installed()` in tests.

### 2c. Optional flags

When the development branch has moved on, run `/rforge:r:cran-prep --tag v1.2.3` with your release tag. Review the returned draft, then run `/rforge:r:cran-prep --check --tag v1.2.3` on the package's existing comments.

The returned draft ends with an `rforge-cran` block whose `read:` and `not-run:` values are `TODO`. Replace them with the date you read CRAN's check page and the exact flavor names that were not run, and copy the block into the `cran-comments.md` you submit (a tagged run never overwrites existing comments).

Then rerun `--check`: the audit stays incomplete (exit 2) until the block is filled in. See [release evidence](../guides/cran-submission.md#release-evidence) for the network check and log options.

```text
/rforge:r:cran-prep --no-revdep         # records that the check was not run
/rforge:r:cran-prep --goodpractice      # add advisory goodpractice checks
/rforge:r:cran-prep --multi-platform    # dispatch win-builder + R-hub async
/rforge:r:cran-prep --incoming          # add the opt-in CRAN-incoming check pass
```

**For a single targeted check** (no orchestration), use:

```text
/rforge:r:check --as-cran
```

See [CRAN submission with rforge](cran-submission-with-rforge.md) for the
full per-package walkthrough.

## Step 3: Roll up the whole ecosystem

```text
/rforge:thorough "Prepare mediationverse for CRAN"
```

`/rforge:thorough` runs the status rollup across all packages…

```bash
python3 -m lib.status --path . --format text
```

…and then **recommends the R-side checks for you to run yourself** (it does
not run them — that's Step 2's territory, per package):

```text
Recommended R-side checks (run in your shell):
  R CMD check --as-cran .
  Rscript -e 'devtools::test()'
  Rscript -e 'covr::package_coverage()'
```

Paste the results back and rforge combines them with the lib-status rollup
into a release-readiness summary.

!!! abstract "Why thorough doesn't run R checks"
    `/rforge:thorough` is an ecosystem rollup — it aggregates health across
    all packages, not a single one. The per-package R execution lives in
    `/rforge:r:cran-prep` (v2.2.0+). `thorough` focuses on fast cross-package
    aggregation and surfaces drift; `cran-prep` does the heavy single-package
    gate.

## Step 4: Plan the submission order

For an ecosystem, you can't submit in arbitrary order — CRAN needs each
dependency *approved and available* before its dependents pass incoming
checks. `/rforge:release` computes the sequence.

### 4a. Get the plan

```text
/rforge:release
```

```text
🚀 CRAN RELEASE PLAN

Submission Order (by dependency):
1. medfit v2.0.0
   Status: ✅ Ready
   Submit: Now

2. probmed v1.5.0
   Status: ⏳ Waiting (needs medfit on CRAN)
   Submit: +2 weeks (after medfit approval)

3. medsim v1.3.0
   Status: ⏳ Waiting
   Submit: +2 weeks

4. mediationverse v1.1.0
   Status: ⏳ Waiting (needs all deps)
   Submit: +4 weeks

Timeline: 4-6 weeks total
```

### 4b. See what blocks a package

Add `--detailed` for per-package readiness with reverse-dependency checks:

```text
/rforge:release --detailed
```

If a package isn't ready, the plan tells you exactly what's blocking it:

```text
1. medfit v2.0.0
   Status: ❌ NOT READY
   Blockers:
     • 3 failing tests
     • NEWS.md incomplete
     • R CMD check has 1 actionable NOTE
   Fix time: ~4 hours
```

That's your signal to loop back to Steps 1–2 for that package.

## A realistic single-package release

Most releases are one package, not a whole verse. The condensed flow:

```text
/rforge:docs:check medfit        # 1. docs content audit (README/vignette calls vs exports)
/rforge:r:cran-prep              # 2. full gate: runs all checks + writes cran-comments.md
# ... fix anything flagged, re-run until "ready" ...
/rforge:release medfit           # 3. confirm ecosystem readiness + submission order
# → review cran-comments.md, submit via https://cran.r-project.org/submit.html
```

For multi-platform verification before submission:

```text
/rforge:r:cran-prep --multi-platform   # dispatches win-builder + R-hub (async)
/rforge:r:winbuilder                   # or run individually
/rforge:r:rhub                         # add --preset numerics for the linux, atlas, nold and mkl platforms
```

## Pre-submission checklist

- [ ] `/rforge:docs:check` has no errors (the default audit does not check NEWS.md or run examples: `description-sync` and `r:check` cover those)
- [ ] `description-sync` passes (DESCRIPTION version == NEWS top entry)
- [ ] DESCRIPTION has `Language: en-US` (or correct BCP 47 code) if package has `man/` or `vignettes/` dirs
- [ ] DOI references in DESCRIPTION use `<doi:10.xxx/yyy>` angle-bracket format, not bare `doi:` or raw `https://doi.org/` URLs
- [ ] `/rforge:r:cran-prep` → verdict `ready` (or `warn` with all NOTEs reviewed)
- [ ] `cran-comments.md` reviewed and accurate — you'll paste this into the CRAN form
- [ ] Multi-platform: win-builder and/or R-hub dispatched and results reviewed
- [ ] `/rforge:release` → package shows ✅ Ready
- [ ] For ecosystems: submit in the order `/rforge:release` gives, waiting
      for each approval before the next

### Optional documentation release gates

A site-only check needs one package and an explicitly supplied `--site URL`;
`--ref` selects a local immutable source snapshot. README replay uses
`--run-examples --examples-budget-seconds 300 --fail-on warn`. Completed A2
discrepancies are warnings, so `--fail-on error` permits them. Both enabled
thresholds return 2 for incomplete coverage. Source assertions do not certify
rendered README output, and this replay does not replace `R CMD check`.

## Next steps

- **[CRAN submission command guide](../guides/cran-submission.md)** — every command's flags, tiers, and the safety model
- **[Ecosystem orchestration](ecosystem-orchestration.md)** — if the
  release surfaced a needed cross-package change, plan it with
  `/rforge:cascade`.
- **[Configuration](../configuration.md)** — set your `cran_mirror` and
  `vignette_engine` so checks use the right defaults.

Syntax lookup: [REFCARD](../REFCARD.md) (`thorough`, `r:check`, `docs:check`, `release`).
