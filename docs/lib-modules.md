# 🐍 Lib Modules (`lib/`)

!!! tip "TL;DR (30 seconds)"
    - **What:** Pure-Python analysis modules (`discovery`, `deps`, `status`, `init`, `cranlint`, `deps_sync`, `ghrelease`, `runiverse`, `s7review`, `changed`, `scaffold`, `sitelint`, `tidyaudit`, `rstatus`, `docaudit`, `announce`, `cranstatus`, `harness`, `badges`) — no Node, and no R except the opt-in `docaudit --run-examples` replay — plus `rcmd` (v2.2.0), the R dev-cycle/quality/CRAN-submission runner behind the `r:` commands.
    - **Why:** No MCP server, no Node, no external deps — just `python3 -m lib.<module>`, fast and scriptable.
    - **How:** Each takes `--path` and `--format text|json`; importable as a Python API too.
    - **Next:** [Reference API docs](reference/discovery.md) for signatures, or [Architecture](architecture.md#path-b-lib-modules) for fit.

⏱️ 10 minutes • 🔵 Intermediate • ✓ 8 sections

Pure-Python R ecosystem analysis, callable from plugin commands or directly
from any shell. Ships with rforge v1.3+ (no R subprocess by default — only
the opt-in `docaudit --run-examples` launches R — no MCP server, no
external dependencies beyond the stdlib).

> **Background.** As of v1.3.0 the plugin's entire analysis surface lives in
> `lib/` — four self-contained Python modules (`discovery`, `deps`, `status`,
> `init`) that replace all 7 implemented `rforge-mcp` tools. See
> [Path B SPEC](https://github.com/Data-Wise/rforge/blob/main/archive/specs/SPEC-mcp-absorb-2026-05-10.md) for the migration plan
> and [reference docs](reference/discovery.md) for auto-generated API listings.

## Why this exists

The original analysis logic ran inside `rforge-mcp` (a separate Node.js server).
v1.2.0 dropped the peer dependency; v1.3.0 absorbs the logic itself. Result:
the plugin's commands no longer require any external service to enumerate
packages, build dependency graphs, reason about change impact, summarize
ecosystem health, or initialize per-user state.

```mermaid
flowchart LR
    cmd["/rforge:detect<br>/rforge:deps<br>/rforge:impact<br>/rforge:status<br>/rforge:init"] -->|bash| py[python3 -m lib.discovery<br>python3 -m lib.deps<br>python3 -m lib.status<br>python3 -m lib.init]
    py --> fs[(R DESCRIPTION<br>+ .STATUS files on disk)]
    py --> state[(~/.rforge/<br>context.json)]
    py --> out[text or JSON<br>to stdout]
```

## Modules

| Module | Public functions | CLI entry point |
|---|---|---|
| `lib/discovery.py` | `detect_ecosystem`, `find_r_packages`, `parse_description`, `read_description`, `parse_manifest`, `read_manifest` | `python3 -m lib.discovery --path . --format text\|json` |
| `lib/deps.py` | `build_graph`, `analyze_impact`, `get_all_dependents`, `get_update_order`, `identify_blockers` | `python3 -m lib.deps [--path .] [--format text\|json] [graph\|impact ...]` |
| `lib/rcmd.py` | `run`, `normalize`, `find_package`, `r_snippet`, `_run_cran_prep`, `_cran_prep_envelope`, `render_cran_comments` (v2.2.0 R-runner) | `python3 -m lib.rcmd --kind <kind> [--path .] [--as-cran] [--preview] [--strict] [--incoming] [--articles-only] [--devel] [--goodpractice] [--multi-platform] [--no-revdep]` |
| `lib/cranlint.py` | `lint_description`, `check_build_hygiene`, `check_planning_consistency`, `run_all` (v2.3.0 CRAN-incoming linter) | `python3 -m lib.cranlint --path . [--format text\|json]` |
| `lib/deps_sync.py` | `scan_usage`, `reconcile`, `deps_sync` (v2.5.0 — *intra*-package DESCRIPTION↔usage reconciliation; complements the *inter*-package `lib.deps`) | `python3 -m lib.deps_sync --path . [--write] [--format text\|json]` |
| `lib/ghrelease.py` | `gh_available`, `submission_tag`, `prerelease_cmd`, `promote_cmd`, `manual_recipe` (v2.6.0 — `gh release` command builders for `r:submit`; pure-Python, shells to nothing itself) | used from `commands/r/submit.md` (constructs the `gh` argv it runs) |
| `lib/runiverse.py` | `remote_owner`, `resolve_universe`, `api_url`, `install_snippet`, `fetch_status`, `summarize`, `verify` (v2.7.0 — R-universe early-access status for `r:submit --universe`; pure-stdlib, `urllib`-only, read-only — never uploads) | `python3 -m lib.runiverse --path . [--universe <owner>] [--format text\|json]` |
| `lib/status.py` | `parse_status_file`, `calculate_health_score`, `aggregate_status`, `format_text`, `format_json` (ecosystem `.STATUS` health snapshot; MCP-compatible shape) | `python3 -m lib.status --path . [--format text\|json]` |
| `lib/init.py` | `init_context`, `format_text`, `format_json` (writes `~/.rforge/context.json`) | `python3 -m lib.init [--path .] [--format text\|json]` |
| `lib/s7review.py` | `check_naming`, `check_validators`, `check_methods`, `check_legacy_oop`, `check_class_docs`, `run_all`, `build_class_registry`, `check_cross_package_contracts`, `run_eco`, `run_all_with_runtime` (v2.10.0 — static S7 convention checker; `--eco` cross-package contracts + `--runtime`) | backs `/rforge:r:s7-review` |
| `lib/changed.py` | `changed_files`, `uncommitted_files`, `changed_packages`, `tag_findings`, `merge_base`, `run_baseline`, `cached_baseline`, `clear_baseline_cache`, `scope_check` (v2.10.0 diff-aware `--changed`; per-package baseline cache v2.13.0) | `python3 -m lib.changed [--path .] [--base dev] [--clear-cache]` |
| `lib/scaffold.py` | `parse_function`, `plan_test`, `plan_package`, `plan_vignette`, `scaffold_data`, `scaffold_citation`, `scaffold` (v2.10.0 — `r:use-*` existing-package scaffolding; dry-run default, `--write` applies) | backs `/rforge:r:use-test\|use-package\|use-vignette\|use-data\|use-citation` |
| `lib/sitelint.py` | `check_site_leaks` (v2.16.0 — scans the pkgdown render surface for leaked planning/dev docs before deploy) | backs `/rforge:r:site --check-leaks` and the `r:cran-prep` Tier 4 `site-leaks` stage |
| `lib/tidyaudit.py` | `check_roxygen_completeness`, `check_news_header`, `run_all` (v2.19.0 — tidyverse-conventions audit: lint preset, DESCRIPTION normalization, roxygen completeness, NEWS.md header currency) | backs `/rforge:r:tidy` and `r:lint --tidy` |
| `lib/rstatus.py` | `parse_rstatus`, `read_rstatus`, `apply_updates`, `diff_rstatus`, `parse_news_header`, `git_snapshot`, `build_recap` (v2.20.0 — `.STATUS` reader/differ backing session-boundary recap + sync) | `python3 -m lib.rstatus recap --path . [--format text\|json]` |
| `lib/docaudit.py` | `audit`, `audit_ecosystem`, `audit_package`, `resolve_scope`, `scan_prose`, `format_text`, `format_json` (v2.21.0 — static documentation-content audit: calls and signatures in README/vignettes vs the exports; scannability; `--since` coverage; `docs.allowlist`) | backs `/rforge:docs:check`; CLI `python3 -m lib.docaudit [--path P] [--eco] [--detailed] [--since TAG] [--fail-on none\|warn\|error]` |
| `lib/announce.py` | `check`, `main` (release-announcement accuracy gate: version, exports, new-since, numbers, citation, install, length, style, optional network) | backs `/rforge:announce`; CLI `python3 -m lib.announce check <posts.md> --repo P --tag vX.Y.Z [--prev-tag T] [--run] [--network] [--format json\|text]` |
| `lib/cranstatus.py` | `fetch_status`, `render_text`, `headline_text`, `main` (CRAN check status: flavors joined to OS and CPU, failure classes, baseline diff; stdlib, network read, writes only the `--save-baseline` snapshot) | backs `/rforge:r:cran-status`; CLI `python3 -m lib.cranstatus --package P [--baseline] [--save-baseline [--accept]]` |
| `lib/badges.py` | `audit`, `ecosystem`, `main` (README and dashboard checks, optional live evidence and guarded edits) | [Badge guide](guides/badges.md) |
| `lib/harness.py` | `review`, `review_eco`, `plan_setup`, `apply_setup`, `exit_code`, `format_text`, `format_json`, `read_harness_config`, `render_harness`, `check_contract`, `discover_packages` (agent-harness audit: skills, agents, pointer region, header hashes, contract sentences, runtime drift; stdlib, read-only) | backs `/rforge:harness:review` and `/rforge:harness:setup`; CLI `python3 -m lib.harness review [path] [--eco] [--expect core\|stats] [--fail-on none\|warn\|error] [--format text\|json]` and `python3 -m lib.harness setup [path] [--profile core\|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--write] [--format text\|json]` |

> **`cranlint` is a pure-stdlib analysis module** like `discovery`/`deps`/`status`/`init`
> — it never touches R. It backs the Tier 4 advisory stages of `r:cran-prep` (v2.3.0):
> `lint_description` (DESCRIPTION incoming nits — non-`Authors@R`, weak `Title`,
> `Description` prose, stale `Date`), `check_build_hygiene` (planning/dev docs that would
> ship in the tarball, each with the exact `.Rbuildignore` regex to add), and
> `check_planning_consistency` (lightweight advisory). `run_all` bundles all three into one
> envelope. These findings are advisory and never block the `ready` verdict on their own
> (though build-hygiene issues still block indirectly via the matching real R CMD check
> NOTE). See [reference/cranlint.md](reference/cranlint.md).

For the rcmd CRAN-incoming flavor flags (`--strict`, `--incoming`): `--strict` makes the
`check` kind run **both** Suggests-withholding flavor passes (`_R_CHECK_DEPENDS_ONLY_` and
`_R_CHECK_SUGGESTS_ONLY_`), each with `--run-donttest`; `--incoming` implies `--strict` and
adds the opt-in CRAN-incoming `_R_CHECK_*` bundle pass. In `cran-prep` the strict passes run
by default and a strict ERROR blocks `ready`; `--incoming` is opt-in.

> **`rcmd` differs from the analysis modules.** `discovery`/`deps`/`status`/`init`
> are pure-stdlib and never touch R. `rcmd` (v2.2.0) shells out to `Rscript`
> running lower-level engines (`rcmdcheck`/`pkgbuild`/`roxygen2`/`testthat`/
> `pkgload`/`covr`/`pkgdown`/`lintr`/`spelling`/`urlchecker`/`styler`) that emit
> JSON, which it normalizes into one envelope. It backs the 17 `r:` dev-cycle +
> quality + CRAN-submission commands and never calls `devtools` (with the exception
> of `r:winbuilder` which requires `devtools::check_win_devel()`). CRAN-submission
> kinds: `revdep`/`goodpractice`/`winbuilder`/`rhub`/`cran-prep` with three tiers:
> **gate** (revdep — blocks submission), **dispatch** (winbuilder/rhub — async,
> non-blocking), **advisory** (goodpractice — opt-in). The `dispatched` status
> is added alongside ok/warn/error for async kinds. See
> [reference/rcmd.md](reference/rcmd.md).

## `lib/discovery.py` — Ecosystem detection

### What it does

Walks a directory tree (depth ≤ 2 by default) for R `DESCRIPTION` files,
parses each into a structured record, and classifies the layout as
`single | ecosystem | hybrid`.

**Ecosystem-manifest enrichment (v2.4.0).** If the root `.rforge.yaml` declares a
`manifest:` path (relative to root), discovery reads that **ecosystem manifest** — a
curated YAML of `role`/`repo`/`cran`/`status_file` per package — and attaches the metadata
to matching packages (by name, case-insensitive). Mismatches surface as **drift**. Parsed by
a vendored YAML-subset reader (`parse_manifest`/`read_manifest`), so the module stays
stdlib-only (no PyYAML). Absent/unreadable manifest → zero behavior change.

### CLI

```bash
# Text (human-readable, with emojis + tree layout)
python3 -m lib.discovery --path . --format text

# JSON (machine-readable)
python3 -m lib.discovery --path ~/projects/r-packages/active --format json
```

### Python API

```python
from lib.discovery import detect_ecosystem

eco = detect_ecosystem(".")
print(eco.kind)           # "single" | "ecosystem" | "hybrid"
print(eco.mode)           # "minimal" | "standard" | "full" (MCP-compatible)
print([p.name for p in eco.packages])
```

### Returned `Ecosystem` dataclass

| Field | Type | Notes |
|---|---|---|
| `root` | `str` | Absolute path that was scanned |
| `packages` | `list[Package]` | One entry per `DESCRIPTION` found |
| `kind` | `"single" \| "ecosystem" \| "hybrid"` | User-facing classification |
| `mode` | `"minimal" \| "standard" \| "full"` | Preserved from `rforge-mcp` for wire compatibility |
| `config_found` | `bool` | `True` if `.rforge.yaml` exists at root |
| `config_path` | `str \| None` | Absolute path to `.rforge.yaml` when present |
| `manifest_path` | `str \| None` | Path to the ecosystem manifest, when configured + found (v2.4.0) |
| `drift` | `Drift` | `manifest_only` / `disk_only` name lists; empty when no manifest (v2.4.0) |

Each `Package` also gains an optional `manifest: ManifestEntry` (the matched curation metadata).

### `.rforge.yaml` config fields

| Field | Purpose |
|---|---|
| `kind: hybrid` | Force the `hybrid` classification (see heuristic below) |
| `manifest: <relative-path>` | Point discovery at an ecosystem manifest to enrich/drift-check against (v2.4.0) |

### Classification heuristic (strict)

- 0–1 packages → `single`
- 2+ packages, no `.rforge.yaml` declaring otherwise → `ecosystem`
- 2+ packages with `kind: hybrid` declared in `.rforge.yaml` → `hybrid`

`hybrid` is opt-in only. Filesystem heuristics (e.g., "sibling non-package
dirs exist") are intentionally NOT used — too fuzzy in practice (a stray
`docs/` directory would flip the classification).

### `Package` dataclass

| Field | Type | Notes |
|---|---|---|
| `name` | `str` | From `Package:` field |
| `version` | `str` | From `Version:` field |
| `path` | `str` | Package root (parent of DESCRIPTION) |
| `category` | `"active" \| "stable" \| "archived"` | Inferred from path (`stable/`, `cran/` → stable; `archived/`, `deprecated/` → archived) |
| `description` | `Description \| None` | Parsed contents of DESCRIPTION |

### DESCRIPTION parser notes

- Handles RFC-822-style continuation lines (indented under previous field)
- Strips version constraints: `dplyr (>= 1.0)` → `"dplyr"`
- Filters out `R` itself from dep lists (it's the runtime, not a package)
- Returns `None` (not an exception) on parse failure / missing `Package:`

## `lib/deps.py` — Dependency graph + impact

### What it does

Given an `Ecosystem`, builds the internal dependency graph (DAG over
internal packages only — external CRAN deps are filtered out), computes
topological build order, detects cycles, and analyzes the downstream blast
radius of changes.

### CLI subcommands

```bash
# Default: print the graph
python3 -m lib.deps --path . --format text
python3 -m lib.deps --path . --format text graph   # explicit

# Impact analysis (requires --package)
python3 -m lib.deps --path . --format text impact \
    --package medfit --change-type breaking

# JSON output
python3 -m lib.deps --path . --format json impact --package medfit --change-type breaking
```

`--change-type` accepts `breaking | feature | fix | internal` (default `feature`).
Optional `--affected-exports name1 name2` adds them to the recommendation list.

### Python API

```python
from lib.discovery import detect_ecosystem
from lib.deps import build_graph, analyze_impact

eco = detect_ecosystem(".")
graph = build_graph(eco)

print(graph.layers)       # [["core"], ["impl"], ["top"]]
print(graph.circular)     # [] if no cycles, else list of cycles

impact = analyze_impact(graph, "core", change_type="breaking")
print(impact.risk_level)             # "high"
print(impact.update_sequence)        # ["core", "impl", "top"]
print(impact.estimated_work)         # "2.0h"
```

### Graph contract

- **Edge convention:** `Edge(from_=importer, to=imported)`.
- **Hard edges only count for topo + cycle detection:** `imports` and
  `depends`. `suggests` and `linkingTo` are recorded as edges but don't
  block layering.
- **Layers contain leaves first** — Layer 0 = packages with no internal
  deps, Layer N = depends only on Layers 0..N−1. This is the correct
  build order.
- **External deps are filtered out** of the graph entirely. They're still
  recoverable from the `Ecosystem` (each `Package.description` has the
  full dep lists).

### Impact heuristic

| Input | Output |
|---|---|
| `breaking` change OR direct dependents > 2 | `risk_level = high` |
| Has direct dependents OR `feature` change | `risk_level = medium` |
| Otherwise (internal/fix with no dependents) | `risk_level = low` |

Work estimate (`estimated_work`): `base + 30 × |direct| + 15 × |indirect|`
minutes, where `base = 60` for breaking, `30` otherwise. Formatted as
`"X min"`, `"X.Yh"`, or `"X day"`. The estimates come straight from the
original `rforge-mcp` heuristic (preserved for side-by-side comparability).

## End-to-end example: mediationverse

Real-world layout: 5 R packages under `~/projects/r-packages/active`.

```bash
$ python3 -m lib.discovery --path ~/projects/r-packages/active --format text
🏗️  Ecosystem: /Users/.../r-packages/active
   Packages: 5 | mode: full | config: not found

   ├─ medfit 0.1.0
   ├─ mediationverse 0.0.0.9000
   ├─ medrobust 0.1.0.9000
   ├─ medsim 0.0.0.9000
   └─ probmed 0.0.0.9000

$ python3 -m lib.deps --path ~/projects/r-packages/active --format text
🔗 DEPENDENCY ANALYSIS

Packages: 5
Internal dependencies: 2

📊 BUILD ORDER (Topological Layers)
  Layer 1: medfit, medrobust, medsim
  Layer 2: mediationverse, probmed

→ DEPENDENCIES
  mediationverse → medfit
  probmed → medfit

🚧 BLOCKING PACKAGES
  • medfit blocks: mediationverse, probmed

📦 EXTERNAL DEPENDENCIES
  S7, checkmate, cli, dplyr, generics, ggplot2, methods, parallel,
  pbapply, rlang, stats, utils

$ python3 -m lib.deps --path ~/projects/r-packages/active \
    impact --package medfit --change-type breaking
📊 IMPACT: medfit (breaking)
  Direct dependents:   2
  Indirect dependents: 0
  Risk level:          high
  Estimated work:      2.0h
  ...
```

## Replacement of `rforge-mcp`

As of v1.3.0 the `lib/` modules **replace** `rforge-mcp` entirely. The MCP
server is no longer required (and is being archived). Anyone migrating from
v1.2.x can remove the `mcpServers.rforge` entry from `~/.claude/settings.json`
— see [`migration/rforge-mcp-deprecation.md`](migration/rforge-mcp-deprecation.md)
for the full migration table mapping old MCP tools to new `lib/` modules.

Field-level wire compatibility: `lib/status.py` reads/writes the same
`.STATUS` shape MCP did, and `lib/init.py` writes the same
`~/.rforge/context.json` schema MCP used — so user state migrates
transparently with no copy step.

## Testing

```bash
python3 -m pytest tests/ -v
```

400+ cases cover DESCRIPTION edge cases, FS traversal, classification,
graph construction, cycle detection, impact heuristics, blockers,
`.STATUS` parsing + health-score math, `~/.rforge/context.json`
round-trip with idempotency, the `rcmd` envelope/normalizer/snippets,
and the analysis modules above — `cranlint`, `deps_sync`, `ghrelease`,
`runiverse`, `s7review`, `changed`, `scaffold` (R subprocess mocked, so
CI stays R-free). Integrated into `tests/test-all.sh` (the full plugin suite).

## See also

- Reference API (auto-extracted signatures + docstrings):
  [`discovery`](reference/discovery.md) ·
  [`deps`](reference/deps.md) ·
  [`status`](reference/status.md) ·
  [`init`](reference/init.md) ·
  [`rcmd`](reference/rcmd.md) ·
  [`cranlint`](reference/cranlint.md) ·
  [`deps_sync`](reference/deps_sync.md) ·
  [`ghrelease`](reference/ghrelease.md) ·
  [`runiverse`](reference/runiverse.md) ·
  [`s7review`](reference/s7review.md) ·
  [`changed`](reference/changed.md) ·
  [`scaffold`](reference/scaffold.md)
- [SPEC: Absorb rforge-mcp (Path B)](https://github.com/Data-Wise/rforge/blob/main/archive/specs/SPEC-mcp-absorb-2026-05-10.md) — full migration plan
- [Migration: rforge-mcp deprecation](migration/rforge-mcp-deprecation.md) — old MCP tool → new lib module table
- [Architecture](architecture.md#path-b-lib-modules) — where lib/ fits in the plugin surface

Optional docs audit: `--site URL` plus optional local `--ref REF`;
`--run-examples --examples-budget-seconds N` for supervised root README replay.
Default remains static. Inspect stage coverage; unpaired rendered assertions and
unsupported options are incomplete. Complete A2 warnings gate warn, incomplete
stages gate warn/error. No site build/deploy/fetch; example replay is opt-in.

## Next steps

- [Contributing](contributing.md): add or change a lib module.
- [Architecture](architecture.md#path-b-lib-modules): where `lib/` fits in the plugin.
- [Commands reference](commands.md): the commands that call these modules.

## Internal modules

The CRAN stages sit on internal modules with no reference page (`_crancomments`, `_cransubmit`, `_crantests`, `_cranio`, `_cranparse`, `_cranclassify`, `_cranstate`, `_crandiff`). The `docs:check` stages sit on their own internal modules (`_sitestd`, `_sitemarks`, `_docsite`, `_docrelease`, `_docexamples`), reached through `lib.docaudit`. They are subject to refactor: call the CRAN ones through `lib.rcmd` or `lib.cranstatus` and the docs ones through `lib.docaudit`, not directly. The one documented direct call is `python3 -m lib._cransubmit policy`.
