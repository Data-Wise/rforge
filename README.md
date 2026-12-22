# RForge Plugin

[![Version](https://img.shields.io/github/package-json/v/Data-Wise/rforge?label=version&color=blue)](https://github.com/Data-Wise/rforge/releases)
[![License: MIT](https://img.shields.io/github/license/Data-Wise/rforge?color=green)](https://github.com/Data-Wise/rforge/blob/main/LICENSE)
[![CI](https://github.com/Data-Wise/rforge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Data-Wise/rforge/actions/workflows/ci.yml)

**R package ecosystem orchestrator for Claude Code — 50 commands, R-aware hooks, validation skills.**

Self-contained R package analysis for Claude Code. As of v1.3.0 the plugin is fully self-sufficient — pure-Python `lib/` modules handle discovery, dependencies, status, and init. No MCP server required.

Check README badges offline with `/rforge:badges`, add `--eco` for the dashboard or `--live` for public evidence. Use `--sync` to [preview badge edits](docs/guides/badges.md).

## Codex personal plugin

The source `rforge-openai` adapter 0.2.0 provides three skills:
`$rforge-check` for package validation, `$rforge-docs-check` for static
README/vignette API audits, and `$rforge-lint` for CI-aware package lint.
All reuse the existing Rforge engines. Package/docs skills were verified in
fresh sessions on isolated medfit copies; the new lint skill still needs
installation and fresh-session discovery. The original adapter was integrated
on `dev`
([PR #92](https://github.com/Data-Wise/rforge/pull/92)); it is not a published
adapter release or a port of the Claude command catalog and hooks.

Start with the [Codex installation and checks guide](docs/guides/codex-checks.md). Claude
marketplace and Homebrew installation below do not install these Codex skills.

## What's new in v2.33.1

A patch release with no command-surface change. `/rforge:docs:check --standard` now reads `site.profile` from a strict YAML parse, so flow style, quoted keys, block scalars and anchors are audited instead of returning a false INCOMPLETE (duplicate keys, merge keys, explicit tags, wrong types and invalid YAML stay INCOMPLETE). The emoji rule scans indented list prose, ignores escaped backticks, and handles code spans that cross lines; a favicon symlink that leaves `pkgdown/favicon` is a containment error. A BOM before a fence and nested list items no longer hide emoji, and a symlink loop in the audited tree no longer raises `RuntimeError` on Python 3.11 and 3.12.

## What's new in v2.33.0

A minor release with no new commands. `/rforge:docs:check --standard` (opt-in, offline, one package) checks a pkgdown site against the Yazd site standard: the `extra.scss` core block by hash, forbidden template keys, `.Rbuildignore`, SVG marks, favicons and the web manifest, emoji in prose (warn) and the offline badge audit. It needs `site.profile: mediationverse` in `.rforge.yaml` and PyYAML; missing or ambiguous input gives INCOMPLETE, not clean. See `docs/guides/site-standard.md`.

## What's new in v2.32.0

A minor release with no new commands and three behavior changes. `/rforge:r:cran-prep` now returns `blocked` and exits 1 when the reverse-dependency check fails or is incomplete (it was `warn`; a `--no-revdep` skip does not block). `cran-prep --check` reads platforms and dates from one fenced `rforge-cran` block in `cran-comments.md` and no longer parses prose, and the draft ends with a block of `TODO` values that keeps the audit incomplete until you fill them in. `--tag` builds the tagged source from the commit's tree object, so `export-ignore` no longer drops files. `/rforge:badges` follows the 2026-12-18 standard badge set.

## What's new in v2.31.0

A minor release with no new commands. `/rforge:r:cran-prep --tag TAG` prepares from an exact
local release tag, and `--check` audits an existing `cran-comments.md` (log freshness, source
commit, day counts, read dates, declared platform gaps). CRAN statements are listed for you to
compare; the audit does not judge them. A failed audit or a remote build that did not dispatch
now stops the verdict at `warn`.

## What's new in v2.30.0

A minor release with no new commands. `/rforge:r:rhub --preset numerics` runs the
arithmetic platforms (`linux`, `atlas`, `nold`, `mkl`); a green run is not evidence of
BLAS-independence, and the command says so. With both `--preset` and `--platforms`, your
`--platforms` list now wins, `--rc-mode` tells you when it drops a platform list, and
`--platforms clang23` is accepted.

## What's new in v2.29.1

A patch release with two safety fixes and no new commands. `/rforge:r:macbuilder`
now binds your approval to the builder flavor, so a preview for `release` cannot
upload to `devel`, and `--preview` no longer reaches an upload. `/rforge:r:cran-status
--save-baseline` skips a `PENDING` run instead of overwriting the saved baseline.

## What's new in v2.29.0

Run `/rforge:badges` to find stale workflow links and duplicate badges.
Use `/rforge:badges --eco --sync` to preview the ecosystem dashboard without
editing package READMEs. See the [badge guide](docs/guides/badges.md).

## What's new in v2.28.0

- **`/rforge:harness:review`.** A read-only audit of an R package's agent harness (the `.claude/` and `.agents/` skills and agents, the `CLAUDE.md`/`AGENTS.md` pointer region and the `harness:` block). It tells a legacy hand-written harness from a generated one, reports hand edits, missing files, drifted Claude and Codex copies and changed contract sentences, and exits 2 on an incomplete audit. `--expect` and `--eco` are available.
- **`/rforge:harness:setup`.** The only writer: plans, and with `--write` applies, a harness for a new or existing package. Dry run by default; it never overwrites an edited file, a filled slot or an existing config block, and never commits or pushes. Git calls are hardened against repository-configured commands.

## What's new in v2.27.0

- **`r:cran-prep --submission-holds`.** An opt-in, read-only check of CRAN's submission rules: a tarball already in an incoming queue, a package published under 48 hours or 30 days ago, a version that does not increase. Advisory only, and it never blocks `ready`. The 1-2 month spacing is CRAN's guidance, not a block.
- **CRAN policy watch.** `python3 -m lib._cransubmit policy` compares CRAN's policy page against a saved snapshot and reports when a pinned rule phrase goes missing.

## What's new in v2.26.0

- **`/rforge:r:cran-status`.** Reads CRAN's check pages for a package, joins each flavor to its OS and CPU, classifies failures, and diffs against a saved baseline (#160).
- **`/rforge:r:macbuilder`.** Submits to CRAN's macOS builder only after a preview and an explicit yes, bound to a manifest digest that is re-verified at upload (#161).
- **CRAN-mode test report.** `r:cran-prep` now reports which test files run when `NOT_CRAN` is unset, which are filtered out and how many tests skip, as an advisory stage (#163).
- **Locale-collation stages.** `r:cran-prep` adds advisory `locale-use` and `locale-emul` rows that flag locale-sensitive tests and rerun them under C collation (#162).
- **Real-R tests in CI.** A dedicated job runs them with R installed, and it caught a macbuilder bug that stale local files had hidden.

## What's new in v2.25.0

- 📋 **`/rforge:docs:check --release-docs`.** Checks release documentation for drift against the package's own version and changelog (#121).
- ⚡ **Faster CI.** The pytest suite runs in parallel with pytest-xdist, pushes to `dev` run as two shards on Python 3.11, and `scripts/local-ci.sh` records `.local-ci/evidence.json`.

## What's new in v2.24.0

- 📣 **`/rforge:announce` drafts and checks release posts.** Drafts LinkedIn, Bluesky and Mastodon posts for an R package release and checks every claim (version, exports, "New since" items, citation, install line, length, style) against the release tag. It never posts and never writes to the package repo; `--run` and `--network` are opt-in (45 commands). See the [reference](https://data-wise.github.io/rforge/reference/announce/).
- 🧪 **Local CI mirror.** `scripts/local-ci.sh` runs the slow CI jobs locally, and pull requests into `dev` now run Python 3.11 and 3.15 instead of all four.

## What's new in v2.23.1

- 🧠 **ADHD-friendly documentation site.** A documented design system, regrouped navigation, a "What do you want to do?" home page with a 5-minute quickstart path, and a TL;DR, time line and next-step block on tutorials, guides and top-level pages. Docs-only: no command or flag changes (44 commands). See the [design system](https://data-wise.github.io/rforge/reference/adhd-design-system/).

## What's new in v2.23.0

- 🧭 **`--site` audits Quarto articles and pkgdown development-mode sites.** `.qmd`, `.Rmd` and `.rmd` articles map to `articles/*.html`, and `development.mode` resolves from the pinned `DESCRIPTION` version with pkgdown 2.2.1's rule. `--site` must equal the source `url` plus the development prefix. Every site stage reports `content_freshness` and `deploy_layout` as `unverified`, so a complete stage means route presence only. Sites that were previously incomplete can now complete and fail `--fail-on`. No command-surface change. See the [Docs audit guide](https://data-wise.github.io/rforge/guides/docs-audit/).

## What's new in v2.22.2

- 🍎 **The A2 release gate moves from `macos-14` to `macos-15`.** GitHub retires the macOS 14 runner image on 2026-11-02, so the gate now requires `ubuntu-24.04` and `macos-15`. `pytest tests/`, the gate's required command, works under the pinned pytest 8.4.2 again, and the artifact actions moved to `upload-artifact` 7 and `download-artifact` 8. The source-only Codex adapter 0.2.0 adds `rforge-lint`. No command-surface change.

## What's new in v2.22.1

- 🔢 **`--run-examples` compares short integers exactly.** A documented whole number of up to six digits must match the real output (`[1] 100` against `[1] 101` is now a mismatch). Decimals, scientific notation and longer integers keep their tolerance. See the [Docs audit guide](https://data-wise.github.io/rforge/guides/docs-audit/).

## What's new in v2.22.0

- 🌐 **`/rforge:docs:check --site URL [--ref REF]`** audits a deployed pkgdown site over HTTP and **`--run-examples [--examples-budget-seconds 300]`** replays README examples in a guarded R process. Both are opt-in; the default stays offline. Incomplete stages exit 2 with either enabled threshold, and `--site` reports pkgdown development-mode sites and `.qmd` articles as incomplete rather than clean. Accepted on ubuntu-24.04 and macos-14 (662 required checks each). See the [Docs audit guide](https://data-wise.github.io/rforge/guides/docs-audit/).

## What's new in v2.21.0

- 🔎 **`/rforge:docs:check` is a real docs audit** — `lib/docaudit.py` checks the calls and signatures in your README and vignettes against the package exports: `signature-named-arg` (error), `signature-names` / `signature-arity` (warn), `scannability` (info), `--since` coverage. `--eco`, `--detailed`, `--fail-on none|warn|error`, `docs.allowlist`. Reports end `INCOMPLETE` / `NOT AUDITED` instead of `no findings` when it could not finish. Opt-in A2 stages add `--site URL [--ref REF]` and `--run-examples [--examples-budget-seconds 300]`; the default stays offline. README execution is partial coverage and runs package code. Completed A2 discrepancies are warnings; incomplete stages exit 2 with either enabled threshold. See the [Docs audit guide](https://data-wise.github.io/rforge/guides/docs-audit/).
- 🐛 **`/rforge:finish`** keeps `.STATUS` version annotations and still adds `version:` when missing (#84).
- 📚 New Ecosystem analysis guide, a "Fix a docs:check finding" tutorial, corrected command cards, one Quick Start.

## What's new in v2.20.1

- 🐛 **`.STATUS` parsing fixes** — `lib.status` (behind `/rforge:status` and `/rforge:health`) now reads the `key: value` frontmatter dialect every mediationverse package uses (#75) and takes `phase` only from a `phase:` key, not from old history lines in the prose (#82).
- 🐛 **`/rforge:restore` NEWS count** — entries grouped under `##` subsections are counted again (#78).
- 📚 **MediationVerse doctrine** in the CRAN-submission, dev-cycle and S7-review Command Guides (#76).

## What's new in v2.20.0

- 🔖 **`/rforge:restore` + `/rforge:finish`** (PR #71) — R-package session-boundary commands: recap a single package's state (DESCRIPTION/NEWS.md/git/`.STATUS`) and sync `.STATUS` from what actually happened, dry-run by default with a redundant-edit guard and a version-drift check against DESCRIPTION.
- 🛡️ Backed by a new `lib/rstatus.py` reader/differ, with an `apply_updates()` helper closing a data-loss trap (a bare `RStatus(...)` construction silently defaulted every untouched field to `None`) found in a 4-agent adversarial review before merge.

## What's new in v2.19.0

- 🔍 **`r:urlcheck` evidence-based 403 triage** (#67) — replaces the hardcoded `doi.org` heuristic with root-then-URL probing, classifying `dead`/`real_403` (gate) vs `bot_blocked`/`transient` (advisory).
- 🐛 **`r:rhub` dispatch bugfix** (#66) — `rhub::rhub_check()`'s first param is `gh_url`, not a local path; fixed via `setwd()`.
- 🧹 **`r:tidy` command + `r:lint --tidy`** (#65) — tidyverse-conventions audit: lint preset, DESCRIPTION normalization, roxygen completeness, NEWS.md header currency.

Full release history: [`CHANGELOG.md`](CHANGELOG.md).

## Quick Start

```bash
# Quick analysis (< 30 seconds)
/rforge:analyze "Update RMediation bootstrap algorithm"

# Ultra-fast (< 10 seconds)
/rforge:quick

# CRAN submission gate (per-package)
/rforge:r:cran-prep

# Prepare from a trusted local release tag, then audit the comments
/rforge:r:cran-prep --tag v1.2.3
/rforge:r:cran-prep --check --tag v1.2.3

# Ecosystem rollup (2-5 minutes)
/rforge:thorough "Prepare for CRAN release"
```

## Features

✨ **Auto-delegation** - Recognizes task patterns, selects appropriate tools
⚡ **Parallel execution** - Invokes multiple `lib/` modules simultaneously
📊 **Live progress** - Real-time updates as tools complete
🎯 **Smart synthesis** - Combines results into actionable summary
🧠 **ADHD-friendly** - Fast feedback, clear structure, visual progress
🐍 **Pure-Python `lib/`** - `lib/discovery.py`, `lib/deps.py`, `lib/status.py`, `lib/init.py`, `lib/cranlint.py` (pure Python, no R); `lib/rcmd.py` runs R engines for the `r:*` dev-cycle + CRAN commands. No MCP server, no Node.js. See [`docs/lib-modules.md`](docs/lib-modules.md).

## How It Works

```
User Request
    ↓
Pattern Recognition (CODE_CHANGE, BUG_FIX, etc.)
    ↓
Tool Selection (impact, tests, docs, health)
    ↓
Parallel `lib/` invocations (python3 -m lib.* in subprocess)
    ↓
Results Synthesis (impact + quality + maintenance + next steps)
    ↓
Actionable Summary
```

## Skills

### /rforge:analyze
Balanced analysis with recommendations (< 30 seconds)
```bash
/rforge:analyze "Update code"
```

### /rforge:quick
Ultra-fast status check (< 10 seconds)
```bash
/rforge:quick
```

### /rforge:thorough
Comprehensive analysis with R CMD check (2-5 minutes)
```bash
/rforge:thorough "Prepare for CRAN"
```

## Requirements

1. **Python 3.10+** (the `lib/` modules run via `python3 -m lib.<tool>`)
2. **R Environment**
   - R >= 4.0.0
   - devtools package (optional, for `/rforge:thorough`)
   - testthat package (optional)
   - covr package (optional, for coverage analysis)
3. **Claude Code CLI or Claude Desktop**
   - Plugin works in both environments

> **Migrating from v1.2.x?** If you have an `mcpServers.rforge` entry in
> `~/.claude/settings.json`, you can remove it — v1.3.0 no longer needs the
> MCP server. See [`docs/migration/rforge-mcp-deprecation.md`](docs/migration/rforge-mcp-deprecation.md).

## Installation

#### Option 1: Claude Code Marketplace (Recommended)

From inside Claude Code:

```text
/plugin marketplace add Data-Wise/rforge
/plugin install rforge
```

The marketplace install reads `.claude-plugin/marketplace.json` from the
repository, fetches the plugin into `~/.claude/plugins/rforge`, and wires
it up automatically. Works on macOS, Linux, and Windows. Update later with
`/plugin update rforge`, or `claude plugin update rforge` in a terminal (restart to apply).

#### Option 2: Homebrew (macOS)

```bash
# Add the Data-Wise tap
brew tap data-wise/tap

# Install rforge plugin
brew install rforge
```

The Homebrew formula automatically:
- Installs the plugin to `~/.claude/plugins/rforge`
- Makes it available in Claude Code CLI and Claude Desktop

#### Option 3: Manual Installation (Local Development)

**For Claude Code CLI and Claude Desktop:**

```bash
# Clone the repository
git clone https://github.com/Data-Wise/rforge.git
cd rforge

# Install in development mode (symlink - changes reflected immediately)
ln -s $(pwd) ~/.claude/plugins/rforge

# Or install in production mode (copy - stable)
cp -r . ~/.claude/plugins/rforge
```

**Installation locations:**
- Plugin directory: `~/.claude/plugins/rforge`
- Commands: `~/.claude/plugins/rforge/commands/`
- Agent: `~/.claude/plugins/rforge/agents/orchestrator.md`
- Lib: `~/.claude/plugins/rforge/lib/`

### Verify Installation

**Step 1: Check plugin**

```bash
# Check plugin directory exists
ls -la ~/.claude/plugins/rforge

# Verify plugin.json
cat ~/.claude/plugins/rforge/.claude-plugin/plugin.json
```

**Step 2: Check Python**

```bash
python3 --version    # Expect 3.10+
```

**Step 3: Test end-to-end**

```bash
# Navigate to an R package
cd ~/projects/r-packages/active/RMediation

# Start Claude Code
claude

# Test a command
/rforge:status
```

**Expected output:**

```
📊 RMediation - Single Package
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Version: 2.4.0
Tests: 187 passing
Health: 87/100 (B+)
```

### Using in Claude Code CLI

After installation, commands are immediately available:

```bash
# Navigate to any R package
cd ~/my-r-package

# Start Claude Code
claude

# Use rforge commands
/rforge:analyze "Update bootstrap algorithm"
/rforge:status
/rforge:quick
```

### Using in Claude Desktop App

RForge automatically loads when you open Claude Desktop. Commands work the same way:

1. Open Claude Desktop app
2. Navigate conversation to an R package directory (or specify path)
3. Use slash commands: `/rforge:analyze`, `/rforge:status`, etc.

### Migration

- **From v1.2.x:** the `mcpServers.rforge` entry in `~/.claude/settings.json` is no longer needed in v1.3.0. Remove it manually (we don't auto-edit user settings). See [`docs/migration/rforge-mcp-deprecation.md`](docs/migration/rforge-mcp-deprecation.md) for the full migration table.

### Migration from rforge-orchestrator (historical, pre-v1.3.0)

> Only relevant if you skipped v1.2.x and are coming from a much older
> `rforge-orchestrator` setup. v1.3.0 doesn't use any MCP server, so the
> end state is just: remove these entries entirely.

If your `~/.claude/settings.json` has either an `rforge-orchestrator` or `rforge-mcp` entry under `mcpServers`, **delete it**:

```json
// Delete BOTH of these patterns if present:
{
  "mcpServers": {
    "rforge-orchestrator": { ... },
    "rforge-mcp": { ... }
  }
}
```

In v1.3.0+ the plugin runs entirely in-process via `lib/` modules — there's no MCP server to configure. The plugin loads via `/plugin install rforge`; no `settings.json` entries are required.

For the full transition narrative, see [`docs/migration/rforge-mcp-deprecation.md`](docs/migration/rforge-mcp-deprecation.md).

## Pattern Recognition

The orchestrator automatically detects what you're doing:

| Your Request | Pattern | Tools Used |
|-------------|---------|------------|
| "Update algorithm" | CODE_CHANGE | impact, tests, docs, health |
| "Add function" | NEW_FUNCTION | detect, tests, docs |
| "Fix bug" | BUG_FIX | tests, impact |
| "Update docs" | DOCUMENTATION | docs, detect |
| "Release 2.1.0" | RELEASE | health, impact, tests, docs |

## Example Outputs

### Quick Analysis
```
⚡ Quick analysis running...
✅ Done! (8.2 seconds)

📊 QUICK SUMMARY:
✅ Impact: 2 packages (MEDIUM)
✅ Tests: 187/187 passing
⚠️ Docs: NEWS.md needs update
✅ Health: 87/100 (B+)
```

### Full Analysis
```
🎯 IMPACT: MEDIUM
  • 2 packages affected (mediate, sensitivity)
  • Estimated cascade: 4 hours

✅ QUALITY: EXCELLENT
  • Tests: 187/187 passing (94% coverage)
  • CRAN: Clean

📝 MAINTENANCE: 2 items
  • NEWS.md needs entry
  • Vignette example outdated

📋 NEXT STEPS:
  1. Implement changes (3 hours)
  2. Auto-fix documentation
  3. Run cascade for dependents
```

## Architecture

```
┌─────────────────────────────────────┐
│      Claude Code Session            │
│                                     │
│  ┌───────────────────────────────┐ │
│  │  RForge Orchestrator Plugin   │ │
│  │                               │ │
│  │  • Pattern Recognition        │ │
│  │  • Tool Selection             │ │
│  │  • Parallel Execution         │ │
│  │  • Progress Display           │ │
│  │  • Results Synthesis          │ │
│  └───────┬───────────────────────┘ │
│          │                          │
└──────────┼──────────────────────────┘
           │ Parallel python3 -m lib.* calls
           ↓
    ┌──────┴──────┬──────┬──────┐
    ↓             ↓      ↓      ↓
[discovery]  [deps] [status] [init]
    ↓             ↓      ↓      ↓
  (8s)          (5s)   (3s)   (7s)
    │             │      │      │
    └─────────────┴──────┴──────┘
                  │
                  ↓
         Results synthesized
         by orchestrator
```

## Performance

| Mode | Tools | Time | Use Case |
|------|-------|------|----------|
| Quick | 4 quick tools | ~10s | Status check |
| Analyze | 4 quick + synthesis | ~30s | Daily dev |
| Thorough | Background R | 2-5m | Pre-release |

**Time savings:** Parallel execution = 4x faster than sequential!

## ADHD-Friendly Design

1. **Fast feedback** - Results in seconds, not minutes
2. **Clear structure** - Consistent output format
3. **Visual progress** - See what's happening
4. **Actionable** - Always provides next steps
5. **Interruptible** - Can cancel/resume anytime
6. **Incremental** - Results stream as they complete

## Troubleshooting

**"python3: command not found"**
```bash
# Verify Python 3.10+ is on PATH
python3 --version

# macOS: install via Homebrew
brew install python@3.12
```

**"Package not detected"**
```bash
# Run from package directory
cd /path/to/package

# Or specify path explicitly
/rforge:analyze --package /path/to/package
```

**"Analysis too slow"**
- Use `/rforge:quick` for fast status
- Use `/rforge:analyze` for balanced speed/depth
- Only use `/rforge:thorough` when needed

## Configuration

Plugin settings in `plugin.json`:

```json
{
  "settings": {
    "default_mode": "quick",           // quick, analyze, or thorough
    "parallel_execution": true,         // Run tools in parallel
    "show_progress": true,              // Show progress bars
    "auto_synthesize": true             // Auto-generate summary
  }
}
```

## Development

**Plugin structure:**
```
~/.claude/plugins/rforge/
├── .claude-plugin/
│   ├── plugin.json          # Plugin manifest (v2.33.1)
│   ├── marketplace.json     # Marketplace install metadata
│   ├── config.json          # User-tunable options (CRAN mirror, etc.)
│   ├── hooks/
│   │   └── pretooluse.py    # R-aware Write/Edit guard (4 rules)
│   └── skills/
│       └── validation/
│           └── description-sync.md  # DESCRIPTION ↔ NEWS.md drift check
├── commands/                # Slash commands (/rforge:*); count in the plugin manifest
├── agents/
│   └── orchestrator.md      # Pattern recognition + delegation
├── lib/                     # Pure-Python analysis modules
│   ├── discovery.py         # Package detection + ecosystem layout
│   ├── deps.py              # Dependency graph + impact
│   ├── status.py            # DESCRIPTION + .STATUS health snapshot
│   ├── init.py              # ~/.rforge/context.json initializer
│   ├── rcmd.py              # R dev-cycle + quality + CRAN-submission engines
│   ├── cranlint.py          # CRAN-incoming linter — DESCRIPTION + build-hygiene (v2.3.0)
│   ├── formatters.py        # Output formatting helpers
│   └── ...                  # more modules: see docs/lib-modules.md
└── docs/                    # User-facing docs
```

## Contributing

Ideas for improvement:
- [ ] Add caching for repeated analyses
- [ ] Track user preferences for tool selection
- [ ] Add more pattern types
- [ ] Improve time estimates
- [ ] Add result export (markdown, JSON)

## License

MIT

## Links

- v1.3.0 absorbed the prior `rforge-mcp` prototype (local-only, never published to GitHub or npm). See [`docs/migration/rforge-mcp-deprecation.md`](docs/migration/rforge-mcp-deprecation.md) for the migration narrative.
- Claude Code: https://claude.com/code
- Documentation: See `docs/` folder

---

**Version:** 2.33.1
**Status:** Active development
**Compatibility:** Claude Code 0.1.0+
