# SPEC: `/rforge:r:macbuilder` submits to the macOS builder and never hides the result (#161)

**Status:** revised after grill, adversarial review and the Codex review (artifact binding, D6), 2026-12-06 (`GRILL-macbuilder-2026-12-06.md`). Spec only; no code.
**Version label:** V1 (submit). Classification of results is deferred to V2 (see Out of scope).
**Engine:** a new `rcmd` kind `macbuilder` (R snippet through `devtools::check_mac_*`), same shape as `r:winbuilder`.

## Objective

`/rforge:r:macbuilder [package] [--release|--devel]` submits the package to CRAN's macOS builder after an explicit
confirmation, always shows the result URL, and says plainly what a result can and cannot tell you. Found while shipping
medfit 0.22.2: `devtools::check_mac_release(quiet = TRUE)` hid the URL, so the first submission was unconfirmed. rforge has
`r:winbuilder` and `r:rhub` but no macOS command. `r:cran-status` tells you which CRAN macOS flavors are red and on which
OS and CPU; this command is the "reproduce it" half.

Users: R package maintainers (this author's own packages first). Success: a submission is never silently unconfirmed, and
nothing is uploaded to the public builder without the user having seen what is in the tarball.

## Assumptions

1. Submission goes through `devtools::check_mac_release()` / `check_mac_devel()`, not a hand-written upload to the builder's HTTP API.
2. V1 submits and reports. It does not poll, fetch or classify a result.
3. No state file in V1. The URL is printed and returned in the JSON envelope; saving it belongs to #73 (grill D5).
4. Default flavor is `release`; `--devel` selects R-devel; the flags are mutually exclusive.

## Verified facts (checked 2026-12-06, not assumed)

- **devtools 2.5.2** (installed here): `check_mac_release(pkg, dep_pkgs, args, manual = TRUE, quiet = FALSE)` and `check_mac_devel(...)` call `check_mac()`, which builds the tarball with `pkgbuild::build()` into `tempdir()`, POSTs it to `https://mac.r-project.org/macbuilder/v1/submit`, and **returns the result URL invisibly**. With `quiet = FALSE` it also prints the URL. With `quiet = TRUE` nothing is printed, so the URL is lost unless the return value is kept. (Source read with `print(devtools:::check_mac)`.)
- **`check_mac()` calls `check_installed("httr2")` after the build**, so a missing `httr2` fails late. `httr2` is not in rcmd's `INSTALL_HINT` or `_guard` today.
- **With `quiet = FALSE`, `pkgbuild::build()` writes the whole `R CMD build` log to stdout** (9 lines in a local run); `cli_inform` messages go to stderr. `rcmd._parse_json` already tolerates log lines before the JSON by taking the last parseable line (lib/rcmd.py:59-76).
- **The builder page** (`https://mac.r-project.org/macbuilder/submit.html`, read 2026-12-06) says submitting means you accept its conditions (you hold the copyright or permission to distribute), that you must be the maintainer, and that **uploaded files are exposed: job directories are randomly named but anyone who knows or guesses the name can download them**. It also says the machine by default matches the CRAN M1 build machine; the issue's observed runs reported macOS Tahoe 26.6 arm64, while CRAN's failing medfit flavors are macOS 13.x (`r:cran-status` live run 2026-12-06). The command must never assert the builder's OS; it points to the log and to `r:cran-status`.
- **The upload request can be inspected before it is sent (verified locally 2026-12-06, httr2 1.3.0, devtools 2.5.2, no network).** `httr2::req_perform()` calls `getOption("httr2_mock")` first; a mock that returns `NULL` lets the real request proceed, and one that raises aborts it before any bytes are sent. With `httr2::local_mocked_responses()` around `devtools::check_mac_release()`, the mock received the request, `req$body$data$pkgfile` was a `form_file` whose `path` was the freshly built tarball, and `untar(path, list = TRUE)` listed its members. The call also returned the URL and printed the build log, as predicted.
- **Two builds of the same tree differ in exactly one member (verified locally, scratch package):** the built `DESCRIPTION`, because `R CMD build` stamps a `Packaged:` line. All other members hashed identically. `tools::sha256sum` exists in R 4.6.2 (R 4.5.0 and later).
- **`check_mac()` accepts a package directory only and always rebuilds it** (`pkgbuild::build(pkg$path, tempdir())`), so a previewed tarball cannot be handed to it. Approval therefore has to be bound by content, not by file identity (rule 7).
- **`R CMD build` ships every file not excluded by `.Rbuildignore`**, so a stray `.env` or local data file would be uploaded to a public service.
- **Not verified:** the shape of a mac-builder result page or log, and the real network leg of the submit (both need a real submission, which V1's tests do not make; see Testing strategy).

## Interface

```
/rforge:r:macbuilder [package] [--release | --devel]
python3 -m lib.rcmd --kind macbuilder --path P [--mac-flavor release|devel]
```

- `package`: package directory (default cwd), like `r:winbuilder`.
- **Preview, then confirm, then submit (grill D1, D4, D6).** Submit cannot run without a preview: `--kind macbuilder` requires `--approved-digest D`, and `D` only exists after `--kind macbuilder-preview`.
  1. `python3 -m lib.rcmd --kind macbuilder-preview --path P` builds the tarball once and prints the member listing and the **manifest digest** `D` (rule 7). Read-only except a temp tarball.
  2. The command file has Claude show package, version, maintainer, flavor, the listing, `D`, and the notice that the builder's uploads are reachable by anyone who guesses the job directory, then ask for an explicit yes. No yes, no submit. There is no `--yes` bypass.
  3. `python3 -m lib.rcmd --kind macbuilder --path P --mac-flavor F --approved-digest D` submits. The snippet checks the tarball that is actually about to be POSTed against `D` and refuses on any difference (rule 7).
- **Submit:** status `dispatched` (exit 0) only if every condition in rule 2 holds; otherwise `error` (exit 1) with the cause.
- The text view is rendered by the command prompt from the JSON envelope (rcmd prints JSON only); URL first, then the reminder.

## Data model and rules

1. **URL contract.** The snippet keeps the return value: `u <- devtools::check_mac_release(pkg, quiet = FALSE)`, and ends with one `cat(jsonlite::toJSON(list(submitted = TRUE, url = as.character(u), flavor = "release"), auto_unbox = TRUE, null = "list"))`. `quiet` is never `TRUE`. The JSON object is the **final stdout line**; the `R CMD build` log precedes it and is ignored by the parser.
2. **`dispatched` has one definition.** Exit 0, stdout parses to a dict, `submitted` is exactly `true`, and `url` is a **string** starting `https://mac.r-project.org/`. Anything else is `error`, including: non-JSON stdout, `url` missing, `url` an empty list (`as.character(NULL)`), `submitted: false`, a URL on another host, a timeout. `macbuilder` is **not** added to the `("winbuilder", "rhub")` tuple in `_status_for`, and the envelope does not default `submitted` to true.
3. **Engine guard.** `devtools`, `httr2` and `jsonlite` are all required; a missing one gives status `warn`, `engine_missing` naming it, and the install hint (`httr2` is added to `INSTALL_HINT`).
4. **Bounded run.** `_invoke_r` is called with a timeout (900 s); `timed_out` is an `error`, never `dispatched`. `manual = TRUE` is the devtools default and needs LaTeX; the command text says so and offers no flag in V1.
5. **The reminder is fixed text, not a claim about the builder's OS.** A pass here is weak evidence for older macOS; to see which OS and CPU CRAN's failing flavors use, run `/rforge:r:cran-status`; read the OS the builder's own log reports.
6. **Side effects.** Submit uploads the package (network, outward-facing, not reversible). It is recommend-only for the orchestrator and never auto-run. The confirmation in the Interface section is the gate; the notice in the output repeats it, it does not replace it.
7. **Approval is bound to the artifact that is uploaded (Codex review, grill D6).** The approved thing is a **manifest**: the sorted list of `(member path, digest)` for every member of the previewed tarball, where the digest is `tools::sha256sum` (or `tools::md5sum` when `sha256sum` is absent; this detects accidental change, it is not a security boundary), except that the built `DESCRIPTION` is hashed with its `Packaged:` line removed. `D` is the digest of that manifest text. At submit time the snippet wraps `devtools::check_mac_*` in `httr2::local_mocked_responses()` with a function that, for the one request to `https://mac.r-project.org/macbuilder/v1/submit`, extracts the tarball it is about to upload, recomputes the manifest and `D`, and: returns `NULL` (the real request proceeds) only if it equals the approved `D`; otherwise raises, so **nothing is sent**. It fails closed on anything unexpected: the mock hook is unavailable, `pkgfile` is missing or not a `form_file`, the request URL is not the submit URL, or the recompute errors. A mismatch is `error` with `submitted: false`, names the members that differ, and tells the user to re-run the preview; it is never retried by itself. Consequence: any change to the tree, `.Rbuildignore` or build output between preview and upload forces a fresh preview and a fresh yes. Spurious mismatches (a vignette that embeds a timestamp) fail safe and are accepted.

## Project structure

```
commands/r/macbuilder.md          command file (frontmatter arguments: kept in sync with ## Usage; confirmation step)
lib/r/macbuilder.R                R functions mac_manifest(tarball), mac_preview(pkg_path), mac_submit(pkg_path, flavor, approved_digest); stable return keys (the lib/r/*.R convention; sourced by the snippet, parse-checked in test-all.sh)
lib/rsnippets.py                  r_snippet("macbuilder-preview" / "macbuilder", ..., mac_flavor=..., approved_digest=...) sourcing lib/r/macbuilder.R; _MAC_FN = {"release": "devtools::check_mac_release", "devel": "devtools::check_mac_devel"}
lib/rcmd.py                       kinds "macbuilder-preview" and "macbuilder": --kind choices, --mac-flavor, --approved-digest (required for submit), own _status_for branch, envelope {macbuilder: {url, flavor, note}}, INSTALL_HINT httr2, run()/main() parameter
tests/test_rcmd.py                snippet, status and envelope tests (stubbed R, hermetic)
tests/_check_agent_engines.py     agent-guard list gains the kind
docs/commands.md                  new section; every --flag literal (_check_commands_doc.py): --release, --devel
docs/guides/cran-submission.md    short section next to r:winbuilder and r:rhub
agents/orchestrator.md            recommend-only list gains /rforge:r:macbuilder
```

Command count 46 to 47 touches: `mkdocs.yml` `command_count`, then `scripts/version_sync.py` (README, plugin.json, package.json, CLAUDE.md and AGENTS.md headings), `.claude-plugin/marketplace.json` description by hand, `docs/REFCARD.md`, the `assert commands == N` literal in `tests/a2/test_docs.py`, then `python3 scripts/refresh_a2_manifest.py --rehash-only` with `PYTEST_ADDOPTS` unset, CHANGELOG `[Unreleased]`, and the "46" mentions in `.STATUS` and CLAUDE.md. No new public module, so no reference page, nav entry or `automated-tests.sh` line.

## Code style

Match `lib/rsnippets.py`'s winbuilder branch (a guarded snippet ending in one `cat(jsonlite::toJSON(...))`); the `httr2` check is a second `requireNamespace` guard in the same prefix:

```python
if kind == "macbuilder":
    # the R side does the work: sources lib/r/macbuilder.R, calls mac_submit(), cats one JSON line last
    return _guard_all(("devtools", "httr2"),
        f'source("{_R_DIR}/macbuilder.R"); '
        f'cat(jsonlite::toJSON(mac_submit({p}, "{mac_flavor}", "{approved_digest}"), '
        f'auto_unbox = TRUE, null = "list"))')
```

US English, no emoji.

## Testing strategy

- **Hermetic by default.** R is stubbed; the snippet is checked as text; `run()` is tested with a fake `Rscript`. No test touches the network or uploads anything.
- **Live exercise without an upload (grill D3, strengthened by D6).** Real `Rscript`, real `devtools::check_mac_release`, real `rcmd` parsing, with only the HTTP layer mocked through `httr2::local_mocked_responses()` (verified to work locally, so the real tarball build and the real upload request are exercised, with no network): (a) approved digest matches: the mock sees the real tarball, the call returns the mocked URL after the build log, status `dispatched`; (b) a file is added or edited in the package between preview and submit: refused, the mock records **zero** pass-through requests, status `error`, `submitted: false`; (c) the mocked response carries a URL on another host: `error`; (d) the mock hook is made unavailable: refused, nothing sent. Quote the transcript in the PR body. Each can fail.
- **Not exercised, and reported as such:** the real POST to the builder. It is first exercised by the user's next real submission, after the confirmation step.
- **Planted defects** (mutate, watch the named test go red, revert): skip the manifest comparison and always return `NULL` from the mock (criterion 10); keep the `Packaged:` line in the digest (criterion 1 goes red: every submit refuses); drop `url` from the envelope (criterion 1); treat an empty URL as dispatched (criterion 2); add the kind to the `("winbuilder", "rhub")` tuple (criterion 2 tests for `submitted: false` and non-JSON go red); pass `quiet = TRUE` (criterion 1); skip the `httr2` guard (criterion 6).
- **Gates:** `bash tests/test-all.sh`, the full pytest command, `scripts/local-ci.sh` in the tree the PR ships from; quote exact counts. Run the a2-literal edit and the rehash before the gates.

## Success criteria (acceptance)

1. **URL always shown.** A stub returning `https://mac.r-project.org/macbuilder/results/x/` after noisy stdout gives status `dispatched`, exit 0, and the URL is in the JSON and the rendered text.
2. **`dispatched` has one definition.** Each of: non-JSON stdout, missing `url`, `url: []`, `submitted: false`, a URL on another host, a timeout gives `error`, exit 1.
3. **Flavor flags.** `--release` calls `check_mac_release`, `--devel` calls `check_mac_devel`; both together is a usage error; default is release.
4. **`quiet` is never TRUE** in the generated snippet (test on the snippet text for every flavor).
5. **Confirmation gate.** The command file requires the preview listing, the digest `D` and an explicit yes before submit, and has no `--yes`; a guard test asserts the command text contains the gate and no bypass flag, and `--kind macbuilder` without `--approved-digest` is a usage error.
6. **Engine missing.** Missing `devtools`, `httr2` or `jsonlite` gives `warn` with `engine_missing` naming it and the install hint; `httr2` has an `INSTALL_HINT` entry.
7. **Orchestrator** lists the command as recommend-only; the agent-guard check includes the kind.
8. **No unverified claim in output.** The reminder text contains no builder OS string; a test fails if "Tahoe" or a macOS version appears in the command's output text.
9. Gates green: `test-all.sh` (all checks), full pytest, `version_sync.py --check`, `_check_commands_doc.py`, strict docs build.
10. **Artifact binding.** After a preview, editing, adding or removing any package file (including `.Rbuildignore`) makes submit refuse with `submitted: false`, the mocked HTTP layer sees zero pass-through requests, and the error names the differing members. A change to only the `Packaged:` line of the built `DESCRIPTION` does **not** refuse (two builds of an unchanged tree submit). The mock hook unavailable, a missing or non-`form_file` `pkgfile`, or a non-submit URL each refuse.

## Boundaries

- **Always:** never pass `quiet = TRUE`; JSON as the final stdout line; confirm before upload; verify the uploaded tarball against the approved manifest at the moment of upload and fail closed; state the public-exposure fact; guard `httr2`.
- **Ask first:** a real submission (outside the confirmation flow); `dep_pkgs`; adding a state file (that is #73); polling the builder.
- **Never:** upload anything whose manifest was not approved; auto-run submit from the orchestrator; upload a package that is not the user's; write to the package repo; call the builder's HTTP API directly (the `httr2` hook only inspects what `devtools` is about to send); report a pass as proof for older macOS; add a `--yes` bypass.

## Out of scope (deferred)

- **V2: `--classify URL|FILE` and `lib/_macresult.py`.** Starts only when real result logs are captured as dated fixtures (the two medfit 0.22.2 runs and a clean run). Constraints recorded for it: define how an empty package library differs from one genuinely missing dependency (both end at `checking package dependencies`); decide whether WARNING and NOTE count as `package_ok`; an unparsable log is `unclassified`, never ok; the fetch accepts `https://mac.r-project.org/` only, caps size, and strips control characters from quoted log lines (`urllib` reads `file://`, verified locally).
- **Polling or fetching the result after submit** (the builder takes 5 to 10 minutes). V1 prints the URL and a pointer.
- **Saving the URL to a state file** (#73).
- **`dep_pkgs`** (custom dependency tarballs) and pinned dependency versions (#166).
- **Notifications.**

## Open questions (need a human decision)

1. **Release grouping.** Ship alone as a minor, or together with #163, #164 and #165 (the same CRAN-prep set)?
2. **V2 data.** Where are the result URLs or saved logs from the two medfit 0.22.2 runs and one clean run? Needed before V2, not before V1.
