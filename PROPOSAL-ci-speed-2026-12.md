# PROPOSAL: CI and test speed, de-duplication (2026-12-15)

Status: proposal, revised after two Codex adversarial reviews (section 6). P1 to P4
remain proposals. Three small changes have shipped since: #213 (durations report),
#218 (Real-R tests in parallel) and #219 (a test taken off the network); their
measured results are in section 7. Baselines are GitHub run data for `main` run
49227504843 (c51b102, v2.29.0) plus the last 100 runs, and one local pytest run.
Savings for P1 to P4 are estimates from step timings, not measurements of a change.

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
one. It is the only large lever on the release path. Within it the cost is
concentrated in a few transitive dependencies. From the run 49227504843 logs
(source installs, checked against the log timestamps): `stringi` took 316 s on
macOS (06:34:01 to 06:39:17 UTC) and `ragg` took 144 s on ubuntu (06:36:23 to
06:38:46 UTC). Target those first when measuring any provisioning change.

Baseline corrections (second review, section 6):
- Run 49227504843 was attempt 2. Attempt 1 failed Python 3.15 after 206 s and was
  rerun after macOS finished, so the 1450 s upper figure includes the retry. The
  macOS `a2-release` job at 1215 s is the longest single piece either way.
- Reported by Codex, not re-run by me: `test_guardian.py` failed first in all four
  retried runs of its 100-run sample (49227504843, 48913313645, 48589767674,
  47727177449), which fits the known slow-runner flake class. Investigate that
  before spending effort on provisioning.
- Reported by Codex, not re-run by me: on development PRs the `Real-R` job can be
  the longest (run 49225011915: 167 s against 119 s and 104 s for the two shards;
  run 49222651977: 208 s against 191 s and 196 s). Successful `dev` pushes had a
  median of 196 s over 28 runs. The P5 durations report already covers that job (#213).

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
- Both evidence producers stay cold, not only release runs. A plain feature-branch
  dispatch skips A2, but explicit `a2-release.yml` and `a2-observations.yml`
  dispatches can produce candidate-bound evidence from a feature branch, so a
  branch-based cache policy could contaminate acceptance evidence. Any cached
  experiment must be isolated from acceptance, in a separate workflow or a clearly
  non-evidence run. This replaces the earlier plan to allow a cache on non-release
  runs.
- Cold-run speedup instead: `scripts/provision_a2.R` sets the CRAN repository
  explicitly and `install_version` installs from source, so `use-public-rspm` alone
  changes nothing. A binary install from a pinned Posit Package Manager snapshot is a
  measurement candidate only. The `Packaged` and `Built` fields of
  `packageDescription` are metadata, not integrity checks, and matching them across
  two cold runs does not establish that a binary is the intended artifact (the
  verifier checks the R version and six package versions only). Before adoption
  require trusted artifact SHA-256 digests, dependency provenance, and a
  source-versus-binary behavioral comparison on both platforms.
- If none of this is acceptable, the release path stays at about 1400 s (about 1200 s
  without a retry) and this item is rejected; record that in the ledger.

### P2. One composite action for the A2 environment (deferred)

`a2-platform.yml` and `a2-observations.yml` repeat the same steps (read R lock,
setup-r, pandoc, Linux apt libraries, provision, pip install). Codex found no
composite-nesting or secrets obstacle, but the change is not free:
- `tests/a2/test_release_ci.py:33-40` asserts these steps inline in the workflow file
  (setup-python inputs, setup-r `r-version`, pandoc `3.1.11`, the system-libraries
  step and its order before provisioning). Those assertions would need rewriting.
- `tests/a2/required.json` pins four sha256 values (lines 1610, 1631, 1646, 2030) tied
  to the edited test files. Re-pin with `python3 scripts/refresh_a2_manifest.py
  --rehash-only`; never hand-edit. That script rehashes the test sources each group
  already lists, so a workflow-only edit needs no re-pin by it; any edit to a pinned
  test file does.
- The workflow and the composite action are part of the evidence contract, so the
  earlier claim that the acceptance manifest stays unchanged is withdrawn.

About 25 duplicated lines is not worth changing release-gate tests. Revisit only if a
third workflow needs the same environment.

### P3. Stop running A2 three times per release (needs a decision)

A2 runs on the release PR and again on the push to `main`; a third run happens only if
`a2-release.yml` is dispatched, so "three times per release" is conditional (the
100-run sample held no dispatches). The release gate is candidate-SHA bound, so the PR
run (merge ref, for example 49225041492 on 0e32260) and the push run (merge commit,
49227504843 on c51b102) are different SHAs and not interchangeable. Preserve both. Options: (a) leave as is; (b) skip the push-to-`main` A2 when the tag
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

### P5. Collect CI-side test durations before touching any test (done: #213, analysis in section 7)

Locally the slowest tests are the R-gated ones (`test_crantests_r`,
`test_macbuilder_*`, `test_lint_environment`), which skip in the main matrix. The
real-R job runs five files (`ci.yml:210-212`) and `test_lint_environment.py` is not
among them, so some R-gated tests run nowhere in CI; decide whether that is intended.
CI has 4 vCPUs against 18 locally, so the local ranking does not transfer. #213
(d03b526) added `--durations=25` to the main pytest step and the real-R step (no
behavior change). The durations from 11 later CI runs are analyzed in section 7: no
single test dominates, and the Real-R job was the lever (done in #218). Sharding the
PR jobs is the open follow-up; do not trim individual tests. The one local
timing (96 s, 4380 passed, 10 skipped) may be contaminated by an overlapping second
pytest run, so treat it as indicative only.

### P6. Smaller items

- On `main` the site builds three times: the `docs` job, `mkdocs build --strict` in
  Deploy Documentation, and again inside `mkdocs gh-deploy` (`docs.yml:30-34`).
  The saving is small: in run 49227504760 the strict build step took 11 s and the
  whole deploy step 6 s, and Codex measured the two builds at 10.72 s and 2.61 s.
  Removing one cannot save 30 s and is off the release critical path. Not worth it.
- `validate` gates three jobs and costs 6 s serially. Dropping the dependency saves
  about 6 s and removes fail-fast on structure errors. Not worth it.
- The hardcoded-path grep that CI's `validate` runs is already mirrored:
  `tests/test_harness_hardening.py` (`test_ci_hardcoded_path_grep_is_clean`) checks
  `commands`, `agents` and `lib`, and `local-ci.sh` runs `tests/test_*.py`. The
  earlier claim that `local-ci.sh` omits it is withdrawn. The shell step itself is
  still not run locally; the test covers the same needles.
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
| P1 binary provisioning from a pinned snapshot | provision 503 s ubuntu, 740 s macOS (stringi 316 s macOS, ragg 144 s ubuntu) | blocked | needs trusted SHA-256 digests, provenance and a source-versus-binary comparison; `Packaged` and `Built` are metadata |
| P2 composite action | n/a | needs test rewrite and 4 re-pins | deferred |
| P4 shared R setup | 22 s engine install | no time saving | deferred |
| P5 durations | none | merged (#213, d03b526: `--durations=25` on the main pytest step and the real-R step); 11 runs analyzed in section 7 | done; no single test dominates |
| Real-R tests in parallel (#218, 77f10f7) | pytest step 114 s median, job 204 s median (11 runs) | pytest step 42.6 s and 49 s, job 136 s and 120 s (two runs); 65 passed both | kept; one more run needed per extra confidence |
| `test_urlcheck_403_non_doi_not_classified` live probe (#219, 5632aec) | failed on the `dev` push for bd97aa7 (`assert 0 == 1`) | probe stubbed, guard fixture added; full suite 4401 passed, 10 skipped | fixed |
| shard the PR 3.11 and 3.15 jobs | 199 s and 204 s job medians | not measured; dev-push shards ran 84 to 91 s of pytest | open follow-up |
| gate de-dup in test-all.sh | 6 s | not worth it | rejected |
| third docs build on main | 11 s + 6 s steps | cannot save 30 s | rejected |
| investigate `test_guardian.py` first-failure retries | 4 of 4 retried runs (Codex sample) | no `test_guardian.py` failure in the 11 runs since #213 (the one failure was the urlcheck test above) | open, lower priority; still unreproduced |

## 5. Verification plan

Order: P5 is done (#213 instrumentation, section 7 analysis) and so is the Real-R
parallelization (#218). Next: measure sharding the PR jobs, then the `test_guardian.py`
retry investigation (not seen in 11 runs), then any P1 binary-provisioning measurement, isolated from
acceptance evidence. For P1, dispatch cold twice and quote both wall times, the
`runtime_probe` versions from the evidence JSON, and trusted per-package digests.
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

### Second review (2026-12-16)

A second Codex adversarial review of the merged proposal (PR #212, read-only,
delegated through the `codex:codex-rescue` agent) returned: block P1 adoption, approve
P5. Two blockers (P1 treats `Packaged` and `Built` metadata as checksums; the cache
boundary is ambiguous because explicit dispatches can produce candidate-bound evidence
on feature branches), three important (the baseline hides recurring failures; the
development bottleneck is misidentified; "three times per release" is conditional),
one nit group (path grep already mirrored, `refresh_a2_manifest.py` rehash scope,
docs build cost). All are applied above. I confirmed against the repository and logs:
the `stringi` and `ragg` timings (run 49227504843 logs), the attempt-2 status of that
run, the mirrored path grep, the `refresh_a2_manifest.py` rehash scope, and the deploy
step timings (run 49227504760). Not re-run by me: the `test_guardian.py` retry
pattern, the development-PR Real-R timings, the 28-run median, and the main-push
range of 982 to 1450 s. Not covered by the review: CPU counts, branch protection,
snapshot availability and binary equivalence.

## 7. Measured results (2026-12-16)

Source: the `--durations=25` reports and job timings of 11 `ci.yml` runs since #213
(runs 49716471537 to 49852015926, 33 jobs with durations), read from the run logs and
the Actions jobs API. Test rankings come from each run's top 25 only, so a test that
never reached a top 25 is absent, and summed medians are not wall time.

| Job | Median job time | pytest step | Slowest entry |
|---|---|---|---|
| Real-R (n=11) | 204 s (164 to 227) | 114 s, serial | `test_timeout_is_incomplete` 20.5 s |
| Python 3.15, PR (n=6) | 204 s (193 to 213) | 178 s | `test_slow_sitemap_total_deadline` 10.0 s |
| Python 3.11, PR (n=6) | 199 s (192 to 204) | 176 s | same |
| Python 3.11 shards, `dev` push (n=5, n=4) | 110 s and 104 s | 91 s and 84 s | same |

Findings:
- No single test dominates. The longest main-suite test is 10 s of about 177 s; the
  `test_guardian.py` and `test_docsite.py` entries are 2 to 5 s each. Do not trim
  individual tests.
- On `dev` pushes the serial Real-R job was the longest job, ahead of both shards.
  That confirms the second review's point about the development bottleneck.
- Real-R cases copy their fixture into `tmp_path` and install into their own temporary
  library, so they can run in parallel (read from the tests, then confirmed by two
  runs). #218 added `-n auto --dist loadgroup` and `pytest-xdist==3.8.0` to that step:
  the pytest step went from 113.5 s (run 49852015926) to 42.6 s (run 49853537398,
  `workflow_dispatch` on the branch) and 49 s (PR run 49855221185); the job went from
  a 204 s median to 136 s and 120 s; 65 tests passed in each. Two runs, no timing
  flake seen. What remains is setup (70 to 90 s of non-test time: apt, R, the R engines) plus the
  21 s timeout test, so Real-R is still slightly longer than the `dev` shards.
- PR wall time is now set by the Python 3.11 and 3.15 jobs (about 200 s each). Sharding
  them as `dev` pushes already do is the next lever; the saving is an estimate until
  measured.
- The only failure in the 11 runs was `test_urlcheck_403_non_doi_not_classified` on the
  `dev` push for bd97aa7, a `.STATUS`-only commit. It sent live HEAD requests to
  `example.com` through `rcmd._probe_status`. #219 stubs the probe and adds an autouse
  guard so a probe in that file fails loudly. No `test_guardian.py` failure occurred
  in these runs, so the recurring-failure claim in section 1 is neither confirmed nor
  refuted here.

Review status: #219 was approved by a Codex adversarial review at its final head
(508a7b0). #218 was not Codex-reviewed; its evidence is CI only (the two runs above).
This section has not been reviewed by Codex.
