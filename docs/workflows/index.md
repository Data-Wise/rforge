# 📊 Visual Workflows

!!! tip "TL;DR (30 seconds)"
    - **What:** Every rforge workflow as a diagram, on one page.
    - **Why:** Visual learners (and anyone) can see the whole shape before reading the steps.
    - **How:** Find your scenario below → follow the diagram → click through to the matching tutorial.
    - **Next:** [Tutorials](../tutorials/README.md) for the step-by-step versions.

⏱️ 5 minutes • 🟢 Beginner • ✓ 14 workflows

This page collects the rforge workflows as diagrams. Each one links to the
tutorial that walks it through in detail.

## 🚀 First-time onboarding

From zero to your first analysis.

```mermaid
flowchart LR
    A["Install<br/>brew / marketplace"] --> B["/rforge:detect<br/>see the packages"]
    B --> C["/rforge:init<br/>register active package"]
    C --> D["/rforge:status<br/>health snapshot"]
    D --> E["/rforge:analyze<br/>first real analysis"]
```

*In words:* Install rforge, detect the packages, register the active package, take a status snapshot, then run the first analysis.

→ [Getting started](../tutorials/getting-started.md) (~10 min)

## 🔁 R package dev cycle

The inner loop: every code change runs through these `r:` commands.

```mermaid
flowchart TD
    A["edit code in R/*.R"] --> B["/rforge:r:cycle\ndocument → test → check"]
    B --> C{"All stages\npassed?"}
    C -- "yes ✅" --> D["commit / push"]
    C -- "no ❌" --> E["fix the failing stage"]
    E --> B

    D --> F["pre-commit quality\n(optional but recommended)"]
    F --> G["/rforge:r:lint\n/rforge:r:spell\n/rforge:r:urlcheck"]
    G --> H{"Clean?"}
    H -- "yes ✅" --> I["open PR"]
    H -- "style issues" --> J["/rforge:r:style\n(auto-fix formatting)"]
    J --> G
```

*In words:* Edit code, run `r:cycle` (document, test, check); on failure fix the stage and rerun, on success commit and push, then run lint, spell and urlcheck, opening a PR when clean or auto-fixing style issues with `r:style` and rechecking.

→ [R package dev cycle](../tutorials/r-dev-cycle.md) (~10 min)

## 🔬 Diff-aware merge gate

Before merging a branch: separate the findings *you* introduced from pre-existing debt.

```mermaid
flowchart TD
    A["/rforge:r:check --changed --base dev"] --> B{"merge-base found?"}
    B -- "no" --> Z["full check + warning<br/>(scope-only fallback)"]
    B -- "yes" --> C["baseline run in a detached<br/>worktree at the merge-base"]
    C --> D["set-diff vs HEAD findings"]
    D --> E["tag [introduced] / [pre-existing]"]
    E --> F{"--fail-on introduced?"}
    F -- "≥1 introduced" --> G["exit non-zero ❌<br/>(fix before merge)"]
    F -- "none introduced" --> H["exit 0 ✅<br/>(pre-existing debt only)"]
```

*In words:* `r:check --changed --base dev` looks for the merge-base; if none, it does a full check with a warning, otherwise it runs a baseline in a detached worktree, diffs the findings and tags each as introduced or pre-existing, then exits non-zero when any are introduced and exits 0 when only pre-existing debt remains.

→ [Diff-aware checks](../tutorials/diff-aware-checks.md) (~8 min)

## 🧬 S7 convention checking

Audit S7 OOP conventions — statically, across the ecosystem, or at runtime.

```mermaid
flowchart TD
    A["/rforge:r:s7-review"] --> B{"scope?"}
    B -- "this package" --> C["STATIC (default)<br/>pure-Python, 5 families"]
    B -- "--eco" --> D["ecosystem sweep<br/>static × every package"]
    B -- "--runtime" --> E["runtime pass (needs R+S7)<br/>dead_generic · validator_not_enforcing<br/>· method_on_missing_class"]
    C --> F["advisory envelope<br/>(looks like / consider)"]
    D --> F
    E --> F
    E -. "R/S7 absent" .-> G["degrades to warn<br/>(static intact, exit 0)"]
```

*In words:* `r:s7-review` branches by scope: the default static pass, `--eco` for an ecosystem sweep, or `--runtime` for a runtime pass; all three produce an advisory envelope, and the runtime pass degrades to a warning with the static results intact if R or S7 is absent.

→ [S7 convention checking](../tutorials/s7-convention-checking.md) (~10 min)

## 🔁 Ecosystem daily loop

The habit: change code with R tools, check the ecosystem with rforge.

```mermaid
flowchart TD
    A["Write code + tests<br/>usethis / devtools (R)"] --> B["/rforge:quick<br/>10s snapshot"]
    B --> C{"Change touches a<br/>shared package?"}
    C -- "no" --> D["devtools::test() (R)"]
    C -- "yes" --> E["/rforge:impact<br/>what breaks?"]
    E --> D
    D --> F["git commit"]
```

*In words:* Write code and tests, take a quick snapshot, run `impact` if the change touches a shared package, then run the tests and commit.

→ [rforge in the R package lifecycle](../tutorials/rforge-in-the-r-lifecycle.md) (~12 min)

## 🎛️ Choosing analysis depth (modes)

One command, four depths — let context pick, or force it with `--mode`.

```mermaid
flowchart TD
    A["/rforge:analyze"] --> B{"What do I need?"}
    B -- "quick sanity check" --> D["default<br/>(no flag, <10s)"]
    B -- "something's broken" --> E["--mode debug<br/>(<2 min)"]
    B -- "it works but feels slow" --> F["--mode optimize<br/>(<3 min)"]
    B -- "shipping to CRAN" --> G["--mode release<br/>(<5 min)"]
```

*In words:* `analyze` runs by default for a quick sanity check, with `--mode debug` when something is broken, `--mode optimize` when it feels slow, and `--mode release` when shipping to CRAN.

→ [Understanding modes](../tutorials/understanding-modes.md) (~5 min)

## 🔗 Ecosystem orchestration

Map → assess → plan, for multi-package changes.

```mermaid
flowchart LR
    A["/rforge:deps<br/>map structure"] --> B["/rforge:impact<br/>blast radius"]
    B --> C{"Severity<br/>acceptable?"}
    C -- "yes" --> D["/rforge:cascade<br/>plan rollout"]
    C -- "reconsider" --> E["redesign as<br/>feature + deprecation"]
    E --> B
    D --> F["execute in<br/>topological order"]
```

*In words:* Map structure with `deps`, assess the blast radius with `impact`, and if the severity is acceptable plan the rollout with `cascade` and execute in topological order; otherwise redesign as a feature plus deprecation and reassess impact.

→ [Ecosystem orchestration](../tutorials/ecosystem-orchestration.md) (~15 min)

## 📦 CRAN release pipeline

Per-package gate → ecosystem rollup → submission order.

```mermaid
flowchart TD
    A["/rforge:docs:check\ndocs vs API audit"] --> B

    subgraph gate["Per-package gate (v2.2.0+, strict by default v2.3.0+)"]
        B["/rforge:r:cran-prep\ndocument→lint→spell→urlcheck→test→coverage\ncheck → check (noSuggests) → check (suggests-only)\nTier 4: description, build-hygiene, docs-consistency\nrevdep · writes cran-comments.md"]
    end

    B --> C{"ready / warn\n/ blocked?"}
    C -- "blocked ❌" --> D["fix blockers\n(loop back)"]
    D --> A
    C -- "ready ✅ or warn 🟡" --> E["/rforge:thorough\necosystem rollup"]
    E --> F["/rforge:release\nCRAN submission order"]
    F --> H["/rforge:r:submit\npre-release + handoff\n(opt: --universe early-access)"]
    H --> G["submit via\nCRAN web form"]
```

*In words:* `docs:check` feeds the per-package `r:cran-prep` gate; a blocked verdict sends you back to fix blockers and rerun, while ready or warn moves on to the `thorough` ecosystem rollup, `release` for submission order, `r:submit` for the pre-release and handoff, and finally the CRAN web form.

→ [CRAN submission with rforge](../tutorials/cran-submission-with-rforge.md) (~15 min, per-package gate)
→ [CRAN release prep](../tutorials/cran-release-prep.md) (~15 min, ecosystem pipeline)

!!! tip "R-universe early-access (v2.7.0+)"
    CRAN review takes days; [R-universe](https://r-universe.dev) rebuilds your package from its GitHub repo within minutes and serves CRAN-like binaries. Run `/rforge:r:submit --universe` to verify your package's R-universe build is green — users can then `install.packages("<pkg>", repos = "https://<owner>.r-universe.dev")` **while** CRAN review runs in parallel. It's **read-only** (R-universe builds on `git push`) and **advisory** — it never blocks or triggers the still-manual CRAN submission.

!!! warning "Strict passes block `ready` (v2.3.0+)"
    As of v2.3.0 the gate runs two Suggests-withholding flavor passes — `check (noSuggests)` and `check (suggests-only)` — **by default**, each with `--run-donttest`, and a strict ERROR blocks the `ready` verdict. A package that was 🟢 `ready` under `--as-cran` can now turn 🔴 once the noSuggests pass catches a `Suggests` package used unconditionally. The Tier 4 stages (`description`, `build-hygiene`, `docs-consistency`, backed by `lib/cranlint.py`) are advisory and never block on their own. Add `--incoming` for the opt-in CRAN-incoming `_R_CHECK_*` pass.

## 📦 Tarball check (v2.17.0+)

Builds a source tarball and runs `rcmdcheck` on it rather than the source
tree — catches artifact leaks (`.quarto/`, `_freeze/`, `.html`, `*_files/`)
that a source-tree check masks.

```mermaid
flowchart TD
    A["/rforge:r:cran-prep"] --> B["Pass 1: dev cycle"]
    B --> C["devtools::build()"]
    C --> D["tar -tzf inspect<br/>(pure-Python tarfile)"]
    D --> E{"Leaked artifacts?"}
    E -- "yes" --> F["surface as advisory<br/>(not blocking)"]
    E -- "no" --> G["rcmdcheck(tarball, --as-cran)"]
    G --> H{"Errors/Warnings/real NOTEs?"}
    H -- "yes" --> I["blocking ❌"]
    H -- "no" --> J["Pass 3: ecosystem → ready ✅"]
    F --> G
```

*In words:* `r:cran-prep` runs the dev cycle, builds the tarball and inspects it; leaked artifacts are surfaced as an advisory, then `rcmdcheck` runs on the tarball, where errors, warnings or real NOTEs block, and otherwise the gate's last pass (labeled "Pass 3: ecosystem" in the diagram) can end with a ready verdict for this package.

→ [Win-builder + tarball-check tutorial](../tutorials/cran-winbuilder-tarball-check.md)

## 🌐 Multi-platform verification (optional)

Async dispatch to win-builder and R-hub before CRAN submission.

```mermaid
flowchart LR
    A["/rforge:r:cran-prep\n--multi-platform"] --> B["/rforge:r:winbuilder\nasync dispatch"]
    A --> C["/rforge:r:rhub\nasync dispatch"]
    B --> D["results emailed\nto DESCRIPTION maintainer"]
    C --> E["results in repo's\nGitHub Actions tab"]
    D --> F["review + address\nany Windows-specific issues"]
    E --> F
    F --> G["submit to CRAN"]
```

*In words:* `r:cran-prep --multi-platform` dispatches `r:winbuilder` and `r:rhub` asynchronously; win-builder results are emailed to the maintainer and R-hub results appear in GitHub Actions, both feeding a review of platform-specific issues before submitting to CRAN.

→ [CRAN submission — multi-platform section](../tutorials/cran-submission-with-rforge.md)

## 📝 Docs audit gate

Check that the docs still describe the API before you build or release.

```mermaid
flowchart LR
    A["/rforge:docs:check"] --> B{"report ends with<br/>INCOMPLETE / NOT AUDITED?"}
    B -- "yes" --> C["fix the unreadable file<br/>or the unclosed call, re-run"]
    C --> A
    B -- "no" --> D{"findings?"}
    D -- "error / warn" --> E["check the call against<br/>man/*.Rd, fix the docs<br/>or allowlist it"]
    E --> A
    D -- "none" --> F["/rforge:r:cran-prep"]
```

*In words:* Run `docs:check`; if the report ends INCOMPLETE or NOT AUDITED, fix the unreadable file or unclosed call and rerun; if it has error or warn findings, check them against `man/*.Rd`, fix the docs or allowlist, and rerun; with no findings, continue to `r:cran-prep`.

→ [Fix a docs:check finding](../tutorials/fix-a-docs-check-finding.md) (~10 min) · [Docs audit guide](../guides/docs-audit.md)

## 🧹 Tidy conventions

A "how tidy am I?" report. Every stage is advisory and never blocks.

```mermaid
flowchart LR
    A["/rforge:r:tidy<br/>read-only report"] --> B{"status ok?"}
    B -- "yes" --> Z["done"]
    B -- "warn" --> C["/rforge:r:tidy --fix<br/>styler + DESCRIPTION rewrite"]
    C --> D["fix the rest by hand:<br/>roxygen tags, NEWS.md"]
    D --> A
```

*In words:* Run the read-only `r:tidy` report; if status is ok you are done, and if it warns, run `r:tidy --fix`, fix the rest by hand (roxygen tags, NEWS.md), and rerun the report.

→ [Tidy a package with r:tidy](../tutorials/tidy-your-package.md) (~10 min)

## 🔗 Dependency reconciliation

Make `DESCRIPTION` match what the code actually uses.

```mermaid
flowchart LR
    A["/rforge:r:deps-sync<br/>report only"] --> B{"missing or<br/>misclassified?"}
    B -- "yes" --> C["/rforge:r:deps-sync --write<br/>applies adds and moves"]
    C --> D["re-run: only advisory<br/>unused entries remain"]
    D --> E["review unused by hand<br/>(may be used dynamically)"]
    B -- "no" --> E
```

*In words:* Run `r:deps-sync` as a report; if entries are missing or misclassified, `--write` applies the adds and moves and a rerun leaves only unused entries, which you review by hand, and with none you skip `--write` and go straight to that review.

→ [Dependency reconciliation](../tutorials/dependency-reconciliation.md) (~6 min)

## 🔚 Session boundary

Start a session with a recap; end it by syncing `.STATUS`.

```mermaid
flowchart LR
    A["/rforge:restore<br/>read-only recap"] --> B["work"]
    B --> C["/rforge:finish<br/>dry run: proposed .STATUS diff"]
    C --> D{"diff looks right?"}
    D -- "yes" --> E["/rforge:finish --write"]
    D -- "no" --> B
```

*In words:* Start with the read-only `restore` recap, do the work, then run `finish` as a dry run showing the proposed `.STATUS` diff; if it looks right run `finish --write`, otherwise go back to work.

→ [Session boundary guide](../guides/session-boundary.md)

## How rforge fits with R's own tools

The boundary in one picture: R tools build a package; rforge orchestrates
the set.

```mermaid
flowchart LR
    subgraph R["R toolchain (per package)"]
        U["usethis::create_package()"]
        D["devtools::document()"]
        T["devtools::test()"]
        K["R CMD check"]
    end
    subgraph RF["rforge (across packages)"]
        DET["/rforge:detect"]
        DEP["/rforge:deps"]
        IMP["/rforge:impact"]
        REL["/rforge:release"]
    end
    R -->|"packages exist on disk"| RF
```

*In words:* The R toolchain (usethis, devtools document and test, R CMD check) works per package, and once the packages exist on disk rforge (detect, deps, impact, release) works across them.

→ [rforge in the R package lifecycle](../tutorials/rforge-in-the-r-lifecycle.md)

## See also

- **[Tutorials](../tutorials/README.md)** — step-by-step versions of every workflow above
- **[REFCARD](../REFCARD.md)** — all {{ rforge.command_count }} commands on one page
- **[Architecture](../architecture.md)** — how the plugin's internals fit together

### Optional site and README stages

The default docs audit remains static. A single-package `--site URL [--ref REF]`
reads its sitemap without crawling or deploying. `--run-examples` executes
partial README coverage and always needs human authorization; the orchestrator
recommends it, including combined site/examples runs. Prefer the terminal when
the wrapper lifetime is unknown; reserve 15 seconds beyond the example budget.
Use `--fail-on warn` to gate completed A2 warnings; either enabled threshold
blocks incomplete stages with exit 2.

!!! success adhd-next "Next step"
    Pick the scenario above and open its tutorial from the [tutorials index](../tutorials/README.md).
