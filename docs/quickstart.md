# 📖 RForge Quick Start

⏱️ **5 minutes** • 🟢 Beginner • ✓ 5 steps

For Codex, start with the [two-skill setup and usage guide](guides/codex-checks.md).
The slash commands below are for Claude Code.

Get started with RForge in 5 minutes. This guide walks you through installation, basic usage, and your first analysis.

!!! tip "TL;DR (30 seconds)"
    - **What:** Install rforge, then run your first command in an R-package directory.
    - **Fast path:** install (Step 1), then `/rforge:quick` (about 10 s), `/rforge:analyze` (about 30 s) or `/rforge:thorough` (2-5 min).
    - **Next:** the [REFCARD](REFCARD.md) for all {{ rforge.command_count }} commands, or the [tutorials](tutorials/README.md).

## ⚡ 5-minute path

Want a first successful run with no reading? Do these five steps. Everything after this section is the full guide.

1. **Install the plugin** in Claude Code:

    ```text
    /plugin marketplace add Data-Wise/rforge
    /plugin install rforge
    ```

2. **Restart Claude Code** so the commands register.
3. **Start Claude Code from an R package folder** (one with a `DESCRIPTION` file).
4. **Check its health:** run `/rforge:status` inside Claude Code (under 10 seconds).
5. **See what a change affects:** run `/rforge:analyze "what I just changed"` (about 30 seconds).

```mermaid
flowchart LR
    A["Install"] --> B["Restart<br/>Claude Code"]
    B --> C["cd into<br/>an R package"]
    C --> D["/rforge:status"]
    D --> E["/rforge:analyze"]
```

!!! success "You are done when"
    `/rforge:status` prints a status report for your package. If it errors, see [Troubleshooting](#troubleshooting).
    Needs Claude Code, Python 3.10+ and R 4.0+ (details in [Prerequisites](#prerequisites)).

## Prerequisites

Before installing RForge, ensure you have:

1. **Claude Code** - RForge is a Claude Code plugin

   ```bash
   # Check Claude Code version
   claude --version
   ```

2. **R Environment** (>= 4.0.0)

   ```bash
   # Check R version
   R --version
   ```

3. **Required R Packages**

   ```r
   # Install in R
   install.packages(c("devtools", "testthat"))

   # Optional (for coverage)
   install.packages("covr")
   ```

## Installation

> **v1.3.0 note:** RForge is now fully self-contained. The MCP server is
> no longer required (and is being archived). If you previously had an
> `mcpServers.rforge` entry in `~/.claude/settings.json`, see
> [`migration/rforge-mcp-deprecation.md`](migration/rforge-mcp-deprecation.md).

### Step 1: Install RForge Plugin

```bash
# Via Claude Code marketplace (recommended)
/plugin marketplace add Data-Wise/rforge
/plugin install rforge

# Or via Homebrew (macOS)
brew install data-wise/tap/rforge

# Or from source (development)
git clone https://github.com/Data-Wise/rforge.git
cd rforge
./scripts/install.sh --dev
```

### Step 2: Verify Python 3.10+

```bash
python3 --version    # Expect 3.10 or newer
```

The `lib/` modules run via `python3 -m lib.<tool>`; modern macOS / Linux
distros ship with a compatible Python by default.

### Step 3: Restart Claude Code

```bash
# Exit and restart Claude Code
# The plugin will be automatically loaded
```

### Step 4: Verify Installation

```bash
# Navigate to any R package directory
cd ~/path/to/your-r-package

# Run a quick status check
/rforge:status
```

You should see output showing your package health status. If you get an error, check that:
- The plugin loaded (`ls ~/.claude/plugins/rforge`)
- You're in an R package directory (has `DESCRIPTION` file)
- Python 3.10+ is on PATH (`python3 --version`)

## Basic Usage

### Quick Status Check (<10 seconds)

```bash
/rforge:status
```

**Example output:**
```text
╭──────────────────────────────────────────╮
│ 📊 RForge Status - mypackage             │
├──────────────────────────────────────────┤
│                                          │
│ Health Score: 85/100 ✅                  │
│                                          │
│ 📦 Package: mypackage v0.1.0             │
│ 📂 Path: /path/to/mypackage              │
│ 🌿 Git: main (clean)                     │
│                                          │
│ ✅ Dependencies: 5 packages, all current │
│ ✅ Tests: 42 passing                     │
│ ⚠️  Coverage: 78% (target: 80%)          │
│                                          │
╰──────────────────────────────────────────╯
```

### Analyze Package (<30 seconds)

```bash
/rforge:analyze "Check package health before CRAN submission"
```

This performs:
- Dependency analysis
- Test execution status
- Documentation completeness
- NAMESPACE validation
- Git status check

### Mode System

`/rforge:analyze` is **mode-aware** — one command, four depth/time tradeoffs.
(`/rforge:status` and `/rforge:quick` are always fast and ignore modes.)

| Mode | Command | Time budget | Use Case |
|------|---------|-------------|----------|
| **default** | `/rforge:analyze` | <10s | Daily check-ins, balanced output |
| **debug** | `/rforge:analyze --mode debug` | <120s | Deep inspection, root-cause traces |
| **optimize** | `/rforge:analyze --mode optimize` | <180s | Performance profiling (R subprocess) |
| **release** | `/rforge:analyze --mode release` | <300s | CRAN prep, R CMD check equivalent |

No `--mode` flag = default mode. rforge also infers mode from context words
("debug", "optimize", "CRAN") when you don't pass the flag explicitly.

**Example:**
```bash
# Default mode — fast, balanced (no flag needed)
/rforge:analyze "Updated bootstrap algorithm"

# Debug mode for investigating test failures
/rforge:analyze --mode debug "Why are tests failing on CI?"

# Release mode for comprehensive CRAN check
/rforge:analyze --mode release "Prepare for CRAN submission"
```

## Common Workflows

### 1. Daily Development Check

```bash
# Morning check-in
/rforge:status

# If issues found
/rforge:analyze --mode debug "Investigate warnings"
```

### 2. Before Committing Code

```bash
# Quick pre-commit validation
/rforge:status

# Check impact of your changes
/rforge:cascade "Updated base dependency version"
```

### 3. CRAN Preparation

```bash
# Comprehensive release check
/rforge:analyze --mode release "CRAN submission checklist"

# Plan release sequence (for ecosystems)
/rforge:release

# Generate dependency graph
/rforge:deps
```

### 4. Ecosystem Management

```bash
# Detect project structure
/rforge:detect

# Analyze cross-package impact
/rforge:impact "Changed API in base package"

# Plan coordinated updates
/rforge:cascade "Major version bump in dependency"
```

## Output Formats

??? note "Output formats: terminal, JSON, Markdown"
    RForge supports 3 output formats:

    **Terminal (Default)**
    Rich colors, emojis, and formatted tables for human readability.

    ```bash
    /rforge:status
    ```

    **JSON**
    Machine-readable with metadata envelope for automation.

    ```bash
    /rforge:status --format json > status.json
    ```

    **Markdown**
    Documentation-ready for reports and READMEs.

    ```bash
    /rforge:status --format markdown > STATUS.md
    ```

## Project Structure Detection

??? note "Project types rforge detects"
    RForge automatically detects three project types:

    **Single Package**
    ```text
    mypackage/
    ├── DESCRIPTION
    ├── NAMESPACE
    ├── R/
    ├── man/
    └── tests/
    ```

    **Ecosystem (Multiple Packages)**
    ```text
    my-ecosystem/
    ├── base-package/
    │   └── DESCRIPTION
    ├── extension-1/
    │   └── DESCRIPTION
    └── extension-2/
        └── DESCRIPTION
    ```

    **Hybrid (Mixed Content)**
    ```text
    my-project/
    ├── packages/
    │   ├── pkg-1/DESCRIPTION
    │   └── pkg-2/DESCRIPTION
    ├── analysis/
    └── docs/
    ```

    Use `/rforge:detect` to see how RForge categorizes your project.

## Troubleshooting

### "python3: command not found"

**Solution:**
```bash
# Verify Python 3.10+ is installed
python3 --version

# macOS: install via Homebrew
brew install python@3.12

# Linux: install via your distro's package manager
```

### "Not an R package directory"

**Solution:**
```bash
# Ensure you're in a directory with DESCRIPTION file
ls -la DESCRIPTION

# Or specify package path explicitly
cd /path/to/your-package
```

### "R CMD not found"

**Solution:**
```bash
# Check R is in PATH
which R

# Add R to PATH if needed (macOS/Linux)
export PATH="/usr/local/bin:$PATH"

# Restart Claude Code after updating PATH
```

??? note "Performance issues: analysis is slow"
    If analysis is slow:

    1. **Use faster modes:**

       ```bash
       /rforge:status  # Instead of /rforge:analyze
       ```

    2. **Check for large .Rcheck directories:**

       ```bash
       find . -name "*.Rcheck" -type d
       # Remove if found
       rm -rf *.Rcheck
       ```

    3. **Limit scope for ecosystems:**

       ```bash
       /rforge:status mypackage  # Specify single package
       ```

## Common Commands Cheat Sheet

```bash
# Status and analysis
/rforge:status                    # Quick health check
/rforge:analyze                   # Balanced analysis
/rforge:quick                     # Ultra-fast (<10s)
/rforge:thorough                  # Comprehensive (2-5min)

# Ecosystem management
/rforge:detect                    # Detect project structure
/rforge:cascade                   # Plan coordinated updates
/rforge:impact                    # Analyze change impact
/rforge:release                   # Plan CRAN release sequence
/rforge:deps                      # Visualize dependencies

# Documentation
/rforge:docs:check                # Audit docs against the exports
/rforge:complete                  # Mark tasks complete
/rforge:capture                   # Quick capture ideas
/rforge:next                      # Get next task suggestion

# Health checks
/rforge:health                    # Ecosystem health metrics
/rforge:r:check                   # R CMD check integration
```

## Your daily R loop and a docs check

```bash
# Inner loop on one package
/rforge:r:cycle                   # document -> test -> check
/rforge:r:lint                    # static analysis (read-only)
/rforge:r:tidy                    # tidyverse-conventions audit (advisory)

# Before a release: do the docs still match the API?
/rforge:docs:check                # README/vignette calls vs exports
/rforge:docs:check --fail-on error  # exit 1 on an error; 2 if it could not finish
/rforge:r:cran-prep               # the full CRAN gate
```

The docs audit prints its scope on the first line and `checked N of M` at the end; a report ending in
`INCOMPLETE` or `NOT AUDITED` is not clean. Optional `--site URL [--ref REF]` checks one sitemap; `--run-examples` replays partial README assertions using package code. Use `--fail-on warn` for A2 discrepancies; both enabled gates block incomplete stages. See [Fix a docs:check finding](tutorials/fix-a-docs-check-finding.md).

## Session start and end

```bash
/rforge:restore                   # recap of this package (read-only)
/rforge:finish                    # dry run: the proposed .STATUS update
/rforge:finish --write            # apply it
```

## Uninstall

??? note "Remove rforge (Homebrew)"
    ```bash
    brew uninstall rforge
    ```

## Getting Help

- **GitHub Issues:** [Data-Wise/rforge/issues](https://github.com/Data-Wise/rforge/issues)
- **Documentation Site:** [data-wise.github.io/rforge](https://data-wise.github.io/rforge)
- **npm Package:** [@data-wise/rforge-plugin](https://www.npmjs.com/package/@data-wise/rforge-plugin)

## 🚀 Next steps

- **[Commands reference](commands.md)** - all {{ rforge.command_count }} commands in detail
- **[Getting started tutorial](tutorials/getting-started.md)** - a guided 10-minute walkthrough
- **[rforge in the R package lifecycle](tutorials/rforge-in-the-r-lifecycle.md)** - where rforge fits with devtools and usethis
