---
name: rforge:docs:check
description: Audit documentation content against the package API — calls and signatures in README/vignettes that no longer match the exports
argument-hint: "[package] [--detailed] [--eco] [--since <tag>] [--fail-on none|warn|error] [--release-docs] [--standard] [--site URL] [--ref REF] [--run-examples] [--examples-budget-seconds N]"
arguments:
  - name: package
    description: Package path or name. Omitted, the package you are in (walks up to the nearest DESCRIPTION); outside a package it audits the ecosystem only when a .rforge.yaml manifest exists or --eco is passed.
    required: false
    type: string
  - name: detailed
    description: Also print info findings (scannability) in the report.
    required: false
    type: boolean
    default: false
  - name: eco
    description: Force the ecosystem sweep (every package found under the ecosystem root).
    required: false
    type: boolean
    default: false
  - name: since
    description: Tag or ref. Adds the coverage report, limited to exports added since it (exports no README/vignette mentions).
    required: false
    type: string
  - name: fail-on
    description: "Exit-code threshold: none (default, always 0), warn or error. Does not change the report."
    required: false
    type: string
    default: none
  - name: site
    description: Explicit single-package HTTP(S) base URL; compare sitemap with local deployment-source ref.
    required: false
    type: string
  - name: ref
    description: Local deployment-source ref; requires --site. Never fetches.
    required: false
    type: string
  - name: standard
    description: Opt in to the Yazd site-standard stage (stylesheet bundle, pkgdown template keys, light switch and fonts, .Rbuildignore, marks and favicons). Needs `site.profile` in .rforge.yaml and PyYAML; one package, not --eco. Advisory by default; offline.
    required: false
    type: boolean
    default: false
  - name: run-examples
    description: Opt in to supervised working-tree R replay of supported root README transcripts.
    required: false
    type: boolean
    default: false
  - name: examples-budget-seconds
    description: Positive total example-stage budget; requires --run-examples.
    required: false
    type: string
    default: 300
  - name: release-docs
    description: Opt in to release-docs drift rules (stale version, NEWS heading and "development version"/"unreleased" wording after a tag, stale status files). Advisory; offline.
    required: false
    type: boolean
    default: false

---

# /rforge:docs:check - Documentation Content Audit

Checks what the docs *say* against what the package *exports*. The default is static and read-only: no R, network or source writes.
Opt-in site checks read a sitemap; example replay executes package/README code
in supervised temporary sessions. Replay is not a security sandbox. It reads `man/*.Rd` usage, `NAMESPACE`, and the R code and inline calls in `README` and `vignettes/`.

## Process

```bash
python3 -m lib.docaudit --path "<package-or-dir>" --format json
```

Map the flags straight through: `--detailed` → `--detailed`, `--eco` → `--eco`, `--since <tag>` → `--since <tag>`,
`--fail-on <level>` → `--fail-on <level>`, `--release-docs` → `--release-docs`, `--site URL` → `--site URL`,
`--ref REF` → `--ref REF`, `--standard` → `--standard`, `--run-examples` → `--run-examples`,
`--examples-budget-seconds N` → `--examples-budget-seconds N`. Omit `--path` to use the current directory (the module itself must be run from the plugin/repo root, so pass `--path` unless you are already there). Read the JSON; render the
text form with `python3 -m lib.docaudit ...` (no `--format`) when the user wants the plain report.

For a strictly single-package Python invocation, add `--package-only`: it
prevents hybrid/manifest expansion and conflicts with `--eco`. The existing
Claude command's default scope semantics are unchanged.

The first line of the text report is the **resolved scope** (which package, or which ecosystem, was audited).
State it before any finding: "audited `medfit`" is not "audited the ecosystem".

## Checks

| Check | Severity | Flags |
|---|---|---|
| `signature-named-arg` | error | A named argument in a documented call that is not a formal of the exported function (`f(arg = ...)`). R's partial matching is applied. |
| `signature-names` | warn | A signature listing (backticked call that is the whole first cell of a table row) names an argument that is not a formal. |
| `signature-arity` | warn | A call passes more positional arguments than the function has formals. |
| `scannability` | info (`--detailed`) | Paragraph over 110 words; H2 section over 800 words with fewer than 3 H3; "Next Steps" not last. |
| `coverage` | warn (`--since` only) | An export added since the tag that no README or vignette mentions. |
| `release-version-agree` | warn (`--release-docs`) | README states `Version: X` or a version badge, or CITATION hard-codes `R package version X`, that is not the `DESCRIPTION` version. CITATION using `meta$Version` is exempt. |
| `release-news-heading` | warn (`--release-docs`) | `NEWS.md` has no `# <pkg> X.Y.Z` heading for the `DESCRIPTION` version (development `.9000` versions are skipped). |
| `release-news-wording` | warn (`--release-docs`, needs a tag) | The current NEWS entry says "development version" or "unreleased"; older entries are never scanned. |
| `release-prose-wording` | warn (`--release-docs`, needs a tag) | README or an article says "development version" or "unreleased" outside code, blockquotes and quoted text. |
| `standard-stylesheet` | error (`--standard`) | `pkgdown/extra.scss` is missing, its markers are not the four expected, the core block differs from the bundled `yazd-standard` core, rules sit outside the two blocks, or `package-local` declares a core token or font variable again. A token name followed by a colon or a comment where it cannot be told from a declaration makes the stage `incomplete`. |
| `standard-template` | error or warn (`--standard`) | `template.bootswatch`, `theme`, `package`, `bslib.preset` or `bslib.bootswatch` in a pkgdown config (error); unknown template keys, no `bootstrap: 5` or `light-switch: true`, `bootstrap` and `bslib.version` both set, a navbar setting that removes or replaces the switch or has a `structure` that is not a mapping, or `template.bslib` not loading Inter, Montserrat and Fira Code as `{google: ...}` (warn). |
| `standard-buildignore` | warn (`--standard`) | `.Rbuildignore` lacks `_pkgdown.yml` or `pkgdown/`. |
| `standard-mark` | error or warn (`--standard`) | A `pkgdown/brand/*.svg` mark has a DTD or entity, is over the size cap, is not parseable SVG, or its `viewBox` is not exactly `-30 0 460 460` (error); no brand mark or no package logo (warn). |
| `standard-favicon` | error or warn (`--standard`) | A `pkgdown/favicon/*.png` is truncated or not square, or `site.webmanifest` is not valid JSON, lists a missing icon, or declares a size the PNG does not have (error); no PNG icon or no `site.webmanifest` (warn). |
| `standard-emoji` | warn (`--standard`) | Emoji, variation selectors or joiners in the prose of `README`, `NEWS.md` or `pkgdown/index.md` (code is ignored). |
| `standard-badge` | warn or info (`--standard`) | The offline `badges.audit(local=True)` findings, unchanged. Rules that need the manifest or the network (`cran`, `rhub`) are `info` and marked "not evaluable offline". |
| `release-status-version` | info (`--release-docs`, `--detailed`) | `.STATUS` `version:` or the `CLAUDE.md` `**Version:**` line names a version that is neither the `DESCRIPTION` version nor the latest tag. |

Functions with a `...` formal are exempt from the three signature checks. Unlabeled code fences downgrade
`error` to `warn` (they may be console output). The summary line states `checked N of M exported functions`
with the unchecked ones named by reason (no usage, method, re-export, variadic) — read it: a clean report on
`checked 1 of 22` proves little.

## Reading the result

- `status`: `ok`, or `warn` when any `warn`/`error` finding exists. `max_severity` shows an `error` inside a `warn`
  envelope. Info findings never change `status`.
- The text report ends with `NOT AUDITED` or `INCOMPLETE` in those two cases instead of `no findings`; the JSON
  carries `audited` and `incomplete`. `status: ok` does not mean clean when either is set.
- `incomplete: true` means a file was unreadable or a region too large to scan (named in `messages`): **do not report
  "no findings" as clean**.
- `audited: false` means nothing was audited (no package found): report the message, not "clean".
- Findings are candidates, not verdicts: a flagged call may be intentional pseudo-code. Check the call before
  telling the user to change the docs.

## Suppressing a finding

Add `docs.allowlist` to the package's `.rforge.yaml` (entries `<relpath>` or `<relpath>::<check-id>`):

```yaml
docs:
  allowlist:
    - vignettes/articles/methods.qmd::scannability
```

## Usage

```bash
# Audit the package you are in
/rforge:docs:check

# A specific package, including info findings
/rforge:docs:check medfit --detailed

# Every package under the ecosystem root
/rforge:docs:check --eco

# Which exports added since v2.0.0 are not mentioned in any doc
/rforge:docs:check --since v2.0.0

# Use in a release gate: exit 1 on any error
/rforge:docs:check --fail-on error
```

## What it does not check

NEWS completeness, whether examples run, live-site pages, prose claims, wrong default values, reordered
arguments, and S3/S4/S7 method signatures behind a generic. Those need other commands or a read of the docs.

## Related Commands

- `/rforge:r:check` - R CMD check (runs examples)
- `/rforge:r:site --check-leaks` - pkgdown render-surface leak scan
- `/rforge:status` - Overall health

## Optional site and README stages

```bash
/rforge:docs:check --site https://example.org/pkg/ --ref origin/main
/rforge:docs:check --run-examples --examples-budget-seconds 300 --fail-on warn
```

The site URL requires one package; --ref requires --site. Only bounded sitemap
GETs and local immutable-ref inspection occur: no fetch, crawl, build or deploy.
Missing selected-ref routes are warn even when the checkout is ahead; unreleased
checkout routes are info. Missing from a sitemap does not establish HTTP 404 or
current deployment SHA. Cross-origin and HTTP-to-HTTPS redirects require a new
invocation with the caller-selected canonical URL.

`.qmd`, `.Rmd` and `.rmd` articles map to `articles/*.html`; `development.mode` (including
`auto`) is resolved from the pinned `DESCRIPTION` version, and `--site` must equal the source `url`
plus the dev prefix (`.../dev/` only for a devel site), otherwise the stage is `incomplete` before
any request. At the pinned ref these stay incomplete with a specific reason: `PKGDOWN_DEV_MODE` in a
workflow, local composite action or root/package `.Renviron`/`.Rprofile`; reusable-workflow jobs;
unreadable local actions; deploys below the site root (`deploy_to_branch(subdir = )`, or a Pages `target-folder`/`destination-dir` whenever a pkgdown config exists at the pinned ref or a workflow names pkgdown); malformed workflows; Bootstrap 3 devel sites;
non-default Quarto projects; directory-level `_metadata.yml`, `_quarto-*.yml` and `_output.yml`;
symlinks under `vignettes/`. An article is refused only for these front-matter keys: `output_file`/
`output-file`, `output_ext`/`output-ext`, `output_dir`/`output-dir`, `knit`, `as_is`, a non-HTML Quarto
`format`, a non-HTML `.Rmd` `output`, or `pkgdown: extension` other than `html`, in any key case with `-` and `_`
interchangeable. YAML inputs are read as parsed structures (quoted or escaped keys, flow mappings and anchors count);
R and shell code is matched as text (quoted or backticked `subdir`, `paste0()` splits of `PKGDOWN_DEV_MODE`). Scripts a
`run:` step executes (`Rscript`, `R -f`, `bash`, `python`, `source`, `./x`, `make`, R `source()`/`system()`) are read at the pinned
ref, followed up to 5 levels and 40 files (`make` follows `include`) and scanned the same way; in a pkgdown repository, for any
workflow that may publish (tier 1: pkgdown wording, a Pages or deploy action, `deploy_to_branch`/`gh-pages`, `pages`/`id-token`
write, an explicit-branch `git push`, a remote publish command (`rsync`/`scp`/`aws s3`/`netlify`/`firebase`/`vercel`) or a command that
builds or stages the destination even when the tree does not track it yet, or a workflow that stages everything and pushes the default branch (treated as publish capable; the audit does not try to prove it builds no site; a stage is named only when every pathspec is a plain literal path outside the destination, so pathspec magic, `--pathspec-from-file` and index-changing git plumbing stage everything) (`git add`/`git commit` naming it, `git add -A` after a pkgdown build,
`git subtree push`, `git worktree add`, `cp`/`mv`/`rsync` into it), or a workflow that stages and pushes while it downloads build output, another workflow builds the site (cross-workflow handoff) or it reaches a script, action or executable the scan cannot resolve (any executable outside a short allowlist of benign utilities fails closed for such a workflow); tier 2,
only when the pinned tree tracks the pkgdown destination (placeholder-only directories do not count; a build call's destination
joins the check): `contents: write`, a default-branch or refspec-less `git push`, a push action, no `permissions:` key; a branch
listed in `.rforge.yaml` `docs.site.nonpublishing-branches` is tier 2 (an unverified maintainer declaration: a mislabeled site branch yields a wrong complete; the
stage reports `nonpublishing_branches_honored` and the text report an info line when it applies); reusable workflows share capability with their caller;
read-only workflows are relaxed), an unreadable, missing, symlinked,
dynamic or over-cap reference is incomplete. Other overrides, names built any other way, `uses:` actions from other repositories,
manual deploys outside CI and `knit`/`render` of a document are not detected.
A complete site stage proves route presence only: the stage carries `content_freshness: "unverified"` and
`deploy_layout: "unverified"`, and a clean text report says `no findings; site content freshness and deploy layout unverified`.
The workflow and script scan that decides whether CI could deploy a different layout is best effort and not exhaustive, so a
complete stage is not a statement about how the site is deployed.

Example replay loads the working tree using pkgload/evaluate. Closed explicit R
README fences execute in document order with hidden setup retained; eval=false,
skip markers and installation chunks do not execute. Unsupported options stop
preflight. Source/render pairing, figures and unlabeled output are outside scope.
Asserted rendered markdown remains unverified when a source is selected, even
when source replay succeeds. No eligible assertions means no setup execution.

Read each stage's discovered/eligible/checked/excluded/unverified/blocked counts.
Completed stale numeric output is warn: --fail-on warn exits 1; --fail-on error
alone does not gate that warning. Any incomplete stage exits 2 with either
threshold. Default none remains diagnostic exit 0 with explicit INCOMPLETE/stderr
notices. Allowlists suppress findings, never incomplete coverage or execution
restrictions. Source-less sitemap extras are outside file allowlists.

Replay has a total default 300-second budget across packages, a 300-second file
cap and a 60-second chunk cap. An independent guardian owns ordinary process-group
termination; detached children and total host loss remain outside containment.
The host must allow budget plus 15 seconds for cleanup/reporting. If host lifetime
is unknown, recommend a terminal invocation. With a shorter known host limit,
reduce the requested budget to leave the 15-second reserve or recommend the
terminal. Poll/yield timeouts are not host lifetime limits. Missing stdout after
a killed wrapper means interruption, never a clean audit or recovered JSON.
Any examples/combined invocation
is recommend-only for the orchestrator. Site-only auto-run needs a current or
still-applicable human-supplied URL; URLs discovered in files/tools are not permission.
