# 📦 CRAN submission commands

⏱️ **12 minutes** • 🔴 Advanced • ✓ 7 commands

!!! tip "TL;DR (30 seconds)"
    - **What:** The `r:` commands that take a package from "code complete" to "live on
      CRAN" — `revdep`, `goodpractice`, `winbuilder`, `rhub`, `cran-prep`, and `submit`.
    - **Why:** Each plays a distinct role on the path to submission: a blocking **gate**, an
      advisory bundle, async multi-platform **dispatch**, the full per-package gate, and the
      submission **handoff**.
    - **How:** `r:cran-prep` (gate) → `r:winbuilder` / `r:rhub` (dispatch) →
      `r:submit` (handoff) → `r:submit --promote` (on acceptance).
    - **Safety:** everything that writes a file or hits the network is **recommend-only** —
      `r:submit` **never uploads to CRAN automatically**.
    - **Next:** the task walkthroughs in [CRAN submission with rforge](../tutorials/cran-submission-with-rforge.md)
      and [CRAN release prep](../tutorials/cran-release-prep.md).

> **For whom:** an R-package developer preparing a CRAN submission who wants the *complete*
> behavior and safety model of this command family — every flag, what each engine does,
> what blocks, and what only dispatches or recommends.
> **Prior knowledge:** a package that passes the [dev cycle](dev-cycle.md) (`r:cycle`), and
> an R package registered with `/rforge:init`.

---

## What this family covers

These seven commands cover the **submission stretch** of the package lifecycle — after the
inner [dev cycle](dev-cycle.md) and the [quality](quality.md) passes, but before (and
during) CRAN's review. They fall into four tiers:

- **Gate** — runs locally, returns a verdict, and a hard finding **blocks** progress.
- **Advisory** — surfaces suggestions; never blocks, never changes a verdict.
- **Dispatch** — fires an *async* remote check and returns immediately with a `dispatched`
  status; results arrive out-of-band (email / Actions tab).
- **Handoff** — wraps the moment of submission; prepares artifacts, then hands the actual
  CRAN upload back to you.

| Command | Tier | Blocks? | Engine |
|---------|------|---------|--------|
| `r:revdep` | gate (reverse-dep) | yes — broken downstream | `revdepcheck` via `lib.rcmd` |
| `r:goodpractice` | advisory | no | `goodpractice` via `lib.rcmd` |
| `r:winbuilder` | dispatch (async) | no — returns `dispatched` | `lib.rcmd` when available; devtools fallback when `lib.rcmd` is not importable |
| `r:rhub` | dispatch (async) | no — returns `dispatched` | `rhub::rhub_check` via `lib.rcmd` |
| `r:macbuilder` | dispatch (async, upload) | no — returns `dispatched` only after a preview and your yes | `devtools::check_mac_*` via `lib.rcmd` |
| `r:cran-prep` | gate (full per-package) | yes — strict ERROR blocks `ready` | `lib.rcmd` (`cran-prep`) + `lib.cranlint` (Tier 4) |
| `r:submit` | handoff | no — **never auto-submits** | `lib.ghrelease` (+ `lib.runiverse` for `--universe`) |

All are **single-package** — they act on the path you pass (or the current directory). For
ecosystem-level submission *ordering*, use `/rforge:release` (it consumes `cran-prep`'s
verdict and sequences multi-package submissions). For the engine details behind these, see
the [`rcmd`](../reference/rcmd.md), [`cranlint`](../reference/cranlint.md),
[`ghrelease`](../reference/ghrelease.md), and [`runiverse`](../reference/runiverse.md)
references.

## The recommended order

```mermaid
flowchart TD
    A["/rforge:r:cran-prep<br/>full per-package GATE<br/>→ ready / warn / blocked"] --> B{"ready?"}
    B -- "blocked" --> X["fix blockers<br/>(loop back)"]
    X --> A
    B -- "ready / warn" --> C["/rforge:r:winbuilder<br/>+ /rforge:r:rhub<br/>async DISPATCH"]
    C --> D["/rforge:r:submit<br/>build + GitHub pre-release<br/>+ CRAN submit HANDOFF"]
    D --> E["you submit to CRAN<br/>(web form / submit_cran())"]
    E --> F["/rforge:r:submit --promote<br/>flip pre-release → full release<br/>on acceptance"]
```

`r:revdep` runs **inside** `r:cran-prep` by default; run it standalone only for a quick
downstream-impact check. `r:goodpractice` is an optional advisory pass you can fold in with
`r:cran-prep --goodpractice`.

---

## `r:revdep` — reverse-dependency gate

Runs `revdepcheck::revdep_check()` against your package's **CRAN downstream** packages — a
hard CRAN obligation for API-changing updates. (Distinct from rforge's *internal* ecosystem
edges in `/rforge:deps` / `/rforge:impact`.) It builds each downstream package, so it can be
slow. If `revdepcheck` is not installed it reports 🟡 plus an install hint.

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to check |

```bash
/rforge:r:revdep
```

**Output / status:** `🟢 none broken` / `🔴 broken downstream`, with the `revdep.broken` count;
broken packages point you at
`revdep/problems.md`. The `revdep.failures` list identifies packages whose checks
could not finish. Broken packages and execution errors prevent a `ready` verdict; inside `r:cran-prep` they make it `blocked` (exit 1), and standalone `r:revdep` exits 1.
`revdep.new_problems` is always empty for now, so the `🟡 new problems` status does not occur; the
engine does not measure new problems yet (#242).

## `r:goodpractice` — advisory best-practice bundle

Runs `goodpractice::gp()` — an **opt-in, advisory** bundle that re-runs `R CMD check`,
`lintr`, and `covr` under the hood, plus extra checks (cyclomatic complexity, TODO/FIXME
scan, DESCRIPTION completeness). It is **not** part of `r:cycle` (that already runs
check/test/document — adding goodpractice would double-run them). Use it as a pre-submission
pass, not on every save. Missing `goodpractice` → 🟡 + install hint.

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to check |

```bash
/rforge:r:goodpractice
```

**Output / status:** `🟢 all checks passed` / `🟡 advisories`, listing each entry from
`goodpractice.checks`. Findings are **advisory** — they never change a `ready`/`warn`/`blocked`
verdict.

## `r:winbuilder` — async win-builder dispatch

Submits the package to [win-builder](https://win-builder.r-project.org/) for a remote
Windows check. **Default (`--platform all`) dispatches three flavors** (devel, release,
oldrelease) in sequence. This is an **async dispatch**: nothing returns synchronously —
results are **emailed to the DESCRIPTION Maintainer** (~30 min). A CRAN pre-submission
obligation for Windows-targeting packages; run it at least once per release, typically
after a clean `r:check --as-cran`. Missing `devtools` → 🟡 + hint.

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to submit |
| `--platform` | string | `all` | `devel` / `release` / `oldrelease` (one flavor) — `all` (devel + release + oldrelease via devtools). For multi-platform R-hub checks, use `/rforge:r:rhub`. |

```bash
/rforge:r:winbuilder                        # default: all 3 win-builder flavors
/rforge:r:winbuilder --platform devel       # R-devel only
/rforge:r:winbuilder --platform release     # current R release only
/rforge:r:winbuilder --platform oldrelease  # previous R release only
```

**Output / status:** `🚀 dispatched` plus `winbuilder.note`. For `all`, each flavor
dispatches in turn — check your inbox for results emails.

## `r:macbuilder` — macOS builder, after a preview and your yes

Submits the package to [CRAN's macOS builder](https://mac.r-project.org/macbuilder/submit.html).
Unlike `r:winbuilder`, this **uploads your package source to a public service** whose job
directories are reachable by anyone who knows or guesses the name, so it runs in three steps:
a read-only preview (package, version, maintainer, the full member listing and a digest), an
explicit yes from you, then the submit. The submit re-checks the tarball it is about to upload
against the digest you approved and refuses on any difference, so a package edited after the
preview is never sent. The digest is also bound to the builder flavor: a preview made for `release`
cannot upload to `devel`, or the reverse, so run a fresh preview for the other flavor. The command
prints the result URL first and does not poll for the result.

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to submit |
| `--release` | boolean | on | R-release builder; mutually exclusive with `--devel` |
| `--devel` | boolean | off | R-devel builder |
| `--mac-flavor` | string | `release` | CLI only (`lib.rcmd`): `release` or `devel`; the submit must use the flavor that was previewed |

```bash
/rforge:r:macbuilder            # preview, confirm, then R-release
/rforge:r:macbuilder --devel    # preview, confirm, then R-devel
```

!!! note "`--preview` never uploads"
    The submit kind refuses `--preview` and sends nothing. The preview is its own kind,
    `macbuilder-preview`, which is read-only.

!!! warning "A pass here is weak evidence for older macOS"
    To see which OS and CPU CRAN's failing flavors use, run `r:cran-status`, and read the OS the
    builder's own log reports. The manual is built too, so LaTeX must be installed.

## `r:rhub` — async R-hub v2 dispatch

Runs `rhub::rhub_check(platforms=...)` — an **async dispatch** to R-hub v2, which triggers
GitHub Actions workflows checking the package across the selected platforms (Linux, Windows,
macOS-ARM, sanitizers). Platforms are **always passed explicitly** (never `NULL`, which would
hang headlessly). Results appear in the **repo's Actions tab** — the URL is built from your
git remote and opened in your browser. Missing `rhub` → 🟡 + hint.

!!! warning "rhub.yaml must already exist — a GitHub remote is required"
    This command **never** runs `rhub::rhub_setup()` (that would create a spurious commit on
    every invocation). `.github/workflows/rhub.yaml` must already exist and be committed; if
    it's missing, the pre-flight hard-stops with `rhub_yaml_missing`. Run `rhub::rhub_setup()`
    in R once and commit the file before dispatching.

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to submit |
| `--platforms` | string | — | Comma-separated list (e.g. `linux,windows,macos-arm64,atlas`); overrides preset |
| `--preset` | string | `cran-submission` | `cran-submission` / `cran-submission-strict` / `sanitizers` / `all-vm` / `numerics` |
| `--rc-mode` | flag | off | Use RC shared runners via `rc_submit()` instead of your own GitHub account |

```bash
/rforge:r:rhub                                    # cran-submission preset (linux, windows, macos-arm64, atlas)
/rforge:r:rhub --preset cran-submission-strict    # adds clang-asan [unstable]
/rforge:r:rhub --preset numerics                  # linux, atlas, nold, mkl
/rforge:r:rhub --platforms linux,windows,macos-arm64
/rforge:r:rhub --rc-mode                          # RC shared runners
```

**When to use `numerics`:** when a package's results depend on floating-point arithmetic
and you want to see them on the platforms CRAN uses for additional checks: `linux` is the
reference run, `atlas` an alternate BLAS, `nold` R built without long double and `mkl`
Intel MKL. R-hub's own platform descriptions come back `NA`, so these meanings come from
the platform names and CRAN's additional-check names. It is not part of the submission
presets because `nold` and `mkl` add run time and queue cost.

!!! warning "Four passes are not evidence of BLAS independence"
    A green `numerics` run shows no crash and no check failure on those platforms. It does
    not show a result is BLAS- or long-double-independent; that is the package's own tests'
    job. The command adds an advisory (`rhub_mkl_weak_evidence`) whenever `mkl` runs, because
    the platform protocol in the medfit numerical ADR (N-8) is still proposed. `--rc-mode`
    takes no platform list, so combined with `--preset` or `--platforms` it adds
    `rhub_rc_mode_ignores_platforms` and the chosen platforms do not run.

**Pre-flight (before dispatch):** missing rhub.yaml or a broken platform (e.g. `macos`,
retired Dec 2025) → hard-stop; missing `pak-version: stable` or a broken default-config
platform, an `mkl` platform, or `--rc-mode` with a chosen platform list → advisory (dispatch continues, finding surfaced).

**Output / status:** `🚀 dispatched` plus `run_url` (the Actions tab) and any advisory
`findings`.

## `r:cran-prep` — the full per-package gate

The orchestrating gate. It sequences the dev-cycle + quality stages, then the strict check
passes, the Tier-4 advisory stages, and the reverse-dependency check, and **writes
`cran-comments.md`**. Composes with `/rforge:release` (this = single-package gate; release =
cross-package ordering).

### Stage sequence

**Default stage sequence (in order):** `document` → `lint` → `spell` → `urlcheck` → `test` →
`coverage` → `check` (`--as-cran` + NOTE classifier) → `check (noSuggests)` → `check
(suggests-only)` → `tarball-check` → `description` / `build-hygiene` / `docs-consistency` /
`test_config` / `site-leaks` / `locale-use` / `locale-emul` / `cran-tests` (Tier 4) → `submission-holds` (opt-in) → `revdep`.

It also verifies the PDF reference manual builds (Tier 1b) — `warn` (never block) if no
LaTeX is available.

!!! note "Tarball check catches source-tree blind spots"
    `tarball-check` builds a source tarball with `devtools::build()` and runs `R CMD check --as-cran`
    on the tarball itself (what CRAN and win-builder see). Source-tree `devtools::check()`
    pre-builds vignettes into `inst/doc/` before R CMD check runs, which can hide missing
    `VignetteBuilder` entries and vignette artifact leaks. The tarball check catches those
    failures and **blocks `ready`** on errors/warnings/real NOTEs.

!!! note "doi.org 403 handling in `urlcheck`"
    `urlcheck` classifies doi.org URLs that return HTTP 403 separately from real broken
    links. 403 responses from doi.org are transient server-side blocks (not dead URLs), so
    they downgrade `urlcheck` status from `error` → `warn` and appear in `doi_blocked_count`
    rather than `broken`. If `urlcheck` reports `🟡 warn` with only doi.org 403s, you may
    proceed to submit — no link is actually broken.

### Flags

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to gate |
| `--goodpractice` | boolean | `false` | Also run the advisory `goodpractice` bundle |
| `--multi-platform` | boolean | `false` | Dispatch win-builder + R-hub (async) |
| `--tag` | string | unset | Use a local release tag or check the recorded commit |
| `--check` | boolean | `false` | Audit existing comments without writing |
| `--check-log` | path | unset | Include another log in the audit |
| `--no-revdep` | boolean | `false` | Skip the reverse-dependency check |
| `--no-cran-tests` | boolean | `false` | Skip the advisory CRAN-mode test report (it runs the package tests once more) |
| `--submission-holds` | boolean | `false` | Add the opt-in network check of CRAN's submission holds (queue, settle time, spacing, version increase); advisory |
| `--incoming` | boolean | `false` | Add the opt-in `check (incoming)` CRAN-incoming `_R_CHECK_*` pass on top of the default strict passes |

```bash
/rforge:r:cran-prep                    # full default gate, writes cran-comments.md
/rforge:r:cran-prep --no-revdep        # first submission, no dependents
/rforge:r:cran-prep --multi-platform   # also dispatch win-builder + R-hub
/rforge:r:cran-prep --incoming         # add the CRAN-incoming check pass
/rforge:r:cran-prep --no-cran-tests    # skip the CRAN-mode test report
```

### Release evidence

```bash
/rforge:r:cran-prep --tag v1.2.3
/rforge:r:cran-prep --check --tag v1.2.3 --check-log /path/to/00check.log
```

**Prepare from a tag.** Run at the package repository root. Rforge resolves the exact local tag to a commit and writes that commit's files, byte for byte, into a temporary directory. `.gitattributes` `export-ignore` and `export-subst` are not applied, and end-of-line and ident conversion is skipped, so the audited tree is exactly what was committed. Missing tags, links, submodules, paths that name or alias `.git`, paths that differ only by case, and package name mismatches stop the run.

Use trusted source only. The checks execute package code. Rforge skips `document` to keep the tagged documentation intact and refuses `--multi-platform`.

The CRAN-mode stage builds its own tarball from the exported tag tree before other checks. The draft identifies the tag and commit. Test cases count reported expectations and skips, including failures, rather than `test_that()` blocks. Check the filtered file count and warnings before quoting numbers. Skipped or unavailable measurements supply no counts.

The counts are local measurements. They say nothing about which tests CRAN actually ran.

**Review the draft.** The tagged run writes `cran-comments.md` in the package root
if absent. If present, it preserves that file and returns a temporary draft in
`cran_comments_path`. Review and merge the evidence and copy what you need: rforge never
deletes that directory, and the operating system clears its temporary directory on its
own schedule. Untagged preparation retains its usual overwrite behavior.
Preparation reports local warnings about the previous file before writing.

**Audit the existing file.** `--check` skips builds and submissions. It reads the package's CRAN check page and the flavor page. It compares the file modification time with the newest available `00check.log` in the package root or a `<package>.Rcheck` directory there or beside it. For logs retained elsewhere, pass `--check-log FILE` using the relevant path from `check_logs`.

A timestamp is a review hint. It cannot establish source identity. Adding `--tag` checks the recorded commit. Without a log, freshness remains unknown.

Declare what you read from CRAN in one fenced block. The audit reads only this
block for platforms and dates; it never parses prose. The fence starts at column 0
and its info string is exactly `rforge-cran`. The text below is illustrative for a
hypothetical release.

````text
```rforge-cran
read: 2026-12-03
not-run: r-release-macos-x86_64
not-run: r-devel-windows-x86_64
```
````

Keys are `read` (one ISO date, required) and `not-run` (zero or more, one exact CRAN flavor name per line, as listed on CRAN's flavors page). An unknown key, a duplicate `read`, a second block, an unclosed fence or a bad date gives a `malformed-block` finding and an incomplete result (exit 2). A `TODO` value, which `r:cran-prep` writes into a new draft, gives `unfilled-block` (incomplete) until you replace it. A flavor name that CRAN does not list gives `unknown-platform` (offline, a name that is not shaped like a flavor).

Fenced code other than the `rforge-cran` block, such as a pasted check log, is ignored. A code fence left open, an `rforge-cran` header spelled any other way (indented, in another case, with extra text, inside a quote or inside another fence) is `malformed-block` too, so a block can never be skipped silently. Without a `00check.log` the audit adds a `no-check-log` note, because the read date cannot be compared with a check run.

The audit also flags feasibility day counts outside fences (`day-count`), a `read` date before the newest check log or in the future (`stale-date`), a file older than the newest check log (`older-than-check`), a missing `cran-comments.md` (`missing-comments`), a source commit that does not match `--tag` (`source-mismatch`), and CRAN pages that could not be read (`cran-unavailable`). Prose that starts with `Not run` gives `legacy-not-run` (a warning); move the list into the block. Without a block, `not_run` is `null` and a `no-declaration` warning appears (exit 1), so text the audit does not recognize as a block can never read as clean.

`not_run` is `null` as well when CRAN could not be read. `not_run` holds the declared flavor names only after a successful CRAN read. A package that is not on CRAN yet is checked against the flavors page alone (`not-on-cran` note).

Every audit carries one `manual-review` note: prose is not read, so compare each
CRAN statement with the CRAN check page yourself. An `ok` result covers structure
only. Exit 0 means no problems detected, 1 indicates findings and 2 indicates
incomplete evidence or invalid input. The audit never grants submission approval.

During preparation, the same audit runs on an existing `cran-comments.md`. Any
warning or incomplete result adds a blocker, so the verdict is `warn`, not
`ready`, until you review the comments.

### Verdicts

| Verdict | Meaning |
|---------|---------|
| `🟢 ready` | All blocking stages clean — proceed to dispatch / submit |
| `🟡 warn` | Passed, but has real NOTEs or advisory findings — review first |
| `🔴 blocked` | A blocking stage errored, or the reverse-dependency check failed or was incomplete — fix and re-run |

Exit codes: `ready` and `warn` exit 0, `blocked` exits 1; `--check` exits 0 (clean), 1 (findings) or 2 (incomplete).

The result table is one row per stage with its status dot; `🔴 blocked` lists the blockers,
`--multi-platform` adds a "Dispatched (async)" section, and the footer reports
`cran-comments.md`'s path.

Read the reverse-dependency section of `cran-comments.md` before submission. With `--no-revdep`, it says the checks were not run. A missing engine, a failed check or an unavailable summary leaves results incomplete and makes the verdict `blocked` with exit 1; `--no-revdep` alone does not block. Resolve the problem and rerun the check.

If the report names broken packages, contact their maintainers separately. Rforge does not send notifications.

### Strict passes and Tier 4

!!! note "Strict passes run by default; a strict ERROR blocks `ready`"
    The two strict flavor passes — `check (noSuggests)` (`_R_CHECK_DEPENDS_ONLY_=true`) and
    `check (suggests-only)` (`_R_CHECK_SUGGESTS_ONLY_=true`), each with `--run-donttest` —
    run **by default** and emulate CRAN's post-acceptance flavors. A strict-pass **ERROR
    blocks `ready`** and appends the blocker *"noSuggests/donttest check failed"*. These are
    the same passes `r:check --strict` runs.

!!! warning "Behavior change — a package green today can turn red"
    Because the strict passes are on by default, a package that reports 🟢 `ready` under
    `--as-cran` alone can turn 🔴 once `check (noSuggests)` detects a `Suggests` package used
    unconditionally. This is intended. **Fix:** move it to `Imports`, or guard with
    `requireNamespace()` in code **and** `skip_if_not_installed()` in tests.

The **Tier 4** stages (`description`, `build-hygiene`, `docs-consistency`, `test_config`,
`site-leaks`) are pure-Python ([`lib.cranlint`](../reference/cranlint.md) +
[`lib.sitelint`](../reference/sitelint.md)), **advisory**, and **never block `ready`** — they
surface as `warn` only. `build-hygiene` scans both the source tree and, when a tarball was
built, the tarball itself for planning/dev docs and build artifacts (``.quarto/``, ``_freeze/``,
``.html``, ``*_files/``) that would ship. (A `build-hygiene` finding can still block *indirectly*
once R's own "non-standard top-level files" NOTE fires in the `check` stage.)

### The CRAN-mode test report (`cran-tests`)

!!! tip "TL;DR (30 seconds)"
    `cran-tests` runs your tests the way CRAN does and counts which files ran. It warns when
    your `tests/testthat.R` filters files out. It never blocks `ready`.

**Why it exists.** medfit 0.22.2's `tests/testthat.R` ran a 49-file smoke subset (of 250
files) when `NOT_CRAN` is unset. The test that failed on CRAN's macOS builders was outside
the subset, so it never ran there, and nothing said so.

**What it does.** It builds the tarball (so `.Rbuildignore`d test files are not counted),
installs it to a temporary library, and runs `tests/testthat.R` under `Rscript --vanilla`
with `NOT_CRAN` and `CI` removed from the child's environment. A JUnit reporter is injected
through `options(testthat.default_check_reporter = ...)`; the package is not edited.

**What it reports.**

| Field | Meaning |
|-------|---------|
| `files_present` | Test files in the tarball's `tests/testthat/` |
| `files_run` | Files that appear in the JUnit XML |
| `files_filtered` | Present but not run (names, capped at 20 plus a count) |
| `files_all_skipped` | Files where every test was skipped |
| `tests_run`, `tests_skipped` | Test and skip totals from the XML |
| `elapsed_seconds` | Local run time |

The report ends with one line, for example `CRAN-mode tests: 49 of 250 files ran (201
filtered out by tests/testthat.R), 12 of 1344 tests skipped, 8.3 s` (illustrative numbers).

**When it warns.** Files are filtered out, any file is all-skipped, no file ran, or
`tests/testthat/` has files but `tests/testthat.R` never calls `test_check()`, so nothing
runs them on CRAN. It never changes the `ready` verdict.

**When it is `incomplete`.** No XML or unparsable XML, an install failure, a timeout (15
minutes), a missing engine (testthat, pkgbuild, jsonlite, xml2 or R), or a package that overrides
the reporter. `incomplete` is never a pass. A failing test in this run is reported in counts
only; the `check` stage owns the failure.

!!! note "Why `NOT_CRAN` matters"
    rforge itself never sets `NOT_CRAN`, so its other stages inherit whatever your shell has,
    and `devtools::check()` forces `NOT_CRAN = "true"`. A shell with `NOT_CRAN=true` (common in
    `.Renviron`) runs tests in "local" mode, the mode CRAN does not use. This stage removes
    `NOT_CRAN` and `CI` from its child process, so your shell does not change its result.

!!! warning "Elapsed time is local, not CRAN's"
    medfit's CRAN-mode run took about 8 s locally, while the check took 780 to 803 s on
    CRAN's Intel macOS builders. Local time says little about the builders, and builder speed
    is not reproducible locally.

The stage runs your tests once more, which can be slow (15-minute timeout); skip it with
`--no-cran-tests`. It executes package code, so the orchestrator only recommends it. For
direct use: `python3 -m lib.rcmd --kind cran-tests --path <path>`.

### CRAN submission holds (`submission-holds`)

Opt-in with `--submission-holds`; it reads CRAN's public queue, package and archive pages. It warns when your tarball is already in an incoming queue (CRAN asks for no further submission while an upload is pending), when the package was published two days ago or less (wait at least 48 hours for the check page), when it was published under 30 days ago (CRAN's "no more than every 1-2 months" is guidance for established packages, with fixes the usual exception), and when the DESCRIPTION version is not above CRAN's. It never blocks `ready`.

An unreadable page is `incomplete`. The reviewer-named folders under `/incoming/` are not scanned and listings can lag a fresh upload, so an empty result is not proof that nothing is pending. Direct use: `python3 -m lib.rcmd --kind submission-holds --path <path>`.

To see whether CRAN's submission policy page changed, run `python3 -m lib._cransubmit policy`. It diffs the page against a saved snapshot and checks five pinned anchor phrases; add `--save` to store a new snapshot (`~/.rforge/cran-policy/snapshot.json`).

## `r:submit` — GitHub pre-release + CRAN submit handoff

Wraps the *moment of submission*: it gates on `cran-prep`, builds the exact tarball, cuts a
GitHub **pre-release** of it (not "Latest"), and prints the CRAN submit checklist. A second
invocation (`--promote`) flips the pre-release to a full release once CRAN accepts. Backed by
pure-Python [`lib.ghrelease`](../reference/ghrelease.md) (`gh` is a soft dependency — if it
is absent or unauthed, `r:submit` prints the manual `gh` recipe instead of failing).

!!! danger "It NEVER uploads to CRAN automatically"
    The actual CRAN upload stays a manual step *you* run (`devtools::submit_cran()` or the
    [web form](https://cran.r-project.org/submit.html)). `r:submit` prepares everything up to
    that line and stops. The two channels — passive GitHub pre-release vs. active CRAN submit
    — never share a trigger.

| Flag | Type | Default | Effect |
|------|------|---------|--------|
| `package` | string | current dir | Package path to submit |
| `--promote` | boolean | `false` | Phase 2 — promote the existing pre-release to a full release (after CRAN accepts) |
| `--dry-run` | boolean | `false` | Show the tag, assets, and checklist; touch nothing on GitHub |
| `--no-verify` | boolean | `false` | With `--promote`, skip the optional cran.r-project.org version check |
| `--force` | boolean | `false` | Cut the pre-release even if `cran-prep` is not `ready` (records the override) |
| `--universe` | boolean | `false` | Also verify the package's R-universe early-access build is green (read-only; never uploads) |
| `--universe-name` | string | git remote owner | Override the auto-detected R-universe owner |

```bash
/rforge:r:submit                 # gate → build → GitHub pre-release → print CRAN checklist
/rforge:r:submit --dry-run       # show tag/assets/checklist; touch nothing
/rforge:r:submit --universe      # also report the R-universe early-access build status
/rforge:r:submit --promote       # after CRAN accepts: flip pre-release → full release
```

**Output / status:** Phase 1 prints the "Ready to submit" checklist (pre-release cut, the
CRAN submit line, confirm-via-email, and the `--promote` reminder). Phase 2 (`--promote`)
optionally verifies the version is live on CRAN, then promotes the release in place.

!!! note "Expected behavior — the gate and graceful degradation"
    `r:submit` **refuses** unless `cran-prep` reports `ready` (override with `--force`, which
    records the reasons). If `gh` is absent/unauthed it prints the manual `gh` recipe rather
    than failing. `--promote` with no matching pre-release **warns** with guidance — never a
    destructive action.

!!! tip "`--universe` — install the new version while CRAN reviews"
    `--universe` reads the public R-universe API ([`lib.runiverse`](../reference/runiverse.md))
    and reports per-platform early-access build status plus the install snippet
    (`install.packages("<pkg>", repos = "https://<owner>.r-universe.dev")`). R-universe builds
    automatically on `git push`, so this is **read-only** — it verifies, never uploads — and is
    **advisory**: offline / unregistered → a `warn` envelope that never blocks the CRAN handoff.
    See the [R-universe early-access tutorial](../tutorials/r-universe-early-access.md).

---

## MediationVerse doctrine

!!! note "Package names below are a worked example, not something rforge hardcodes"
    Everything above this section is generic — it applies to any R package. The following
    is CRAN-prep doctrine specific to the MediationVerse package family (`medfit` →
    `{probmed, rmediation, medsim}` → `mediationverse`; `medrobust` semi-independent),
    kept here because it's the ecosystem this tool is developed and dogfooded against.
    Skip it if you're not working on one of these packages.

**Dependency chain (submit upstream → downstream):**
`medfit → {probmed, rmediation, medsim} → mediationverse`; `medrobust` is semi-independent
(uses `medfit` optionally).

- **medfit** — P0, CRAN-bound. Known blocker class: **vignette ambiguity** — CRAN rebuilds
  vignettes from a clean checkout with no network and a time budget. Declare the engine
  (`VignetteBuilder: knitr` or `quarto` in DESCRIPTION, matching `%\VignetteEngine{…}` /
  `vignette:` YAML per vignette); avoid heavy compute or network at build time (precompute
  and load a cached object instead, or `eval=FALSE` with shown results); resolve any
  `.Rmd`/`.qmd`/built-`.html` ambiguity for the same topic to one source of truth in
  `vignettes/` and remove stray built artifacts from version control.
- **rmediation** — already on CRAN; changes must clear `r:revdep` for downstream.
- OOP standard is **S7** across the ecosystem (see the [S7 review guide](s7-review.md#mediationverse-doctrine)).
  Estimand notation: VanderWeele (NIE/NDE/CDE, θ, a/b paths).

**Multi-package release coordination:**

1. Freeze versions; bump per semver in DESCRIPTION + `NEWS.md` (user-facing changes only).
2. Submit **upstream first** (`medfit`), wait for it to land on CRAN, then rebuild/recheck
   downstream against the released version.
3. For packages with reverse deps (`rmediation`/`medfit`): `r:revdep` before submitting; if
   it breaks a downstream, coordinate a simultaneous update and note it in
   `cran-comments.md`.
4. Keep a shared `cran-comments.md` template across the ecosystem; reference the test
   environments and the single explained NOTE.

When working any downstream package, read `medfit`'s shared S7 classes / bootstrap
interfaces first — they set the contract the rest of the ecosystem depends on.

---

## Safety model

Everything in this family that **writes a file or reaches the network** is
**recommend-only** — the orchestrator never auto-runs it. Read-only analyses
(`status`/`deps`/etc.) auto-run; these do not:

| Action | Why it's recommend-only |
|--------|-------------------------|
| `r:cran-prep` | Writes `cran-comments.md` at the package root |
| `r:submit` | Cuts a GitHub release **and** hands off the CRAN upload |
| `r:winbuilder` | Network dispatch to win-builder (emails the Maintainer) |
| `r:rhub` | Network dispatch to R-hub; first run commits a workflow file |
| `r:macbuilder` | Uploads the package source to a public service (job directories are reachable by anyone who guesses the name); needs a preview and your explicit yes |
| `r:revdep` | Builds downstream packages (slow, side-effecting) |
| `r:urlcheck` | Network requests to every package URL |

The non-negotiable invariant: **`r:submit` never uploads to CRAN automatically.** It builds
the tarball, cuts the *pre-release*, and prints the submit checklist — the actual upload is
always a manual step you run. The passive channel (a GitHub pre-release, and R-universe's
build-on-push) and the active channel (CRAN submission) never share a trigger, so "CRAN is
explicit" is structurally guaranteed.

!!! warning "Async dispatch is not verification"
    `r:winbuilder`, `r:rhub` and `r:macbuilder` return `🚀 dispatched` the instant they fire — that is **not**
    a pass. Results arrive out-of-band: win-builder by **email** (~30 min), R-hub in the
    repo's **Actions tab**, the macOS builder at the **result URL** the command prints. If the local gate is already green you need not wait for them to
    proceed, but you must read the results before relying on multi-platform coverage.

## `r:cran-status` — what CRAN's checks say now

After a submission is accepted (or any time CRAN re-checks), `r:cran-status` reads CRAN's own check
pages for the package and tells you which flavors are red, on which OS and CPU, and what changed
since your last look. It is a read: it never edits the package and never submits.

| Headline | Meaning | Exit |
|---|---|---|
| `CLEAN` | every flavor is OK at the current version | 0 |
| `WARNINGS (n ...)` | WARN or NOTE rows only | 0 |
| `PENDING (n flavors not rechecked)` | some flavors still report an older version; their stale status is shown but not counted as failing | 0 |
| `FAILING` | at least one ERROR or FAIL row at the current version (with a baseline, exit 1 only for a regression) | 1 |
| `INCOMPLETE` | a fetch or parse problem, or a baseline flavor vanished without CRAN retiring it | 2 |
| `NOT-ON-CRAN` | no check page for that name | 3 |

For a mac-only failure, the OS Info and CPU Info on each failing row tell you whether it is the
arm64 or the x86_64 builder, and the slow-builder flag marks flavors whose check time is at least 4
times the fastest of the same OS type. Reproduce with `r:rhub` or `r:winbuilder`.

!!! warning "A baseline never forgets a regression by accident"
    `--save-baseline` does not advance past a new or worsened failure. The regression keeps
    exiting 1 until you review it and run `--save-baseline --accept`.

!!! note "A PENDING run is never saved"
    While CRAN has not rechecked some flavors (`PENDING`), `--save-baseline` skips the save and
    prints a note, so stale rows cannot replace the saved OK or WARN ranks. Rerun once CRAN finishes.

## Next steps

- [CRAN submission with rforge](../tutorials/cran-submission-with-rforge.md) — the single-package submission walkthrough
- [CRAN release prep](../tutorials/cran-release-prep.md) — the ecosystem-level release workflow + submission ordering
- [R-universe early-access](../tutorials/r-universe-early-access.md) — ship binaries to users *while* CRAN reviews
- [Read CRAN's check results](../tutorials/read-cran-check-results.md) — `r:cran-status`: which flavors are red, on which OS and CPU
- [Check on the macOS builder](../tutorials/macbuilder-safely.md) — `r:macbuilder`: preview, confirm, submit
- [Release announcements](announce.md) — `announce`: draft release posts and check every claim against the tag

Engine details: [`rcmd`](../reference/rcmd.md), [`cranlint`](../reference/cranlint.md),
[`ghrelease`](../reference/ghrelease.md) and [`runiverse`](../reference/runiverse.md) references;
terse flag list in the [commands reference](../commands.md).
