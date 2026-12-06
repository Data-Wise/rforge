# TASKS: CRAN-mode test report for `r:cran-prep` (#163)

Plan: `PLAN-cran-mode-tests-2026-12-06.md`. Spec: `SPEC-cran-mode-tests-2026-12-06.md`. Each task is one focused session, touches at most about 5 files, and ends with its
Verify command passing. "PD" is the planted-defect control: mutate the named line, the named test must go red, then revert. Real-R tests skip with a reason when `Rscript`,
`testthat`, `pkgbuild` or `jsonlite` is missing. Never run a test against a real package in place: use copies in `tmp_path`.

- [ ] **T1: R script, fixture package, real-R tests**
  - Acceptance: first, read the environment `R CMD check` gives the test run (the check's own source) and record the variables in the script header (`LC_COLLATE`, `LANGUAGE`, `R_TESTS` and
    any others found). `lib/r/cran-tests.R` takes the package directory, builds the tarball with `pkgbuild::build()`, installs it to a temporary library, extracts the tarball's `tests/`, runs
    `Rscript --vanilla` there with `NOT_CRAN` and `CI` removed and the recorded variables set, with `options(testthat.default_check_reporter = testthat::JunitReporter$new(file = <absolute path>))`
    then `source("testthat.R")`, parses the XML, and prints the contract line (see the plan). Detects `no_test_check`. `incomplete` with a message for: missing engine, install failure, no or empty or
    unparsable XML (including a package that overrides the reporter), timeout (a knob for tests, default 15 minutes). The fixture `tests/fixtures/cran_tests/pkg/` has three test files, a
    `tests/testthat.R` that filters to two when `NOT_CRAN` is not `"true"`, and one `skip_on_cran()` test per file; a second fixture variant has no `test_check()` call.
  - Verify: `PYTHONPATH="$PWD" python -m pytest tests/test_crantests_r.py -q`. Tests: with a filter of two files `files_run` is 2, `files_filtered` is the third, `tests_skipped` is the sum of the XML's
    `skipped`; removing one file from the filter regex lowers `files_run` by one; `NOT_CRAN=true` and `CI=true` set in the calling shell still give the CRAN-mode result; a file in `.Rbuildignore`
    is not counted as present; the no-`test_check()` fixture sets `no_test_check`; an overridden reporter is `incomplete`; the package source is byte-identical afterward. PD: do not remove
    `NOT_CRAN` from the child (the shell test goes red); PD: count present files from the source tree (the `.Rbuildignore` test goes red); PD: treat a missing XML as all-ran (the overridden-reporter test goes red).
  - Files: `lib/r/cran-tests.R`, `tests/test_crantests_r.py`, `tests/fixtures/cran_tests/*`, `tests/test-all.sh` (add the script to the R parse-check list)

- [ ] **T2: Python module**
  - Acceptance: `lib/_crantests.py` (docstring states the contract, `from __future__ import annotations`, stdlib, `__all__`) exposes `run(path, *, timeout=900)` returning an envelope
    `{kind: "cran-tests", status, outcome, counts, findings, messages, engine_missing, text}` and a pure `interpret(result: dict)` (testable without R). Findings: `files_filtered` (names capped at 20
    plus a count), `files_all_skipped`, `none_ran` (present > 0 and run == 0), `no_test_check`; status `warn` for any of them, `ok` otherwise, `incomplete`-derived `warn` with the reason for a missing
    or unparsable line, a nonzero exit without a line, or a timeout; never `ok` without a parsed result. The text line is `CRAN-mode tests: N of M files ran (K filtered out by tests/testthat.R), S of T tests skipped, X.X s`
    plus the sentence that the time is local and builder speed is not reproducible here; no medfit figures in the output.
  - Verify: `... python -m pytest tests/test_crantests.py -q`. Tests use committed result-line fixtures (including a real one captured from T1's fixture run) and cover every finding, every fail-closed case,
    the cap, and the text. PD: report `ok` when the line is missing, the fail-closed test goes red; PD: count `files_filtered` from `files_present - files_run` without the names, the names test goes red.
  - Files: `lib/_crantests.py`, `tests/test_crantests.py`, `tests/fixtures/cran_tests/results/*`

- [ ] **T3: rcmd wiring and the agent guard**
  - Acceptance: `rcmd` has kind `cran-tests` (CLI: `python3 -m lib.rcmd --kind cran-tests --path P`); `_run_cran_prep` runs the stage by default as Tier 4, advisory, between `locale-emul` and `revdep`,
    adds its row and findings, and never changes the `ready` verdict; `--no-cran-tests` skips it and the report says so; the stage appears in the envelope with the counts. `cran-tests` is not in
    `SAFE_AUTORUN`; `tests/_check_agent_engines.py` rejects an orchestrator `--kind cran-tests` auto-run recipe (as for the other recommend-only kinds).
  - Verify: `... python -m pytest tests/test_rcmd.py tests/test_crantests.py -q -k "cran_tests or cran_prep"`; `python tests/_check_agent_engines.py`. PD: let the stage block `ready` on a finding, the unchanged-verdict
    test goes red; PD: add the kind to `SAFE_AUTORUN`, the agent guard goes red.
  - Files: `lib/rcmd.py`, `tests/test_rcmd.py` (or `tests/test_rcmd_cran_tests.py`), `tests/_check_agent_engines.py`

- [ ] **T4: Docs and housekeeping**
  - Acceptance: `commands/r/cran-prep.md` gets the stage row, the Tier 4 note, the `--no-cran-tests` flag in the frontmatter `arguments:` and `## Usage`; `docs/commands.md` cran-prep section has the flag literal;
    `docs/guides/cran-submission.md` gets a short section (what the stage reports, why `NOT_CRAN` matters, the elapsed-time caveat with the medfit 8 s versus 780 to 803 s figures); CHANGELOG `[Unreleased]` entry.
    No command-count change, no new public module.
  - Verify: `python scripts/version_sync.py --check`, `python tests/_check_commands_doc.py`, `bash tests/test-all.sh` (all checks), a strict docs build.
  - Files: `commands/r/cran-prep.md`, `docs/commands.md`, `docs/guides/cran-submission.md`, `CHANGELOG.md`

- [ ] **T5: Integration, live check, gates**
  - Acceptance: a real-R test through `rcmd.run("cran-prep", ...)` on the fixture shows the stage, the warn status and the unchanged `ready`; a live run on a COPY of medfit's source in a temporary directory (never in
    place) reproduces the issue's figures (49 of 250 files; about 8 s locally) or the report states honestly how they differ; `scripts/local-ci.sh` run alone, and the serial full pytest, pass; exact counts and the
    transcript are quoted in the PR body; the PR notes whether CI's image ran the real-R tests or skipped them.
  - Verify: transcripts and exact counts recorded; nothing written outside temporary directories and the repo.
  - Files: `tests/test_crantests_integration.py` (if not covered in T3), no other source changes
