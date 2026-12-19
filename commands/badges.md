---
name: rforge:badges
description: Audit README badges or the ecosystem dashboard and preview reviewed edits
argument-hint: "[path] [--eco] [--live] [--sync [--write]]"
arguments:
  - name: path
    description: Package or ecosystem root (defaults to the current directory)
    required: false
    type: string
  - name: eco
    description: Audit manifest members and target only the mediationverse dashboard for edits
    required: false
    type: boolean
    default: false
  - name: live
    description: Consult public CRAN, R-universe, GitHub and applicable Codecov evidence
    required: false
    type: boolean
    default: false
  - name: sync
    description: Preview badge edits
    required: false
    type: boolean
    default: false
  - name: write
    description: Apply the confirmed preview with --sync
    required: false
    type: boolean
    default: false
---

# /rforge:badges

## Usage

```bash
/rforge:badges [path] [--eco] [--live] [--sync [--write]]
```

Default to one package offline. With `--eco`, use the ecosystem root
containing .rforge.yaml and a manifest. Only mediationverse/STATUS.md
can change in this mode. Use `--live` only on request. Report observation
times and sources. Distinguish empty histories, manual or PR triggers,
inactive coverage and stale results from unavailable evidence. Never infer a passing
build from a branch badge or registry membership. Respect PR target branches.
Show coverage only for declared badges with a local Codecov upload workflow
on production pushes. Keep live findings separate from preview decisions.
Review the dashboard table (Install and cite, Health and the hub-only dev
column) and the workflow links under Quick Links → GitHub Actions. Point out
any legacy repository statuses the migration would remove. Packages follow
the 2026-12-18 standard badge set: two labeled rows, identical in the README
and the `_pkgdown.yml` sidebar, with no R-hub badges. Report `standard`,
`missing`, `sidebar`, `rhub` and `layout` findings; sync never adds a badge.

Resolve the requested root before changing directories. From the plugin root run
`python3 -m lib.badges --path "<absolute root>"` with the requested
flags. Reject standalone `--write`. Report the source, findings and any diff.
An offline audit cannot establish publication, build success or coverage.

For `--sync --write`, use an interactive terminal. Show the actual pending
diff and wait for explicit approval before entering `yes`. Never pipe an
automatic answer. If interactive input is unavailable, show the preview
and give the user the exact command. Exit 2 means blocked or incomplete.
Report any `render-required` instructions without executing README code.
Never commit, push, render or edit any file beyond the reviewed target.
