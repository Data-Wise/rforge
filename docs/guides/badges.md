# Check README badges

3 minutes · Package or ecosystem · Offline by default

!!! tip "TL;DR (30 seconds)"
    Run `/rforge:badges` at the package root. Add `--sync` to inspect
    the diff. Only `--sync --write` asks to apply it.

## The standard badge set

Since 2026-12-18 every package shows one identical set in two labeled rows,
in the README, the pkgdown sidebar and the hub dashboard:

```markdown
<!-- badges: start -->
**Install and cite:**
[![CRAN version](...)](...)
...
[![Downloads](...)](...)<br>
**Health:**
[![Lifecycle](...)](...)
...
<!-- badges: end -->
```

**Install and cite** holds CRAN version, r-universe version, GitHub release,
paper, license and monthly downloads. **Health** holds lifecycle, repository
status, CRAN checks, R-CMD-check, Codecov, website and commits since release.
A badge appears only where it applies: CRAN badges for CRAN packages, Codecov
once coverage runs in CI. The `<br>` keeps both rows in one paragraph, so a
release-mode pkgdown site hides the whole block and the sidebar shows it.

For a README in this layout, the audit reports:

- `standard` when a badge sits in the wrong row or out of order;
- `missing` when an applicable badge is absent (sync never adds one);
- `sidebar` when the `package-badges` paragraphs in `_pkgdown.yml` differ
  from the README rows, or are missing;
- `rhub` for any R-hub badge, which sync removes.

A README without the labeled rows gets one `layout` note instead.

## Pin a build badge

```bash
/rforge:badges
/rforge:badges --sync
/rforge:badges --sync --write
```

For example, missingmed has a workflow named R-CMD-check in `check.yml`.
Its push filter includes main. The preview changes the image suffix
from `check.yml/badge.svg` to `check.yml/badge.svg?branch=main`.
Check the destination and branch before typing `yes`. Repeating the preview
should produce no diff.

## What the check can establish

The audit uses DESCRIPTION, the local ecosystem manifest when available, and workflow files. It checks linked Markdown badges on individual header lines. It can pin native and Shields workflow badges with explicit push branch lists containing main or master.

Review other triggers manually. A branch pin cannot establish that a build passed. Publication, registration and coverage remain unverified offline.

Sync collects adjacent recognized badges into the managed block, preserves custom badges and repository status, and removes R-hub badges. In the labeled layout it reports a missing R-CMD-check badge instead of inserting one. Resolve duplicate or conflicting badges before applying changes. Put notes and links on separate lines from badges.

Balanced parentheses in URLs such as `pmed()` are fine. Keep the badge block above the first section heading, including headings underlined with dashes. Sync skips YAML metadata and fenced or indented examples, including fences that start on a list item. If the README starts with `---`, use a clear YAML key and closing delimiter.

Sync rejects ambiguous opening rules and backslash escapes in badge URLs. Use percent encoding for literal escapes.

!!! warning "When edits are blocked"
    Use a feature branch with a clean, tracked README at the Git root.
    Resolve ambiguous sources, malformed markers or unsafe paths first.
    If the reviewed inputs change, preview again.

## Generated READMEs

A generation notice in README.md selects README.qmd or README.Rmd. For
probmed, preserve both the stable core and experimental estimands. If
`render-required` appears, review the package's render instructions. Run
the render separately and repeat the audit to compare the badge rows.
Matching badges alone cannot verify the rest of the rendered page.

## Review an ecosystem

Run these from the directory whose `.rforge.yaml` points to the ecosystem
manifest. Member paths are relative to the manifest file.

```bash
/rforge:badges --eco
/rforge:badges --eco --sync
/rforge:badges --eco --live
```

Review the diff before adding `--write` to the preview. In mediationverse/STATUS.md,
sync converts the legacy overview or the earlier two tables into one table:
**Install and cite** and **Health** repeat each package's README rows, and
**dev** shows the dev-branch check, which only the hub carries. A package
whose README predates the labeled rows gets the same set built from its
evidence.

Migration stops for an unfamiliar table header, handwritten notes in a legacy row, or dashboard markers and tables in fenced examples. Move notes outside the table before retrying, including links next to package names or badges. Each legacy row must start with a pipe in the first column. Keep links separate from badge markup.

Only standalone marker lines delimit the dashboard. Inline examples can stay in the surrounding text. Sync preserves up to three leading spaces and any trailing spaces on the Quick Links and GitHub Actions headings.

Keep notes outside `<!-- rforge:badges start -->` and `<!-- rforge:badges end -->`. Sync also updates the package workflow bullets under **Quick Links → GitHub Actions** in their existing order. Keep notes separate from these bullets. If both headings are absent, sync adds the links after the table.

Sync leaves all member READMEs alone. Space-separated badges can be audited together. Give each badge its own line before requesting a package edit.

On the first migration, only repository statuses declared in package READMEs
carry over. Review any status that appears only in the old table before
accepting its removal. On later syncs, the README takes precedence and the
marked table supplies the status if the README has none.

**Site build** opens the pkgdown workflow. Sync removes earlier **R-hub
history** links. A dash means no eligible badge was found.

Coverage needs a Codecov badge in the README or existing dashboard and a local workflow that lists the production branch under `push.branches` and uses `codecov/codecov-action`. The image is pinned to that branch. A manual upload alone does not qualify.

The check reads standard two-space workflow indentation and excludes manual-only jobs and steps. Complex conditions can cause a qualifying upload to be omitted. This static check cannot confirm that an upload ran or succeeded.

Use `--live` to check the declared coverage sources, including those omitted from the preview. Check the live report for current results. The table stays stable across network outages and CI runs.

## Verify live evidence

Use `--live` for a single package or add `--eco` for the whole registry.
This sends package and repository names to public services. The report
includes UTC observation times and source URLs.

- CRAN check results are compared with recorded publication status.
- R-universe platform builds can disagree. Review the JSON platform rows.
- GitHub push runs must cover the requested branch HEAD. A stale result
  cannot establish current success. Manual R-hub runs have separate dates.
  A confirmed empty run history is `no-runs`.
- The dashboard reads the local check workflow for each branch. For example,
  probmed allows manual runs and pull requests targeting main. Its Health
  row shows **main: PR/manual** (`pr-manual`) and the dev column shows
  **Manual only** (`manual-only`).
  Neither label claims that a commit passed. The parser recognizes literal
  branch lists in standard block-style triggers. Unsupported PR filters such
  as `branches-ignore` cannot establish PR eligibility.
- Codecov coverage is `stale` when the reported commit differs from the
  production branch tip. An empty branch history and an explicit
  `active: false` from Codecov mean `inactive`. Both states raise warnings.
  Live results never add or remove coverage badges from the preview.

Unknown evidence makes verification incomplete. Review the sources before
changing any declarations. Harness review includes only offline badge advice
and keeps its existing exit thresholds.

## Automation

From the rforge checkout, use the Python CLI for structured diagnostics.

```bash
python3 -m lib.badges --path /path/to/package --format json --fail-on error
```

The default threshold is `none`. Choose `error` or `warn` to exit 1 at
that severity or higher. Exit 2 indicates a blocked or incomplete operation.

`/rforge:docs:check --standard` runs the same offline audit and reports its findings under
`standard-badge`; see the [site standard guide](site-standard.md).

!!! success adhd-next "Next step"
    Review the [command reference](../commands.md#rforgebadges), then run `/rforge:badges` at a package root.
