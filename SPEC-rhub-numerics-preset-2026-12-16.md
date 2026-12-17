# SPEC: `r:rhub --preset numerics` (2026-12-16)

Status: draft, not implemented. Source decisions: `GRILL-numerical-rollout-2026-12-16.md` (D2, D3), `BRAINSTORM-numerical-accuracy-2026-12-16.md` (idea 2). Not covered here: the `stats` oracle-check numerics section (D2, deferred until a package adopts the harness), the N-9 scanner, the sibling-repo N-6 tests.

## Problem

`/rforge:r:rhub` has four presets (`lib/rhub.py:31-36`). `atlas` (an alternate BLAS) is in three of them (`cran-submission`, `cran-submission-strict`, `sanitizers`), so the default already exercises it. Nothing runs R built without long double (`nold`) or Intel MKL (`mkl`), although CRAN runs both as additional checks. The medfit numerical-conventions ADR (N-4, N-8) records that the `noLD` case has never been run. A package author who wants the arithmetic platforms has to know the tokens and pass `--platforms linux,atlas,nold,mkl` by hand.

## Change

Add one preset to `_RHUB_PRESETS` in `lib/rhub.py`:

```python
"numerics": ["linux", "atlas", "nold", "mkl"],
```

- `linux`: the reference run to compare the others against.
- `atlas`: alternate BLAS, already in three presets including the default.
- `nold`: R built without long double (the unrun `noLD` gap).
- `mkl`: Intel MKL BLAS.

R-hub's own platform descriptions come back `NA` from `rhub::rhub_platforms()`, so the meanings above come from the platform names and CRAN's additional-check names, not from R-hub text. State that in the docs.

Not in the default preset and not in `cran-submission-strict`: `nold` and `mkl` add run time and queue cost to every submission check, and the ADR's BLAS protocol (N-8) is still open.

All four tokens exist in a live `rhub::rhub_platforms()` (rhub 2.0.1, checked 2026-12-16) and in `ALLOWED_RHUB_PLATFORMS`. No change to `_RHUB_BROKEN_PLATFORMS`. The same check found one live platform the allow-list lacks, `clang23`, so validation would reject it today; adding it is a separate one-line fix, not part of this preset.

### `--rc-mode` ignores platforms

`--rc-mode` calls `rhub::rc_submit()` with no platform argument (`lib/rsnippets.py:360-366`), so `--rc-mode --preset numerics` would run neither `nold` nor `mkl` and the user would not be told. Required behavior: in rc-mode, when `--preset` or `--platforms` was given, add one advisory finding saying the platform choice is ignored by `--rc-mode` and `nold`/`mkl` did not run, and do not add the `mkl` advisory. This also fixes the same silent drop for the existing presets. Covered by test 7.

### Advisory note

When the resolved platform list contains `mkl` and the run is not `--rc-mode`, by either route (`--preset numerics` or `--platforms linux,mkl`), `_run_rhub` adds one advisory finding to the envelope: "mkl evidence is weak until the platform protocol in the medfit numerical ADR (N-8, proposed) is settled; a green mkl run does not certify BLAS-independence." Severity advisory, never blocks dispatch. This is new code: today `advisories` (`lib/rhub.py:229`) is built only from rhub.yaml preflight findings and reaches the envelope at `:256`, so the new finding is appended after that list is built. `test_run_advisory_rides_along_into_findings` shows the shape to follow.

## Files

| File | Edit |
|---|---|
| `lib/rhub.py` | the preset, a comment line, the `mkl` advisory |
| `lib/rcmd.py` | the `--preset` help string at line 1350, which lists the four names |
| `commands/r/rhub.md` | `preset` argument description (line 15), the Presets table (lines 70-77) and one usage example; keep the `## Usage` body in sync with `arguments:` |
| `docs/commands.md` | the `--preset` row (line 1614) and one example, additive only (the A2 pins are node ids, not file hashes) |
| `docs/guides/cran-submission.md` | the `--preset` row (line 181), the example block (lines 185-189), and a short "When to use `numerics`" paragraph with the MKL caveat |
| `CHANGELOG.md` | an `[Unreleased]` entry |
| `tests/test_rcmd_rhub.py` | new tests below |

No new command, so the command count (50) and `scripts/version_sync.py` surfaces do not change. The existing `test_allowed_platforms_covers_presets` (`tests/test_rcmd.py:1258`) already iterates every preset and will cover the new tokens. Because `tests/a2/test_docs.py` is hash-pinned, do not edit it; re-check with the A2 gate after the docs edits.

Release: ships in the next minor (a new preset value is additive behavior), not in the v2.29.1 patch.

## Tests

1. `test_preset_numerics_platforms`: `_RHUB_PRESETS["numerics"] == ["linux", "atlas", "nold", "mkl"]`.
2. `test_preset_numerics_resolves_and_dispatches`: `run("rhub", path, preset="numerics")` with the R call mocked passes the four platforms to the snippet and returns the `mkl` advisory.
2b. `test_mkl_advisory_for_explicit_platforms`: `run("rhub", path, platforms=["linux", "mkl"])` also returns the advisory; `platforms=["linux"]` does not.
3. `test_preset_numerics_is_not_default`: `cran-submission` and `cran-submission-strict` do not contain `nold` or `mkl`.
4. Planted defect (can fail): remove `nold` from the preset; test 1 must fail. Add `nold` to the default preset; test 3 must fail. Remove `numerics` from the dict; tests 1 and 5 must fail.
5. `test_unknown_preset_lists_every_preset`: the unknown-preset error message lists every key of `_RHUB_PRESETS` including `numerics`. The existing test (`tests/test_rcmd_rhub.py:247-252`) pins only the prefix "Unknown preset", so this one is new coverage.
7. `test_rc_mode_ignores_preset_with_advisory`: `run("rhub", path, preset="numerics", rc_mode=True)` returns the "ignored in rc-mode" advisory and not the `mkl` advisory; the snippet contains no `platforms`. Planted defect: drop the rc-mode branch; the test must fail.
6. Safety: the mocked dispatch asserts zero real R-hub requests (the mock is structural, per `feedback_batch_briefs_make_mocks_structural`).

## Evidence required before the PR (e2e rule)

- Quote the output of the mocked dispatch test (tests 2, 2b, 7) showing the platform list and the advisories. The CLI cannot stub R, and a real run needs a scratch package with `.github/workflows/rhub.yaml`, or `_rhub_preflight()` blocks it.
- Quote the live platform check recipe from `lib/rhub.py` (`rhub::rhub_platforms()`) and its result at PR time.
- Optional, not a gate: one real dispatch on a scratch package that has an R-hub workflow, quoting the run URL. R-hub dispatch is network and mutating; if done, use a throwaway repo and say so.
- Full suite and `scripts/local-ci.sh` in the PR's own worktree, with counts.

## Risks and open questions

0. **Reach.** A package needs `.github/workflows/rhub.yaml` (preflight) before any preset can run. missingmed has none, so the preset cannot reach it until that file is added.

1. **Name.** `numerics` is short and matches the ADR's vocabulary. Alternatives: `arithmetic`, `blas-ld`. Open.
2. **MKL cost and queue time.** Not measured. The first real run should record wall time so the docs can state it.
3. **Token drift.** R-hub adds and removes platforms; the allow-list comment already says to regenerate, and `clang23` shows it has already drifted. What happens at dispatch when a token is removed was not tested; confirm before relying on it.
4. **Misleading green.** Four passes do not show a result is BLAS- or long-double-independent; they show no crash and no check failure on those platforms. The advisory and the docs say so. Numeric comparison across platforms is the package's own test's job (N-8, N-9).
5. **`clang-ubsan` is in no preset.** It is left out of `numerics` on purpose (grill D3: it checks undefined behavior, not arithmetic, and adds a run); reach it with `--platforms`. Whether to add it to `sanitizers` is a separate question.
