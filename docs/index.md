# RForge Plugin

[![Version](https://img.shields.io/github/package-json/v/Data-Wise/rforge?label=version&color=blue)](https://github.com/Data-Wise/rforge/releases)
[![License: MIT](https://img.shields.io/github/license/Data-Wise/rforge?color=green)](https://github.com/Data-Wise/rforge/blob/main/LICENSE)
[![CI](https://github.com/Data-Wise/rforge/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Data-Wise/rforge/actions/workflows/ci.yml)

**R package ecosystem orchestrator for Claude Code — {{ rforge.command_count }} commands, R-aware hooks, validation skills.**

⏱️ **5 minutes** • 🟢 Beginner • ✓ 3 steps (install, restart, first command)

!!! tip "TL;DR (30 seconds)"
    - **What:** R package *ecosystem* analysis from inside Claude Code. {{ rforge.command_count }} slash commands.
    - **Why:** Fast feedback on multi-package R repos: discovery, dependencies, change impact, CRAN cascade planning.
    - **How:** `/plugin install rforge` (or `brew install data-wise/tap/rforge`), then `/rforge:analyze "<what changed>"`.
    - **Next:** pick a card in [What do you want to do?](#what-do-you-want-to-do) or follow the [Quick Start](quickstart.md).

## 🎯 What do you want to do?

<div class="grid cards" markdown>

-   :material-rocket-launch: **Get it running**

    ---
    Install and run your first command in 5 minutes.

    [:octicons-arrow-right-24: Quick Start](quickstart.md)

-   :material-flash: **Check my package before a commit**

    ---
    `/rforge:quick` returns in under 10 seconds.

    [:octicons-arrow-right-24: Basic usage](quickstart.md#basic-usage)

-   :material-magnify-scan: **See what my change affects**

    ---
    `/rforge:analyze "<change>"` shows impact and next steps.

    [:octicons-arrow-right-24: Ecosystem analysis](guides/ecosystem-analysis.md)

-   :material-package-up: **Get ready for CRAN**

    ---
    `/rforge:r:cran-prep` runs the full submission gate.

    [:octicons-arrow-right-24: CRAN prep](tutorials/cran-release-prep.md)

-   :material-file-document-check: **Check my docs still match the code**

    ---
    `/rforge:docs:check` audits README and vignette calls.

    [:octicons-arrow-right-24: Docs audit guide](guides/docs-audit.md)

-   :material-school: **Learn step by step**

    ---
    A guided 10-minute walkthrough with a package of your own.

    [:octicons-arrow-right-24: Getting started](tutorials/getting-started.md)

</div>

## 🧭 Which command should I run?

```mermaid
flowchart TD
    A["I want to..."] --> B{"Ship to CRAN?"}
    B -- "yes" --> C["/rforge:r:cran-prep"]
    B -- "no" --> D{"Check ecosystem health?"}
    D -- "yes" --> E["/rforge:status"]
    D -- "no" --> F{"Just changed code?"}
    F -- "yes" --> G["/rforge:analyze"]
    F -- "no" --> M{"Docs vs API?"}
    M -- "yes" --> N["/rforge:docs:check"]
    M -- "no" --> H{"Quick pre-commit sanity?"}
    H -- "yes" --> I["/rforge:quick"]
    H -- "no" --> J{"Deep dive / release prep?"}
    J -- "yes" --> K["/rforge:thorough"]
    J -- "no" --> L["Browse the Reference Card"]
```

*In words:* to ship to CRAN run `r:cran-prep`; for ecosystem health run `status`; after changing code run `analyze`; for docs against the API run `docs:check`; for a quick pre-commit sanity pass run `quick`; for a deep dive or release prep run `thorough`; otherwise browse the Reference Card.

Not sure yet? Start with `/rforge:quick`, then see the [Reference Card](REFCARD.md) for all {{ rforge.command_count }} commands.

## ⚡ What you'll run daily

Most work runs through these four; the rest of the {{ rforge.command_count }} commands are specialized.

<div class="grid cards" markdown>

-   :material-flash: **`/rforge:quick`** · <10s

    ---
    Ultra-fast snapshot. Run before every commit.

-   :material-magnify-scan: **`/rforge:analyze "<change>"`** · ~30s

    ---
    Balanced analysis with impact + recommendations after a change.

-   :material-clipboard-check: **`/rforge:r:cran-prep`** · per-pkg

    ---
    The full CRAN gate; document → strict check → Tier 4 → revdep; writes `cran-comments.md`.

-   :material-layers-triple: **`/rforge:thorough`** · 2-5 min

    ---
    Cross-package ecosystem rollup + submission order.

</div>

## 🔌 Where rforge fits

```mermaid
flowchart LR
    A["usethis<br/>scaffold"] --> B["devtools<br/>document · test · build"]
    B --> C["rforge<br/>discover · deps · impact<br/>check --changed · s7-review<br/>cran-prep · site --deploy"]
    C --> D["CRAN<br/>ordered submission"]
    C -. "diff-aware<br/>feedback loop" .-> B

    style A fill:#00897b,color:#fff,stroke:#00695c
    style B fill:#00897b,color:#fff,stroke:#00695c
    style C fill:#ff8f00,color:#fff,stroke:#ff6f00
    style D fill:#00897b,color:#fff,stroke:#00695c
```

*In words:* usethis scaffolds, devtools documents, tests and builds, rforge adds discovery, dependencies, impact, diff-aware checks and CRAN prep, and its results loop back into the devtools step before ordered CRAN submission.

!!! abstract "rforge orchestrates your ecosystem and automates your build cycle"
    **usethis/devtools build one package. rforge automates the whole ecosystem.** rforge
    wraps the standard R toolchain; it doesn't replace it.

    - **`usethis` / `devtools`** scaffold, document, test, and build a *single* package.
    - **rforge** wraps those same tools at the ecosystem level: `r:cycle` runs document → test → check across any package in your workspace, `r:check --changed` scopes to what you edited, `r:cran-prep` runs the multi-pass CRAN gate, and `r:build` builds the binary.
    - rforge also answers the cross-cutting questions usethis/devtools can't: *Which packages exist here? What depends on what? If I change `medfit`, what breaks downstream? In what order do I submit to CRAN?*

## 📦 Installation

```text
/plugin marketplace add Data-Wise/rforge
/plugin install rforge
```

Restart Claude Code so the commands register, then verify with `/help` (look for `/rforge:` entries). Homebrew and from-source options are in [Installation](installation.md).

### Requirements

| Requirement | Needed for |
|---|---|
| **Claude Code CLI** | everything (this is a Claude Code plugin) |
| **Python 3.10+** on PATH | the `lib/` modules (`discovery`, `deps`, `status`, `init`) |
| **R 4.0+** (+ optional engines via `lib.rcmd`) | all `r:*` commands and `/rforge:thorough` |

!!! warning "Using Codex?"
    This install is for Claude Code only and does not add the Codex skills. See the [Codex installation and checks guide](guides/codex-checks.md).

!!! note "Migrating from v1.2.x?"
    If `~/.claude/settings.json` still has an `mcpServers.rforge` entry, it's no longer needed; remove it. See the [migration guide](migration/rforge-mcp-deprecation.md).

## 🆕 What's new in {{ rforge.version }}

**A site-standard audit, no new commands.** `/rforge:docs:check --standard` checks one package site against the Yazd site standard: the `extra.scss` core by hash, forbidden template keys, `.Rbuildignore`, SVG marks, favicons and the web manifest, emoji in prose (warn) and the offline badge audit. It is opt-in through `site.profile: mediationverse` in `.rforge.yaml`, and missing or ambiguous input reports INCOMPLETE, never clean. See the [site standard guide](guides/site-standard.md) and the [changelog](changelog.md).

??? note "From 2.32.0"
    **Stricter CRAN-prep verdicts and a structured comments audit, no new commands.** `/rforge:r:cran-prep` now returns `blocked` and exits 1 when the reverse-dependency check fails or is incomplete (a `--no-revdep` skip does not block). `--check` reads one fenced `rforge-cran` block in `cran-comments.md` instead of parsing prose, and the draft ends with a block of `TODO` values that keeps the audit incomplete until you fill them in. `--tag` builds from the commit's tree object, so `export-ignore` no longer drops files. See the [changelog](changelog.md).

??? note "From 2.31.0"
    **Release-tag preparation and a comments audit, no new commands.** `/rforge:r:cran-prep --tag TAG`
    prepares from an exact local tag, and `--check` audits an existing `cran-comments.md` for log
    freshness, source commit, day counts, read dates and declared platform gaps. CRAN statements are
    listed for you to compare; the audit does not judge them. A failed audit or a build that did not
    dispatch now keeps the verdict at `warn`. See the [changelog](changelog.md).

??? note "From 2.30.0"
    **A new R-hub preset for arithmetic checks, no new commands.** `/rforge:r:rhub --preset numerics`
    runs `linux`, `atlas`, `nold` and `mkl`: the reference run, an alternate BLAS, R built without
    long double and Intel MKL. Four passes show no crash on those platforms; they do not show a
    result is BLAS-independent, and the command adds an advisory saying so. With both `--preset` and
    `--platforms`, your `--platforms` list now wins. See the [changelog](changelog.md).

??? note "From 2.29.1"
    **Two safety fixes, no new commands.** `/rforge:r:macbuilder` now binds your
    approval to the builder flavor, so a preview for `release` cannot upload to
    `devel`, and `--preview` no longer reaches an upload. `/rforge:r:cran-status
    --save-baseline` skips a `PENDING` run instead of overwriting the saved
    baseline. See the [changelog](changelog.md).

??? note "From 2.29.0"
    **Check README badges before publishing.** Run `/rforge:badges` in a package
    to find duplicates, missing workflows and build badges that follow the wrong
    branch. The default audit runs offline.

    | Goal | Command |
    | --- | --- |
    | Preview README changes | `/rforge:badges --sync` |
    | Check public services | `/rforge:badges --live` |
    | Preview the dashboard from the ecosystem root | `/rforge:badges --eco --sync` |

    All three commands leave files unchanged. The [badge guide](guides/badges.md)
    explains how to review and apply a preview.

??? note "From 2.28.0"
    - **`/rforge:harness:review`.** A read-only audit of an R package's agent harness: hand edits, missing files, drifted Claude and Codex copies, changed contract sentences, with `--expect` and `--eco`. It exits 2 on an incomplete audit. See [commands](commands.md) and the [harness guide](guides/harness.md).
    - **`/rforge:harness:setup`.** The only writer: plans, and with `--write` applies, a harness. Dry run by default; it never overwrites an edited file, a filled slot or an existing config block, and never commits or pushes.

??? note "From 2.27.0"
    - **`r:cran-prep --submission-holds`.** An opt-in, read-only check of CRAN's submission rules (a queued tarball, the 48-hour and 30-day spacing, a version that does not increase).
    - **CRAN policy watch.** `python3 -m lib._cransubmit policy` compares CRAN's policy page against a saved snapshot.

??? note "From 2.26.0"
    - **`/rforge:r:cran-status`.** Reads CRAN's check pages for a package, joins each flavor to its OS and CPU, classifies failures, and diffs against a saved baseline (#160).
    - **`/rforge:r:macbuilder`.** Submits to CRAN's macOS builder only after a preview and an explicit yes, bound to a manifest digest that is re-verified at upload (#161).
    - **CRAN-mode test report and locale stages.** `r:cran-prep` reports which test files run when `NOT_CRAN` is unset, and adds advisory `locale-use` and `locale-emul` rows (#162, #163).
    - **Real-R tests in CI.** A dedicated job runs them with R installed.

??? note "From 2.25.0"
    - 📋 **`/rforge:docs:check --release-docs`.** Checks release documentation for drift against the package's own version and changelog (#121). Opt-in and advisory. See [`/rforge:docs:check`](commands.md).
    - ⚡ **Faster CI.** The pytest suite runs in parallel with pytest-xdist, pushes to `dev` run as two shards on Python 3.11, and `scripts/local-ci.sh` records `.local-ci/evidence.json`.

??? note "From 2.24.0"
    - 📣 **`/rforge:announce` drafts and checks release posts.** Drafts LinkedIn, Bluesky and Mastodon posts for an R package release and checks every claim (version, exports, "New since" items, citation, install line, length, style) against the release tag. It never posts and never writes to the package repo; `--run` and `--network` are opt-in. See [`/rforge:announce`](commands.md) and the [`announce` reference](reference/announce.md). 45 commands.
    - 🧪 **Local CI mirror.** `scripts/local-ci.sh` runs the slow CI jobs locally, and pull requests into `dev` now run Python 3.11 and 3.15 instead of all four.

??? note "From 2.23.1"
    - 🧠 **ADHD-friendly documentation site.** A documented [design system](reference/adhd-design-system.md), regrouped navigation, a "What do you want to do?" home page with a 5-minute [quickstart](quickstart.md) path, and a TL;DR, time line and next-step block on tutorials, guides and top-level pages. Docs-only: no command or flag changes.

??? note "From 2.23.0"
    - 🌐 **`/rforge:docs:check --site` audits Quarto articles and pkgdown development-mode sites.** `--site` must equal the source `url` plus the development prefix. A complete site stage proves route presence only; content freshness and deploy layout are reported as unverified. See the [Docs audit guide](guides/docs-audit.md).

??? note "From 2.20.1"
    - 🐛 **`.STATUS` parsing fixes** — `lib.status` (behind `/rforge:status` and `/rforge:health`)
      reads the `key: value` frontmatter dialect every mediationverse package uses, and takes
      `phase` only from a `phase:` key, not from old history lines in the prose.
    - 🐛 **`/rforge:restore` NEWS count** — entries grouped under `##` subsections are counted again.
    - 📚 **MediationVerse doctrine** in the [CRAN submission](guides/cran-submission.md),
      [dev cycle](guides/dev-cycle.md) and [S7 review](guides/s7-review.md) guides.

??? note "From 2.20.0"
    - 🔖 **`/rforge:restore` + `/rforge:finish`** — R-package session-boundary commands: recap a
      single package's state (DESCRIPTION/NEWS.md/git/`.STATUS`) and sync `.STATUS` from what
      actually happened, dry-run by default with a redundant-edit guard and a version-drift check
      against DESCRIPTION. See the [session boundary guide](guides/session-boundary.md).
    - 🛡️ Backed by a new `lib/rstatus.py` reader/differ, with an `apply_updates()` helper closing
      a data-loss trap (a bare `RStatus(...)` construction silently defaulted every untouched
      field to `None`) found in a 4-agent adversarial review before merge.

Full release history: [CHANGELOG.md](https://github.com/Data-Wise/rforge/blob/main/CHANGELOG.md).

## 🔍 Optional documentation checks

`/rforge:docs:check` keeps its static, offline default. Use `--site URL --ref REF`
for a bounded sitemap comparison against a local source ref, or `--run-examples`
for partial README replay. Execution runs package code and needs a host lifetime
longer than the example budget plus 15 seconds; use the terminal when that limit
is unknown. A2 discrepancies are warnings, while incomplete coverage exits 2
with either enabled severity gate. See the [Docs audit guide](guides/docs-audit.md).

## 🛠️ Under the hood

??? note "Codex personal plugin"
    The source `rforge-openai` adapter 0.2.0 provides three skills:
    `$rforge-check` for package validation, `$rforge-docs-check` for static
    README/vignette API audits, and `$rforge-lint` for CI-aware package lint.
    All reuse the existing Rforge engines. Package/docs skills were verified in
    fresh sessions on isolated medfit copies; the new lint skill still needs
    installation and fresh-session discovery. The original adapter was integrated
    on `dev`
    ([PR #92](https://github.com/Data-Wise/rforge/pull/92)); it is not a published
    adapter release or a port of the Claude command catalog and hooks.

    Start with the [Codex installation and checks guide](guides/codex-checks.md). Claude
    marketplace and Homebrew installation above do not install these Codex skills.

??? note "How it works"
    Since v1.3.0 the plugin is fully self-sufficient: pure-Python `lib/` modules handle discovery, dependencies, status, and init. **No MCP server, no Node.js** at runtime. The fast ecosystem commands (analysis, deps, status) are pure Python; the `r:*` dev-cycle commands and `/rforge:thorough` shell out to R via `lib/rcmd.py`.

    ```text
    You invoke /rforge:<command>
        ↓
    Claude reads commands/<name>.md as its prompt
        ↓
    Claude orchestrates pure-Python lib/ modules + Bash tools as needed
        ├── python3 -m lib.discovery   (ecosystem + package detection)
        ├── python3 -m lib.deps        (dependency graph + change impact)
        ├── python3 -m lib.status      (health snapshot)
        └── python3 -m lib.init        (~/.rforge/context.json setup)
        ↓
    PreToolUse hook diagnoses risky Write/Edit ops (blocks man/*.Rd edits, etc.)
        ↓
    Validation skills run autonomously (description-sync, etc.)
        ↓
    Results synthesized into an actionable summary
    ```

??? note "Design principles (ADHD-friendly)"
    1. **Fast feedback** — `/rforge:quick` returns in seconds, not minutes.
    2. **Clear structure** — consistent, scannable output across commands.
    3. **Visual progress** — you see what's happening as it happens.
    4. **Always actionable** — every result ends with next steps.
    5. **Interruptible & incremental** — results stream as they complete.

## 📚 More documentation

- **[Reference Card](REFCARD.md)** — all {{ rforge.command_count }} commands on one page
- **[Quick-Reference Cards](command-cards.md)** — commands grouped by purpose
- **[Commands](commands.md)** — full per-command reference
- **[Ecosystem orchestration](tutorials/ecosystem-orchestration.md)** — managing several packages at once
- **[rforge in the R lifecycle](tutorials/rforge-in-the-r-lifecycle.md)** — how it fits with devtools and usethis
- **[Glossary](glossary.md)** — terminology explained
- **[Architecture](architecture.md)** — how the `lib/` modules fit together
- **[Hooks & Skills](hooks-and-skills.md)** — the R-aware `PreToolUse` hook
- **[Configuration](configuration.md)** — CRAN mirror, vignette engine, R version pin, CLAUDE.md budget
- **[Troubleshooting](troubleshooting.md)** — when commands misbehave
- **[Contributing](contributing.md)** — how to help improve rforge
- **[Changelog](changelog.md)** — version history

!!! success adhd-next "Next step"
    Run `/rforge:quick` in a package, then open the [Quick Start](quickstart.md).

## 📄 License

MIT. Source: <https://github.com/Data-Wise/rforge>
