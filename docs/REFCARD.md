# 📚 RForge Plugin - Reference Card

For Codex, start with the [two-skill setup and usage guide](guides/codex-checks.md).
The slash commands below are for Claude Code.

> **Version:** {{ rforge.version }} | **Last Updated:** {{ rforge.release_date }}

!!! tip "TL;DR (30 seconds)"
    - **What:** All {{ rforge.command_count }} commands in one page — categorized by use case.
    - **Why:** Forget command syntax? Scan the ASCII box below.
    - **How:** Daily? `/rforge:status` `/rforge:quick`. After changes? `/rforge:analyze "what?"`. Per-package CRAN gate? `/rforge:r:cran-prep`. Ecosystem rollup? `/rforge:thorough`.
    - **Next:** [Commands reference](commands.md) for full per-command docs.

⏱️ 3 minutes • 🟢 Beginner • ✓ 1 scan

```text
┌─────────────────────────────────────────────────────────────────────────────┐
│  RFORGE PLUGIN REFERENCE                                            v{{ rforge.version }}  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  COMMANDS ({{ rforge.command_count }})                                                              │
│  ─────────                                                                  │
│                                                                             │
│  DAILY                                                                      │
│    /rforge:status         Ecosystem status dashboard                        │
│    /rforge:next           Get next-task recommendation                      │
│    /rforge:quick          Ultra-fast snapshot (<10s)                        │
│                                                                             │
│  ANALYSIS                                                                   │
│    /rforge:analyze        Mode-aware analysis (~30s)                        │
│    /rforge:thorough       Comprehensive analysis + R CMD check (2-5m)       │
│    /rforge:impact         Change impact across ecosystem                    │
│    /rforge:deps           Dependency graph                                  │
│    /rforge:detect         Auto-detect project structure                     │
│                                                                             │
│  ECOSYSTEM                                                                  │
│    /rforge:health         Ecosystem health check                            │
│    /rforge:cascade        Plan coordinated updates across packages          │
│    /rforge:release        Plan CRAN submission sequence                     │
│                                                                             │
│  TASKS                                                                      │
│    /rforge:capture        Capture tasks / ideas                             │
│    /rforge:complete       Mark complete (with doc cascade)                  │
│                                                                             │
│  CHECKS                                                                     │
│    /rforge:docs:check     Docs-vs-API content audit                         │
│    /rforge:badges         README or dashboard (--eco, --live, --sync)       │
│    /rforge:announce       Draft release posts + accuracy gate (never posts) │
│                                                                             │
│  SETUP                                                                      │
│    /rforge:init           Initialize ~/.rforge/context.json                 │
│                                                                             │
│  SESSION                                                                    │
│    /rforge:restore        Recap a single R package state (read-only)        │
│    /rforge:finish         Sync .STATUS from current state (dry-run default) │
│                                                                             │
│  R DEV CYCLE (v2.1.0)                                                       │
│    /rforge:r:load         Load package namespace (pkgload)                  │
│    /rforge:r:document     Regenerate Rd docs + NAMESPACE (roxygen2)         │
│    /rforge:r:test         Run tests, pass/fail/skip counts (testthat)       │
│    /rforge:r:check        R CMD check with structured output (rcmdcheck)    │
│    /rforge:r:coverage     Coverage report + untested lines (covr)           │
│    /rforge:r:build        Build source tarball (pkgbuild)                   │
│    /rforge:r:install      Install locally (R CMD INSTALL)                   │
│    /rforge:r:site         Build pkgdown website                             │
│    /rforge:r:cycle        document → test → check in one pass               │
│                                                                             │
│  R QUALITY (v2.1.0)                                                         │
│    /rforge:r:lint         Static analysis (lintr)                           │
│    /rforge:r:spell        Spell check (spelling)                            │
│    /rforge:r:urlcheck     URL breakage check (urlchecker)                   │
│    /rforge:r:style        Auto-format source (styler)                       │
│    /rforge:r:deps-sync    Reconcile DESCRIPTION vs code usage (--write)     │
│    /rforge:r:s7-review    S7 conventions; --eco/--runtime (v2.10.0)         │
│                                                                             │
│  R AUTHORING (v2.10.0+, scaffold existing pkgs — dry-run; --write to apply) │
│    /rforge:r:use-test     Draft a testthat file (assertions left as TODO)   │
│    /rforge:r:use-package  Declare a dep (Imports/Suggests) + @importFrom    │
│    /rforge:r:use-vignette Scaffold a vignette/article skeleton + outline    │
│    /rforge:r:use-data     Document a dataset (R/data.R + DESCRIPTION patch) │
│    /rforge:r:use-citation Scaffold inst/CITATION from DESCRIPTION metadata  │
│                                                                             │
│  CRAN SUBMISSION (v2.2.0)                                                   │
│    /rforge:r:revdep       Reverse-dep check vs CRAN downstream (revdepcheck)│
│    /rforge:r:goodpractice Advisory best-practice bundle (goodpractice)      │
│    /rforge:r:tidy         Tidyverse-conventions audit (advisory)            │
│    /rforge:r:winbuilder   Dispatch to win-builder R-devel — async           │
│    /rforge:r:rhub         Multi-platform checks via R-hub v2 — async        │
│    /rforge:r:cran-prep    Full CRAN gate + strict passes + cran-comments.md │
│    /rforge:r:submit       Pre-release of tarball + CRAN submit handoff      │
│    /rforge:r:cran-status  CRAN check results per OS/CPU + baseline diff     │
│    /rforge:r:macbuilder   Upload to macOS builder after confirm — async     │
│                                                                             │
│  AGENT HARNESS                                                              │
│    /rforge:harness:review Read-only audit of the agent harness (--eco)      │
│    /rforge:harness:setup  Plan or write harness files (dry run by default)  │
│                                                                             │
│  CRAN-INCOMING STRICT (v2.3.0)                                              │
│    r:check --strict       Both Suggests-withholding flavor passes           │
│    r:check --incoming     + opt-in CRAN-incoming _R_CHECK_* bundle          │
│    cran-prep stages:      check, check (noSuggests), check (suggests-only), │
│                           [check (incoming)], description, build-hygiene,   │
│                           docs-consistency, site-leaks, cran-tests,         │
│                           [submission-holds], revdep                        │
│                           (strict ERROR, failed or incomplete revdep blocks)│
│                                                                             │
│  DIFF-AWARE --changed on r:check / r:test / r:lint (v2.11-2.13)             │
│    --changed [--base <ref>]  scope to changed packages vs the baseline      │
│    tags each finding:  [introduced] / [pre-existing] / [uncommitted]        │
│    --fail-on introduced (default) errors only on findings you introduced    │
│    per-package baseline cache (merge-base SHA key); --no-cache to skip it   │
│    clear with:  python3 -m lib.changed --clear-cache                        │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

> **Accessible version:** The ASCII box above is decorative — all content is also available in the tables below.

---

## How It Works (v1.3.0+)

```text
User invokes /rforge:<command>
    ↓
Claude reads commands/<name>.md as its prompt
    ↓
Claude orchestrates lib/ modules + Bash tools as needed
    ├── python3 -m lib.discovery   (ecosystem + package detection)
    ├── python3 -m lib.deps        (dependency graph + impact)
    ├── python3 -m lib.status      (health snapshot)
    └── python3 -m lib.init        (~/.rforge/context.json setup)
    ↓
PreToolUse hook diagnoses risky Write/Edit ops (man/*.Rd block, etc.)
    ↓
Validation skills run autonomously (description-sync, etc.)
    ↓
Results synthesized into actionable summary
```

No MCP server. No Node.js. No R subprocess for status/discovery/deps —
only `r:*` commands and `thorough` shell out to R (via `lib.rcmd`).

## Orchestrator agent (v2.9.0)

Ask a *goal* instead of picking commands — the [orchestrator](orchestrator.md)
recognizes the intent and runs the read-only analyses, then synthesizes one summary.

| Intent | Trigger | Auto-runs (read-only) |
|--------|---------|------------------------|
| CODE_CHANGE | "refactor / impact of" | discovery · deps impact · rcmd test |
| NEW_FUNCTION | "add a function" | discovery · rcmd check |
| BUG_FIX | "fix / failing" | rcmd test · deps |
| DEPS_AUDIT | "dependencies / imports" | deps_sync · deps |
| QUALITY | "coverage / lint / spelling" | rcmd coverage · lint · spell |
| CRAN_READINESS | "is this CRAN-ready" | rcmd check · cranlint · runiverse |
| ECOSYSTEM_HEALTH | "status / overview" | status · discovery · deps |

🔒 **Safety:** writes/network are **recommend-only** — `document`, `style`, `build`,
`cran-prep`, `submit`, `winbuilder`, `rhub`, `macbuilder`, `urlcheck`, `revdep`, `deps-sync --write`
are named and handed back to you, never auto-run.

---

## Common Workflows

| Daily check-in              | Pre-commit                      |
|-----------------------------|---------------------------------|
| 1. `/rforge:status`         | 1. `/rforge:quick`              |
| 2. `/rforge:next`           | 2. Fix any issues               |
|                             | 3. `git commit`                 |

| After code changes               | Pre-CRAN release                |
|----------------------------------|---------------------------------|
| 1. `/rforge:analyze "what?"`     | 1. `/rforge:thorough`           |
| 2. Review impact + tests         | 2. `/rforge:r:check`            |
| 3. `/rforge:cascade` if dep      | 3. `/rforge:docs:check`         |
|    updates needed                | 4. `/rforge:release`            |

---

## Requirements

- **Claude Code CLI** installed
- **Python 3.10+** (for `lib/` modules)
- **R 4.0+** — needed for all `r:*` commands and `thorough`

No MCP server or Node.js required (since v1.3.0).

---

## RForge Lib Modules (v1.3.0+)

As of v1.3.0 the plugin is self-contained — slash commands dispatch to pure-Python `lib/` modules instead of an MCP server. CLI form: `python3 -m lib.<module>`.

| Module | Purpose | Speed |
|--------|---------|-------|
| `lib.discovery` | Ecosystem + package detection | <2s |
| `lib.deps` | Dependency graph + impact analysis | ~8s |
| `lib.status` | Ecosystem health snapshot | <5s |
| `lib.init` | Initialize `~/.rforge/context.json` | <5s |
| `lib.rcmd` | R dev-cycle + quality + CRAN-submission engines (v2.2.0) | R-bound |
| `lib.cranlint` | CRAN-incoming linter — DESCRIPTION + build-hygiene (v2.3.0) | <2s |
| `lib.deps_sync` | DESCRIPTION ↔ usage reconciliation (v2.5.0) | <2s |
| `lib.ghrelease` | `gh release` builders for `r:submit` (v2.6.0) | <1s |
| `lib.runiverse` | R-universe early-access status (v2.7.0) | net |
| `lib.s7review` | S7 convention checker; `--eco`/`--runtime` (v2.10.0) | <2s |
| `lib.changed` | Diff-aware `--changed` + baseline cache (v2.10.0) | <2s |
| `lib.scaffold` | `r:use-*` scaffolding (v2.10.0) | <1s |
| `lib.sitelint` | pkgdown deploy leak guard (v2.16.0) | <2s |
| `lib.tidyaudit` | Tidyverse-conventions audit (v2.19.0) | <2s |
| `lib.rstatus` | `.STATUS` recap and sync for `restore`/`finish` (v2.20.0) | <1s |
| `lib.docaudit` | `docs:check` content audit (v2.21.0) | <5s |
| `lib.announce` | Release-post accuracy gate (v2.24.0) | <2s |
| `lib.cranstatus` | CRAN check-status reader (v2.26.0) | net |
| `lib.harness` | Agent-harness review and setup (v2.28.0) | <2s |
| `lib.badges` | README badge audit (v2.29.0) | <2s |

See [`docs/lib-modules.md`](lib-modules.md) and the [reference API docs](reference/discovery.md) for full call signatures.

---

## Hooks & Skills (v1.2.0+)

RForge ships autonomous tooling that activates without an explicit
slash command.

**`pretooluse.py` hook** — runs on every `Write`/`Edit`:

| Rule | Severity |
|------|----------|
| Edit `man/*.Rd` (roxygen-generated) | **BLOCK** |
| Edit `R/*.R` | warn (NAMESPACE/DESCRIPTION reminder) |
| Bad SemVer in `DESCRIPTION` `Version:` | warn |
| Write outside current worktree | warn |

**`skills/validation/description-sync.md`** — verifies `DESCRIPTION`
`Version:` matches the top entry of `NEWS.md` / `CHANGELOG.md`. Pure
shell, no R required. Runs in `release` mode pre-CRAN.

See [Hooks & Skills Reference](hooks-and-skills.md) for full details.

---

## Pattern Recognition

When `/rforge:analyze` runs, it detects task types and selects which `lib/` modules to invoke:

| Pattern | Triggers When... | Modules / Tools |
|---------|------------------|-----------------|
| **CODE_CHANGE** | "update", "modify", "change code" | `lib.deps` (impact), `lib.discovery` |
| **BUG_FIX** | "fix", "bug", "error" | `lib.deps`, `lib.status` |
| **RELEASE_PREP** | "release", "CRAN", "publish" | `lib.status`, R CMD check, `description-sync` |
| **HEALTH_CHECK** | "check", "status", "quick" | `lib.status` |
| **FEATURE_ADD** | "add feature", "new function" | `lib.deps`, `lib.discovery` |

---

## Installation

**Claude Code marketplace (Recommended, v1.2.0+):**

From inside Claude Code:

```text
/plugin marketplace add Data-Wise/rforge
/plugin install rforge
```

Update later with `/plugin update rforge`, or `claude plugin update rforge` in a terminal (restart to apply). Works on macOS, Linux, Windows.

**Homebrew (macOS):**

```bash
brew install data-wise/tap/rforge
```

**Manual:**

```bash
git clone https://github.com/Data-Wise/rforge.git
ln -s "$(pwd)/rforge" ~/.claude/plugins/rforge
```

See the [Home page](index.md#installation) for the full matrix of
install options.

---

## Configuration

User-tunable settings live in `.claude-plugin/config.json` (CRAN mirror, vignette engine, R version pin, CLAUDE.md budget). See [`docs/configuration.md`](configuration.md) for the full list of options.

No `~/.claude/settings.json` entries required since v1.3.0 — the plugin is fully self-contained.

---

## File Structure

```text
rforge/
├── .claude-plugin/        # Plugin manifest + extras (v{{ rforge.version }})
│   ├── plugin.json
│   ├── marketplace.json
│   ├── config.json
│   ├── hooks/pretooluse.py
│   └── skills/validation/description-sync.md
├── commands/              # {{ rforge.command_count }} slash commands (/rforge:*)
│   ├── docs/check.md      # /rforge:docs:check (v2.0.0+)
│   └── r/                 # /rforge:r:* (v2.0.0+, expanded v2.1.0, v2.2.0)
├── agents/                # 1 orchestrator agent
│   └── orchestrator.md
├── scripts/               # Installation scripts
│   ├── install.sh
│   └── uninstall.sh
├── lib/                   # Pure-Python analysis modules (v1.3.0+)
│   ├── discovery.py
│   ├── deps.py
│   ├── status.py
│   ├── init.py
│   ├── rcmd.py            # R dev-cycle + quality + CRAN-submission engines (v2.7.0)
│   ├── cranlint.py        # CRAN-incoming linter (v2.3.0)
│   ├── deps_sync.py       # DESCRIPTION ↔ usage reconciliation (v2.5.0)
│   ├── ghrelease.py       # gh release builders for r:submit (v2.6.0)
│   ├── runiverse.py       # R-universe early-access status (v2.7.0)
│   ├── s7review.py        # S7 convention checker; --eco/--runtime (v2.10.0)
│   ├── changed.py         # diff-aware --changed + baseline cache (v2.10.0)
│   ├── scaffold.py        # r:use-* scaffolding (v2.10.0)
│   └── formatters.py
└── docs/                  # Documentation
    └── REFCARD.md (this file)
```

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Commands not showing | Restart Claude Code, check `~/.claude/plugins/` |
| `/rforge:<old-name>` says "RENAMED" | Use the new v2.0.0 name (see [migration tutorial](migration/v2.0.0-rename.md)) |
| Slow performance | Check Python 3.10+ is on PATH; `lib/` modules should run in seconds |
| Pattern not recognized | Use clearer task description |
| No R package found | Must be in R package directory (has DESCRIPTION) |
| R CMD check missing | Install R 4.0+ from CRAN; required for `r:check` / `thorough` only |

---

## Examples

### After Code Changes

```text
/rforge:analyze "Updated bootstrap algorithm in mediate() function"

→ Pattern: CODE_CHANGE
→ Modules: lib.deps (impact), lib.discovery
→ Result: Impact assessment + test status + doc updates needed
```

### Quick Pre-commit Check

```text
/rforge:quick

→ Pattern: HEALTH_CHECK
→ Module: lib.status
→ Result: Quick health status + blocking issues
```

### Before CRAN Release

```text
/rforge:thorough "Prepare for CRAN submission"

→ Pattern: RELEASE_PREP
→ Modules: lib.status + R CMD check + description-sync skill
→ Result: Comprehensive checklist + recommendations
```

---

## More Documentation

- **Main README:** [README.md](https://github.com/Data-Wise/rforge/blob/main/README.md) on GitHub
- **Plugin Repository:** <https://github.com/Data-Wise/rforge>
- **GitHub Releases:** <https://github.com/Data-Wise/rforge/releases>
- **Migration tutorials:** [v2.0.0 rename](migration/v2.0.0-rename.md) · [rforge-mcp deprecation](migration/rforge-mcp-deprecation.md)
- **Command guides** (per-family deep-dives): [dev-cycle](guides/dev-cycle.md) · [quality](guides/quality.md) · [scaffolding](guides/scaffolding.md) · [s7-review](guides/s7-review.md) · [diff-aware](guides/diff-aware.md) · [CRAN submission](guides/cran-submission.md)

---

## Comparison: When to Use Each Command

| Situation | Use | Why |
|-----------|-----|-----|
| Made small code change | `/rforge:analyze` | Understand impact |
| About to commit | `/rforge:quick` | Fast sanity check |
| Preparing release | `/rforge:thorough` | Catch everything |
| Testing new feature | `/rforge:analyze` | Check tests/docs |
| Fixing bug | `/rforge:analyze` | Verify fix, check tests |
| Daily development | `/rforge:status` + `/rforge:next` | Dashboard + decision |
| Running R CMD check | `/rforge:r:check` | Single-package deep check |
| Docs match the API | `/rforge:docs:check` | README/vignette calls vs exports |
| Announce a release | `/rforge:announce` | Drafts LinkedIn, Bluesky and Mastodon posts and checks every claim against the release tag (never posts) |
| CRAN pre-submission gate | `/rforge:r:cran-prep` | Full gate + cran-comments.md |
| CRAN Windows check | `/rforge:r:winbuilder` | Async R-devel on Windows |
| CRAN multi-platform | `/rforge:r:rhub` | Async GitHub Actions matrix |
| Reverse-dep check | `/rforge:r:revdep` | CRAN downstream obligation |
| Advisory best practices | `/rforge:r:goodpractice` | Pre-submission advisory pass |
| Tidyverse conventions | `/rforge:r:tidy` | Lint preset, DESCRIPTION, roxygen, NEWS header (advisory) |
| Check S7 conventions | `/rforge:r:s7-review` | Static, advisory — naming/validators/methods/legacy/docs; `--eco` cross-package contracts, `--runtime` dispatch checks |
| Check only changed packages | `/rforge:r:check --changed` | Scopes to packages changed vs `--base`; tags findings [introduced]/[pre-existing]/[uncommitted] via a per-package-cached merge-base baseline (`--fail-on introduced` by default; `--no-cache` to skip the cache) |
| Scaffold a test file | `/rforge:r:use-test` | Draft test_that() blocks (TODO assertions) |
| Add a dependency | `/rforge:r:use-package` | Imports/Suggests + @importFrom |
| Scaffold a vignette | `/rforge:r:use-vignette` | knitr skeleton + outline |
| Document a dataset | `/rforge:r:use-data` | R/data.R roxygen + DESCRIPTION (LazyData/Depends) |
| Scaffold a citation | `/rforge:r:use-citation` | inst/CITATION from DESCRIPTION (deterministic year) |

---

**Quick Start:** `/rforge:status` → Get instant health snapshot of your R package ecosystem!

Optional docs audit: `--standard` (Yazd site standard; offline), `--site URL` plus optional local `--ref REF`; `--run-examples --examples-budget-seconds N` for supervised root README replay.

Default remains static: no R, network or writes. `--site` reads only the sitemap over HTTP(S); without `--ref` the deployment source is inferred from one unambiguous pkgdown deploy branch, falling back to local `origin/main`, then `main`, when there is none; ambiguous candidates are incomplete.

Replay is partial coverage: root README only, and unpaired rendered assertions or unsupported options are incomplete. Inspect stage coverage.

Complete A2 warnings gate warn, incomplete stages gate warn/error. Allow the budget plus 15 seconds; use a terminal when the host lifetime is unknown. No site build or deploy.

## Next steps

- [Quickstart](quickstart.md): run your first check in under 5 minutes.
- [Commands reference](commands.md): flags and behavior for every command.
- [Visual workflows](workflows/index.md): the same commands as diagrams.
