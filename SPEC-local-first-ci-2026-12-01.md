# SPEC: local-first CI — parallel pytest, recorded local evidence, slimmer push runs

Status: approved 2026-12-01. Source: `PROPOSAL-local-ci-2026-12-01.md` (2eaa4d3).

## Summary

The test suite has about 3000 tests and runs on one core. Every merged change is tested twice in hosted CI. This spec does three things:

- Runs pytest in parallel with `pytest-xdist`, both locally and in `ci.yml`.
- Has `scripts/local-ci.sh` record its result as a local evidence file.
- Cuts the post-merge push-to-`dev` run down to a smoke check.

The A2 release gate is not touched.

## Motivation

The measurements behind the proposal:

- Pytest takes 628 s of each 654 s hosted test job.
- A local profile ran 3009 tests in 849 s. The 35 slowest tests add up to about 115 s, so no single test dominates.
- `pytest-xdist` is not installed.
- PRs and the push to `dev` run the same matrix.

**Correction to the proposal:** step 2 is already done. `local-ci.sh` (lines 63-71) already starts each venv's pytest in the background and waits for all of them. Its run takes about 14 minutes because each concurrent run is single-threaded.

## Goals

- **G1.** The local full gate (`scripts/local-ci.sh`, both venvs) finishes in ≤ 4 min on this 18-core machine. The baseline is about 14 min.
- **G2.** The hosted PR test job finishes in ≤ 5 min. The baseline is 654 s.
- **G3.** The push to `dev` after a merged PR finishes in ≤ 3 min.
- **G4.** `local-ci.sh` writes `.local-ci/evidence.json`. It is gitignored, and its contents can be quoted in a PR body.
- **G5.** Pass, fail and skip counts are identical with and without xdist. The baseline is 3009 passed, 5 skipped.

## Non-goals

- Changing `scripts/run_a2_release.py`, `a2-platform.yml` or `a2-release.yml`. The release capture plugin (`-p tests.a2.release_capture`) writes a single `pytest-records.json`. Running it under xdist workers would split or race those records. The release gate stays serial.
- Changing `tests/a2/required.json`, or the node IDs of any test.
- A CI job that verifies local evidence (proposal step 4). This is deferred.
- Widening any test's timing budget.

## Scope

### In scope (decided)

1. **xdist dependency.** Pin `pytest-xdist` (exact version, compatible with pytest 8.4.2) in:
   - the `ci.yml` test-job install line
   - the documented dev-venv package list in CLAUDE.md, AGENTS.md and `docs/contributing.md`
   - the dependency check that `test-all.sh` warns about
2. **Serial island.** Tests that depend on wall-clock deadlines run on one worker. That covers `tests/a2/test_guardian.py`, `test_group_pin.py` and `test_site_http.py`, plus any others the stress run finds. They are grouped with `@pytest.mark.xdist_group("serial-timing")` and the run uses `--dist loadgroup`. The marker does not change node IDs.
3. **`local-ci.sh`.**
   - Add `-n <N> --dist loadgroup` to each venv's pytest, with N = max(2, ncpu / number of venvs).
   - Add a `--serial` flag that falls back to the current behavior.
   - Write `.local-ci/evidence.json`: HEAD SHA, whether the tree is dirty, the venv Python versions, and the rc, duration, and pass/fail/skip counts (parsed from the pytest summary) for each step.
   - Add `.local-ci/` to `.gitignore`.
4. **`ci.yml`.**
   - The test job uses `-n auto --dist loadgroup`.
   - On `push` to `dev`, the matrix is reduced to Python 3.11 only. `validate` and `docs` are unchanged.
   - PRs, pushes to `main` and `workflow_dispatch` keep their current matrices.
5. **Docs.**
   - CLAUDE.md and AGENTS.md: the "Test gates" and "Local CI mirror" paragraphs.
   - `docs/contributing.md`.
   - A CHANGELOG entry under `[Unreleased]`.
   - Note in the proposal that step 2 is already done.

### Out of scope (YAGNI / deferred)

- Splitting tests across hosted runners (sharding), except the two-shard `dev` push job added to meet H2.
- Caching pip and R dependencies.
- A pre-push hook that enforces local evidence.

## Architecture

There is no new module. The changes are confined to:

- `scripts/local-ci.sh`
- `.github/workflows/ci.yml`
- the test files that get the marker
- `.gitignore`
- the docs listed above

The evidence file is written in shell with an embedded `python -c` that parses `N passed, M skipped`. It uses no new dependencies.

## Dependencies

- `pytest-xdist` (pinned).
- Nothing else is added.

## Error handling

- **xdist missing.** `local-ci.sh` detects that `import xdist` fails, prints a one-line warning and runs serially. It does not fail the run.
- **Evidence write fails.** A warning is printed. The exit code still reflects the test results.
- **Dirty tree.** The evidence records `"dirty": true` and is never omitted.

## Testing

- **T1 (G5 parity).** Run serially and with `-n auto` on the same commit. The pass/fail/skip counts must be equal.
- **T2 (flake stress).** Run `-n auto` 5 times in a row with no failures. A test that fails here joins the serial group.
- **T3 (manifest).** `tests/a2/test_manifest.py` passes under `-n auto`, and `python3 scripts/refresh_a2_manifest.py --check` stays clean.
- **T4 (planted defect).** Break one assertion. `local-ci.sh` must exit non-zero and the evidence must record the failure. Then revert.
- **T5 (timing).** Record the G1 and G2 times from a real local run and from a hosted PR run. Quote both in the PR body.
- **T6.** The gates pass:
  - `bash tests/test-all.sh`: 47 checks
  - `mkdocs build --strict`
  - `python3 scripts/version_sync.py --check`

## Documentation impact

The docs listed under Scope item 5. The commands table needs no change, because no command changes.

## Implementation order

Each PR goes into `dev` from `feature/local-first-ci`.

1. **PR 1:** the xdist pin, the serial markers, and `-n` in `ci.yml` and `local-ci.sh`. Prove T1-T3 and T5. If T1 or T3 fails, stop and report; do not continue.
2. **PR 2:** the evidence file, `.gitignore`, the `--serial` flag and T4.
3. **PR 3:** `scripts/goal-check.sh` (L1), the slimmer `push: dev` matrix (L2), the docs and the CHANGELOG entry (L3), driven by the goals below.

## Goals for `/goal` (remaining work)

PR 1 (#154) and PR 2 (#155) are merged. Each goal below is one condition for Claude Code's `/goal`: Claude keeps working until the check exits 0. Run them in order; each later goal assumes the earlier ones hold.

**Harness.** `scripts/goal-check.sh <id>` (PR 3's first commit, on `feature/local-first-ci-pr3`) prints `PASS <id>` or `FAIL <id>: <reason>` and exits 0 only on PASS. It reads files and `gh` output only: it never runs the suite, never pushes and never edits. `scripts/goal-check.sh all` runs every local goal (L1-L4). Hosted goals (H1-H2) need a finished GitHub run and are checked separately.

| ID | Goal | Check (`goal-check.sh` implements) |
|---|---|---|
| L1 | Harness exists | `bash -n scripts/goal-check.sh` and `scripts/goal-check.sh --self-test` pass; the self-test feeds a planted bad `evidence.json` and expects FAIL |
| L2 | `push: dev` runs 3.11 only | the `ci.yml` matrix expression yields `["3.11"]` for `push` to `dev`, `["3.11","3.15"]` for PRs into `dev`, and all four for `main`, release PRs and `workflow_dispatch` (parsed with PyYAML, not grep) |
| L3 | Docs and records updated | CLAUDE.md and AGENTS.md "Test gates" bodies match (`version_sync.py --check`); `pytest-xdist` named in the CLAUDE.md venv list, `docs/contributing.md` and the `test-all.sh` dev-dep warning; CHANGELOG `[Unreleased]` mentions xdist, `evidence.json` and the `push: dev` matrix; the PROPOSAL notes step 2 done |
| L4 | Local gate green, fast, fresh (G1, G4, G5) | `.local-ci/evidence.json`: `ok` true, `dirty` false, `serial` false, `head` equals `git rev-parse HEAD`; each `pytest-py*` step has `failed`=0, `errors`=0, `passed`=3009, `skipped`=5 (update if a PR adds tests, never lower); the sum of the slowest parallel step plus the gate steps is ≤ 240 s |
| H1 | Hosted PR job ≤ 5 min (G2) | `gh run list --workflow ci.yml --event pull_request --branch <pr3 branch> -L1` is `success`, and each `Tests (Python …)` job runs ≤ 300 s (`gh run view --json jobs`) |
| H2 | `dev` push ≤ 3 min (G3) | after the user merges PR 3, the first `push` run on `dev` is `success`, has two test jobs (3.11, `--shard 1/2` and `2/2`; shell gates on shard 1 only), and its wall time is ≤ 180 s |

**Ready-to-paste conditions.** Paste one after `/goal`:

1. `scripts/goal-check.sh L1 exits 0 in the feature/local-first-ci-pr3 worktree`
2. `scripts/goal-check.sh L2 exits 0 and test-all.sh reports 47/47`
3. `scripts/goal-check.sh L3 exits 0 and mkdocs build --strict passes`
4. `scripts/goal-check.sh all exits 0 after a fresh scripts/local-ci.sh run on a clean tree`
5. `PR 3 is open into dev and scripts/goal-check.sh H1 exits 0` (stop there; merging needs the user's word)
6. `scripts/goal-check.sh H2 exits 0` (only after the user merges PR 3)

**Rules every goal inherits.** Never widen timing budgets or lower the expected counts to make a check pass. Never touch `run_a2_release.py`, `a2-platform.yml`, `a2-release.yml` or `tests/a2/required.json`. Unset `PYTEST_ADDOPTS`. A FAIL that needs a decision (a count change, a budget miss after optimization) stops the goal and is reported, not worked around.

## Open questions / risks

- **Q1.** Should the `push: dev` smoke run use 3.11 (the oldest supported version) or 3.15 (the newest)? Default: 3.11.
- **R1.** Tests may share temporary paths or generated files. `test-all.sh` already notes shared state, and some pytest tests may share it too. T2 catches this. The fix is `tmp_path` or the serial group, never retries.
- **R2.** Hosted runners have 4 cores, so G2 depends on how much of the time is spent waiting rather than computing. T5 measures it.

## Sources

- The profile in `PROPOSAL-local-ci-2026-12-01.md`.
- `scripts/local-ci.sh:63-71`
- `scripts/run_a2_release.py:27`
- `tests/a2/test_manifest.py:19`
