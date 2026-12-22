# 📖 RForge Commands Reference

!!! tip "TL;DR (30 seconds)"
    - **What:** Full per-command reference (parameters, examples, output format).
    - **Why:** REFCARD is a cheat sheet; this page is the deep dive.
    - **How:** Jump to a category below, or `Ctrl+F` for a specific command.
    - **Next:** [REFCARD](REFCARD.md) for the at-a-glance summary.

⏱️ **Lookup** • 🔵 Reference • ✓ one section per command
{ .adhd-meta }

Complete reference for all **{{ rforge.command_count }}** RForge commands. Commands are organized by category with usage examples and parameter details.

## Jump to a command

Pick the family, then the command. Each family starts with a one-line TL;DR.

| Family | Commands |
|---|---|
| [Setup & State](#setup-state) | [`init`](#rforgeinit) |
| [Session Boundary](#session-boundary) | [`restore`](#rforgerestore) · [`finish`](#rforgefinish) |
| [Status & Analysis](#status-analysis) | [`status`](#rforgestatus) · [`analyze`](#rforgeanalyze) · [`quick`](#rforgequick) · [`thorough`](#rforgethorough) |
| [Ecosystem Management](#ecosystem-management) | [`detect`](#rforgedetect) · [`cascade`](#rforgecascade) · [`impact`](#rforgeimpact) · [`release`](#rforgerelease) · [`deps`](#rforgedeps) · [`r:deps-sync`](#rforgerdeps-sync) |
| [Documentation & Tasks](#documentation-tasks) | [`docs:check`](#rforgedocscheck) · [`badges`](#rforgebadges) · [`announce`](#rforgeannounce) · [`complete`](#rforgecomplete) · [`capture`](#rforgecapture) · [`next`](#rforgenext) |
| [Agent Harness](#agent-harness) | [`harness:review`](#rforgeharnessreview) · [`harness:setup`](#rforgeharnesssetup) |
| [Health Checks](#health-checks) | [`health`](#rforgehealth) · [`r:check`](#rforgercheck) |
| [R Development Cycle](#r-development-cycle) | [`r:load`](#rforgerload) · [`r:document`](#rforgerdocument) · [`r:test`](#rforgertest) · [`r:coverage`](#rforgercoverage) · [`r:build`](#rforgerbuild) · [`r:install`](#rforgerinstall) · [`r:site`](#rforgersite) · [`r:cycle`](#rforgercycle) |
| [R Quality](#r-quality) | [`r:lint`](#rforgerlint) · [`r:tidy`](#rforgertidy) · [`r:s7-review`](#rforgers7-review) · [`r:spell`](#rforgerspell) · [`r:urlcheck`](#rforgerurlcheck) · [`r:style`](#rforgerstyle) |
| [CRAN Submission](#cran-submission) | [`r:revdep`](#rforgerrevdep) · [`r:goodpractice`](#rforgergoodpractice) · [`r:winbuilder`](#rforgerwinbuilder) · [`r:rhub`](#rforgerrhub) · [`r:cran-prep`](#rforgercran-prep) · [`r:submit`](#rforgersubmit) · [`r:cran-status`](#rforgercran-status) · [`r:macbuilder`](#rforgermacbuilder) |
| [R Authoring](#r-authoring) | [`r:use-test`](#rforgeruse-test) · [`r:use-package`](#rforgeruse-package) · [`r:use-vignette`](#rforgeruse-vignette) · [`r:use-data`](#rforgeruse-data) · [`r:use-citation`](#rforgeruse-citation) |

Looking for something else? [By time budget](#by-time-budget), [by use case](#by-use-case) and [global flags](#global-flags) are at the bottom of the page.

## Command Categories

- [Setup & State](#setup-state) (1 command)
- [Session Boundary](#session-boundary) (2 commands)
- [Status & Analysis](#status-analysis) (4 commands)
- [Ecosystem Management](#ecosystem-management) (6 commands)
- [Documentation & Tasks](#documentation-tasks) (6 commands)
- [Agent Harness](#agent-harness) (2 commands)
- [Health Checks](#health-checks) (2 commands)
- [R Development Cycle](#r-development-cycle) (8 commands)
- [R Quality](#r-quality) (6 commands)
- [CRAN Submission](#cran-submission) (8 commands)
- [R Authoring](#r-authoring) (5 commands)

---

## Setup & State

!!! tip "TL;DR"
    Run `/rforge:init` once per package, or when you switch packages. Every other command reads the context it saves.

### /rforge:init

Initialize the active rforge context for the current R package or ecosystem. Writes per-user state to `~/.rforge/context.json` so other commands know which package you're working on.

**Usage:**
```bash
/rforge:init [--path PATH] [--quick] [--format FORMAT]
```

**Parameters:**
- `--path` (optional) — Package or ecosystem root (defaults to current directory)
- `--quick` (optional) — Skip comprehensive analysis (faster, lighter context file)
- `--format` (optional) — Output format: `text` (default) or `json`

**Examples:**
```bash
# Initialize from the current directory
/rforge:init

# Quick init (skip analysis)
/rforge:init --quick

# Initialize a specific package
/rforge:init --path ~/projects/medfit
```

**What this does:**
- Detects the package or ecosystem layout (uses `lib/discovery.py`)
- Writes `~/.rforge/context.json` marking the path as the active context
- Idempotent — re-running on the same path is a no-op for state, may refresh analysis
- Per-user, not per-package — switching contexts overwrites the state file

**When to run:** First time using rforge on a package, or when switching active context. Other commands (`/rforge:status`, `/rforge:deps`, etc.) read this file to know which package they're operating on.

**Time budget:** <5s (`--quick`), <15s (default)

**Underlying module:** `python3 -m lib.init` — see [init API reference](reference/init.md).

---

## Session Boundary

!!! tip "TL;DR"
    Start a session with `/rforge:restore` (read-only recap). End it with `/rforge:finish` (syncs `.STATUS`; dry-run by default).

### /rforge:restore

Recap a single R package's state — DESCRIPTION, NEWS.md, git, and `.STATUS` (if present). Read-only.

**Usage:**
```bash
/rforge:restore [path] [--format FORMAT]
```

**Parameters:**
- `path` (optional) — R package directory to recap (defaults to current directory)
- `--format` (optional) — Output format: `text` (default) or `json`

**Examples:**
```bash
# Recap the current directory
/rforge:restore

# Recap a specific package
/rforge:restore /path/to/medfit

# Machine-readable JSON
/rforge:restore --format json
```

**What this does:**
- Reads DESCRIPTION (version, dependencies), NEWS.md's top section, git state (branch/last
  commit/dirty), and `.STATUS`'s `next:`/`blockers:`/`cran_status:` fields if present
- Flags version drift when the leading version token of `.STATUS`'s `version:` mirror (annotations
  after it are ignored) disagrees with DESCRIPTION's actual `Version`
- If no `.STATUS` exists, offers (never auto-writes) to scaffold one in the R-package shape
- Never writes, never commits — read-only, same invariant as craft's `/restore` and savant's `/restore`

**When to run:** Returning to an R package repo after a break; before starting work, to confirm
current version/CRAN state; precedes `/rforge:finish`.

**Underlying module:** `python3 -m lib.rstatus recap` — see [rstatus API reference](reference/rstatus.md).

---

### /rforge:finish

Sync a single R package's `.STATUS` from its current state. Dry-run by default; `--write` applies.

**Usage:**
```bash
/rforge:finish [path] [--write]
```

**Parameters:**
- `path` (optional) — R package directory to close out (defaults to current directory)
- `--write` (optional) — Apply the diffed `.STATUS` changes (default: dry-run, shows the diff only)

**Examples:**
```bash
# Dry-run: show what would change, write nothing
/rforge:finish

# Apply after reviewing the diff
/rforge:finish --write

# Close out a specific package
/rforge:finish /path/to/medfit --write
```

**What this does:**
- Reads the same state `/rforge:restore` recaps, composes the intended `.STATUS` update
- **Redundant-edit guard:** a diff that's only an `updated:` timestamp bump (no real content
  change) is reported "already current" and never written
- **Version-drift correction:** when the leading version token of `.STATUS`'s `version:` mirror
  disagrees with DESCRIPTION, it is corrected to match (DESCRIPTION is always the source of
  truth, never the reverse); with no drift, `version:` and its annotations are left untouched
- Never commits or pushes — leaves the edit in the working tree plus a suggested commit message
- If no `.STATUS` exists, proposes scaffolding one (same as `/rforge:restore`); declining means
  nothing to sync

**When to run:** Closing out a work session on an R package repo — the producer of the state
`/rforge:restore` and `/rforge:next` read.

**Underlying module:** `python3 -m lib.rstatus` (diff via `lib.rstatus.diff_rstatus`) — see
[rstatus API reference](reference/rstatus.md).

---

## Status & Analysis

!!! tip "TL;DR"
    Four depths of "how is my package doing?": `status` and `quick` for a glance, `analyze` for change impact, `thorough` for a full audit.

### /rforge:status

Quick ecosystem-wide status dashboard with mode-specific detail levels.

**Usage:**
```bash
/rforge:status [package] [--mode MODE] [--format FORMAT]
```

**Parameters:**
- `package` (optional) - Package name (defaults to current or ecosystem)
- `--mode` (optional) - Status detail level: `default`, `debug`, `optimize`, `release`
- `--format` (optional) - Output format: `terminal`, `json`, `markdown`

**Examples:**

??? example "Show all examples"

    ```bash
    # Quick health check (default mode)
    /rforge:status

    # Debug mode for detailed diagnostics
    /rforge:status --mode debug

    # JSON output for automation
    /rforge:status --format json

    # Specific package status
    /rforge:status mypackage --mode release
    ```

**Output includes:**
- Health score (0-100)
- Package version and path
- Git status
- Dependencies status
- Test results
- Coverage metrics
- **Role column + manifest drift (v2.4.0)** — when an ecosystem manifest is configured via
  `.rforge.yaml` `manifest:`, the dashboard adds a conditional `Role` column (from the manifest)
  and a drift block. Without a manifest, the dashboard is unchanged.

**Time budget:** <10s (default), up to 300s (release mode)

---

### /rforge:analyze

Deep analysis with mode system support and intelligent recommendations.

**Usage:**
```bash
/rforge:analyze [description] [--mode MODE] [--format FORMAT]
```

**Parameters:**
- `description` (optional) - What to analyze or focus on
- `--mode` (optional) - Analysis depth: `default`, `debug`, `optimize`, `release`
- `--format` (optional) - Output format: `terminal`, `json`, `markdown`

**Examples:**

??? example "Show all examples"

    ```bash
    # Balanced analysis
    /rforge:analyze "Check package health"

    # Debug mode for investigating issues
    /rforge:analyze --mode debug "Why are tests failing?"

    # Release mode for CRAN preparation
    /rforge:analyze --mode release "Prepare for CRAN submission"

    # Performance analysis
    /rforge:analyze --mode optimize "Identify bottlenecks"
    ```

**Performs:**
- Pattern recognition (CODE_CHANGE, BUG_FIX, CRAN_RELEASE, etc.)
- Tool selection based on context
- Parallel pure-Python `lib/` module execution (no MCP server)
- Results synthesis with actionable recommendations

**Time budget:** <30s (default), up to 300s (release mode)

---

### /rforge:quick

Ultra-fast status check using only quick tools (<10 seconds).

**Usage:**
```bash
/rforge:quick [description] [--package PATH]
```

**Parameters:**
- `description` (optional) - Brief context for the check (narration only)
- `--package` (optional) - Path to a specific package (defaults to current directory)

**Examples:**
```bash
# Morning stand-up check
/rforge:quick

# Pre-commit validation
/rforge:quick "Before committing changes"

# Snapshot a specific package
/rforge:quick --package /path/to/RMediation
```

**Provides:**
- Basic package info
- Git status
- Critical issues only
- No deep analysis

**Time budget:** <10s (guaranteed)

---

### /rforge:thorough

Comprehensive analysis with R CMD check integration (2-5 minutes).

**Usage:**
```bash
/rforge:thorough [description]
```

**Parameters:**
- `description` (optional) - Analysis context

**Examples:**
```bash
# Full CRAN preparation
/rforge:thorough "Prepare for CRAN submission"

# Deep quality audit
/rforge:thorough "Pre-release audit"
```

**Includes:**
- R CMD check execution
- Full dependency tree analysis
- Complete test suite with coverage
- Documentation completeness check
- All quality metrics

**Time budget:** 2-5 minutes

---

## Ecosystem Management

!!! tip "TL;DR"
    For multi-package work: discover the layout, map dependencies, and plan the order of updates, impact and release.

### /rforge:detect

Auto-detect project structure (single package, ecosystem, or hybrid).

**Usage:**
```bash
/rforge:detect [--format FORMAT]
```

**Parameters:**
- `--format` (optional) - Output format: `text` (default) or `json`

**Examples:**
```bash
# Detect current directory structure
/rforge:detect

# Machine-readable output
/rforge:detect --format json
```

**Output:**
- Project type: single, ecosystem, or hybrid
- Package count and names
- Directory structure summary
- Dependency relationships

**Ecosystem manifest (v2.4.0):** if the root `.rforge.yaml` declares a `manifest:` path,
`/rforge:detect` reads that ecosystem manifest, shows a `manifest:` header field and a per-package
`role`, and reports **drift** (packages in the manifest but not on disk, and vice-versa). Add the
field to `.rforge.yaml` as `manifest: <relative-path-to.yaml>`; with no manifest configured, output
is unchanged.

---

### /rforge:cascade

Plan coordinated updates across dependent packages.

**Usage:**
```bash
/rforge:cascade [description] [--detailed]
```

**Parameters:**
- `description` (optional) - What's changing and why
- `--detailed` (optional) - Show the full per-package task breakdown

**Examples:**
```bash
# Plan update cascade
/rforge:cascade "Update base package dependency from v1 to v2"

# Version bump cascade
/rforge:cascade "Major version bump in core package"

# Detailed cascade plan
/rforge:cascade --detailed
```

**Analyzes:**
- Dependency graph
- Update order (respecting dependencies)
- Breaking changes impact
- Test coverage for affected packages

---

### /rforge:impact

Analyze change impact across ecosystem packages.

**Usage:**
```bash
/rforge:impact --package PKG [--change-type TYPE] [--affected-exports "a b c"]
```

**Parameters:**
- `--package` (required) - Package whose change is being analyzed
- `--change-type` (optional) - Nature of change: `breaking`, `feature` (default), `fix`, `refactor`
- `--affected-exports` (optional) - Space-separated list of changed exports

**Examples:**
```bash
# API (breaking) change impact
/rforge:impact --package medfit --change-type breaking

# Feature change with specific affected exports
/rforge:impact --package medfit --change-type feature --affected-exports "extract_mediation predict"
```

**Reports:**
- Affected packages
- Breaking vs non-breaking changes
- Required updates
- Test implications

---

### /rforge:release

Plan CRAN submission sequence based on dependencies.

**Usage:**
```bash
/rforge:release [package] [--detailed]
```

**Parameters:**
- `package` (optional) - Package to release (defaults to the ecosystem-wide CRAN sequence)
- `--detailed` (optional) - Show the full submission sequence with internal dependency-order sequencing

**Examples:**
```bash
# Generate release plan
/rforge:release

# Detailed release plan
/rforge:release --detailed
```

**Provides:**
- Submission order (base packages first)
- Pre-submission checklist per package
- Version compatibility check
- Timeline estimate

---

### /rforge:deps

Build and visualize dependency graph across R package ecosystem.

**Usage:**
```bash
/rforge:deps [--format FORMAT]
```

**Parameters:**
- `--format` (optional) - Output format: `terminal`, `json`, `mermaid`

**Examples:**
```bash
# Terminal visualization
/rforge:deps

# Mermaid diagram for documentation
/rforge:deps --format mermaid > deps.mmd

# JSON for programmatic use
/rforge:deps --format json
```

**Output:**
- Dependency graph (directed acyclic graph)
- Import vs Suggest relationships
- Circular dependency detection
- External dependencies

### /rforge:r:deps-sync

Reconcile **one package's** `DESCRIPTION` against what its code actually uses (the *intra*-package
counterpart to `/rforge:deps`, which maps the *inter*-package graph). Pure-Python — scans
`R/`/`tests/`/`vignettes/` + `NAMESPACE`.

**Usage:**
```bash
/rforge:r:deps-sync [package] [--write]
```

**Parameters:**
- `package` (optional) — package path (defaults to current directory)
- `--write` (optional) — apply the unambiguous `Imports`/`Suggests` changes to `DESCRIPTION` (default is report-only)

**Findings:** `missing` (used, undeclared → Imports), `misclassified` (in Suggests but used
unconditionally in `R/` → Imports — the static sibling of `r:check --strict`'s noSuggests pass),
`missing_suggests` (tests/vignettes-only → Suggests), `unused` (declared, no usage — advisory).
Emits a suggested patch; `--write` applies only the unambiguous parts (advisory removals are never
auto-applied).

---

## Documentation & Tasks

!!! tip "TL;DR"
    Check docs against the package API, then track what you finished, captured or should do next.

### /rforge:docs:check

Audit documentation content against the package API: calls and signatures in `README` and `vignettes/` that no longer match the exports. The default is static and read-only (`lib.docaudit`); opt-in `--site` reads a sitemap and `--run-examples` executes README code in supervised R sessions.

**Usage:**
```bash
/rforge:docs:check [package] [--detailed] [--eco] [--since <tag>] [--fail-on none|warn|error]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package path or name; defaults to the package you are in (walks up to the nearest `DESCRIPTION`) |
| `--detailed` | optional | Also print `info` findings (scannability) |
| `--eco` | optional | Force the ecosystem sweep |
| `--since <tag>` | optional | Add the coverage report, limited to exports added since the tag |
| `--fail-on` | optional | Exit-code threshold: `none` (default), `warn` or `error`; does not change the report |
| `--standard` | optional | Add the Yazd site-standard stage (stylesheet bundle, template keys, light switch and fonts, `.Rbuildignore`, SVG marks, logo, favicons and web manifest, emoji in prose, offline badge audit); needs `site.profile: mediationverse` in `.rforge.yaml` and PyYAML, one package only. See the [site standard guide](guides/site-standard.md) |
| `--release-docs` | optional | Add the release-docs drift rules: stale README/CITATION version, no NEWS heading for the version, and "development version"/"unreleased" wording once the version is tagged (advisory, offline) |

**Examples:**
```bash
# Audit the current package
/rforge:docs:check

# Whole ecosystem, with info findings
/rforge:docs:check --eco --detailed
```

**Checks:** `signature-named-arg` (error), `signature-names` and `signature-arity` (warn), `scannability` (info), `coverage` (warn, `--since` only), with `--standard` the `standard-*` checks (stylesheet, template, buildignore, mark, favicon, emoji, badge), and with `--release-docs` the `release-*` checks (warn, plus info for stale status files). The first report line states the resolved scope; the summary line states how many exports were checked. Suppress findings with `docs.allowlist` in `.rforge.yaml`.

---

Optional stages: `--site URL` reads one package's sitemap against local `--ref REF`
(or an inferred deployment ref); `--run-examples` executes supported root README
transcripts with `--examples-budget-seconds N` (default 300, positive integer).
Source/render pairing is deferred: asserted rendered output remains unverified.
Incomplete stages exit 2 with warn/error thresholds; completed A2 warnings gate
only warn. Site GETs never build/deploy/fetch; replay is opt-in, not sandboxed.
A complete site stage proves route presence only, not content freshness or the CI deploy layout.

??? info "`--site` and `--run-examples` in detail (what is detected, what is incomplete)"

    `--site` maps `.qmd`/`.Rmd`/`.rmd` articles and resolves `development.mode` from the pinned
    `DESCRIPTION`; `--site` must equal the source `url` plus the dev prefix (`.../dev/` for a devel
    site only), else `incomplete`. Incomplete with a specific reason, at the pinned ref: `PKGDOWN_DEV_MODE`
    (workflow, local action, `.Renviron`/`.Rprofile`), reusable or unreadable local actions, deploys below
    the site root (`deploy_to_branch(subdir = )`, or a Pages `target-folder`/`destination-dir` whenever a pkgdown config exists at the pinned
    ref or a workflow names pkgdown), malformed workflows, directory-level `_metadata.yml`/`_quarto-*.yml`/`_output.yml`,
    symlinks under `vignettes/`. An article is refused only for the front-matter keys `output_file`/`output-file`,
    `output_ext`/`output-ext`, `output_dir`/`output-dir`, `knit`, `as_is`, a non-HTML `format`/`output` or
    `pkgdown: extension`, in any key case with `-` and `_` interchangeable; YAML is read as parsed structures and R/shell
    code as tolerant text; scripts a `run:` step executes are read at the pinned ref (5 levels, 40 files) and scanned the
    same way (`make` follows `include`), and an unreadable, missing, symlinked, dynamic or over-cap reference is incomplete in a
    pkgdown repository for any workflow that may publish (tier 1: pkgdown wording, a Pages or deploy action, `deploy_to_branch`/`gh-pages`,
    `pages`/`id-token` write, an explicit-branch `git push`, a remote publish command (`rsync`/`scp`/`aws s3`/`netlify`/`firebase`/`vercel`) or a command that
    builds or stages the destination even when the tree does not track it yet, or a workflow that stages everything and pushes the default branch (treated as publish capable; the audit does not try to prove it builds no site; a stage is named only when every pathspec is a plain literal path outside the destination, so pathspec magic, `--pathspec-from-file` and index-changing git plumbing stage everything) (`git add`/`git commit` naming it, `git add -A` after a pkgdown build,
    `git subtree push`, `git worktree add`, `cp`/`mv`/`rsync` into it), or a workflow that stages and pushes while it downloads build output, another workflow builds the site (cross-workflow handoff) or it reaches a script, action or executable the scan cannot resolve (any executable outside a short allowlist of benign utilities fails closed for such a workflow);
    tier 2, only when the pinned tree tracks the pkgdown destination (placeholder-only directories do not count; a build call's destination
    joins the check): `contents: write`, a default-branch or refspec-less `git push`, a push action, no `permissions:` key; a branch listed in
    `.rforge.yaml` `docs.site.nonpublishing-branches` is tier 2 (an unverified maintainer declaration: a mislabeled site branch yields a wrong complete; the
    stage reports `nonpublishing_branches_honored` and the text report an info line when it applies); reusable workflows share capability with their caller; read-only workflows are relaxed);
    other overrides, names built any other way, `uses:` actions from other repositories, manual deploys outside CI and
    `knit`/`render` of a document are not detected. A complete site stage proves route presence, not
    content freshness (`content_freshness: "unverified"`) and not the CI deploy layout (`deploy_layout: "unverified"`): the
    workflow scan is best effort.



### /rforge:badges

Check one package offline or use `--eco` at the manifest root to audit the dashboard.
Add `--live` to distinguish empty histories and inactive or stale coverage from unavailable evidence. The preview uses local PR target branches and requires a declared badge and a production push upload workflow for coverage. Live results leave the preview unchanged. Ecosystem sync targets only mediationverse/STATUS.md.

```bash
/rforge:badges [path] [--eco] [--live] [--sync [--write]]
```

Use `--sync` to preview. Add `--write` to confirm the exact diff on a clean
feature branch. README code never runs. See the [badge guide](guides/badges.md).

### /rforge:announce

Draft LinkedIn, Bluesky and Mastodon posts for a release and check every claim against the release tag. Never posts and never writes to the package repo; drafts go to `announce/` in the current directory.

**Usage:**
```bash
/rforge:announce <package-repo> --tag vX.Y.Z [--prev-tag vA.B.C] [--run] [--network]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | yes | Path to the R package git repo (read via `git show <tag>:<path>`) |
| `--tag` | yes | Release tag the posts announce |
| `--prev-tag` | optional | Tag that "New since" items are compared against (default: the version in the "New since" header; MANUAL when neither is given) |
| `--pkg-dir` | optional | Exported tree of `--tag` to load for `--run` (default: `git archive` of the tag into a temp dir) |
| `--run` | optional | Run code blocks with `pkgload::load_all` to verify printed numbers (needs R) |
| `--network` | optional | Check CRAN and r-universe versions, URLs, and the tag on origin |

**Checks:** version, exports, new-since, numbers, citation, install, length, style, network. Exit 0 with no FAIL, 1 with any FAIL, 2 on usage error. Without `--run` and `--network` the check is read-only.

**CLI:** `python3 -m lib.announce check <posts.md> --repo P --tag vX.Y.Z [--format json|text]`

### /rforge:complete

Mark tasks complete with automatic documentation cascade.

**Usage:**
```bash
/rforge:complete [task_id] [--no-cascade]
```

**Parameters:**
- `task_id` (optional) - Task ID (e.g. `T-YYYY-MM-DD-NNN`) or short description
- `--no-cascade` (optional) - Skip the documentation cascade detection

**Examples:**
```bash
# Mark task complete
/rforge:complete "Implemented bootstrap CI method"

# Trigger doc cascade
/rforge:complete "Fixed critical bug in mediation function"

# Complete without the doc cascade
/rforge:complete T-2025-01-15-001 --no-cascade
```

**Actions:**
- Updates task tracking
- Triggers documentation updates
- Updates CHANGELOG if configured
- Git commit prompt (optional)

---

### /rforge:capture

Quick capture ideas and tasks for later (with automatic doc cascade detection).

**Usage:**
```bash
/rforge:capture [idea]
```

**Parameters:**
- `idea` (required) - What to capture

**Examples:**
```bash
# Capture feature idea
/rforge:capture "Add support for weighted mediation"

# Capture bug note
/rforge:capture "Edge case: NA handling in bootstrap"
```

**Stores:**
- Idea with timestamp
- Context (current package, branch)
- Suggested next actions

---

### /rforge:next

Get ecosystem-aware next task recommendation.

**Usage:**
```bash
/rforge:next [package] [--context TEXT]
```

**Parameters:**
- `package` (optional) - Package to focus the recommendation on
- `--context` (optional) - Free-form context (e.g. `"Before release"`, `"Daily check-in"`)

**Examples:**
```bash
# Get next task suggestion
/rforge:next

# Focused on a release context
/rforge:next --context "Before release"
```

**Considers:**
- Unfinished tasks
- Blocking issues
- Dependency order
- Quick wins
- Priority indicators

**Output:**
- ONE recommended task
- WHY this task (reasoning)
- Time estimate
- 2-3 alternatives

---


## Agent Harness

!!! tip "TL;DR"
    Audit (`review`, read-only) and create or update (`setup`, dry run by default) the agent harness an R package carries: skills, agents and the pointer region.

### /rforge:harness:review

Audit the agent harness of an R package: the `.claude/` and `.agents/` skills and agents, the pointer region in `CLAUDE.md` and `AGENTS.md`, and the optional `harness:` block in `.rforge.yaml`. Static and read-only: no writes, no network, no R, and it never follows a symlink out of the package.

**Usage:**

```bash
/rforge:harness:review [path] [--format text|json] [--fail-on none|warn|error] [--expect core|stats] [--eco]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `path` | no | Package root (default: current directory); with `--eco`, the root searched for packages |
| `--format` | no | `text` (default) or `json` |
| `--fail-on` | no | Exit-code threshold: `none` (default, always 0), `warn` or `error`; does not change the report |
| `--expect` | no | Require a harness of this profile (`core` or `stats`); a missing, legacy or different-profile harness is an error |
| `--eco` | no | Review every package found under the path (depth 4, 500 directories, no directory symlinks) and print a summary table |

**Examples:**

```bash
# Review the current package
/rforge:harness:review

# CI gate: require the stats profile, fail on any error
/rforge:harness:review --expect stats --fail-on error

# Every package under an ecosystem root
/rforge:harness:review ~/projects/r-packages/active --eco
```

**Executes:**

- Detects the mode once per package: `legacy` (a hand-written harness with no rforge header), `headered`, or `none` (reports `status: none` and names `setup` as the next step)
- Runs the checks (`structural`, `header-invalid`, `artifact-missing`, `placeholder`, `home-path`, `template-drift`, `foreign`, `runtime-drift`, `slot-drift`, `contract`, `push-authority`, `slot-unfilled`, `ignore-entries`, `block-missing`, `runtime-block`, `agents-size`); legacy mode skips the header and hash checks and downgrades some severities
- Exit codes: `0` below the threshold or `--fail-on none`, `1` at or above it, `2` `INCOMPLETE` or `NOT AUDITED` with `--fail-on warn` or `error`
- The command body adds an advisory checklist (trigger prompts, placeholder prose, verification tier); it never changes the exit code

**CLI:** `python3 -m lib.harness review [path] [--eco] [--expect core|stats] [--fail-on none|warn|error] [--format text|json]`

**Related commands:** `/rforge:docs:check`, `/rforge:restore`

---

### /rforge:harness:setup

Plan, and with `--write` create or update, the agent harness of an R package: the `.claude/` and `.agents/` skills and agents, the pointer region in `CLAUDE.md` and `AGENTS.md`, the `harness:` block in `.rforge.yaml` and the ignore entries. The default is a dry run that prints a plan. It never overwrites a hand-edited file, never deletes, never writes a backup, never commits or pushes, and writes only inside the package.

**Usage:**

```bash
/rforge:harness:setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--write] [--format text|json]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `path` | no | Package root (default: current directory) |
| `--profile` | no | `core` or `stats`; used only when there is no `harness:` block (an existing block wins) |
| `--runtimes` | no | Comma-separated `claude`, `codex`; used only when there is no `harness:` block |
| `--new` | no | A package with no harness: profile defaults to `core`, and the plan ends with the three hand steps (fill slots, review the block, commit); refused when any harness exists, legacy included |
| `--adopt` | no | Add an rforge header to one foreign file whose content equals a template render; otherwise refuse |
| `--write` | no | Apply the plan; without it setup prints the plan and stops |
| `--format` | no | `text` (default) or `json` |

**Examples:**

```bash
# Dry run
/rforge:harness:setup

# New package, then write
/rforge:harness:setup --new --write

# Retrofit with the stats profile
/rforge:harness:setup --profile stats --runtimes claude,codex --write
```

**Executes:**

- Plans every file with an action: `CREATE`, `UPDATE`, `EDITED` (reported with a diff, not written), `FOREIGN`, `KEPT` (slot), `ORPHAN`, `SKIP`
- Refuses, writing nothing, on a symlink or hard-link target, a home path in the render, malformed pointer markers, a flag that disagrees with the block, a repository config key outside a short allowlist (`untrusted-git-config`; filters, textconv, merge drivers, includes and promisor remotes can run commands; Git LFS repos are refused in v1), or a dirty or git-ignored file setup would rewrite
- With `--write`: temp file and rename, a bytes check before each file, stop on the first mismatch (`partial`), then runs `review`; rerun after a partial write
- Exit codes: `0` applied or planned, `1` refusals or a review error, `2` usage, `partial`, `incomplete`

**CLI:** `python3 -m lib.harness setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--write] [--format text|json]`

**Related commands:** `/rforge:harness:review`, `/rforge:docs:check`

---

## Health Checks

!!! tip "TL;DR"
    Two gauges: `health` for ecosystem-wide metrics, `r:check` for `R CMD check` on one package.

### /rforge:health

Comprehensive ecosystem health metrics with visual dashboard.

**Usage:**
```bash
/rforge:health [--format FORMAT]
```

**Parameters:**
- `--format` (optional) - Output format: `terminal`, `json`, `markdown`

**Examples:**
```bash
# Visual health dashboard
/rforge:health

# JSON metrics
/rforge:health --format json
```

**Metrics:**
- Overall health score (0-100)
- Per-package scores
- Test coverage distribution
- Dependency freshness
- Documentation completeness

---

### /rforge:r:check

R CMD check integration with detailed error reporting.

**Usage:**
```bash
/rforge:r:check [package] [--strict] [--incoming] [--changed] [--base <ref>] [--changed-strict]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package to check (defaults to current) |
| `--strict` | optional | Run both CRAN Suggests-withholding flavors (default: false) |
| `--incoming` | optional | Emulate CRAN's incoming `_R_CHECK_*` bundle; implies `--strict` (default: false) |
| `--changed` | optional | Scope the check to the package(s) changed on this branch and tag each finding **`[introduced]`** (new on your branch) vs **`[pre-existing]`** (already at the fork point), via a baseline run in a detached worktree at `merge-base(HEAD, --base)`; an `[introduced]` finding whose file still has uncommitted changes is further refined to **`[uncommitted]`** (counts as introduced for `--fail-on`) (default: false) *(v2.10.0; tagging v2.11.0; `[uncommitted]` refinement v2.12.0)* |
| `--base <ref>` | optional | Comparison ref for `--changed`; the baseline is run at `merge-base(HEAD, base)` (default: `dev`) *(v2.11.0)* |
| `--fail-on <introduced|none>` | optional | Exit non-zero only on findings tagged `[introduced]` (default: `introduced`); `none` is advisory *(v2.11.0)* |
| `--no-cache` | optional | `--changed`: bypass the baseline cache; force a fresh merge-base baseline run and skip writing it (default: false) *(v2.13.0)* |
| `--changed-strict` | optional | Documented no-op (default: false) *(v2.10.0)* |

**Examples:**

??? example "Show all examples"

    ```bash
    # Check current package (single --as-cran pass)
    /rforge:r:check

    # Check specific package
    /rforge:r:check mypackage

    # Strict CRAN-incoming check (both Suggests flavors)
    /rforge:r:check --strict

    # Add the opt-in incoming env-var bundle
    /rforge:r:check --incoming

    # Tag findings [introduced]/[pre-existing] vs the fork point; fail only on introduced
    /rforge:r:check --changed --base dev
    ```

**Executes:**
- R CMD check with `--as-cran` flags
- Parses output for errors/warnings/notes
- Categorizes issues (NOTEs classified as `spurious` vs `real`)
- Suggests fixes

**Strict mode (v2.3.0):** `--strict` runs **two additional flavor passes** as distinct stage rows — `check (noSuggests)` (`_R_CHECK_DEPENDS_ONLY_=true`) and `check (suggests-only)` (`_R_CHECK_SUGGESTS_ONLY_=true`), each with `--run-donttest`. These catch the error classes CRAN's post-acceptance flavors detect but a plain `--as-cran` run misses. `--incoming` implies `--strict` and adds a third `check (incoming)` row.

!!! warning "Behavior change in v2.3.0"
    A package that passes the default `--as-cran` check today can fail `--strict` once the **noSuggests** pass catches a `Suggests` package used unconditionally (the medfit 0.2.1 class — `MASS::mvrnorm` in a default code path). This is intended: CRAN would bounce such a package post-acceptance. Move the dependency to `Imports`, or guard it with `requireNamespace()` in code and `skip_if_not_installed()` in tests.

**Note:** This can take 1-5 minutes depending on package size. Strict mode runs the baseline plus two flavor passes (~3× check time; ~4× with `--incoming`).

??? info "Diff-aware mode (`--changed`) in detail"

    **Diff-aware mode (v2.10.0; tagging v2.11.0; `[uncommitted]` refinement v2.12.0):** `--changed` scopes the check to the R package(s) touched on this branch and tags each finding **`[introduced]`** vs **`[pre-existing]`** — computed honestly by a second baseline run in a detached worktree checked out at `merge-base(HEAD, --base)` (default base `dev`). An `[introduced]` finding whose file still has **uncommitted** changes (per `git status --porcelain`) is further refined to **`[uncommitted]`** — "you caused this with edits you haven't committed yet" vs committed branch work. This is a file-level refinement (no third check run), so every introduced finding in a dirty file tags `[uncommitted]`; string findings (R CMD check messages with no file) stay `[introduced]`. `[uncommitted]` is a subset of introduced: `--fail-on introduced` still fails on it.

    `--fail-on introduced` (the default) exits non-zero only on findings your branch introduced (incl. `[uncommitted]`), so CI fails on regressions you caused — not pre-existing debt (`--fail-on none` is advisory). Identity is line-shift-immune (findings key on file + message, not raw line). Degrades gracefully: not a git repo / no merge-base / baseline-worktree failure → falls back to a real full check plus a warning (scope-only, no tagging — no regression of v2.10.0); no changes → a clean no-op.

    Out of scope: finding-precise uncommitted attribution (would need a third clean-HEAD run). From v2.13.0 the baseline findings are cached per package under `~/.rforge/baseline-cache/`, keyed by repo, merge-base SHA, kind and engine flags; `--no-cache` skips the cache. `--changed-strict` is a documented no-op.

---

## R Development Cycle

!!! tip "TL;DR"
    The everyday loop for one package: load, document, test, measure coverage, build, install, build the site, or run `r:cycle` for document, test and check in one pass.

### /rforge:r:load

Load the package into a namespace via `pkgload::load_all()` for interactive development.

**Usage:**

```bash
/rforge:r:load [package]
```

**Parameters:**

- `package` (optional) - Package path to load (defaults to current directory)

**Examples:**

```bash
# Load current package
/rforge:r:load

# Load specific package
/rforge:r:load ~/projects/mypackage
```

**Executes:**

- Simulate-installs the package into a namespace via `pkgload::load_all()`
- Reports load status and any errors

**Related commands:** `/rforge:r:test` (auto-loads inside test_local), `/rforge:r:document`

---

### /rforge:r:document

Regenerate `man/*.Rd` documentation and `NAMESPACE` via `roxygen2::roxygenize()`.

**Usage:**

```bash
/rforge:r:document [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Regenerate docs for current package
/rforge:r:document
```

**Executes:**

- Runs `roxygen2::roxygenize()` (the blessed regeneration path — hand-edits to `man/*.Rd` are blocked by the PreToolUse hook)
- Reports success and recommends reviewing `git diff man/ NAMESPACE`

**Related commands:** `/rforge:r:check` (verify after regenerating), `/rforge:docs:check` (audit docs against the API)

---

### /rforge:r:test

Run package tests via `testthat` and report pass/fail/skip counts.

**Usage:**

```bash
/rforge:r:test [package] [--changed] [--base <ref>]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package path (defaults to current directory) |
| `--changed` | optional | Scope tests to the package(s) changed on this branch and tag findings `[introduced]`/`[pre-existing]` via a merge-base baseline run; an introduced failure in an uncommitted file is refined to `[uncommitted]` (default: false) *(v2.10.0; tagging v2.11.0; `[uncommitted]` refinement v2.12.0)* |
| `--base <ref>` | optional | Comparison ref for `--changed` (default: `dev`) *(v2.11.0)* |
| `--fail-on <introduced|none>` | optional | Exit non-zero only on `[introduced]` findings (default: `introduced`) *(v2.11.0)* |
| `--no-cache` | optional | `--changed`: bypass the baseline cache; force a fresh merge-base baseline run and skip writing it (default: false) *(v2.13.0)* |

**Examples:**

```bash
# Test current package
/rforge:r:test

# Test only packages changed on this branch
/rforge:r:test --changed --base dev
```

**Executes:**

- Runs `testthat::test_local()` (self-loads the package via pkgload)
- Reports passed, failed, skipped, and warning counts
- Lists failing files when failures are present

**Related commands:** `/rforge:r:cycle` (document → test → check), `/rforge:r:coverage`

---

### /rforge:r:coverage

Compute test coverage via `covr` — total percentage, per-file breakdown, and untested lines.

**Usage:**

```bash
/rforge:r:coverage [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Coverage for current package
/rforge:r:coverage
```

**Executes:**

- Runs `covr::package_coverage()` plus `zero_coverage()` for gap detection
- Reports total %, lowest-covered files, and specific untested line ranges
- If `covr` is missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:test`

---

### /rforge:r:build

Build a source tarball via `pkgbuild::build()` and report the artifact path and size.

**Usage:**

```bash
/rforge:r:build [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Build current package
/rforge:r:build
```

**Executes:**

- Builds a `.tar.gz` source tarball via `pkgbuild::build()`
- Reports the artifact path and size in KB

**Related commands:** `/rforge:r:check` (validate before building), `/rforge:r:install`

---

### /rforge:r:install

Install the package locally via `R CMD INSTALL` and report the installed version.

**Usage:**

```bash
/rforge:r:install [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Install current package
/rforge:r:install
```

**Executes:**

- Runs `R CMD INSTALL` on the package
- Reports exit status and installed version, or surfaces dependency errors

**Related commands:** `/rforge:r:build`

---

### /rforge:r:site

Build the pkgdown website (vignettes → articles) with optional preview.

**Usage:**

```bash
/rforge:r:site [package] [--preview] [--strict] [--articles-only] [--devel] [--check-leaks] [--deploy] [--branch gh-pages] [--force]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package path (defaults to current directory) |
| `--preview` | optional | Open the built site via `pkgdown::preview_site()` |
| `--strict` | optional | Fail-fast config check via `check_pkgdown` (useful in CI) |
| `--articles-only` | optional | Build only articles/vignettes (reinstalls first) |
| `--devel` | optional | Fast in-process build via `load_all` (lower fidelity) |
| `--check-leaks` | optional | Read-only preflight (`lib.sitelint`) that flags stray scratch files pkgdown would publish; no build |
| `--deploy` | optional | Deploy from a clean ref (detached-HEAD `git worktree`) via `pkgdown::deploy_to_branch` — MUTATING + NETWORK, recommend-only (never auto-run) |
| `--branch` | optional | Target branch for `--deploy` (default `gh-pages`) |
| `--force` | optional | Override the `--deploy` leak gate — proceed despite non-allowlisted committed files (downgrades block→warn) |

**Examples:**


??? example "Show all examples"

    ```bash
    # Build site for current package
    /rforge:r:site

    # Build and preview in browser
    /rforge:r:site --preview

    # CI-strict config check then build
    /rforge:r:site --strict

    # Rebuild only articles quickly
    /rforge:r:site --articles-only

    # Fast dev build (no install)
    /rforge:r:site --devel

    # Preflight: flag stray docs pkgdown would publish (no build)
    /rforge:r:site --check-leaks

    # Deploy from a clean ref (recommend-only — pushes to gh-pages)
    /rforge:r:site --deploy

    # Deploy to a custom branch, overriding the leak gate
    /rforge:r:site --deploy --branch docs --force
    ```

**Executes:**

- Validates config via `pkgdown_sitrep()` (or `check_pkgdown()` with `--strict`)
- Builds the site; needs `pandoc` to render vignettes
- If `pkgdown` is missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:document` (ensure Rd docs exist before building)

---

### /rforge:r:cycle

Full dev cycle — runs `document` → `test` → `check` in sequence, stopping at the first hard error.

**Usage:**

```bash
/rforge:r:cycle [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Full cycle for current package
/rforge:r:cycle
```

**Executes:**

- Runs `/rforge:r:document`, `/rforge:r:test`, `/rforge:r:check` in order
- Stops at first hard failure and reports the failing stage with detail
- Returns a stage-by-stage status table

**Related commands:** `/rforge:r:check`, `/rforge:r:test`, `/rforge:r:document`, `/rforge:thorough` (ecosystem rollup)

---

## R Quality

!!! tip "TL;DR"
    Checks that find lint, style, tidyverse, S7, spelling and URL problems. Most are advisory and never block, so run them whenever you like.

### /rforge:r:lint

Static analysis of the package via `lintr` — grouped report of style and code-quality issues.

**Usage:**

```bash
/rforge:r:lint [package] [--tidy] [--set-lintr] [--changed] [--base <ref>]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package path (defaults to current directory) |
| `--tidy` | optional | Also run the tidyverse linter preset (`object_name_linter("snake_case")`, `brace_linter`, `spaces_inside_linter`, `trailing_whitespace_linter`, `semicolon_linter` — `tidyverse_linters()` was removed in lintr 3.x) alongside the default preset; report shows only the additional tidy-only findings, grouped by file (default: false) *(v2.19.0, issue #65)* |
| `--set-lintr` | optional | `--tidy`: write a `.lintr` activating the tidy preset permanently; refuses to overwrite an existing `.lintr` (default: false) *(v2.19.0, issue #65)* |
| `--changed` | optional | Scope lint to the package(s) changed on this branch and tag findings `[introduced]`/`[pre-existing]` via a merge-base baseline run; line-shift-immune identity; an introduced lint in an uncommitted file is refined to `[uncommitted]` (default: false) *(v2.10.0; tagging v2.11.0; `[uncommitted]` refinement v2.12.0)* |
| `--base <ref>` | optional | Comparison ref for `--changed` (default: `dev`) *(v2.11.0)* |
| `--fail-on <introduced|none>` | optional | Exit non-zero only on `[introduced]` findings (default: `introduced`) *(v2.11.0)* |
| `--no-cache` | optional | `--changed`: bypass the baseline cache; force a fresh merge-base baseline run and skip writing it (default: false) *(v2.13.0)* |

**Examples:**


??? example "Show all examples"

    ```bash
    # Lint current package
    /rforge:r:lint

    # Lint only packages changed on this branch
    /rforge:r:lint --changed --base dev

    # Also surface tidyverse-preset-only findings
    /rforge:r:lint --tidy

    # ...and make the tidy preset permanent
    /rforge:r:lint --tidy --set-lintr
    ```

**Executes:**

- Runs `lintr::lint_package()` (read-only; no files are changed unless `--set-lintr`)
- Groups findings by file with line numbers and lint rule names
- If `lintr` is missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:style` (auto-format fixes many style lints), `/rforge:r:tidy` (full tidyverse-conventions audit: this preset + DESCRIPTION normalization + roxygen completeness + NEWS.md header)

---

### /rforge:r:tidy

Tidyverse-conventions audit — a "how tidy am I?" report. **All four stages are advisory and never block** (unlike `/rforge:r:cran-prep`). Read-safe by default: without `--fix`, nothing on disk is touched.

**Usage:**

```bash
/rforge:r:tidy [package] [--fix]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)
- `--fix` (optional, v2.19.0, issue #65) - Auto-fix what's safe: runs `styler::style_pkg()` and applies the DESCRIPTION normalization to the real file instead of previewing it. MUTATING (default: false)

**Examples:**

```bash
# Preview only — nothing written
/rforge:r:tidy

# Apply the safe fixes (styler + DESCRIPTION normalization)
/rforge:r:tidy --fix
```

**Stages:**

| Stage | What it does | Writes files? |
|-------|--------------|----------------|
| `lint (tidy)` | tidyverse lintr preset (same as `r:lint --tidy`) — additions grouped by file | no |
| `tidydesc` | `usethis::use_tidy_description()` preview (scratch-dir diff), or applied with `--fix` | only with `--fix` |
| `style` | only with `--fix` — `styler::style_pkg()` | only with `--fix` |
| `roxygen_completeness` | exported (`@export`) functions missing `@examples`/`@return`/`@family` | no |
| `news_header` | top `NEWS.md` entry matches `## Package X.Y.Z` and its version matches DESCRIPTION | no |

`roxygen_completeness` and `news_header` are pure-Python static analysis (no R) with no `--fix` behavior — a missing `@examples` block or a stale NEWS.md entry needs a human, not an auto-fix.

**Output:** one `{kind: "tidy", status: "ok"|"warn", stages: [...], messages: [...]}` envelope. Exit 0 always (advisory-only).

**Related commands:** `/rforge:r:lint --tidy` (just the lint-preset stage), `/rforge:r:style` (just the styler stage), `/rforge:r:cran-prep` (the CRAN-readiness gate — blocking, separate from this)

---

### /rforge:r:s7-review

Static **S7 OOP convention checker** — scans `R/*.R` + `NAMESPACE` and reports advisory convention findings across five static families. **Advisory only, never blocks** (mirrors `r:cran-prep`'s Tier-4 tone). The static pass is pure Python — no R, no Rscript. An opt-in `--runtime` pass adds two R-backed families (loads the package and introspects S7 at runtime), and `--eco` sweeps the static families across the whole ecosystem manifest.

**Usage:**

```bash
/rforge:r:s7-review [package] [--kind all|naming|validators|methods|legacy|docs] [--eco] [--runtime] [--format json|text]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package directory to review (defaults to current directory) *(positional)* |
| `--kind` | optional | Limit to one convention family: `all` (default), `naming`, `validators`, `methods`, `legacy`, or `docs` |
| `--eco` | optional | Sweep the static families across **every package** in the ecosystem manifest, aggregated (pure-stdlib; composes with `--runtime`). Also runs the ecosystem-only `cross-package-contract` family: flags a method dispatching on a **sibling** package's S7 class that isn't declared (`cross_package_undeclared_contract`) or is declared but unexported (`cross_package_unexported_class`) — the static, ecosystem-scoped sibling of `--runtime`'s `method_undeclared_dependency` |
| `--runtime` | optional | Add an R-backed runtime pass (`method-dispatch` + `validator-runtime`) via `lib.rcmd`; degrades to an advisory `warn` when R/S7 is unavailable |
| `--format` | optional | Output format: `json` (default) or `text` |

There is **no** `--write`/`--fix` — S7 fixes need human judgement.

**Examples:**


??? example "Show all examples"

    ```bash
    # Review all S7 conventions in the current package
    /rforge:r:s7-review

    # Only the naming family, as text
    /rforge:r:s7-review --kind naming --format text

    # Review a specific package
    /rforge:r:s7-review ~/projects/mypackage

    # Sweep the whole ecosystem (static families)
    /rforge:r:s7-review --eco

    # Add the R-backed runtime pass (dead generics + non-enforcing validators)
    /rforge:r:s7-review --runtime
    ```

**Convention families:**

| Family | Example codes | Source |
|---|---|---|
| naming | `class_name_case`, `class_name_mismatch`, `generic_name_case`, `prop_name_case` | static |
| validators | `missing_validator`, `validator_return_shape` | static |
| methods | `dangling_method`, `missing_methods_register` | static |
| legacy | `legacy_s4_in_s7`, `legacy_r5_in_s7`, `legacy_s3_generic` | static |
| docs | `undocumented_export`, `prop_type_unresolvable` | static |
| method-dispatch (`--runtime`) | `dead_generic`, `method_on_missing_class`, `method_undeclared_dependency` | runtime |
| validator-runtime (`--runtime`) | `validator_not_enforcing` | runtime |

??? info "Runtime method-dispatch family in detail"

    The `method-dispatch` runtime family reports `dead_generic` (an S7 generic with no registered method), `method_on_missing_class` (a method whose dispatch signature references an S7 class with no resolvable namespace binding — e.g. an inline `new_class()` left in a `method()` call — making the method unreachable), and `method_undeclared_dependency` (a method dispatching on an S7 class that *does* resolve but whose providing package — `attr(class, "package")` — is not declared in `DESCRIPTION` `Imports`/`Depends`/`LinkingTo`, typically a `Suggests`-only class; where that package is absent the dispatch class never registers and the method never fires). Each `S7_method` carries its dispatch class objects (`attr(., "signature")`), so resolvability is decided by object identity against the package's classes; base types and the package's own classes are not flagged, and base/recommended packages (`base`, `methods`, `stats`, `utils`, `S7`, …) are always treated as declared.

**Output:** one `{kind: "s7review", status: "ok"|"warn", stages: [...]}` envelope. Each finding carries `source: "static"` and `severity: "advisory"`, worded "looks like / consider", never "must". Exit 0 always.

**Related commands:** `/rforge:r:cran-prep` (Tier-4 advisory siblings), `/rforge:r:document`

---

### /rforge:r:spell

Spell-check the package documentation via `spelling` and triage typos vs. technical terms.

**Usage:**

```bash
/rforge:r:spell [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Spell-check current package
/rforge:r:spell
```

**Executes:**

- Runs `spelling::spell_check_package()`
- Lists misspelled words with file and line location
- Recommends fixing real typos or adding technical terms to `inst/WORDLIST`
- If `spelling` is missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:check` (spelling NOTEs also surface in R CMD check)

---

### /rforge:r:urlcheck

Check package URLs for breakage and redirects via `urlchecker` — a common CRAN rejection cause.

**Usage:**

```bash
/rforge:r:urlcheck [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Check URLs in current package
/rforge:r:urlcheck
```

**Executes:**

- Runs `urlchecker::url_check()`
- Lists broken or redirected URLs with suggested replacements
- If `urlchecker` is missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:check` (broken URLs also flagged by R CMD check)

---

### /rforge:r:style

Auto-format the package source via `styler::style_pkg()` and show the diff.

**Usage:**

```bash
/rforge:r:style [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Style-format current package
/rforge:r:style
```

**Executes:**

- Runs `styler::style_pkg()` — **this rewrites files**
- Reports file count changed and shows `git diff --stat` summary
- Recommends `git diff` review and `git checkout -- <files>` if the changes are unwanted
- If `styler` is missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:lint` (find issues that styler does not auto-fix)

---

## CRAN Submission

!!! tip "TL;DR"
    The pre-submission gauntlet: revdep, goodpractice, win-builder, R-hub, `r:cran-prep` as the readiness gate, then `r:submit` for the handoff.

### /rforge:r:revdep

Reverse-dependency check against CRAN downstream packages via `revdepcheck`.

**Usage:**

```bash
/rforge:r:revdep [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Check reverse dependencies for current package
/rforge:r:revdep

# Check specific package
/rforge:r:revdep ~/projects/medfit
```

**Executes:**

- Runs `revdepcheck::revdep_check()` — a hard CRAN obligation for API-changing updates
- Reports broken downstream packages and incomplete checks separately. `revdep.new_problems` is currently always empty because the engine does not measure new problems yet (#242), so a result is never `🟡 new problems` today
- `revdepcheck` is optional — if missing, reports 🟡 with install hint
- Note: can be slow (builds downstream packages)
- **Exit code:** 1 when a downstream package is broken or the check errors, otherwise 0. Inside `/rforge:r:cran-prep` the same failure makes the verdict `blocked` (exit 1).

**Related commands:** `/rforge:r:cran-prep` (runs revdep as part of the submission gate), `/rforge:deps` / `/rforge:impact` (internal ecosystem deps, not CRAN downstream)

---

### /rforge:r:goodpractice

Advisory best-practice bundle — goodpractice checks (opt-in, not part of `r:cycle`).

**Usage:**

```bash
/rforge:r:goodpractice [package]
```

**Parameters:**

- `package` (optional) - Package path (defaults to current directory)

**Examples:**

```bash
# Run advisory best-practice checks for current package
/rforge:r:goodpractice
```

**Executes:**

- Runs `goodpractice::gp()` — re-runs R CMD check, lintr, and covr plus additional checks (cyclomatic complexity, TODO/FIXME scan, DESCRIPTION completeness, etc.)
- Reports advisories with counts and descriptions
- `goodpractice` is optional — if missing, reports 🟡 with install hint
- Not part of `/rforge:r:cycle` to avoid double-running check/lint/coverage

**Related commands:** `/rforge:r:check`, `/rforge:r:lint`, `/rforge:r:coverage`, `/rforge:r:cran-prep`

---

### /rforge:r:winbuilder

Submit to win-builder (devel/release/oldrelease) — async dispatch.

**Usage:**

```bash
/rforge:r:winbuilder [package] [--platform devel|release|oldrelease|all]
```

**Parameters:**

- `package` (optional) - Package directory path (defaults to current directory; must be a directory, not a `.tar.gz`)
- `--platform` (optional) - Target: `devel`, `release`, `oldrelease`, or `all` (default, all three). For multi-platform R-hub checks, use `/rforge:r:rhub`.

**Examples:**

```bash
# Dispatch to all three win-builder flavours (default)
/rforge:r:winbuilder
# Dispatch only to R-devel win-builder
/rforge:r:winbuilder --platform devel
```

**Executes:**

- Primary: runs `python3 -m lib.rcmd --kind winbuilder` when the plugin's `lib/` is on `PYTHONPATH`
- Fallback: if `lib.rcmd` is not importable, dispatches via `devtools::check_win_*()` directly in R (path must be a package directory, not a tarball)
- Submits the package to [win-builder](https://win-builder.r-project.org/) for a remote Windows check
- **Async dispatch** — results are emailed to the DESCRIPTION Maintainer; nothing returns synchronously
- `devtools` is optional — if missing, reports 🟡 with install hint
- Run at least once per release after a clean `/rforge:r:check --as-cran` pass

**Related commands:** `/rforge:r:cran-prep` (runs winbuilder under `--multi-platform`), `/rforge:r:rhub`

---

### /rforge:r:rhub

Multi-platform checks via R-hub v2 (`rhub::rhub_check`) — async dispatch via GitHub Actions.

**Usage:**

```bash
/rforge:r:rhub [package] [--platforms linux,windows] [--preset cran-submission] [--rc-mode]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package path (defaults to current directory) |
| `--platforms` | optional | Comma-separated platform list (e.g. `linux,windows,macos-arm64,atlas`); overrides preset |
| `--preset` | optional | Named platform preset: `cran-submission` (default), `cran-submission-strict`, `sanitizers`, `all-vm`, `numerics` (linux, atlas, nold, mkl) |
| `--rc-mode` | optional | Use RC shared runners via `rc_submit()` instead of your own GitHub account |

**Examples:**

```bash
# Default: cran-submission preset (linux, windows, macos-arm64, atlas)
/rforge:r:rhub
# Named preset (adds clang-asan)
/rforge:r:rhub --preset cran-submission-strict
# Arithmetic platforms (reference run, alternate BLAS, no long double, MKL)
/rforge:r:rhub --preset numerics
# Explicit platforms
/rforge:r:rhub --platforms linux,windows,macos-arm64
# RC shared runners
/rforge:r:rhub --rc-mode
```

**Executes:**

- Runs `rhub::rhub_check(platforms=...)` — triggers GitHub Actions workflows across the selected platforms (always passed explicitly; never `NULL`, never an interactive menu)
- **Async dispatch** — results appear in the repo's Actions tab; the URL is built from your git remote and opened in your browser
- **Never** calls `rhub::rhub_setup()` — `.github/workflows/rhub.yaml` must already exist and be committed (pre-flight hard-stops with `rhub_yaml_missing` if absent)
- Pre-flight: hard-blocks broken platforms (e.g. `macos`); advises on missing `pak-version: stable`, broken default-config platforms, an `mkl` platform (weak evidence until the medfit numerical ADR's N-8 protocol is settled) and `--rc-mode` dropping a chosen `--preset`/`--platforms` (advisories don't block)
- A GitHub remote is required
- `rhub` is optional — if missing, reports 🟡 with install hint

**Related commands:** `/rforge:r:cran-prep` (includes rhub under `--multi-platform`), `/rforge:r:winbuilder`

---

### /rforge:r:cran-prep

Per-package CRAN-readiness gate — runs the full pre-submission sequence and generates `cran-comments.md`.

**Usage:**

```bash
/rforge:r:cran-prep [package] [--tag TAG] [--incoming] [--goodpractice] [--multi-platform] [--no-revdep] [--no-cran-tests] [--submission-holds]
/rforge:r:cran-prep [package] --check [--tag TAG] [--check-log FILE]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | Package path (defaults to current directory) |
| `--incoming` | optional | Also run the opt-in CRAN-incoming `_R_CHECK_*` pass (default: false) |
| `--goodpractice` | optional | Also run the advisory goodpractice bundle (default: false) |
| `--multi-platform` | optional | Dispatch win-builder + R-hub async checks (default: false) |
| `--tag TAG` | optional | Prepare from a local tag, or verify the recorded commit with `--check`. Incompatible with dispatch. |
| `--check` | optional | Read-only audit of existing comments: freshness, source commit, day counts, read dates and declared platform gaps. Prose is not parsed; a single `manual-review` note reminds you to compare CRAN statements yourself. |
| `--check-log FILE` | optional | Include a retained check log in the `--check` freshness comparison. |
| `--no-revdep` | optional | Skip the reverse-dependency check and record it as not run in `cran-comments.md` (default: false) |
| `--no-cran-tests` | optional | Skip the advisory CRAN-mode test report, which runs the package tests once more (default: false) |
| `--submission-holds` | optional | Add the opt-in network check of CRAN's submission holds: incoming queue, settle time, spacing, version increase (default: false) |

**Examples:**


??? example "Show all examples"

    ```bash
    # Full CRAN-prep gate for current package (strict passes run by default)
    /rforge:r:cran-prep

    # Add the opt-in incoming env-var pass
    /rforge:r:cran-prep --incoming

    # Include goodpractice advisory and multi-platform checks
    /rforge:r:cran-prep --goodpractice --multi-platform

    # Skip revdep (e.g., first CRAN submission with no dependents)
    /rforge:r:cran-prep --no-revdep

    # Skip the CRAN-mode test report (it runs the package tests once more)
    /rforge:r:cran-prep --no-cran-tests
    /rforge:r:cran-prep --submission-holds
    ```

**Executes:**

- Full sequence: `document` → `lint` → `spell` → `urlcheck` → `test` → `coverage` → `check` → strict passes → `tarball-check` → Tier 4 stages → `revdep`
- The `check` stage expands into multiple rows: `check`, `check (noSuggests)`, `check (suggests-only)`, (with `--incoming`) `check (incoming)`, then `tarball-check`
- **Strict passes run by default** (v2.3.0): `check (noSuggests)` + `check (suggests-only)`, each with `--run-donttest`. A strict **ERROR blocks the `ready` verdict** (catches the medfit-class Suggests misuse). Plus a Tier 1b PDF-manual check (warns, never blocks if no LaTeX).
- **Tarball check** (v2.17.0): `devtools::build()` → inspect tarball contents → `rcmdcheck::rcmdcheck(tarball, --as-cran)`. Catches vignette/build leaks and `VignetteBuilder` misconfiguration that a source-tree check hides. **Errors/warnings/real NOTEs block `ready`.**
- **Tier 4 (advisory, NEVER blocks `ready`)** — stages backed by `lib/cranlint.py` and `lib/sitelint.py` (pure Python, no R): `description` (DESCRIPTION incoming nits), `build-hygiene` (planning/dev docs and tarball build artifacts that would ship), `docs-consistency` (lightweight advisory), `test_config`, `site-leaks`. Build-hygiene findings still block indirectly via the matching real R CMD check NOTE once R runs.
- **CRAN-mode test report** (#163, advisory, NEVER blocks `ready`): the `cran-tests` stage runs after `locale-emul` and before `revdep`. It builds the tarball, installs it to a temporary library and runs `tests/testthat.R` with `NOT_CRAN` and `CI` removed, then reports files present, run and filtered out, tests skipped and local elapsed time. A filtered-out file, an all-skipped file, no file run, or a `tests/testthat.R` that never calls `test_check()` gives `warn`. A missing engine, install failure, timeout (15 minutes), bad XML or an overridden reporter is `incomplete`, never a pass. Skip it with `--no-cran-tests`.
- **Submission holds** (advisory, opt-in, network): `--submission-holds` adds a `submission-holds` row that reads CRAN's public queue, package and archive pages and warns on a queued tarball, a package published under 48 hours (`settling`) or 30 days (`too_soon`) ago, or a version not above CRAN's. The 1-2 month spacing is CRAN's guidance, not a block. It never blocks `ready`; an unreadable page is `incomplete`.
- Preparation generates `cran-comments.md` when it reaches the reporting step. A tagged run preserves existing comments and returns a separate draft path. See [release evidence](guides/cran-submission.md#release-evidence).
- Returns a stage-by-stage status table; lists blockers that must be fixed before submission
- **Verdict and exit code:** `ready` and `warn` exit 0; `blocked` exits 1. A failed or incomplete reverse-dependency check makes the verdict `blocked`; a `--no-revdep` skip does not block.
- **`--check` exit codes:** 0 clean, 1 findings, 2 incomplete. Declare read dates and platforms that were not run in one fenced `rforge-cran` block in `cran-comments.md`; see [release evidence](guides/cran-submission.md#release-evidence).
- Composes with `/rforge:release` (this = single-package gate; release = cross-package submission ordering)

!!! warning "Behavior change in v2.3.0"
    Because the strict passes run by default and block `ready`, a package that reports 🟢 `ready` today under `--as-cran` can turn 🔴 `blocked` once the noSuggests pass catches an unconditional `Suggests` use. Intended — CRAN would bounce it post-acceptance. The fix: move the package to `Imports`, or guard with `requireNamespace()` + `skip_if_not_installed()`.

**Related commands:** `/rforge:release` (ecosystem-level submission ordering), `/rforge:r:revdep`, `/rforge:r:check`, `/rforge:r:winbuilder`, `/rforge:r:rhub`, `/rforge:r:cycle`, `/rforge:r:submit`

---

### /rforge:r:submit

GitHub pre-release of the submitted tarball + CRAN submit **handoff** — fills the gap between
`r:cran-prep` (reports `ready`) and CRAN going live. **Never auto-submits to CRAN.**

**Usage:**

```bash
/rforge:r:submit [package] [--promote] [--universe] [--universe-name <owner>] [--dry-run] [--no-verify] [--force]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | optional | package path (defaults to current directory) |
| `--promote` | optional | Phase 2: flip the pre-release to a full release after CRAN accepts |
| `--universe` | optional | Phase 0: also verify the package's **R-universe early-access** build is green (read-only; never uploads). Advisory — never blocks the CRAN handoff. |
| `--universe-name <owner>` | optional | override the auto-detected R-universe owner (defaults to the GitHub `origin` remote owner) |
| `--dry-run` | optional | show the tag/assets/checklist without touching GitHub |
| `--no-verify` | optional | with `--promote`, skip the `cran.r-project.org` version check |
| `--force` | optional | cut the pre-release even if `cran-prep` is not `ready` (records the override) |

**Lifecycle:**

- **Phase 0** (`r:submit --universe`, optional): verify the **R-universe early-access** build.
  R-universe rebuilds the package from its GitHub repo within minutes and serves CRAN-like binaries,
  so users can `install.packages("<pkg>", repos = "https://<owner>.r-universe.dev")` **while** CRAN
  review runs. Auto-detects the universe from the git `origin` remote, reads the public R-universe
  API, and reports per-platform build status. **Read-only** — R-universe builds on `git push`, so it
  never uploads. Backed by pure-stdlib `lib/runiverse.py` (`urllib`-only; no `gh`/R); degrades to a
  `warn` envelope offline/unregistered (with one-time setup guidance), never blocking the steps below.
- **Phase 1** (`r:submit`): gate on `cran-prep` = `ready` → build the tarball (reuse `r:build`) → cut a
  GitHub **pre-release** (not "Latest") tagged `v<version>` with `cran-comments.md` + tarball attached →
  print the CRAN submit checklist for you to run (with an **advisory** R-universe status line).
- **Phase 2** (`r:submit --promote`): optionally verify the version is live on CRAN, then
  `gh release edit v<version> --prerelease=false --latest`.

Uses a *pre-release promoted in place* to avoid tagging a final release before acceptance (resubmissions
bump the version — the r-pkgs anti-pattern). `gh` is a soft dependency: if absent/unauthed, the command
prints the manual `gh` recipe instead of failing. Backed by `lib/ghrelease.py` (release commands) and
`lib/runiverse.py` (R-universe status).

**Related commands:** `/rforge:r:cran-prep` (upstream gate), `/rforge:r:build` (the tarball), `/rforge:release`

---

### /rforge:r:cran-status

Read CRAN's check results for a package, join each flavor to its OS and CPU, classify failures, and diff against a
saved baseline. Network read only: it never writes to the package repo and never submits anything.

**Usage:**

```bash
/rforge:r:cran-status [--package NAME] [--path DIR] [--baseline [FILE]] [--save-baseline [--accept]] [--fail-on error|none] [--format text|json]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `--package` | no | CRAN package name (default: `Package` in `DESCRIPTION` at `--path`) |
| `--path` | no | Package root holding `DESCRIPTION` (default: current directory) |
| `--baseline` | no | Diff against a saved snapshot; give a `FILE`, or the bare flag for `~/.rforge/cran-status/<package>.json` |
| `--save-baseline` | no | Write the current snapshot after a complete run (the only write); never after INCOMPLETE or NOT-ON-CRAN, never past a regression |
| `--accept` | no | With `--save-baseline`, advance the baseline past a regression |
| `--fail-on` | no | `error` (default) exits 1 on failing rows or a regression; `none` never exits 1 (2 and 3 still apply) |
| `--format` | no | `text` (default) or `json` |

**Examples:**

```bash
# What is red on CRAN right now, and on which OS and CPU?
/rforge:r:cran-status --package medfit

# Poll: diff against the last snapshot, then remember this one
/rforge:r:cran-status --package medfit --baseline --save-baseline

# A regression keeps exiting 1 until you accept it
/rforge:r:cran-status --package medfit --baseline --save-baseline --accept
```

**Executes:**

- Two requests: the package's `check_results_<pkg>.html` and CRAN's `check_flavors.html` (generic `User-Agent`)
- Headline `INCOMPLETE > NOT-ON-CRAN > FAILING > PENDING > WARNINGS > CLEAN`; counts line `failing / warning / pending / ok`
- Failing rows first, each with OS Info, CPU Info, failure class (`tests`, `install`, `examples`, `vignettes`, `other`, `unclassified`) and a slow-builder flag
- Exit codes: `0` clean or no regression, `1` failing (no baseline) or regression, `2` incomplete, `3` not on CRAN

**CLI:** `python3 -m lib.cranstatus [--package NAME] [--baseline [FILE]] [--save-baseline [--accept]] [--format text|json]`

**Related commands:** `/rforge:r:check`, `/rforge:r:rhub`, `/rforge:r:winbuilder`, `/rforge:r:submit`

---

### /rforge:r:macbuilder

Submit the package to CRAN's macOS builder after a preview and an explicit confirmation. Network and upload: it sends
the package source to a public service, so it never runs without your yes.

**Usage:**

```bash
/rforge:r:macbuilder [package] [--release | --devel]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `package` | no | Package directory (default: current directory; must be a directory, not a `.tar.gz`) |
| `--release` | no | Submit to the R-release builder (the default) |
| `--devel` | no | Submit to the R-devel builder; mutually exclusive with `--release` |

**Examples:**

```bash
# Preview, confirm, then submit to the R-release builder
/rforge:r:macbuilder

# The same against R-devel
/rforge:r:macbuilder --devel
```

**Executes:**

- Preview: `python3 -m lib.rcmd --kind macbuilder-preview --path <P> --mac-flavor <release|devel>` (same flavor as the submit; the digest is bound to it, so the other flavor needs a fresh preview) builds the tarball once and prints the package, version, maintainer, member listing and a manifest digest (read-only except a temporary tarball)
- Confirmation: Claude shows the preview and the public-exposure notice, then asks for an explicit yes naming package, version and maintainer; there is no bypass flag
- Submit: `python3 -m lib.rcmd --kind macbuilder --path <P> --mac-flavor <release|devel> --approved-digest <D>` re-checks the tarball about to be uploaded against the previewed digest at the moment of upload and refuses on any difference, including a different flavor; nothing is sent in that case. Never pass `--preview` to the submit kind: it refuses the flag and sends nothing
- Result: status `dispatched` only when the upload happened and a `https://mac.r-project.org/` URL came back; the URL is printed first, never hidden
- The builder exposes uploaded files to anyone who knows or guesses the job directory; the manual is built too, so LaTeX is required
- Needs `devtools`, `httr2` and `jsonlite`; a missing one reports a warning with the install hint
- V1 does not poll or classify the result: a pass is weak evidence for older macOS, so run `/rforge:r:cran-status` to see which OS and CPU CRAN's failing flavors use, and read the OS the builder's own log reports

**CLI:** `python3 -m lib.rcmd --kind macbuilder-preview|macbuilder --path P [--mac-flavor release|devel] [--approved-digest D]`

**Related commands:** `/rforge:r:cran-status`, `/rforge:r:winbuilder`, `/rforge:r:rhub`, `/rforge:r:cran-prep`

---

## R Authoring

!!! tip "TL;DR"
    Scaffold tests, dependencies, vignettes, datasets and citations in an existing package. Dry-run by default; nothing is written until you pass `--write`.

Scaffolding commands for **existing** packages. All five are **dry-run by default** — they print the plan and write nothing; pass `--write` to apply and `--force` to overwrite. They never invent expected values or docs prose; generated bodies are left as `# TODO` for you to fill.

### /rforge:r:use-test

Scaffold `tests/testthat/test-<function>.R` for an existing function and draft a `test_that()` block per branch — happy path, one per `stop()`, one per constrained `@param`. **No oracle:** assertions are emitted as `# TODO` (the engine never invents expected values).

**Usage:**

```bash
/rforge:r:use-test <function> [--write] [--force]
```

**Parameters:**

- `function` (required) - The exported function to scaffold tests for (one per call)
- `--write` (optional) - Apply the plan: create the file (sets up testthat 3e infra if absent). Default is dry-run (default: false)
- `--force` (optional) - Overwrite an existing test file, diff shown first (default: false)

**Examples:**

```bash
# Dry-run: print the planned file, write nothing
/rforge:r:use-test my_function

# Apply: create the test file
/rforge:r:use-test my_function --write

# Overwrite an existing file
/rforge:r:use-test my_function --write --force
```

After `--write`, fill each `# TODO` with a real expected value verified against documented behavior, then run `/rforge:r:test`.

**Related commands:** `/rforge:r:test`, `/rforge:r:coverage`, `/rforge:r:document`

---

### /rforge:r:use-package

Declare a single dependency for an existing package. The `Imports`-vs-`Suggests` decision reuses `lib/deps_sync.py`'s usage scan (unconditional `R/` use → **Imports**; tests/vignettes or guarded only → **Suggests**); the `DESCRIPTION` edit reuses the same DCF writer as `/rforge:r:deps-sync`. For an Imports dep, an `#' @importFrom <pkg> <symbol>` is inserted.

**Usage:**

```bash
/rforge:r:use-package <package> [--write] [--force]
```

**Parameters:**

- `package` (required) - The dependency to declare (one per call)
- `--write` (optional) - Apply the change to `DESCRIPTION` + the `@importFrom`. Default is dry-run (default: false)
- `--force` (optional) - Reserved for symmetry with the other `use-*` commands (default: false)

**Examples:**

```bash
# Dry-run: show the field decision + planned DESCRIPTION/@importFrom edits
/rforge:r:use-package rlang

# Apply: write DESCRIPTION + insert @importFrom
/rforge:r:use-package rlang --write
```

The recommendation + reason is always surfaced so you can override it. After `--write` on an Imports dep, run `/rforge:r:document` to regenerate `NAMESPACE`.

**Related commands:** `/rforge:r:deps-sync` (reconcile all deps at once), `/rforge:r:document`, `/rforge:r:check --strict`

---

### /rforge:r:use-vignette

Scaffold `vignettes/<name>.Rmd` for an existing package: a knitr skeleton (YAML index entry + engine) plus a drafted outline seeded from the package Title/Description. Section bodies are `# TODO`.

**Usage:**

```bash
/rforge:r:use-vignette <name> [--article] [--write] [--force]
```

**Parameters:**

| Flag | Required | What it does |
|---|---|---|
| `name` | required | The vignette file name (becomes `vignettes/<name>.Rmd`) |
| `--article` | optional | Create a pkgdown-only article (not built/installed) instead of a vignette (default: false) |
| `--write` | optional | Apply the plan: write the `.Rmd` and register the `VignetteBuilder` via guarded `usethis`. Default is dry-run (default: false) |
| `--force` | optional | Overwrite an existing vignette file, diff shown first (default: false) |

**Examples:**

```bash
# Dry-run: print the planned .Rmd, write nothing
/rforge:r:use-vignette intro

# Apply: write the .Rmd, then register the builder
/rforge:r:use-vignette intro --write

# Create a pkgdown-only article instead
/rforge:r:use-vignette advanced --article --write
```

If `usethis` is absent, a manual `usethis::use_vignette()` recipe is printed (non-fatal — the `.Rmd` is still written).

**Related commands:** `/rforge:r:site` (build vignettes → articles), `/rforge:r:check`

---

### /rforge:r:use-data

Document a package dataset for an existing package: appends a roxygen doc stub to `R/data.R` (`@title`, `@format` with a `\describe{}` skeleton, `@source`, and the trailing `"<name>"` documented-data idiom) and patches `DESCRIPTION` (`LazyData: true` / `Depends: R (>= 2.10)`). Never fabricates the `.rda` — emits a `usethis::use_data(<name>)` reminder. DESCRIPTION edits preserve existing version constraints.

**Usage:**

```bash
/rforge:r:use-data <name> [--write]
```

**Parameters:**

- `name` (required) - The dataset/object name to document
- `--write` (optional) - Apply the plan: append to `R/data.R` (create if absent) + patch DESCRIPTION. Default is dry-run (default: false)

**Examples:**

```bash
# Dry-run: print the planned roxygen block + DESCRIPTION delta
/rforge:r:use-data mydata

# Apply: append the doc + patch DESCRIPTION
/rforge:r:use-data mydata --write
```

A collision guard skips appending if `R/data.R` already documents the same `\name` (warns, no duplicate).

**Related commands:** `/rforge:r:document` (regenerate the Rd), `/rforge:r:check`

---

### /rforge:r:use-citation

Scaffold `inst/CITATION` from `DESCRIPTION`: parses `Title`, `Authors@R` (or fallback `Author`), and `Version`, and renders a `bibentry(bibtype = "Manual", ...)` using the package's own `person()` calls. The year comes from `Date:` if present, else a `<YEAR>` TODO — never a wall-clock date (determinism). Unparseable authors degrade to a `# TODO` block + a warning.

**Usage:**

```bash
/rforge:r:use-citation [--write] [--force]
```

**Parameters:**

- `--write` (optional) - Apply the plan: write `inst/CITATION` (create `inst/` if absent). Default is dry-run (default: false)
- `--force` (optional) - Overwrite an existing `inst/CITATION` (refused without this flag) (default: false)

**Examples:**

```bash
# Dry-run: print the planned inst/CITATION
/rforge:r:use-citation

# Apply: write inst/CITATION
/rforge:r:use-citation --write

# Overwrite an existing inst/CITATION
/rforge:r:use-citation --write --force
```

**Related commands:** `/rforge:r:check` (validates `inst/CITATION` parses)

---

## Command Categories Summary

### By Time Budget

| Time | Commands |
|------|----------|
| <10s | `status`, `quick`, `detect`, `deps` (visual), `next`, `r:s7-review`, `r:use-test`/`r:use-package`/`r:use-vignette`/`r:use-data`/`r:use-citation` (dry-run) |
| <30s | `analyze` (default), `cascade`, `impact`, `docs:check`, `harness:review`, `r:cran-status` (network read) |
| <1min | `r:load`, `r:document`, `r:lint`, `r:spell`, `r:urlcheck`, `r:style` |
| <2min | `analyze` (debug/optimize), `r:test`, `r:coverage`, `r:build`, `r:install` |
| <5min | `thorough`, `analyze` (release), `r:check`, `r:site`, `r:cycle` |
| Async | `r:winbuilder`, `r:rhub`, `r:macbuilder` return at once; results arrive by email, the Actions tab, or a result URL |

### By Use Case

**Daily Development:**
- `/rforge:status` - Morning check-in
- `/rforge:next` - What to work on
- `/rforge:quick` - Pre-commit validation

**Feature Development:**
- `/rforge:analyze` - Check implementation impact
- `/rforge:impact` - Assess ecosystem effects
- `/rforge:complete` - Mark features done

**R Package Development:**
- `/rforge:r:load` - Load package into namespace
- `/rforge:r:document` - Regenerate Rd docs and NAMESPACE
- `/rforge:r:test` - Run testthat suite
- `/rforge:r:coverage` - Coverage gaps and untested lines
- `/rforge:r:cycle` - document → test → check in one pass

**R Quality Checks:**
- `/rforge:r:lint` - Static analysis (lintr)
- `/rforge:r:spell` - Spell-check docs
- `/rforge:r:urlcheck` - Validate URLs
- `/rforge:r:style` - Auto-format source (styler)
- `/rforge:r:tidy` - Tidyverse-conventions audit (advisory)

**Release Preparation:**
- `/rforge:analyze --mode release` - Full audit
- `/rforge:thorough` - Comprehensive checks
- `/rforge:release` - Plan submission order
- `/rforge:r:check` - R CMD check execution
- `/rforge:r:build` - Build source tarball
- `/rforge:r:site` - Build pkgdown website
- `/rforge:r:cran-prep` - Full CRAN readiness gate
- `/rforge:r:winbuilder`, `/rforge:r:rhub`, `/rforge:r:macbuilder` - Remote platform checks (async)
- `/rforge:r:submit` - Pre-release and CRAN handoff
- `/rforge:r:cran-status` - Read CRAN's results after submission
- `/rforge:announce` - Draft release posts

**Ecosystem Management:**
- `/rforge:detect` - Understand structure
- `/rforge:deps` - Visualize dependencies
- `/rforge:cascade` - Plan coordinated updates
- `/rforge:health` - Overall metrics

## Global Flags

All analysis commands support:

**Mode flags:**
- `--mode default` - Quick analysis (<10s)
- `--mode debug` - Detailed diagnostics (<120s)
- `--mode optimize` - Performance focus (<180s)
- `--mode release` - Comprehensive audit (<300s)

**Format flags:**
- `--format terminal` - Rich colors and emojis (default)
- `--format json` - Machine-readable with metadata
- `--format markdown` - Documentation-ready

**Example:**
```bash
/rforge:analyze --mode release --format markdown > analysis.md
```

## See Also

- **[Quick Start Guide](quickstart.md)** - Getting started with RForge
- **[Architecture Guide](architecture.md)** - How RForge works

!!! success adhd-next "Next step"
    Run `/rforge:quick` in a package, or open the [Reference Card](REFCARD.md) for the one-page lookup.
