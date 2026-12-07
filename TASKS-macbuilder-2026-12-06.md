# TASKS: `/rforge:r:macbuilder` V1 (#161)

Plan: `PLAN-macbuilder-2026-12-06.md`. Spec: `SPEC-macbuilder-2026-12-06.md`. Each task is one focused session, touches at most
about 5 files, and ends with its Verify command passing. "PD" is the planted-defect control: mutate the named line, the
named test must go red, then revert. Tests that need R skip with a reason when `Rscript`, `devtools` or `httr2` is absent.

- [ ] **T1: R functions and manifest**
  - Acceptance: `lib/r/macbuilder.R` defines `mac_manifest(tarball)`, `mac_preview(pkg_path)` and `mac_submit(pkg_path, flavor, approved_digest)`.
    The manifest is the sorted `(member path, digest)` list using `tools::sha256sum` (else `md5sum`); the built `DESCRIPTION` is
    hashed without its `Packaged:` line. `mac_preview` builds once and returns `{listing, manifest, digest}`. `mac_submit`
    first self-checks that `httr2` consults its mock (refuses if not), then wraps `devtools::check_mac_*` in a mock that, for the
    submit URL only, recomputes the digest of the tarball it is about to upload and returns `NULL` only on a match; every other
    case (digest differs, hook unavailable, `pkgfile` missing or not a `form_file`, other URL, recompute error) raises before any
    bytes are sent. A tiny fixture package lives in `tests/fixtures/macbuilder/tinypkg/`.
  - Verify: `PYTHONPATH="$PWD" python -m pytest tests/test_macbuilder_r.py -q`. Tests: two builds of the unchanged fixture give the
    same digest; editing, adding or removing a file changes it; a `Packaged:`-only change does not; the self-check refusal fires when
    the mock is simulated as ignored. PD: stop excluding the `Packaged:` line, the same-digest test goes red.
  - Files: `lib/r/macbuilder.R`, `tests/test_macbuilder_r.py`, `tests/fixtures/macbuilder/tinypkg/*`

- [ ] **T2: Python wiring (kinds, status, envelope, guards)**
  - Acceptance: `rcmd` accepts `--kind macbuilder-preview` and `--kind macbuilder`, `--mac-flavor release|devel` (default release),
    and `--approved-digest` (required for submit; its absence is a usage error). `r_snippet` sources `lib/r/macbuilder.R` and prints one
    JSON line last; the guard requires `devtools`, `httr2` and `jsonlite` (`httr2` added to `INSTALL_HINT`; missing gives `warn` with
    `engine_missing`). `_invoke_r` runs with a 900 s timeout; a timeout is `error`. `_status_for("macbuilder")` is its own branch,
    **not** the `("winbuilder", "rhub")` tuple: `dispatched` only on exit 0, a parsed dict, `submitted is True`, and a string `url`
    starting `https://mac.r-project.org/`; everything else is `error` (non-JSON, no url, `url: []`, `submitted: false`, other host,
    timeout). The envelope does not default `submitted` to true. `quiet = TRUE` never appears in any generated snippet.
  - Verify: `... python -m pytest tests/test_rcmd.py -q -k "macbuilder or mac_"`. PD: add the kind to the `("winbuilder", "rhub")`
    tuple, the `submitted: false` and non-JSON tests go red; PD: pass `quiet = TRUE`, the snippet-text test goes red.
  - Files: `lib/rsnippets.py`, `lib/rcmd.py`, `tests/test_rcmd.py`

- [ ] **T3: Real-R integration test (artifact binding)**
  - Acceptance: with real `Rscript`, real `devtools::check_mac_release` and the HTTP layer mocked through `httr2::local_mocked_responses()`,
    through `rcmd.run`: (a) preview then submit with the matching digest returns `dispatched` with the mocked URL, the build log
    before the JSON line ignored; (b) a file edited or added between preview and submit is refused, `submitted: false`, zero
    pass-through requests, error names the differing members; (c) a mocked URL on another host is `error`; (d) the mock hook made
    unavailable is refused with nothing sent. Skips cleanly without R, `devtools` or `httr2`; check that the CI image has them (else
    note it in the PR).
  - Verify: `... python -m pytest tests/test_macbuilder_integration.py -q`; save the transcript for the PR body. PD: skip the manifest
    comparison in `mac_submit` (always return `NULL`), (b) goes red; PD: keep `Packaged:` in the digest, (a) goes red.
  - Files: `tests/test_macbuilder_integration.py`

- [ ] **T4: Command file, orchestrator, agent guard**
  - Acceptance: `commands/r/macbuilder.md` with frontmatter `arguments:` matching `## Usage` (`package`, `release`, `devel`); the flow
    is preview, show package, version, maintainer, flavor, listing, digest and the public-exposure notice, ask for an explicit yes,
    then submit with `--approved-digest`; no `--yes`; the LaTeX note; the fixed reminder text with no builder OS string.
    `agents/orchestrator.md` lists `/rforge:r:macbuilder` as recommend-only; `tests/_check_agent_engines.py` includes the kinds.
    A guard test asserts the command text contains the gate, no `--yes`, and no "Tahoe" or macOS version string.
  - Verify: `... python -m pytest tests/test_macbuilder_command.py -q`; `python tests/_check_agent_engines.py`. PD: add `--yes` to the
    command text, the guard test goes red.
  - Files: `commands/r/macbuilder.md`, `agents/orchestrator.md`, `tests/_check_agent_engines.py`, `tests/test_macbuilder_command.py`

- [ ] **T5: Docs and the count bump**
  - Acceptance: `docs/commands.md` section containing `--release` and `--devel` literally; `docs/guides/cran-submission.md` short section;
    `docs/REFCARD.md` line; CHANGELOG `[Unreleased]`; `mkdocs.yml` `command_count` 46 to 47 then `scripts/version_sync.py`;
    `.claude-plugin/marketplace.json` description by hand; edit `assert commands == 46` to 47 in `tests/a2/test_docs.py`, **then**, with
    `PYTEST_ADDOPTS` unset, `python3 scripts/refresh_a2_manifest.py --rehash-only`; update "46" mentions in `.STATUS` and CLAUDE.md
    (mirror to AGENTS.md).
  - Verify: `python scripts/version_sync.py --check`, `python tests/_check_commands_doc.py`, `bash tests/test-all.sh` (47 checks).
  - Files: about 10 touched, all mechanical

- [ ] **T6: Full gates and evidence**
  - Acceptance: `scripts/local-ci.sh` (run alone, nothing else running, to avoid the timing flakes seen on #173) plus the serial full
    pytest command pass in this worktree; transcripts of the T3 scenarios and exact counts recorded for the PR body. State plainly
    that the real POST to the builder is not exercised until the user's next real submission.
  - Verify: counts quoted; PR opened into `dev` only when asked.
  - Files: none changed (evidence only)
