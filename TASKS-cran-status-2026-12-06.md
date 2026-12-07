# TASKS: `/rforge:r:cran-status` (#160)

Plan: `PLAN-cran-status-2026-12-06.md`. Spec: `SPEC-cran-status-2026-12-06.md`. Each task is one focused session,
touches at most about 5 files, and ends with its Verify command passing. "PD" is the planted-defect control: mutate the
named line, the named test must go red, then revert.

- [ ] **T1: Capture and trim fixtures**
  - Acceptance: `tests/fixtures/cranstatus/` holds (a) the medfit package page (13 flavors, 3 mac ERROR, tests failure),
    (b) the flavors page, (c) a mixed-version page (old version on some flavors), (d) a real install-failure page, (e) a
    not-a-CRAN-package 404 body, (f) a warning-only page (WARN or NOTE rows, no ERROR; codex review finding 2). Each
    file starts with a capture-date comment. Open Question 5 resolved: the install check's real wording is recorded in
    the fixture and in a one-line note in the spec.
  - Verify: `ls tests/fixtures/cranstatus/` lists the six; `grep -c "Check:" ` on (d) shows the install check name.
  - Files: `tests/fixtures/cranstatus/*`, `SPEC-cran-status-2026-12-06.md` (note only)

- [ ] **T2: Flavors parser**
  - Acceptance: `parse_flavors(html)` (stdlib `html.parser`, columns by header text, grill D6) returns `{flavor: {r_version, os_type, cpu_type, os_info, cpu_info, compilers, lc_ctype}}`;
    the four mac flavors give macOS 13.3.1, 13.4, 13.3.1 and 15.7.1 with the right CPU. Unrecognized header raises a
    parse error the caller turns into INCOMPLETE.
  - Verify: `PYTHONPATH="$PWD" python3 -m pytest tests/test_cranstatus.py -k flavors -q`. PD: drop the `&nbsp;` handling.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T3: Package-page parser**
  - Acceptance: `parse_package_page(html)` uses stdlib `html.parser` (grill D6), maps columns by header text, and returns
    one row per flavor (`flavor, version, status, flags, t_install, t_check, t_total, log_url`); an empty cell is `None`
    (the fedora rows have empty install and check cells and only a total time, verified in the raw HTML), status comes
    from the link text. It also returns the details blocks (`Check:`, `Result:`, first lines of output) keyed by version
    and flavor group. Any row that does not parse, or an unknown header, is a parse error (grill D1).
  - Verify: `... -k package_page -q`. PD: read cells by position or flatten to text, the fedora-row test goes red
    (139.25 lands in `t_install`).
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T4: Version compare and row state**
  - Acceptance: `current_version(rows)` compares integer tuples split on `[.-]` (`0.3.2` below `0.21.3`;
    `0.21.3.9000` above `0.21.3`; `1.2-3` parses). Row state is `failing | warning | ok | not-rechecked`; not-rechecked
    rows keep their stale status in the data but are excluded from failing counts. Spec criteria 2 and 3.
  - Verify: `... -k "version or state" -q`. PD: compare versions as strings, criterion 3 goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T5: Failure classification**
  - Acceptance: a row's details block maps to `tests | install | examples | vignettes | other`, no details to
    `unclassified`. medfit mac rows are `tests`; the T1(d) page's failing rows are `install`. Never defaults to `ok`.
  - Verify: `... -k classify -q`. PD: default unparsed to `other`-as-ok, the unclassified test goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T6: Slow-builder flag**
  - Acceptance: a row with `t_check` at least 4 times the lowest `t_check` among rows of the same `os_type` is flagged
    (info only); rows without `t_check` are skipped; a lone row of its OS type is never flagged. medfit: both x86_64 mac
    rows flagged, arm64 mac rows not.
  - Verify: `... -k slow -q`. PD: flip the comparison to the maximum, the flagged-set test goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T7: Diff and exit rules (checkpoint)**
  - Acceptance: `diff(baseline, current, current_flavors)` yields `new-failing | worsened | recovered | version-changed |
    unchanged | missing | retired`, naming flavor and `os_info` for new-failing. A baseline flavor absent from the
    current table is `retired` if also absent from the current flavors page, otherwise `missing`, which makes the report
    INCOMPLETE (exit 2, names the flavors, never recovered; codex finding 3, spec rule 6 and criterion 11). `exit_code(report, baseline_given, fail_on)`: one-shot 1 on any failing row at
    the current version (`none` gives 0); with a baseline 1 only on regression, an unchanged table with ERRORs gives 0;
    incomplete gives 2. Spec criteria 1, 2.
  - Verify: `... -k "diff or exit" -q`; the missing-flavor replay (criterion 11) removes a failing flavor from the (a)
    fixture and checks INCOMPLETE, exit 2, baseline bytes unchanged, then the `retired` variant. PD: ignore
    `new-failing` in the exit rule, criterion 1's test goes red; PD: treat `missing` as `recovered`, criterion 11 goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T8: Fetch layer, 404 and INCOMPLETE**
  - Acceptance: `fetch_status(package, fetch=...)` makes one request each to the package page and the flavors page with a
    descriptive generic `User-Agent` (no personal details); 404 gives guidance text, headline `NOT-ON-CRAN` and exit 3
    (criterion 6, grill D5); network error, empty body or parse error
    gives INCOMPLETE and exit 2 (criterion 5); never raises.
  - Verify: `... -k fetch -q`. PD: treat an empty body as zero rows, the INCOMPLETE test goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T9: Baseline save and load**
  - Acceptance: `--save-baseline` writes `~/.rforge/cran-status/<package>.json` (override with `--baseline FILE`); a run
    without it writes nothing (tmp-HOME test, criterion 7); a baseline for another package or a corrupt file is reported,
    not trusted; with new-failing or worsened rows `--save-baseline` keeps the old file and says so, `--accept`
    advances it (grill D4; adds the `--accept` flag to T10, T11 and `docs/commands.md`). **A save happens only after a
    complete, validated fetch and parse, with or without `--accept`** (codex review finding 1): an `INCOMPLETE`
    (fetch error, parse error, bad row) or `NOT-ON-CRAN` result never writes, so a transient failure cannot replace the
    last valid snapshot. The file is written to a temp name and renamed, so a crash leaves the old bytes intact.
  - Verify: `... -k baseline -q`. Tests assert that fetch errors, parse errors, bad rows and 404s leave an existing
    baseline byte-for-byte unchanged, including with `--accept`. PD: save on every run, the tmp-HOME test goes red;
    PD: save before the INCOMPLETE check, the preserved-bytes test goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T10: CLI and report (text and JSON)**
  - Acceptance: `python3 -m lib.cranstatus [--package|--path] [--baseline] [--save-baseline] [--fail-on] [--format]`;
    package defaults from `DESCRIPTION`; text lists failing rows first, one line each, with OS Info, CPU, class and slow
    flag, then **warning rows (WARN or NOTE) with flavor, status, OS Info and CPU** (codex review finding 2), then
    not-rechecked, then an OK count; a counts line always prints `failing / warning / pending / ok`; the headline follows
    the spec's precedence `INCOMPLETE > NOT-ON-CRAN > FAILING > PENDING > WARNINGS (n) > CLEAN`; JSON has a stable key
    set including `counts: {failing, warning, pending, ok}`; `INCOMPLETE` banner on rule 8. Warnings never change the
    exit status. Criterion 4 replay and the new warning-only replay (criterion 10) pass end to end through `main()`.
  - Verify: `... -k "cli or replay" -q`; `python3 -m lib.cranstatus --help` lists every flag. PD: omit the warning
    section from the renderer, the warning-only replay goes red.
  - Files: `lib/cranstatus.py`, `tests/test_cranstatus.py`

- [ ] **T11: Command file and doc touchpoints**
  - Acceptance: `commands/r/cran-status.md` with frontmatter `arguments:` matching `## Usage`; `docs/commands.md` section
    with every `--flag` literal; module registered in `scripts/gen_lib_reference.py` `MODULES`, `mkdocs.yml` nav,
    `docs/lib-modules.md`, `tests/cli/automated-tests.sh` `PUBLIC_MODULES`; module list in `CLAUDE.md` and `AGENTS.md`
    (mirror); `mkdocs.yml` `command_count` 45 to 46 then `scripts/version_sync.py`; then, with `PYTEST_ADDOPTS` unset,
    `python3 scripts/refresh_a2_manifest.py --rehash-only` (the count bump stales the sha256 of `tests/a2/test_docs.py`
    in `tests/a2/required.json`; grill D2); orchestrator states the command is network, recommend-only.
  - Verify: `python3 scripts/gen_lib_reference.py --check`, `python3 scripts/version_sync.py --check`,
    `python3 tests/_check_commands_doc.py`, `bash tests/test-all.sh` (all pass, counts quoted).
  - Files: about 10 touched, all mechanical; split into two sessions if review prefers (commands and registry, then docs)

- [ ] **T12: Full gates and live E2E**
  - Acceptance: `scripts/local-ci.sh` passes (grill D2; it runs pytest per venv, strict docs build, `test-all.sh`);
    full pytest (`PYTHONPATH="$PWD" python3 -m pytest tests/a2 tests/harness tests/test_*.py -q`) and
    `bash tests/test-all.sh` pass in this worktree; one live run `python3 -m lib.cranstatus --package medfit` returns the
    structure of criterion 4 (13 flavors, OS Info on every non-OK row) with its transcript saved for the PR body;
    a second live run with `--save-baseline` then a diff run exits 0 (criterion 1's unchanged half, live).
  - Verify: transcripts and exact pass counts recorded; nothing under `~/.rforge` other than `cran-status/medfit.json`.
  - Files: none changed (evidence only)
