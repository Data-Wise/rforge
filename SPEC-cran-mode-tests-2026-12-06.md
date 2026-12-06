# SPEC: `r:cran-prep` reports which tests actually run in CRAN mode (#163)

**Status:** draft for review, 2026-12-06. Spec only; no code. **Version label:** V1.
**Engine:** one new R script `lib/r/cran-tests.R` plus one internal, pure-stdlib module `lib/_crantests.py`, wired into `r:cran-prep`
as an advisory stage, the same shape as the `locale-emul` stage (#162). No new command, so no command-count bump.

## Objective

Say, in the `r:cran-prep` report, which test files really run on CRAN and which do not: files present, files run, files
filtered out, tests skipped, and the elapsed time. Found while shipping medfit 0.22.2: its `tests/testthat.R` runs a 49-file smoke
subset when `NOT_CRAN` is unset, the test that failed on CRAN's macOS builders was outside the subset, and nothing in the
check output said so. It took a manual measurement.

Users: R package maintainers (this author's packages first). Success: a package whose CRAN-mode run silently skips most of its
tests gets a visible warning, and the numbers shown are measured, never inferred.

## Assumptions

1. The report is **advisory**: it warns and never blocks `ready`, like the other Tier 4 stages.
2. The numbers come from **running** the tests, not from reading `tests/testthat.R` (see Verified facts).
3. The stage measures what CRAN would receive: it builds the source tarball and uses the `tests/` that are in it, so files excluded by
   `.Rbuildignore` are not counted as present.
4. testthat packages only in V1. `tinytest`, `RUnit` and plain `tests/*.R` scripts get an explicit "not applicable" outcome.

## Verified facts (checked 2026-12-06, not assumed)

- **A static read of `tests/testthat.R` cannot give the numbers.** medfit's real file builds the filter regex with `paste0()`, picks it at
  run time from `MEDFIT_TEST_FILTER`, and decides "hosted" from `NOT_CRAN` and `CI` (read-only inspection of
  `/Users/davood/projects/r-packages/active/medfit/tests/testthat.R`; 250 test files, a 49-file smoke subset on hosted runs).
- **A reporter can be injected without editing the package (testthat 3.3.2, local):** `testthat::check_reporter()` is
  `getOption("testthat.default_check_reporter", "Check")`, and `test_check()` uses it. A `JunitReporter` set through that option wrote
  one `<testsuite>` per test file that ran, with `tests`, `skipped`, `failures`, `errors` and `time`.
- **Prototype on a scratch package (3 test files, `test_check("tp3", filter = "^(a|b)")` when `NOT_CRAN` is not `"true"`, one
  `skip_on_cran()` test per file):** with `NOT_CRAN` and `CI` unset, files `a` and `b` ran (each `tests="2" skipped="1"`) and `c` was
  absent from the XML; with `NOT_CRAN=true` all three ran with `skipped="0"`. So files present, files run, files filtered out and skips
  all come out of the XML, and removing a file from the filter lowers files-run by one (the issue's acceptance test).
- **The reporter path must be absolute:** `test_check()` changes directory, so a relative report path writes to the wrong place (the first prototype
  attempt produced no file).
- **rforge never sets `NOT_CRAN`** (`grep NOT_CRAN lib` finds nothing). `rcmdcheck::rcmdcheck()`'s `env` default is empty, so rforge's own
  `check` and `test` stages inherit whatever the user's shell has. `devtools::check()` forces `NOT_CRAN = "true"`. A shell with
  `NOT_CRAN=true` (common in `.Renviron`) therefore runs rforge's stages in "local" mode, which is exactly the mode CRAN does not use.
- **Precedent for the shape:** `lib/r/emulate-locale.R` plus `lib/_locale.py`, an advisory stage run by default before `revdep`, a 15-minute timeout, one
  result line `RFORGE_LOCALE_RESULT {json}`, and explicit `incomplete` outcomes for missing engines, timeouts and unavailable setup.
- **Not verified:** the exact environment `R CMD check` gives the test run (for example `LC_COLLATE=C`, `LANGUAGE=en`, `R_TESTS`); the stage
  must mirror it, which is checked while building (read the check's own source), not assumed here. Also not verified: how a `test_check()` call
  that passes its own `reporter=` behaves (the injected option would be bypassed; the spec treats that as incomplete).

## Interface

```
python3 -m lib.rcmd --kind cran-prep --path P [--no-cran-tests]      # the stage runs by default
python3 -m lib.rcmd --kind cran-tests --path P                        # the stage alone (recommend-only, not auto-run)
```

- A new `cran-prep` stage `cran-tests`, Tier 4, advisory: it adds findings and a `warn` status when something is filtered out or skipped, and
  never changes the `ready` verdict. `--no-cran-tests` skips it (opt-out; the stage runs the package's tests once more, which can be slow).
- Output per package: `files_present`, `files_run`, `files_filtered` (names, capped at 20 plus a count), `files_all_skipped`, `tests_run`,
  `tests_skipped`, `elapsed_seconds`, and one line of plain text. Example: `CRAN-mode tests: 49 of 250 files ran (201 filtered out by
  tests/testthat.R), 12 of 1344 tests skipped, 8.3 s`.
- The text always adds: this is local time, CRAN's builders are slower (medfit ran in 8 s locally and took 780 to 803 s on CRAN's Intel macOS
  builders), and builder speed is not reproducible here.

## Data model and rules

1. **Build what CRAN gets.** `pkgbuild::build()` the source tarball, `R CMD INSTALL` it into a temporary library, and extract that tarball's
   `tests/` to a temporary directory. "Files present" is the count of `test*.R` files in the extracted `tests/testthat/`.
2. **CRAN-like environment.** Run `Rscript --vanilla` in the extracted `tests/` directory with `NOT_CRAN` and `CI` **removed** from the child environment,
   `R_LIBS` set to the temporary library followed by the user's libraries, and the other variables `R CMD check` sets for tests (decided while
   building, see Verified facts). A shell that has `NOT_CRAN=true` must not change the result.
3. **Measure with a JUnit reporter.** The child sets `options(testthat.default_check_reporter = testthat::JunitReporter$new(file = <absolute path>))`
   and then `source("testthat.R")`. The R script reads the XML and emits one JSON line `RFORGE_CRANTESTS_RESULT {...}` (same convention as `RFORGE_LOCALE_RESULT`).
4. **Definitions.** A file *ran* if its `<testsuite>` is in the XML. *Filtered out* means present in the tarball's `tests/testthat/` and not in the XML.
   *All skipped* means in the XML with `tests == skipped`. A file with at least one executed test counts toward `tests_run`.
5. **Warnings (advisory).** `warn` when `files_filtered > 0`, when any file is all-skipped, or when `files_present > 0` and `files_run == 0`. A package
   whose `tests/testthat/` exists but whose `tests/testthat.R` never calls `test_check()` gets a specific finding ("testthat files exist, but nothing in
   tests/ runs them on CRAN"). No warning when every present file ran with no skips.
6. **Fail closed.** No XML, an empty or unparsable XML, a failed install, a timeout (15 minutes, like `locale-emul`), a missing engine (`testthat`,
   `pkgbuild`, `jsonlite`, `R` itself), or a package that overrides the reporter is outcome `incomplete` with the reason. Never "all files ran" without a parsed XML.
7. **Test failures are not this stage's job.** If the CRAN-mode run has failing tests, report the counts and say the `check` stage owns the failure; do not turn it into `blocked`.
8. **No side effects on the package.** Everything is written to temporary directories; the package source is never modified. The stage executes package code (like `r:test`), so it is recommend-only for the orchestrator and not in `SAFE_AUTORUN`.

## Project structure

```
lib/r/cran-tests.R                R script: build, install, extract, run with the reporter, parse the XML, emit RFORGE_CRANTESTS_RESULT
lib/_crantests.py                 internal module: run the script with a timeout, parse its result line, build findings and the text line (no reference page)
lib/rcmd.py                       kind "cran-tests"; _run_cran_prep calls it as a Tier 4 stage; --no-cran-tests; envelope fields
tests/test_crantests.py           hermetic: result-line parsing, finding rules, text line, fail-closed cases (no R)
tests/test_crantests_r.py         real R (skips without R, testthat, pkgbuild, jsonlite): the fixture package, the filter cases, NOT_CRAN in the shell
tests/fixtures/cran_tests/        a tiny package with three test files and a filtering tests/testthat.R; a captured JUnit XML
commands/r/cran-prep.md           stage table row, Tier 4 note, the --no-cran-tests flag
docs/commands.md                  cran-prep section: the flag and the stage (--no-cran-tests literal)
docs/guides/cran-submission.md    one short section; CHANGELOG [Unreleased]; tests/test-all.sh parse-check list gains the R script
```

No command-count bump, no new public module, no reference page.

## Code style

Match `lib/_locale.py` and `lib/r/emulate-locale.R`: a module docstring stating the contract, `from __future__ import annotations`, stdlib only, `__all__`; the R script
takes the package directory as its argument, prints one result line, and uses the same exit convention (0 pass, 1 test failure, 2 incomplete). US English, no emoji.

## Testing strategy

- **Hermetic by default:** the Python module is tested from committed result-line and JUnit-XML fixtures; no R needed.
- **Real R on a fixture package** (skips cleanly without the engines, and the PR notes whether CI's image has them): the filter-lowers-the-count case, the `skip_on_cran()` case, the
  `NOT_CRAN=true` shell case (the child must still run in CRAN mode), a package with no `test_check()` call, a package that overrides the reporter, an install failure, and a timeout (shortened by a test knob).
- **Planted defects** (mutate, watch the named test go red, revert): do not remove `NOT_CRAN` from the child (the shell-`NOT_CRAN` test goes red); count present files from the source tree instead of the tarball
  (a `.Rbuildignore`d-test case goes red); treat a missing XML as all-ran (the fail-closed test goes red); drop the filter case's file from the regex and expect the count to stay (the acceptance test goes red).
- **Live check without an upload:** run it against medfit read-only (a copy of the source in a temporary directory, never in place) and compare with the issue's figures (49 of 250 files; about 8 s locally). Quote the transcript in the PR body.
- **Gates:** `bash tests/test-all.sh`, the full pytest command, `scripts/local-ci.sh` run alone; exact counts in the PR body.

## Success criteria (acceptance)

1. **Counts are shown.** The `cran-prep` output for a fixture package shows `files_present`, `files_run`, `files_filtered`, `tests_skipped` and `elapsed_seconds`.
2. **The acceptance test from the issue.** Removing one file from the fixture's filter regex lowers `files_run` by exactly one and raises `files_filtered` by one.
3. **Filtered-out files warn.** `files_filtered > 0` gives status `warn` and names the files (capped at 20 plus a count); the `ready` verdict is unchanged.
4. **CRAN mode is real.** With `NOT_CRAN=true` and `CI=true` set in the calling shell, the stage still reports the CRAN-mode result (the child environment has both removed).
5. **Tarball truth.** A test file excluded by `.Rbuildignore` is not counted as present.
6. **Skips are visible.** All-skipped files are listed, and `tests_skipped` equals the sum of the XML's `skipped`.
7. **No `test_check()` call.** A package with `tests/testthat/` files and a `tests/testthat.R` that never calls `test_check()` gets the specific "nothing runs them on CRAN" finding.
8. **Fail closed.** No XML, an unparsable XML, an install failure, a timeout, a missing engine, or an overridden reporter each give `incomplete` with a reason, never a pass.
9. **Local time is labeled.** The text says the elapsed time is local and that builder speed is not reproducible here; the medfit 8 s versus 780 to 803 s figures are not hard-coded in output, only in the docs.
10. **Opt-out and boundaries.** `--no-cran-tests` skips the stage and says so; `cran-tests` is not in `SAFE_AUTORUN` and the agent-guard check proves an orchestrator auto-run of it is rejected; the package source is unchanged after a run.
11. Gates green: `test-all.sh`, full pytest, `version_sync.py --check`, `_check_commands_doc.py` (the new flag literal), strict docs build.

## Boundaries

- **Always:** remove `NOT_CRAN` and `CI` from the child environment; use an absolute reporter path; fail closed on any measurement problem; write only to temporary directories.
- **Ask first:** running against a package other than a copy; changing the 15-minute timeout; adding a baseline or state file (that is #73's territory); changing `r:test`.
- **Never:** infer files-run from `tests/testthat.R` text; report "all ran" without a parsed XML; modify the package source; block `ready` on this stage.

## Out of scope (deferred)

- **Comparing against the previous run** (the issue's case of a file moved into the subset changing what runs on CRAN). V1 prints the filtered-file names and writes `files_run` in the JSON so two runs can be diffed by hand; an automatic diff needs a state file (#73).
- **`tinytest`, `RUnit` and plain `tests/*.R` scripts.**
- **A standalone slash command** (`r:test --cran-mode`). V1 adds the `cran-tests` engine kind for direct use; a command is a later decision.
- **Reusing the tarball built by `tarball-check`** to save one build.
- **`--r-version` and `R_LIBS` handling** (#164): this stage keeps the user's `R_LIBS` after its temporary library and removes only `NOT_CRAN` and `CI`.

## Open questions (need a human decision)

1. **Run by default or opt in?** Recommended: by default, with `--no-cran-tests` to skip (matches `locale-emul`; the whole point is that nobody remembers to ask). Alternative: opt-in `--cran-tests`, which is cheaper but would not have caught the medfit case unless someone asked.
2. **Surface.** Recommended: only the `cran-prep` stage plus the `cran-tests` engine kind (no new command, no count bump). Alternative: also a slash command `/rforge:r:test --cran-mode` now.
3. **Fidelity of the environment.** Recommended: mirror what `R CMD check` sets for tests, verified from its source while building. Alternative: set only `NOT_CRAN` and `CI` unset (simpler, but would miss locale-dependent skips such as `LC_COLLATE=C`).
4. **Release grouping.** Ship alone as a minor, or together with #165 (numbers from the release tag) and #164?
