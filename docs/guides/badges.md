# Check README badges

3 minutes · One R package · Offline

!!! tip "TL;DR (30 seconds)"
    Run `/rforge:badges` at the package root. Add `--sync` to inspect
    the diff. Only `--sync --write` asks to apply it.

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

The audit uses DESCRIPTION, the local ecosystem manifest when available,
and workflow files. It checks linked Markdown badges on individual header
lines. It can pin native and Shields workflow badges with explicit
push branch lists containing main or master. Review other triggers manually.
A branch pin cannot establish that a build passed. Publication, registration
and coverage remain unverified offline.

Sync collects adjacent recognized badges into the managed block, preserves
custom badges and removes repository status and manual R-hub badges from
the package header. Review these removals. Dashboard edits are outside this
command. Resolve duplicate or conflicting badges before applying changes.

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

## Automation

From the rforge checkout, use the Python CLI for structured diagnostics.

```bash
python3 -m lib.badges --path /path/to/package --format json --fail-on error
```

The default threshold is `none`. Choose `error` or `warn` to exit 1 at
that severity or higher. Exit 2 indicates a blocked or incomplete operation.

**Next step** — [Review the command reference](../commands.md#rforgebadges).
