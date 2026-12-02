# PROPOSAL: local-first CI for rforge (2026-12-01)

Status: draft, awaiting decision. Nothing here is implemented.

## Problem

A change takes about 25 minutes of CI wall time before it lands, and a release adds another 20.

| Stage | Wall time | Source |
|---|---|---|
| PR into `dev` (RForge CI) | 670-690 s | recent runs |
| Push to `dev` after the squash merge | 680-700 s | recent runs (same suite again) |
| `dev` to `main` release PR + push | ~1160 s | `a2-release` on macos-15 (ubuntu 745 s) |
| `scripts/local-ci.sh` (two venvs) | ~14 min | `.STATUS` |

## Where the time goes

- **pytest is ~95% of a test job.** On a PR run the test job takes 654 s: pytest 628 s, `test-all.sh` about 6 s, the CLI suites about 1 s. Docs takes 26 s and validate takes 4 s.
- **No single test dominates.** A local `--durations` profile ran 3009 passed and 5 skipped in 849 s. The slowest test takes 10 s, and the top 35 sum to about 115 s. The rest is about 3000 tests averaging roughly 0.25 s each. Many of them wait on real clocks: the A2 guardian, deadline and heartbeat tests.
- **Everything runs serially.** `pytest-xdist` is not installed. The machine has 18 CPUs, and GitHub runners have 4.
- **The same commit is tested twice.** A green PR is squash-merged, and the push to `dev` reruns the identical matrix. Concurrency then cancels most of those push runs when commits arrive close together.
- **`local-ci.sh` runs its venvs one after another**, so it is no faster than hosted CI.
- **The Claude Code hooks are not the cause.** `branch-guard`, `no-switch-guard`, `version-sync-hook` and the others are shell scripts with 3-5 s timeouts. They add seconds per session, not minutes.

## Proposal

### 1. Parallelize pytest (largest win, local and CI)

- Add `pytest-xdist` to the dev venvs and to CI. Pin it the same way pytest 8.4.2 is pinned.
- Run with `-n auto --dist loadfile` locally, and `-n 4` on GitHub runners.
- **Compatibility check required first.** `tests/a2/required.json` pins `pytest --collect-only` node IDs. The manifest test runs that collection in its own subprocess, so xdist should not change it, but verify it by running `refresh_a2_manifest.py --check` and the manifest tests under `-n`. Mark tests that need serial execution (timing-sensitive guardian tests on loaded machines) with an `xdist_group` or a `serial` marker instead of widening budgets again.
- Expected result: 18 cores take pytest from about 14 min to about 1-2 min locally. A 4-core runner takes it from about 10.5 min to about 3-4 min.

### 2. Run `local-ci.sh` venvs concurrently

Run each venv's pytest in the background and wait for all of them, with per-venv logs and a combined exit code. With xdist this needs a CPU split (for example `-n $((NCPU / NVENV))`).

### 3. Make local CI the recorded pre-PR gate

- `local-ci.sh` writes `.local-ci/evidence.json`: commit SHA, tree hash, venv Python versions, and pass/fail/skip counts per stage. The file is gitignored.
- The PR body quotes it. That satisfies the `pre-pr-testing` rule's "counts, not vibes" requirement.
- Optional: a `ci.yml` job verifies that the PR body's SHA matches the head. This step stays a signal, not a trust boundary.

### 4. Stop re-running the full matrix on the push to `dev`

- On `push: dev`, run only `validate` and `docs`, plus one Python version's pytest as a smoke check.
- Keep the full matrix on PRs (into `dev` and `main`) and on `workflow_dispatch`.
- Saves about 11 min of runner time per merged change, and removes the cancelled-run noise.

### 5. Keep hosted CI only where it carries evidence local runs cannot

- `a2-release` on ubuntu-24.04 + macos-15 stays hosted: it is two-platform release evidence that a single Mac cannot provide.
- Release PRs (`dev` to `main`) keep the full four-version matrix.
- Feature PRs into `dev` keep the 3.11 + 3.15 jobs, which run faster once step 1 lands.

## Expected effect

| Path | Today | After 1+2+4 |
|---|---|---|
| Local full gate | ~14 min | ~2-3 min |
| PR into `dev` | ~11.5 min | ~4 min |
| Push to `dev` after merge | ~11.5 min | ~1-2 min (smoke) |
| Release `a2-release` | ~19 min (macOS) | ~8-10 min if xdist also applies there |

These are estimates from the profile, not measurements. Step 1's compatibility check produces the real numbers.

## Risks

- **A2 manifest drift.** xdist could change collection output or the pinned test-file hashes if conftest changes. Mitigation: the compatibility check in step 1, plus pinning the xdist version.
- **Timing tests under parallel load.** Guardian tests already failed on slow macOS runners (see memory `feedback_ci_process_tests_slow_runners`). Mitigation: serialize them with a marker instead of loosening deadlines.
- **Local-evidence trust.** A recorded local run is self-reported. Hosted PR CI stays in place for that reason. This proposal shortens it, it does not remove it.

## Order of work

1. Add xdist on a feature branch, run the A2 manifest check, and measure. This step decides everything else.
2. Run the `local-ci.sh` venvs concurrently and write the evidence file. Step 2 is done (PR 2, #155).
3. Slim the `push: dev` trigger in `ci.yml`.
4. Optional: verify the PR-body evidence SHA in CI.

Each step is a separate PR into `dev`.
