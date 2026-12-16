---
name: rforge:r:cran-status
description: Read CRAN's check results for a package, join flavors to OS and CPU, and diff against a saved baseline
argument-hint: "[--package NAME] [--path DIR] [--baseline [FILE]] [--save-baseline [--accept]] [--fail-on error|none] [--format text|json]"
arguments:
  - name: package
    description: CRAN package name (defaults to Package in DESCRIPTION at --path)
    required: false
    type: string
  - name: path
    description: Package root holding DESCRIPTION (defaults to current directory)
    required: false
    type: string
  - name: baseline
    description: Diff against a saved snapshot; give a FILE, or pass the bare flag for ~/.rforge/cran-status/<package>.json
    required: false
    type: string
  - name: save-baseline
    description: Write the current snapshot after a complete run (the only write this command makes)
    required: false
    type: boolean
    default: false
  - name: accept
    description: With --save-baseline, advance the baseline past a regression (new failing or worsened flavors)
    required: false
    type: boolean
    default: false
  - name: fail-on
    description: "error exits 1 on failing rows or a regression; none never exits 1 (2 and 3 still apply)"
    required: false
    type: string
    default: error
  - name: format
    description: text (default) or json
    required: false
    type: string
    default: text
---

# CRAN Check Status

Read CRAN's public check pages for one package and answer "what is red, on which OS and CPU,
and what changed since I last looked?". Network read only: it never writes to the package repo
and never submits anything. The one file it can write is the baseline snapshot, and only with
`--save-baseline`.

## Usage

```
/rforge:r:cran-status [--package NAME] [--path DIR] [--baseline [FILE]]
                      [--save-baseline [--accept]] [--fail-on error|none] [--format text|json]
```

## Process

```bash
python3 -m lib.cranstatus [--package NAME] [--path DIR] [--baseline [FILE]] \
    [--save-baseline [--accept]] [--fail-on error|none] --format json
```

Run it with `--format json`, then summarize. Make two requests (the package's
`check_results_<pkg>.html` and CRAN's `check_flavors.html`), join each flavor to its OS and CPU,
classify each failing row (`tests`, `install`, `examples`, `vignettes`, `other`, or
`unclassified`), and flag slow builders (`t_check` at least 4 times the fastest flavor of the
same OS type; informational).

A flavor still reporting an older version than CRAN's current one is `not-rechecked`: shown,
counted as pending, and never counted as failing.

## Output Format

```markdown
## CRAN status: {package} {current_version} — {headline_text}
failing {n} / warning {n} / pending {n} / ok {n}

### Failing
- {flavor} — {class} ({check names}) — {OS Info}, {CPU Info} {slow?}

### Warnings (WARN or NOTE)
- {flavor} — {status} ({check names}) — {OS Info}, {CPU Info}

### Not rechecked (stale status)
- {flavor} {old version} {stale status} (current {current_version})

### Changes since baseline
- new-failing / worsened / recovered / version-changed / missing / retired: {flavor}
```

Headline precedence: `INCOMPLETE > NOT-ON-CRAN > FAILING > PENDING > WARNINGS > CLEAN`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Clean, or no regression against the baseline (an unchanged table that still has ERRORs is 0) |
| 1 | Failing rows with no baseline, or a regression against it (`--fail-on none` turns this into 0) |
| 2 | INCOMPLETE: a fetch or parse problem, an unreadable baseline, or a baseline flavor that vanished without CRAN retiring it |
| 3 | The package has no CRAN check page (not on CRAN, or the name is mistyped) |

Warnings and pending rows never change the exit status.

## Baseline rules

- `--baseline` diffs against the saved snapshot; the bare flag uses
  `~/.rforge/cran-status/<package>.json`. No file yet means this run is not a diff.
- `--save-baseline` reads the existing snapshot even without `--baseline`, so a save alone cannot
  overwrite a clean baseline with a regression. An unreadable snapshot is replaced.
- `--save-baseline` writes after a complete, validated run only. It never writes after
  `INCOMPLETE`, `NOT-ON-CRAN` or `PENDING` (rows CRAN has not rechecked have no OK/WARN/ERROR rank,
  so saving them would erase what a later diff compares against; rerun once CRAN finishes), and it does not advance past a regression: the regression keeps
  exiting 1 until you look at it and run `--save-baseline --accept`.
- A baseline flavor that disappears from CRAN's table is `missing` (INCOMPLETE, exit 2, named in
  the report), never `recovered`. It is `retired` only when CRAN's flavors page also dropped it.
- The write is atomic: a crash leaves the old snapshot intact.

## Boundaries

- Network and read-only by default; recommend-only for the orchestrator (it is never auto-run,
  because it reaches the network).
- Fail closed: any row that does not parse makes the whole report INCOMPLETE. Do not report a
  clean result from a page the parser did not understand.
- Quote OS Info and CPU Info from the report; do not guess an OS from a flavor name.

## Related Commands

- `/rforge:r:check` — run R CMD check locally before CRAN sees the change
- `/rforge:r:rhub` — reproduce a platform failure on R-hub
- `/rforge:r:winbuilder` — reproduce a Windows failure
- `/rforge:r:submit` — pre-release and CRAN submission handoff
