# PLAN: CRAN-mode test report for `r:cran-prep` (#163)

Spec: `SPEC-cran-mode-tests-2026-12-06.md` (approved 2026-12-06 as written, so its recommended answers stand: run by default with
`--no-cran-tests`, a stage plus the `cran-tests` engine kind and no slash command, mirror `R CMD check`'s test environment).
Open still: release grouping with #164 and #165. Model for the shape: the `locale-emul` stage (#162), `lib/r/emulate-locale.R` and `lib/_locale.py`.

## Components and order

1. **R script `lib/r/cran-tests.R`** (new) plus a fixture package and real-R tests. It builds the tarball, installs it to a temporary library, extracts the tarball's
   `tests/`, runs `tests/testthat.R` in a CRAN-like environment with a `JunitReporter` injected through `testthat.default_check_reporter`, parses the XML, and prints one line
   `RFORGE_CRANTESTS_RESULT {json}`.
2. **Python module `lib/_crantests.py`** (new, internal): run the script with the timeout, parse the result line, build findings and the one-line text, fail closed. Testable
   without R from committed result-line and JUnit fixtures.
3. **Wiring in `lib/rcmd.py`**: engine kind `cran-tests`, the `cran-prep` Tier 4 stage, `--no-cran-tests`, envelope fields, the agent guard (not in `SAFE_AUTORUN`).
4. **Docs and housekeeping**: `commands/r/cran-prep.md`, `docs/commands.md` (the flag literal), the CRAN guide, CHANGELOG `[Unreleased]`, the parse-check list in `tests/test-all.sh`.
5. **Integration and gates**: the real-R tests through `rcmd.run`, the live check on a copy of medfit, `scripts/local-ci.sh` alone, quoted counts.

## The contract between 1 and 2 (the only coupling if built in parallel)

The R script prints exactly one line `RFORGE_CRANTESTS_RESULT ` followed by JSON, last on stdout, and exits 0 when it measured, 2 when it could not:

```
{"outcome": "measured" | "incomplete" | "not_applicable",
 "files_present": <int>, "files_run": <int>,
 "files_filtered": [<names>], "files_all_skipped": [<names>],
 "tests_run": <int>, "tests_skipped": <int>, "tests_failed": <int>,
 "elapsed_seconds": <number>,
 "no_test_check": <bool>,            // tests/testthat/ has files but tests/testthat.R never calls test_check()
 "messages": [<strings>], "engine_missing": [<names>]}
```

Rules both sides rely on: counts are integers and names are strings, never `null` (use `0` and `[]`); `incomplete` always carries a message; a missing or unparsable line is
`incomplete` on the Python side; the script writes only to temporary directories.

## Risks and how the plan handles them

| Risk | Handling |
|---|---|
| The environment `R CMD check` gives tests is not verified | T1 starts by reading the check's own source (`tools` internals) and records the exact variables in the script's header and the PR; the spec's open question 3 stays honest until then |
| A package that passes its own `reporter=` to `test_check()` bypasses the injected option | Detected by a missing or empty XML: `incomplete`, never "all ran" (spec rule 6); a real-R test covers it |
| Real-R tests skip silently on CI if its image lacks R, testthat or pkgbuild | T5 checks the CI log and says so in the PR (the same open point as macbuilder) |
| The extra test run is slow on big packages | 15-minute timeout (like `locale-emul`), `--no-cran-tests` to skip, text says it re-runs the tests |
| `NOT_CRAN` inherited from the shell | The child environment removes `NOT_CRAN` and `CI`; a real-R test sets both in the calling shell and expects CRAN-mode results |
| Mid-session regression of the fixture's regex edits | Fixture copies are made in `tmp_path`; the package source is never edited in place |

## Verification checkpoints

After T1: the filter-lowers-the-count and NOT_CRAN-in-shell tests pass on the fixture, and the three planted defects go red. After T3: `r:cran-prep` on the fixture shows the stage, the warn status and the unchanged `ready` verdict. After T5: `test-all.sh`, the full pytest command, `version_sync.py --check`, `_check_commands_doc.py` and a strict docs build pass; the live medfit-copy numbers are compared with the issue's (49 of 250 files, about 8 s locally).

## Parallelism

If run through `/batch`, three independent units are valid once the contract above is fixed: (1) R script plus fixture plus real-R tests, (2) the Python module plus the rcmd wiring (tested with the committed fixtures, no R), (3) the docs. The integration test and the live medfit check stay with the coordinator. For a single session the order is 1, 2, 3, 4, 5.
