# PROPOSAL: CI and test speed, de-duplication (2026-12-15)

Status: proposal only, revised after a Codex adversarial review (section 6). No
workflow, script or test was changed. Baselines are GitHub run data for `main` run
49227504843 (c51b102, v2.29.0) plus the last 100 runs, and one local pytest run.
Savings are estimates from step timings, not measurements of a change.

## 1. Where the time goes (measured)

| Event | Wall time | What sets it |
|---|---|---|
| PR into `dev` | about 220 s | pytest 166 s on 3.11, in parallel with 3.15 |
| push to `dev` | about 180 s | same, two shards |
| release PR into `main`, push to `main` | 1040 to 1450 s | `a2-release` on macos-15 (1215 s) |
| `a2-release` ubuntu-24.04 | 720 s | provision 503 s, tests 151 s, setup-r 33 s |
| `a2-release` macos-15 | 1215 s | provision 740 s, tests 337 s, setup-python 55 s, setup-r 56 s |
| Real-R tests job | 189 s | pytest 100 s, apt 35 s, R engines 22 s |
| `main` docs builds | 28 s + 30 s | `docs` job and Deploy Documentation |
| `test-all.sh` / dogfood | 4 s / 2 s | negligible |

Provisioning the locked R packages is 70% of the ubuntu A2 job and 61% of the macOS
one. It is the only large lever on the release path.

## 2. Ranked proposals

### P1. Speed up A2 provisioning without weakening the release gate

The largest item, release path only. A restored R library is not safe for release
evidence. `tests/a2/runtime_probe.py` reads back six package versions only, so a stale
or poisoned cache holding the same versions could pass, and neither
`verify_a2_aggregate.py` nor `verify_a2_producer_run.py` closes that gap. A cache key
of R version, OS and arch also omits the runner image, the system-library ABI and the
install mode (source or binary).

Plan:
- Release runs (release PR into `main`, push to `main`, `a2-release.yml` dispatch)
  stay cold: no restored cache, so evidence stays as strong as today.
- Non-release runs (manual dispatch on a feature branch, probes) may restore a cache
  keyed on `runner.os`, `runner.arch`, the runner image version, the R version, the
  install mode and `hashFiles('tests/a2/fixture-lock.json','scripts/provision_a2.R')`.
- Cold-run speedup instead: `scripts/provision_a2.R` sets the CRAN repository
  explicitly and `install_version` installs from source, so `use-public-rspm` alone
  changes nothing. Measure a binary install from a pinned Posit Package Manager
  snapshot, and adopt it only if the runtime probe and per-package checksums
  (`packageDescription` `Packaged` and `Built` fields) match across two cold runs.
- If neither is acceptable, the release path stays at about 1400 s and this item is
  rejected; record that in the ledger.

### P2. One composite action for the A2 environment (deferred)

`a2-platform.yml` and `a2-observations.yml` repeat the same steps (read R lock,
setup-r, pandoc, Linux apt libraries, provision, pip install). Codex found no
composite-nesting or secrets obstacle, but the change is not free:
- `tests/a2/test_release_ci.py:33-40` asserts these steps inline in the workflow file
  (setup-python inputs, setup-r `r-version`, pandoc `3.1.11`, the system-libraries
  step and its order before provisioning). Those assertions would need rewriting.
- `tests/a2/required.json` pins four sha256 values (lines 1610, 1631, 1646, 2030) tied
  to the edited test files. Re-pin with `python3 scripts/refresh_a2_manifest.py
  --rehash-only`; never hand-edit.
- The workflow and the composite action are part of the evidence contract, so the
  earlier claim that the acceptance manifest stays unchanged is withdrawn.

About 25 duplicated lines is not worth changing release-gate tests. Revisit only if a
third workflow needs the same environment.

### P3. Stop running A2 three times per release (needs a decision)

A2 runs on the release PR, again on the push to `main`, and a third time if
`a2-release.yml` is dispatched. The release gate is candidate-SHA bound, so the PR run
(merge ref) and the push run (merge commit) are different SHAs and not
interchangeable. Options: (a) leave as is; (b) skip the push-to-`main` A2 when the tag
comes from a dispatched `a2-release.yml`. Do not do (b) without a maintainer decision,
because branch protection and the release flow may depend on the push check.
Recommendation: (a).

### P4. Real-R and locale jobs: dedup the YAML only (deferred)

`real-r-tests`, `locale-regression` and `medfit-historical-smoke` repeat the apt,
`setup-r` and `install.packages` steps. All three already use RSPM binaries
(`ci.yml:192-200`, `locale-regression.yml:6-12,25-29,56-61`) and the engine install
measured 22 s, so no time saving is claimed. A composite `setup-r-engines` action
would only shorten the YAML; if added, include it in the `locale-regression.yml` path
filters.

### P5. Collect CI-side test durations before touching any test (do first)

Locally the slowest tests are the R-gated ones (`test_crantests_r`,
`test_macbuilder_*`, `test_lint_environment`), which skip in the main matrix. The
real-R job runs five files (`ci.yml:210-212`) and `test_lint_environment.py` is not
among them, so some R-gated tests run nowhere in CI; decide whether that is intended.
CI has 4 vCPUs against 18 locally, so the local ranking does not transfer. Add
`--durations=25` to the main pytest step and the real-R step (no behavior change),
then decide. Do not shard or reorder tests until that data exists. The one local
timing (96 s, 4380 passed, 10 skipped) may be contaminated by an overlapping second
pytest run, so treat it as indicative only.

### P6. Smaller items

- On `main` the site builds three times: the `docs` job, `mkdocs build --strict` in
  Deploy Documentation, and again inside `mkdocs gh-deploy` (`docs.yml:30-34`).
  Removing one saves about 30 s off the critical path. Low value.
- `validate` gates three jobs and costs 6 s serially. Dropping the dependency saves
  about 6 s and removes fail-fast on structure errors. Not worth it.
- `local-ci.sh` omits the hardcoded-path grep that CI's `validate` runs. Add it so
  local and CI agree (a parity fix, not a speedup).
- `lib_pytest` in `test-all.sh` reruns 7 test files that the main pytest step also
  runs, and `automated-tests.sh` reruns `test_version_sync.py`. Measured cost is under
  10 s combined. Keep them: they make `test-all.sh` usable standalone.

## 3. Rejected or deferred (so they are not re-proposed)

- Dropping Python 3.12 and 3.13 from release runs: saves runner minutes, not wall
  time (they run in parallel). Defer until billing matters.
- Path filters to skip tests on docs-only PRs: required checks that never report
  block merge, and `tests/test_ci_scope.py` encodes the A2 scope. No measured need.
- Trimming or caching `pip install`: install is 10 s.
- Caching the A2 R library on release runs: rejected by review (P1).

## 4. Ledger (fill in when implemented)

| Idea | Baseline | Result | Verdict |
|---|---|---|---|
| P1 cached A2 R library on release runs | ubuntu 720 s, macOS 1215 s | not safe | rejected by review |
| P1 binary provisioning from a pinned snapshot | provision 503 s ubuntu, 740 s macOS | pending | measure cold twice, compare checksums |
| P2 composite action | n/a | needs test rewrite and 4 re-pins | deferred |
| P4 shared R setup | 22 s engine install | no time saving | deferred |
| P5 durations | none | pending | prerequisite |
| gate de-dup in test-all.sh | 6 s | not worth it | rejected |

## 5. Verification plan

Order: P5 first (zero risk), then the P1 binary-provisioning measurement on a
`feature/*` branch. For P1, dispatch the A2 workflow cold twice and quote both wall
times, the `runtime_probe` versions from the evidence JSON, and per-package checksums.
Run `scripts/local-ci.sh`, `bash tests/test-all.sh` and the A2-first pytest command.
Any change to `a2-platform.yml`, `run_a2_release.py` or the A2 tests changes the
acceptance contract: re-pin with `scripts/refresh_a2_manifest.py --rehash-only` and
have the release verifiers re-run on the candidate. After merging, confirm one real
release PR passes A2 on both platforms.

## 6. Review record

Codex adversarial review (2026-12-15), delegated through the `codex:codex-rescue`
agent; its report does not show the Codex invocation itself. Two blockers (P1 cache
could pass stale packages; P2 breaks inline-setup assertions and four manifest pins),
three important (RSPM does not give binaries here; P4 saving unsupported;
`test_lint_environment.py` absent from real-R), one nit (third docs build). All
applied above. I re-checked the P2 test assertion and one manifest pin myself. The
review did not cover "already done" or "missed opportunities", and did not re-measure
timings; those remain unreviewed.
