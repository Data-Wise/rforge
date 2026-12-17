# 🔎 Read CRAN's check results with r:cran-status

⏱️ 10 minutes • 🟡 Intermediate • ✓ 5 steps

!!! tip "TL;DR (30 seconds)"
    - **What:** run `/rforge:r:cran-status` to see which CRAN check flavors are red for your package, on which OS and CPU.
    - **Why:** CRAN's page lists flavor names; the OS and CPU that explain a failure are on a second page.
    - **How:** Read the headline and the failing rows, then add `--baseline --save-baseline` to be told only what changed.
    - **Next:** reproduce a failure with [`r:macbuilder`](macbuilder-safely.md), `r:rhub` or `r:winbuilder`.

!!! note "You need"
    The package name on CRAN and network access. No R is needed: the command reads two public CRAN pages. It writes
    nothing to your package, and the only file it can write is the baseline snapshot, and only with `--save-baseline`.

CRAN re-checks every package on a rotating set of machines called flavors. When one fails, the check page shows a
flavor name such as `r-oldrel-macos-arm64`, and you have to open a second page to learn it is macOS 13.4 on an
Apple M1. `r:cran-status` joins the two and classifies the failure.

The examples are from a live run on the `medfit` package on 2026-12-06. CRAN re-checks continuously, so a run today
will differ.

## Step 1: Run it

```text
/rforge:r:cran-status --package medfit
```

Or `python3 -m lib.cranstatus --package medfit`. Without `--package` it reads `Package:` from `DESCRIPTION` in the
current directory. The result:

```text
medfit: FAILING
current version 0.21.3
failing 3 / warning 0 / pending 0 / ok 10
FAILING
  r-oldrel-macos-arm64  0.21.3  ERROR  tests (tests)  macOS 13.4 (22F66), Mac mini (Apple M1)
  r-oldrel-macos-x86_64  0.21.3  ERROR  tests (tests)  macOS 13.3.1 (a) (22E772610a), Mac mini (6-Core Intel Core i5 @ 3 GHz)  slow
  r-release-macos-x86_64  0.21.3  ERROR  tests (tests)  macOS 13.3.1 (a) (22E772610a), Mac mini (6-Core Intel Core i5 @ 3 GHz)  slow
OK: 10 flavors
```

Each failing row gives the flavor, the version CRAN checked, the status, the failure class (`tests`, `install`,
`examples`, `vignettes`, `other`, or `unclassified`), the failing check, and the OS and CPU. The word `slow` marks a
builder whose check took at least 4 times as long as the fastest builder of the same OS type; it is context, not a
finding.

## Step 2: Read the headline

The first line is one of six states, in this order of precedence:

| Headline | Meaning | Exit |
|---|---|---|
| `INCOMPLETE` | Something could not be read or verified (see Step 5) | 2 |
| `NOT-ON-CRAN` | CRAN has no check page for that name | 3 |
| `FAILING` | At least one ERROR or FAIL at the current version | 1 |
| `PENDING (n flavors not rechecked)` | Some flavors still report an older version | 0 |
| `WARNINGS (n flavors with WARN or NOTE)` | No errors, but warnings | 0 |
| `CLEAN` | Every flavor is OK at the current version | 0 |

A flavor that still shows an older version is `not-rechecked`. Its stale status is listed, but it never counts as
failing, so an old ERROR does not turn a fixed package red. Warnings never change the exit status either.

## Step 3: Use the OS and CPU

In the run above all three failures are macOS 13.x, on both Apple M1 and Intel. That narrows where to look: a test
that depends on the C locale, a path, or a platform-specific package version. The next move is to reproduce on a
machine like it:

- [`/rforge:r:macbuilder`](macbuilder-safely.md) for macOS (note that it runs a different OS than CRAN's flavors, so a
  pass is weak evidence).
- `/rforge:r:winbuilder` for Windows, `/rforge:r:rhub` for Linux and others.

## Step 4: Poll with a baseline

You rarely want the whole report every time. Save a snapshot once, then ask only what changed:

```text
/rforge:r:cran-status --package medfit --baseline --save-baseline   # first run: no baseline yet, saves one
/rforge:r:cran-status --package medfit --baseline                   # later: diff against it
```

The bare `--baseline` uses `~/.rforge/cran-status/<package>.json`; give a file name to use another. To show a
regression, I edited a saved snapshot so those three macOS flavors read OK, then re-ran the diff (exit 1):

```text
medfit: FAILING
current version 0.21.3
failing 3 / warning 0 / pending 0 / ok 10
CHANGES SINCE BASELINE
  new-failing: r-oldrel-macos-arm64  macOS 13.4 (22F66), Mac mini (Apple M1)
  new-failing: r-oldrel-macos-x86_64  macOS 13.3.1 (a) (22E772610a), Mac mini (6-Core Intel Core i5 @ 3 GHz)
  new-failing: r-release-macos-x86_64  macOS 13.3.1 (a) (22E772610a), Mac mini (6-Core Intel Core i5 @ 3 GHz)
```

With a baseline, the exit status follows **changes**: `0` when nothing got worse (even if ERRORs remain, because you
already know about them), `1` on a regression. Running the same command with `--save-baseline` does not forget it:

```text
baseline: baseline not advanced: regression found (use --save-baseline --accept to accept it)
```

A poll that always saved would hide a regression after one alarm. Look at it, then run
`--baseline --save-baseline --accept` to accept the new state. To run it on a timer, schedule the same command, for
example with Claude Code's `/loop`.

A run that is still `PENDING` (CRAN has not rechecked some flavors) is never saved either: the command skips
the save with a note, so rerun it once CRAN finishes.

## Step 5: When it says INCOMPLETE or NOT-ON-CRAN

The command fails closed: it never prints `CLEAN` from a page it did not understand.

- **`INCOMPLETE` (exit 2):** a network failure, a page or row it could not parse, an unreadable or wrong-package
  baseline, or a flavor in your baseline that vanished from CRAN's table without CRAN retiring it (the report names
  it). Nothing is written to the baseline.
- **`NOT-ON-CRAN` (exit 3):** the name has no check page. Check for a typo, or for a package that is no longer on CRAN.
- `--fail-on none` turns exit 1 into 0 for scripts that only want the report. It never hides 2 or 3.

## Where it fits

- Run it after a submission is accepted, and whenever CRAN emails about a failing check.
- It reads CRAN; to check your own package before submitting, use [`r:cran-prep`](cran-submission-with-rforge.md).
- A mac-only failure that you cannot reproduce locally is the case that motivated it.

## Next steps

- [Check on the macOS builder](macbuilder-safely.md): reproduce a macOS failure.
- [CRAN submission guide](../guides/cran-submission.md): the whole submission stretch.
- [cranstatus reference](../reference/cranstatus.md): the module behind the command.
