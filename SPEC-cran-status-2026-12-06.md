# SPEC: `/rforge:r:cran-status` reads CRAN's check results and diffs them (#160)

**Status:** proposed, awaiting approval. **Date:** 2026-12-06. **Issue:** #160 (related: #73, #161).
**Version label:** V1. **Engine:** new public module `lib/cranstatus.py` (pure stdlib, like `lib/runiverse.py`).

## Objective

After a CRAN submission the package's check page is the only evidence of what CRAN's machines think. Reading it by hand
hides the pattern: on 2026-12-06 medfit 0.21.3 showed 3 ERROR rows out of 13, all macOS, all one failing test
(`test-sem-product-token.R:162`), while the arm64 release flavor on macOS 15 was OK. The cause only shows once rows are
joined to the flavor's OS and CPU (macOS 13.3.1 Intel, macOS 13.4 M1 versus macOS 15.7.1 M3). The command prints that
view in one run, and says what changed since the last look.

Success: one read-only command answers "which flavors fail, on what OS, why, and is that new?" with no hand polling.

## Verified facts (checked 2026-12-06, not assumed)

| Fact | Evidence |
|---|---|
| `tools::CRAN_check_results()` works and returns `Flavor, Package, Version, Priority, Maintainer, Status, Flags, T_install, T_check, T_total` | ran it; medfit rows match the web page |
| That table has **no OS, CPU or log URL**. `tools::CRAN_check_flavors` does **not** exist in the R here | `names()` output; "not an exported object" error |
| `CRAN_check_details()` has `Package, Version, Flavor, Check, Status, Output, Flags, Maintainer`; OK rows have empty `Output` | ran it; 13 rows for medfit |
| Each call downloads the whole-CRAN table: `check_results.rds` is 10.97 MB | `Content-Length` header |
| The per-package page `check_results_<pkg>.html` (42 KB) carries status, version, times, a log link per flavor, and an inline "Check Details" block with `Check:`/`Result:` and the test output | fetched and parsed |
| `check_flavors.html` carries OS Info, CPU Info, Compilers, `LC_CTYPE` per flavor | fetched; mac rows read correctly |
| Log URL shape: `https://www.R-project.org/nosvn/R.check/<flavor>/<pkg>-00check.html` | link targets on the package page |

So the issue's "no scraping" holds for the status table only; the OS join needs the flavors HTML page either way.

## Scope

A read-only, network-reading command. It prints, diffs, classifies and optionally saves a baseline. It never writes to
the package repo and never submits anything. Not auto-run by the orchestrator (a network read: recommend-only, like
`r:winbuilder`/`r:rhub`). The orchestrator's authorized read exceptions (`lib.runiverse` is one) are named in
`agents/orchestrator.md`; whether this command joins that list is a plan-phase decision, default no.

**Out of scope (deferred):** `r:macbuilder` (#161); the submission state file (#73; the baseline file here is a separate
format, designed so #73 can adopt it later); following each flavor's full `-00check.html` log; CRAN "Additional issues"
(valgrind, ASAN) rows; an in-process poller or daemon (see Open Question 3); notifications.

## Interface

```
/rforge:r:cran-status [--package NAME] [--path PATH] [--baseline [FILE]] [--save-baseline [--accept]] [--fail-on error|none] [--format text|json]
python3 -m lib.cranstatus [same flags]
```

- `package` defaults to `Package:` in `DESCRIPTION` at `--path` (default cwd). A name that is not on CRAN (HTTP 404) is
  reported as `NOT-ON-CRAN` with exit `3` (grill D5), distinct from a network failure (`INCOMPLETE`, exit `2`).
- `--baseline FILE` diffs against a saved snapshot; `--save-baseline` writes the current snapshot (default
  `~/.rforge/cran-status/<package>.json`, the directory `lib.changed` already uses). Writes happen **only** with
  `--save-baseline`. **Grill D4:** a run that finds `new-failing` or `worsened` rows does **not** advance the baseline
  (it says so); `--save-baseline --accept` advances it on purpose, so a regression keeps exiting `1` on every poll until
  accepted.
- **As built:** `--baseline` takes an optional `FILE`; the bare flag uses the default path. `--accept` is a parser error
  without `--save-baseline`. `--fail-on none` turns exit `1` into `0` only (the facade does it; `_crandiff.exit_code`
  applies `fail_on` without a baseline); it never hides `2` or `3`. The package is `--package`, not a positional.
- JSON is the stable machine form; text is the default and is ADHD-shaped: failing rows first, one line each.

## Data model and rules

One row per flavor: `flavor, version, status, flags, t_install, t_check, t_total, os_info, cpu_info, lc_ctype, log_url,
failing_checks[{check, result, class}]`. Timing fields are optional: the fedora rows on the live page have empty
install and check cells and only a total. Both pages are read with stdlib `html.parser`, columns mapped by header text,
never by position or by flattening to text (grill D6).

1. **Current version** is the numerically highest `Version` among rows (component-wise integer compare; string compare
   would rank `0.3.2` above `0.21.3`).
2. **Row state:** `failing` (ERROR or FAIL at the current version), `warning` (WARN or NOTE), `ok`, `not-rechecked`
   (version below current). A not-rechecked row shows its stale status but is reported separately and never sets the
   exit status. This is the "stale row can still show its old ERROR" case from the issue.
3. **Grouping:** by state, then flavor family, then OS Info; every non-OK row prints OS Info, CPU Info and `LC_CTYPE`.
4. **Failure class** comes from the inline `Check:` name of the row's details block: `tests` is a test failure;
   the "can be installed" check is an install failure; examples, vignettes and anything else map to `examples`,
   `vignettes`, `other`. A row with no parsable details is `unclassified`, never silently `ok`.
5. **Slow-builder flag (info only):** a row whose `t_check` is at least 4 times the lowest `t_check` among rows of the
   same OS type is flagged (medfit: 877 s versus 93 s on macOS). Threshold is a constant, see Open Question 4.
6. **Diff vs baseline:** `new-failing`, `worsened`, `recovered`, `version-changed`, `unchanged`, `missing`, `retired`.
   The report names the flavor and its OS Info for every `new-failing` row. **Missing flavors (codex finding 3):** a
   flavor present in the baseline and absent from a validly parsed current table is `missing`. If that flavor is also
   absent from the current `check_flavors.html` (CRAN retired it) it is `retired`: listed, with no effect on status or
   exit. Otherwise it is unexplained and makes the report `INCOMPLETE` (rule 8). A baseline row is never treated as
   `recovered` just because its row is gone.
7. **Exit status:** one-shot, `1` if any `failing` row at the current version (`--fail-on error`, the default; `none`
   always `0`). With `--baseline`, `1` only for a regression (`new-failing` or `worsened`); an unchanged table is `0`
   even when it still contains ERRORs. See Open Question 2.
8. **Fail closed (the A1 contract):** a page whose table header or shape is not recognized, a **single row that does not
   parse** (grill D1), an **unexplained missing baseline flavor** (rule 6), or a failed fetch, ends the report
   `INCOMPLETE` with exit `2`, names the cause (for `missing`, the flavor names), and never writes the baseline. It
   never prints "all OK" from a parse it did not understand, and never drops a flavor silently.
9. **Headline state (grill D3, D5; codex finding 2):** the report states one of `FAILING`, `PENDING (n flavors not
   rechecked)`, `WARNINGS (n flavors with WARN or NOTE)`, `CLEAN`, `INCOMPLETE`, `NOT-ON-CRAN`, chosen by precedence
   `INCOMPLETE > NOT-ON-CRAN > FAILING > PENDING > WARNINGS > CLEAN`; a counts line `failing / warning / pending / ok`
   always prints, and the JSON carries `counts: {failing, warning, pending, ok}` (so `counts.pending` is the pending
   number). Warning rows are listed in the text report with flavor, status, OS Info and CPU, and never change the exit
   status. A 404 on the package page is `NOT-ON-CRAN` with
   exit `3` (a typo or a pre-acceptance run can never read as clean); exit codes overall: `0` clean or no regression,
   `1` failing or regression, `2` incomplete, `3` not on CRAN. Exit codes are unchanged (rule 7): a pending row never sets the exit
   status, so a poller must read the headline or `counts.pending` to know the result is final.

## Project structure

```
lib/cranstatus.py                 public facade: fetch_status(), render_text(), main(); wires the five modules below
lib/_cranio.py                    transport (two GETs, generic User-Agent) and the atomic baseline store
lib/_cranparse.py                 html.parser readers: parse_flavors(), parse_package_page()
lib/_cranstate.py                 current version, per-row state, counts
lib/_cranclassify.py              failure class per row, slow-builder flag
lib/_crandiff.py                  diff against a baseline, exit-code rules (internal modules do not import each other)
commands/r/cran-status.md         command file (frontmatter arguments: kept in sync with ## Usage)
tests/test_cranstatus.py          unit + fixture tests; network injected as fetch=callable, never real in tests
tests/fixtures/cranstatus/        trimmed page and flavors fixtures (shape of the CRAN pages, capture date in a header)
docs/reference/cranstatus.md      generated by scripts/gen_lib_reference.py
docs/commands.md                  new section; must contain every --flag literally (_check_commands_doc.py)
```

Adding a public module also touches (per CLAUDE.md): `scripts/gen_lib_reference.py` `MODULES`, `mkdocs.yml` nav,
`docs/lib-modules.md`, `tests/cli/automated-tests.sh` `PUBLIC_MODULES`, the public-module list in `CLAUDE.md` and
`AGENTS.md`, the hard-coded `test-all.sh` check count if a check is added, and the command count 45 to 46
(`mkdocs.yml` `command_count`, then `scripts/version_sync.py`). The guide is a section in `docs/guides/cran-submission.md`
(no new nav entry). The A2 rehash step reported "nodes unchanged": the count bump did not stale `tests/a2/test_docs.py`.

## Code style

Match `lib/runiverse.py`: module docstring stating contract and degradation, `from __future__ import annotations`,
`__all__`, stdlib only, returns a dict envelope and never raises on network or parse trouble.

```python
def fetch_status(package: str, *, fetch=_http_get) -> dict:
    """Read-only. Returns the envelope; a 404 is guidance, a failure is INCOMPLETE, never an exception."""
```

## Testing strategy

TDD, offline and hermetic (network injected). Each acceptance test below must be able to fail: a **planted-defect
positive control** (mutate the diff to ignore a new ERROR row, mutate the version compare to string order) must turn the
matching test red, the same shape as the medfit planted-defect tests.

## Success criteria (acceptance)

1. Saved baseline plus a current table with one new ERROR row: exit `1`, output names the flavor and its OS Info.
   Unchanged table: exit `0`. (The issue's test.)
2. A flavor at an older version than the current one prints as `not-rechecked` and does not change the exit status.
   (The issue's addition.)
3. Version `0.3.2` rows beside `0.21.3` rows: `0.21.3` is current (guards string-order compare).
4. Replay of the 2026-12-06 medfit pages: three `failing` rows (`r-release-macos-x86_64`, `r-oldrel-macos-arm64`,
   `r-oldrel-macos-x86_64`), each class `tests`, with macOS 13.3.1, 13.4 and 13.3.1 and the Intel or M1 CPU shown; the
   arm64 release row (macOS 15.7.1) is `ok`; both x86_64 macOS rows carry the slow-builder flag.
5. Unrecognized table header, HTTP error, or empty body: `INCOMPLETE`, exit `2`, never "all OK".
6. A package that is not on CRAN (404): guidance text, headline `NOT-ON-CRAN`, exit `3`, distinct from the INCOMPLETE
   case (grill D5; planted defect: map 404 to exit 0, the test goes red).
7. `--save-baseline` is the only write; a run without it leaves `~/.rforge` untouched (asserted by a tmp-HOME test).
   With a regression present `--save-baseline` leaves the old baseline in place and the next run still exits `1`;
   only `--save-baseline --accept` advances it (grill D4; planted defect: always advance, the test goes red).
   A save also requires a complete, validated fetch and parse: `INCOMPLETE` and `NOT-ON-CRAN` runs never write, with or
   without `--accept`, and an existing baseline stays byte-for-byte unchanged (codex finding 1; planted defect: save
   before the INCOMPLETE check, the preserved-bytes test goes red).
8. Gates: `bash tests/test-all.sh` and the full pytest command pass in the worktree the PR ships from, with counts
   quoted in the PR body; `scripts/gen_lib_reference.py --check`, `version_sync.py --check` and the commands.md gate pass.
9. End-to-end before the PR: one live run against medfit on CRAN, transcript quoted, reproducing criterion 4's shape
   (CRAN pages change, so the live run asserts structure, not the exact rows).
10. Warning-only replay (fixture T1(f), WARN or NOTE rows and no ERROR): headline `WARNINGS (n flavors with WARN or
    NOTE)`, each warning row listed with flavor, status, OS Info and CPU, the counts line shows `warning: n`, exit `0`
    (codex finding 2; planted defect: omit the warning section from the renderer, the test goes red).
11. Missing-flavor replay (codex finding 3): take the medfit fixture, save a baseline, then remove one failing flavor
    from the package-page HTML while the flavors page still lists it: headline `INCOMPLETE`, exit `2`, the report names
    the flavor, and the baseline bytes are unchanged, including with `--accept`. Remove it from both pages: it is
    `retired`, listed, exit as for the remaining rows. Planted defect: treat `missing` as `recovered`, the first test
    goes red.

## Boundaries

- **Always:** read-only toward CRAN and the package repo; fail closed on parse doubt; inject the network in tests.
- **Ask first:** adding a dependency (none planned; no R subprocess); changing the baseline path; making any check a gate.
- **Never:** write to the package repo, submit to CRAN, scrape more than the package page and the flavors page per run,
  auto-run from the orchestrator, or retry in a tight loop (one request each, a descriptive `User-Agent`).

## Open questions (need a human decision)

1. **Data source.** Recommended: parse the two small HTML pages with stdlib (about 45 KB, no R, hermetic fixtures, parser
   fails closed). Alternative: `tools::CRAN_check_results()` through `Rscript` (supported API, no HTML parsing, but an
   11 MB download per run, an R dependency, and the OS join still needs the flavors HTML). Which?
2. **Exit semantics.** Recommended as written in rule 7 (one-shot is status-based, with a baseline it is regression-based).
   Alternative: always regression-based, which makes the first run with no baseline exit `0` even on ERROR. Which?
3. **`--watch`.** The issue says `--watch`. Recommended: no in-process poller; the command is idempotent, so polling is
   `/loop 30m /rforge:r:cran-status medfit --baseline ... --save-baseline` (or a scheduled task). Keeps rforge free of a
   long-running process. Accept, or build a `--watch` that loops?
4. **Slow-builder threshold.** 4 times the same-OS-type minimum is a guess from one package (medfit 9 times, with the
   issue's RMediation numbers 9 and 6 times). Keep 4, or make it a flag?
5. **Install-failure wording: resolved 2026-12-06 (grill).** `CRAN_check_details()` today holds 170 install-failure rows
   across 84 packages. The check name is `whether package can be installed` and the output starts `Installation failed.`
   (for example JMbdirect 0.1.1). T1 captures a fixture from such a live package; rule 4's install class is no longer a
   hypothesis.
6. **Release grouping.** Ship alone as a minor, or bundle with #161 and #163 (the CRAN-prep set filed the same day)?
