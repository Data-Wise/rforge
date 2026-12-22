# Changelog - RForge Plugin

All notable changes to the RForge plugin will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [Unreleased]

### Changed

- `docs:check --standard` now warns on what it used to pass: no `template.light-switch: true` (it used to warn when the switch was present), a navbar setting that drops or replaces the switch (`navbar.structure.right`, `navbar.right` or any `navbar.components.lightswitch` entry), a `navbar.structure` that is not a mapping, `template.bootstrap` set together with `template.bslib.version`, no `bootstrap: 5`, fonts other than Inter, Montserrat and Fira Code, a missing SVG brand mark or package logo, and a missing favicon PNG or `site.webmanifest`. A run with `--fail-on warn` can now fail a site that passed.
- `docs:check --standard` reports an error when `package-local` CSS declares a core `--yz-*` token, `--bs-body-font-family` or `--bs-font-monospace` again.
- `docs:check --standard` reports `incomplete` instead of passing when a pkgdown config candidate is not a regular file, or when a core token name is followed by a colon inside what reads as a comment or string (including a commented-out override).
- `docs:check --standard` judges only the logo pkgdown takes (the first that exists), counts only real PNG files as favicon icons, and accepts `bootstrap: 5.0`.
- Stylesheet findings are clearer: wrong markers are one finding that says to keep package rules in `package-local`, and the messages print the bundled stylesheet's path. A badge audit that did not run now says why.
- The site standard guide's rule table renders whole again, and the opt-in, fix steps and `r:site` pointer are corrected.

### Fixed

- `docs:check --standard` (#300): a FIFO, device or file over 5 MiB at `pkgdown/extra.scss`, `.Rbuildignore`, a pkgdown config or `.rforge.yaml` is `incomplete` instead of blocking the run; a duplicate key in a pkgdown config is `incomplete` (pkgdown refuses the file); a config that is `[]`, `false`, `0` or `''` is no longer read as empty.
- `docs:check --standard` (#301): a core token declared with a comment before its colon asks for review by hand instead of passing; `var(--x` and `@supports (--x: y)` are not declarations; nothing outside the package changes which config or artwork is judged; an unreadable `pkgdown/favicon` or `pkgdown/brand` keeps the other artwork findings; PNG files in `pkgdown/favicon` subfolders must be valid and square; on Python 3.15, artwork behind a permission error is `incomplete` instead of being judged missing or wrong.
- A FIFO `.rforge.yaml` no longer blocks the commands that read its allowlist or manifest path.

---

## [2.33.1] - 2026-12-20

### Fixed

- `docs:check --standard` (#276): `site.profile` (and `site.layout`, parsed but not yet checked) now come from the strict YAML parse, so flow style, quoted keys, block scalars, anchors, `site :` and an empty `layout` are audited instead of returning a false INCOMPLETE; a duplicate key, invalid YAML or missing PyYAML still reports INCOMPLETE. `audit()` returns right after a profile failure (unreadable, ambiguous, missing or unsupported), so those never leave findings beside `state: incomplete`. A `<<` merge key, a duplicate key of any type, multiple documents or a wrong-typed `site`, `profile` or `layout` is INCOMPLETE.
- `docs:check --standard` emoji rule (#278): 4-space or tab-indented prose in lists is scanned (indented code needs a blank line before it and no enclosing list), backslash-escaped backticks no longer open code spans, inline spans may cross line breaks within a paragraph, and a favicon symlink that leaves `pkgdown/favicon` reports a containment error instead of "not a complete PNG".
- `docs:check --standard` emoji rule (#294): a UTF-8 BOM before a fence no longer inverts fence state, and tab or 4-space nested list items are separate paragraphs, so a stray backtick no longer hides emoji. The remaining #294 items are documented approximations.
- `docs:check --standard`: a symlink loop in the audited tree no longer raises `RuntimeError` on Python 3.11 and 3.12 in `lib/_sitestd.py` (found in the v2.33.1 release review).

---

## [2.33.0] - 2026-12-20

### Added

- `/rforge:docs:check --standard` (#262): an opt-in, offline stage that checks a package site against the Yazd site standard (`yazd-standard v1`, the medfit reference). `standard-stylesheet` compares the marked core block of `pkgdown/extra.scss` with the bundled core by hash; `standard-template` rejects `bootswatch`, `theme`, `package`, `bslib.preset` and `bslib.bootswatch`; `standard-buildignore` checks `.Rbuildignore`. It needs `site.profile: mediationverse` in `.rforge.yaml` and PyYAML; with either missing, a duplicate or malformed `site` key, or no pkgdown config, the report is INCOMPLETE instead of clean. One package, never `--eco`. New internal module `lib/_sitestd.py`, bundled assets under `lib/sitestd_assets/`, and `lib.discovery.read_site_profile`. It also checks brand marks (`standard-mark`: no DTD or entity, exact `viewBox`), favicons and the web manifest (`standard-favicon`), emoji in README, NEWS and the site index (`standard-emoji`, warn), and runs the offline badge audit (`standard-badge`; manifest-only rules are `info`, "not evaluable offline"). Logo width and a maintainer-link denylist are not enforced and are listed on the stage. New internal module `lib/_sitemarks.py`. The default run is unchanged. See `docs/guides/site-standard.md`.

---

## [2.32.0] - 2026-12-19

### Changed

- Docs: the CRAN submission guide, `docs/commands.md`, troubleshooting, the release-prep tutorial and `docs/lib-modules.md` now describe the `blocked` revdep verdict and exit codes, the `rforge-cran` block, the policy-watch command and the internal CRAN modules; fixes the "All three" scaffolding count and a stale `rcmd.py` version in `README.md`.

- `/rforge:r:cran-prep` returns `blocked` and exits 1 when the reverse-dependency check fails or is incomplete (behavior change; it was `warn` and exit 0). A `--no-revdep` skip stays `ready` when nothing else blocks, and the other late blockers (`real NOTE(s)`, `tarball-check`) keep `warn` (#243).
- `/rforge:r:cran-prep --check` reads platforms and dates from one fenced `rforge-cran` block in `cran-comments.md` (`read:` and `not-run:` keys) and no longer parses prose (behavior change). The rules `undated`, `ambiguous-date` and `manual-claim` and the `manual_claims` field are gone; new findings are `malformed-block` (also an unclosed fence or a misspelled `rforge-cran` header), `unfilled-block`, `no-check-log`, `legacy-not-run` (prose `Not run`, a warning), `unknown-platform` (exact flavor names), `no-declaration` (a warning: no block was read), `not-on-cran` and a single `manual-review` note. `not_run` is `null` (was `[]`) when no block was read or CRAN could not be read. The draft that preparation writes ends with a block whose `TODO` values keep the audit incomplete until filled in. A package that is not on CRAN yet no longer skips the flavors page (#252, #255, #256).

- `/rforge:badges` follows the 2026-12-18 standard badge set. It reads the two labeled README rows (**Install and cite**, **Health**) and a trailing `<br>`, which it rejected as ambiguous inline badges, so the merged rmediation, medrobust and medsim READMEs failed the audit. It recognizes the Shields r-universe and cranlogs dynamic badges, GitHub release, commits since release, license, paper and CRAN checks. Repository status now stays in the README; R-hub badges are reported as `rhub` and removed by sync (behavior change: the `hub` rule is gone). New findings: `standard` (row or order), `missing` (applicable badge absent; sync never adds one), `sidebar` (the `_pkgdown.yml` sidebar differs from the README rows) and `layout` (info, a README without the rows).
- Dashboard sync writes one table, Package, Install and cite, Health and a hub-only dev column, in place of the Package status and Development tables, and drops R-hub history links from Quick Links (behavior change). The earlier layouts still migrate.

### Fixed

- `r:cran-prep --tag` builds the tagged source from the commit's tree object instead of `git archive`, so `export-ignore` no longer drops files and `export-subst` no longer rewrites them (#258). Paths that name or alias `.git` (`.GIT`, `.git.`, `.\u200cgit`, `GIT~1`, NTFS short names), Windows device or illegal names, drive-like or trailing-dot components, and paths that collide by case or spelling are refused (#257). Blobs stream to disk in chunks with an entry and size cap.
- Test only: `tests/test_crancomments.py` keeps temp drafts and release trees inside pytest's own temp tree. Each run used to leave three `rforge-draft-*` directories in the system temp directory. The guide now says rforge never deletes the temporary draft directory (#252).

## [2.31.0] - 2026-12-17

A minor release: `/rforge:r:cran-prep` can prepare from an exact release tag and audit an
existing `cran-comments.md`, and it no longer reports `ready` after a failed audit or a
remote build that did not dispatch. No new commands (50).

### Added

- `/rforge:r:cran-prep --tag TAG` measures release evidence from an isolated Git archive. `--check` audits existing comments for log freshness, source commit, day counts, read dates and declared platform gaps against CRAN flavor data, and lists CRAN statements for manual comparison without judging them. `--check-log FILE` includes an external log (#165).
- `/rforge:r:cran-prep` adds a blocker, so the verdict is `warn` and not `ready`, when the audit of an existing `cran-comments.md` finds a problem, or when winbuilder or R-hub returns without dispatching. A failed or raised stage keeps its stages, messages, dispatch receipts, retained check logs and tagged source commit, and the tagged pipeline ignores git replacement refs and starts R inside the extracted tree (#165).

### Fixed

- Test only: `test_pending_workload_sigint_retains_direct_child_handle` now reports the spawned PIDs and the guardian's `reason`, `error`, `cleanup_error`, `kill_sent` and `direct_child_reaped` when its reap assertion fails. It failed once on Python 3.15 with only `direct_child_reaped` False, which cannot show whether the child handle was never assigned (`kill_sent` False) or cleanup raised (`cleanup_error` set). The assertion itself is unchanged (#245).
- `/rforge:r:cran-prep` distinguishes skipped and incomplete reverse-dependency checks in `cran-comments.md`. It lists broken packages without claiming that maintainers were notified (#165).
- `/rforge:status` reads explicit progress from `.STATUS` files. Historical percentages and coverage figures no longer inflate package progress. A `📊` percentage counts only when nothing but an end of line, `complete` or `done` follows it and it is at most 100 (`📊 98% coverage` does not), and a bare percent whose sentence wraps onto an indented line (not a bullet, heading or numbered item) does not count either, unless it has a `PROGRESS` keyword or a `complete` or `done` suffix; the first valid one wins.
- `r:revdep` treats a result with a missing, null or malformed `failures` or `new_problems` (including an entry that is not an R package name) as incomplete (`error`), not as an empty result, and the `cran-comments.md` renderer only says "No broken reverse dependencies" when all three lists are present and empty. `revdep.new_problems` is always empty today, so the docs no longer promise a `🟡 new problems` status (#242).

## [2.30.0] - 2026-12-16

A minor release: a new `numerics` preset for `/rforge:r:rhub`, a precedence fix for
`--preset` and `--platforms`, an allow-list fix for `clang23` and a notice when
`--rc-mode` drops a platform list. No new commands (50). One behavior change: with
both `--preset` and `--platforms`, your `--platforms` list now wins.

### Added

- `/rforge:r:rhub --preset numerics` runs `linux`, `atlas`, `nold` and `mkl`: the reference run, an alternate BLAS, R built without long double (CRAN's noLD check) and Intel MKL. It is not in the submission presets because `nold` and `mkl` add run time and queue cost. R-hub's own platform descriptions come back `NA`, so the meanings come from the platform names. A run with an `mkl` platform adds the advisory `rhub_mkl_weak_evidence` (a green run does not certify BLAS-independence; the medfit ADR's N-8 protocol is still proposed). No new command (50).

### Fixed

- Test only: `test_heartbeat_cadence_and_sequence` allows a gap of up to 3 s between guardian heartbeats instead of 1 s. The product cadence is 0.5 s and the stale threshold is 5 s, so the 1 s bound failed on a loaded runner that delayed one beat by half a second. A heartbeat that stops or slows past 3 s still fails the test (checked by slowing the product cadence to 4 s). No product change; the SIGINT-after-spawn reaping suspicion was not reproduced (84 stress runs on Python 3.15) and is left open.
- `/rforge:r:rhub --preset NAME --platforms LIST` now runs `LIST`, as the docs already said (#232). The preset used to win and `--platforms` was dropped without a message, so `--preset numerics --platforms linux` ran `nold` and `mkl` anyway. A misspelled preset name is still an error. If you pass both flags, the run now uses your `--platforms` list; drop `--platforms` to get the preset.
- `/rforge:r:rhub --platforms clang23` is no longer rejected as an unknown platform. R-hub lists `clang23` (rhub 2.0.1) but the allow-list stopped at `clang22`; the list was re-checked against the live platform set on 2026-12-16 and `clang23` was the only missing token.
- `/rforge:r:rhub --rc-mode` no longer drops `--preset` or `--platforms` silently: `rc_submit()` takes no platform list, so the run now adds the advisory `rhub_rc_mode_ignores_platforms` naming the platforms that did not run. This also covers the existing presets.
- The test suite no longer leaves its temp trees behind. A new root `pytest.ini` sets `tmp_path_retention_count = 1` and `tmp_path_retention_policy = failed`, so only failed tests keep their folders. One full run used to leave about 126,000 entries (337 MB) under the user's temp folder and pytest kept the last three runs; macOS deletes that folder's contents at boot, before login, so the backlog slowed startup. A run now leaves about 600 entries. The file sits at the repo root so `rootdir`, and with it the pinned A2 node IDs, does not change.

## [2.29.1] - 2026-12-16

A patch release: two safety fixes in the CRAN tooling and faster, steadier CI.
No new commands (50) and no command-surface change.

### Fixed

- `/rforge:r:macbuilder`: the approval digest now covers the builder flavor.
  A digest previewed for `release` can no longer upload to `devel`, or the
  reverse; the submit refuses and names the flavor. The preview takes
  `--mac-flavor` and reports `flavor` in its envelope (#214).
- `--kind macbuilder --preview` no longer proceeds to an upload. The submit
  kind refuses `--preview` (API, `rcmd.run` and CLI) before R starts; the
  preview is the separate `macbuilder-preview` kind. Found by a Codex
  adversarial review of the v2.29.0 branch (#214).
- `/rforge:r:cran-status --save-baseline` no longer saves a `PENDING` run.
  Rows CRAN had not rechecked replaced the saved OK or WARN ranks, so a later
  WARN or NOTE was reported as `version-changed` instead of `worsened`. The
  save is skipped with a note; rerun once CRAN finishes. Found by a Codex
  adversarial review and reproduced before the fix (#215).
- Test only: `test_urlcheck_403_non_doi_not_classified` no longer sends live
  requests to `example.com` through `rcmd._probe_status`, which made it fail
  on one `dev` push. The probe is stubbed and an autouse guard fails any other
  test in that file that reaches it (#219).

### Changed

- CI prints the 25 slowest tests in the main pytest step and in the real-R
  step (`--durations=25`, #213).
- The real-R CI job runs its tests in parallel with pytest-xdist. Over two
  runs the pytest step went from about 114 s to 43 to 49 s and the job from a
  204 s median to 120 to 136 s, with the same 65 tests passing (#218).

## [2.29.0] - 2026-12-13

Adds README badge checks and dashboard previews, bringing the total to 50 commands.

### Added

- `/rforge:badges` audits one package offline, previews badge changes with
  `--sync` and applies a confirmed edit with `--sync --write`. It leaves
  README rendering to the maintainer.
- `--eco` audits manifest members and previews the mediationverse dashboard.
  `--live` checks registry, workflow and coverage evidence. Harness review
  includes offline badge advice without changing its verdict.
- Badge reports distinguish manual and pull request workflows, confirmed empty
  run histories and inactive Codecov repositories from unavailable evidence.
  Dashboard CI labels follow PR target branches. Coverage badges require
  an explicit production push upload and link the image to that branch.
- The first dashboard migration takes repository statuses from package READMEs.
  Later syncs retain managed statuses when absent from the README. The pkgdown
  workflow link is labeled **Site build**.
- Dashboard sync splits Package status and Development into two tables and
  moves Site build and R-hub history to Quick Links.

### Fixed

- Badge writes reject main and master even when a tag shares the branch name.
  Audits skip unsafe DESCRIPTION inputs, flag R-universe owner mismatches and
  warn about unpublished CRAN badge targets even without a manifest hint.
  Manual-only upload jobs and steps no longer qualify for coverage.

- README sync protects adjacent links and parenthetical notes while allowing
  balanced parentheses in URLs. It recognizes dash-underlined section headings
  and skips YAML metadata and code examples, including fences in lists.
  YAML detection handles a UTF-8 byte order mark and distinguishes URLs from mapping keys.
  Ambiguous opening rules and backslash escapes in badge URLs block sync.

- Dashboard migration rejects unfamiliar columns, annotated legacy rows and
  fenced dashboard examples. It rejects partial tables and nested links,
  recognizes standalone marker lines, protects links next to badges,
  distinguishes inline code from fences and preserves leading and trailing
  spaces on Quick Links and GitHub Actions headings.

## [2.28.0] - 2026-12-11

Adds the R package agent harness: `/rforge:harness:review` (read-only audit) and `/rforge:harness:setup` (the only writer, dry run by default) over the new public module `lib/harness.py`, with git calls hardened against repository-configured commands. 49 commands.

### Added

- `/rforge:harness:review` (48 commands) and the public module `lib/harness.py`: a read-only audit of an R package's agent harness (`.claude/` and `.agents/` skills and agents, the `CLAUDE.md`/`AGENTS.md` pointer region, the optional `harness:` block in `.rforge.yaml`). It detects legacy, headered or no harness and runs the `structural`, `header-invalid`, `artifact-missing`, `placeholder`, `home-path`, `template-drift`, `foreign`, `runtime-drift`, `slot-drift`, `contract`, `push-authority`, `slot-unfilled`, `ignore-entries`, `block-missing`, `runtime-block` and `agents-size` checks. `--expect core|stats`, `--fail-on none|warn|error` (exit 2 on `INCOMPLETE` or `NOT AUDITED`) and `--eco` (bounded, symlink-safe discovery with a summary table). Docs: Command Guide `docs/guides/harness.md`, commands reference, orchestrator `HARNESS` row.
- `python3 -m lib.harness review` now exits 2 on an unknown flag (for example `--fail-onn`) instead of ignoring it; `plan_dir` values that cannot sit in YAML frontmatter are rejected.
- `/rforge:harness:setup` (49 commands): plans, and with `--write` applies, the harness files of an R package. Dry run by default; `--profile core|stats`, `--runtimes claude,codex`, `--new`, `--adopt FILE`, `--format text|json`. Plan rows `CREATE`, `UPDATE`, `EDITED`, `FOREIGN`, `KEPT`, `ORPHAN`, `SKIP`; refuses (writing nothing) on symlink, hard-link or escaping targets, a home path in the render, malformed pointer markers, a flag that disagrees with the `harness:` block, and a dirty or ignored file it would rewrite. Writes use a temp file and rename with a bytes check before each file, stop on the first mismatch (`partial`), delete nothing and make no backup. Recommend-only for the orchestrator. Deferred: change history (`--reason`, `record-drift`), historical contract manifests, descriptor-anchored writes.

### Security

- `lib/harness.py` runs every git call through one hardened helper (`core.fsmonitor=false`, empty `core.hooksPath`, `GIT_CONFIG_NOSYSTEM`, `GIT_ATTR_NOSYSTEM`, `GIT_OPTIONAL_LOCKS=0`, `GIT_DIR`/`GIT_WORK_TREE`/`GIT_INDEX_FILE` dropped), and `setup` fails closed with `untrusted-git-config`: before `git status` it reads the repository-local and worktree config (only `git config` runs first) and refuses on any key outside an allowlist (core file-mode keys, `core.fsmonitor=false`, user, branch tracking, remote url/fetch/pushurl, gc/pull/push/color/advice). Filters, textconv, merge drivers, includes, extensions, promisor remotes, hooks paths, credentials and `insteadOf` are refused; an unreadable `config.worktree` is refused. The finding names the first keys, never the values. `git status` ignores submodules (`--ignore-submodules=all`), and a harness target inside a submodule gitlink is refused. Git LFS repos (`filter.lfs`) are refused in v1.
- `setup` review round (Codex): a `.rforge.yaml` that is not a plain block-style mapping (flow mapping, sequence, scalar, document markers, tab indentation, byte-order mark) is refused with `config-append` and the block text to add by hand, instead of being appended to and corrupted; in a package below the git toplevel the dirty check now compares package-relative paths; every destination (not only existing files) is checked against submodule gitlinks, and a tracked file deleted locally is refused with `tracked-deletion` instead of being recreated; a `.git` entry whose repository git cannot read (failure, timeout, bare checkout) refuses with `git-unavailable` instead of skipping the dirty check (a directory with no `.git` above it still skips and says so); a FIFO, socket or device named like a harness file is refused with `non-regular-file` and never opened (`review` reports it `unreadable`); setup's own added bytes may not carry a home path (`home-path`) and report diffs redact home paths to `<home>`.
- Fixed: setup writes `.rforge.yaml` and the ignore files before the pointer files, so an interrupted first write converges to the same bytes (the `^AGENTS\.md$` line no longer depends on a half-written `AGENTS.md`); `--adopt` refuses a CRLF file instead of rewriting its line endings; a legacy `Agent harness` heading may have up to three leading spaces.

## [2.27.0] - 2026-12-07

Adds an opt-in `r:cran-prep --submission-holds` check of CRAN's submission rules (a tarball already in an incoming queue, the 48-hour settle time, the 1-2 month spacing guidance, a version that does not increase) and a CRAN policy-change watch. Docs only otherwise: the home page lists the right release and the three migration pages follow the ADHD page pattern. 47 commands, no command-surface change.

### Added

- `r:cran-prep --submission-holds` (opt-in, network, advisory): a `submission-holds` row that reads CRAN's public incoming-queue, package and archive pages and warns on a tarball already queued, a package published under 48 hours (`settling`) or 30 days (`too_soon`) ago, or a DESCRIPTION version not above CRAN's. The 1-2 month spacing is CRAN's guidance, so 30 to 59 days is info only. An unreadable page is `incomplete`, never a pass; it never blocks `ready`.
- Internal module `lib/_cransubmit.py` with a policy watch: `python3 -m lib._cransubmit policy [--save]` compares CRAN's policy page against a saved snapshot and reports when a pinned rule phrase (spacing, pending hold, 48 hours, 2 weeks, version increase) is missing.

### Documentation

- The home page's "What's new" section listed the v2.25.0 changes under a v2.26.0 heading; it now lists v2.26.0 and keeps 2.25.0 in a collapsed note. The README gains the missing locale-collation bullet.
- `docs/migration/` pages gain the TL;DR, time line and next-step block of the documentation design system.

## [2.26.0] - 2026-12-06

Adds `/rforge:r:cran-status` and `/rforge:r:macbuilder` (45 to 47 commands), advisory locale-collation and CRAN-mode test stages in `r:cran-prep`, and a CI job that runs the real-R tests.

### Added

- `/rforge:r:cran-prep` locale-collation advisory stages (#162, PR #167): `locale-use` scans for executable locale setters and likely collation-sensitive calls, and `locale-emul` reproduces accepted-but-ignored `LC_COLLATE`/`LC_ALL` changes in a separate R process under C collation with a UTF-8 `LC_CTYPE`, reporting test failures, skips, passes and incomplete runs separately. Both are advisory and keep the ready/blocker contract. The scan is file-level and heuristic, not a control-flow proof, and the emulator uses source testthat tests, not CRAN's builders or ICU collation.
- `/rforge:r:cran-prep` CRAN-mode test report (#163, no command-count change): an advisory Tier 4 stage `cran-tests`, run by default after `locale-emul` and before `revdep`, builds the tarball, installs it to a temporary library and runs the package's own `tests/testthat.R` with `NOT_CRAN` and `CI` removed and a JUnit reporter injected, then reports files present, files run, files filtered out, tests skipped and local elapsed time. It warns (never blocks `ready`) when files are filtered out, a file is all-skipped, no file ran, or `tests/testthat.R` never calls `test_check()`; it is `incomplete`, never a pass, on missing engines, install failure, timeout (15 minutes), unparsable XML or an overridden reporter. `--no-cran-tests` skips it; `python3 -m lib.rcmd --kind cran-tests --path P` runs it alone. Recommend-only for the orchestrator. Documented in the cran-prep command, `docs/commands.md` and the CRAN submission guide.
- `/rforge:r:macbuilder` (#161, 47 commands): submits the package to CRAN's macOS builder (`devtools::check_mac_release()` or `check_mac_devel()`) only after a preview and an explicit yes, and always prints the result URL. The preview lists the package, version, maintainer, every tarball member and a manifest digest; the submit takes `--approved-digest` and refuses, sending nothing, if the tarball about to be uploaded differs from the previewed one. States that the builder exposes uploads to anyone who guesses the job directory, makes no claim about the builder's OS, and points to `/rforge:r:cran-status` for the OS and CPU of CRAN's failing flavors. Recommend-only for the orchestrator; no bypass flag; V1 does not poll or classify the result.
- `/rforge:r:cran-status` (#160, 46 commands): reads CRAN's check pages for a package (`check_results_<pkg>.html` and `check_flavors.html`), joins each flavor to its OS and CPU, classifies failures (`tests`, `install`, `examples`, `vignettes`, `other`, `unclassified`), flags slow builders, and diffs against a saved baseline (`--baseline`, `--save-baseline`, `--accept`). Headline `INCOMPLETE > NOT-ON-CRAN > FAILING > PENDING > WARNINGS > CLEAN`; exit `0` clean or no regression, `1` failing or regression, `2` incomplete, `3` not on CRAN. Fails closed: any row that does not parse makes the report INCOMPLETE, and a baseline never advances after INCOMPLETE or NOT-ON-CRAN or past a regression without `--accept`. New public module `lib/cranstatus.py` over five internal modules (`_cranio`, `_cranparse`, `_cranstate`, `_cranclassify`, `_crandiff`).

### Changed

- CI: a dedicated `real-r-tests` job installs R with `testthat`, `pkgbuild`, `jsonlite`, `xml2`, `httr2` and `devtools` and runs the cran-tests and macbuilder real-R tests; it fails if any of them skips. The main matrix has no R, so these tests skipped there before (#188).

### Fixed

- `/rforge:r:macbuilder`: the preview now writes the manifest record that lets a refusal name the changed files on a fresh machine. `Sys.readlink()` is `NA` for a missing path and `nzchar(NA)` is `TRUE`, so the record was never written and `differing` was always empty; stale records from earlier local runs had hidden it (#188).
- `r:cran-prep` `cran-tests` stage: a top-level `skip_on_cran()` in a file that follows another file is now found (testthat reports it inside the preceding file's suite), so such files are no longer listed as filtered out; a package whose `tests/testthat.R` never calls `test_check()` reports only that finding (#187).
- `r:cran-prep` `cran-tests` stage: a `tests/testthat.R` that exits with an error although no test failed (for example a statement after `test_check()` that stops) is now a `driver_error` finding and `warn`, not `ok`; the result line gains an optional `driver_error` field.
- `r:cran-prep` `locale-emul` stage: a run where every test skips is now `incomplete` (`warn`), not `pass`, because no test exercised the emulated collation.
- `r:cran-prep` `cran-tests` stage: failing tests in the CRAN-mode run now give a `tests_failed` finding and `warn`, not `ok`; the run drops `NOT_CRAN` and `CI`, so a CRAN-only failure passes the earlier stages.
- `r:cran-status --save-baseline` without `--baseline` now reads the existing snapshot and refuses to overwrite it with a regression unless `--accept` is given; an unreadable snapshot is replaced.

## [2.25.0] - 2026-12-01

Adds `/rforge:docs:check --release-docs` and shortens CI with pytest-xdist and sharding.

### Added

- `/rforge:docs:check --release-docs` (#121): opt-in, advisory release-docs drift rules in `lib/docaudit.py` (new internal module `lib/_docrelease.py`). `release-version-agree` (README version claim or hard-coded CITATION version differs from `DESCRIPTION`), `release-news-heading` (no NEWS heading for the version), `release-news-wording` and `release-prose-wording` ("development version"/"unreleased" in the current NEWS entry, README or articles once the version is tagged), and `release-status-version` (info: `.STATUS` `version:` or `CLAUDE.md` `**Version:**` names a stale version). Historical NEWS entries, quotes and code are never flagged; without readable git tags the tag-dependent rules are skipped and the report is INCOMPLETE. The default run is unchanged.

### Changed

- CI test job: the wall-clock a2 tests are split into two xdist groups (`test_guardian.py` alone, the other three together) so they run on two workers in parallel, shortening the push run on dev.
- CI test job: pushes to dev split pytest across two 3.11 shards (`tests/conftest.py --shard I/N`, a deterministic split that keeps each xdist group whole); `test-all.sh`, dogfood and e2e run on shard 1 only. Other events are unsharded.
- `scripts/local-ci.sh` runs pytest with pytest-xdist (`-n` up to 8 workers, `--dist loadgroup`), runs the venvs concurrently, accepts `--serial`, and writes `.local-ci/evidence.json` (HEAD, dirty flag, per-step rc, seconds and pytest counts). `tests/conftest.py` puts the four wall-clock a2 test files in one `serial-timing` xdist group. `test-all.sh` warns when pytest-xdist is missing.
- CI: a push to `dev` runs the test job on Python 3.11 only; pull requests and `main` keep their matrices.
- New `scripts/goal-check.sh` checks the local-first CI goals (L1-L4 local, H1-H2 hosted); read-only.
- `scripts/version_sync.py` also stamps `mkdocs.yml` `extra.rforge.prev_version` and `release_date`, read from the dated `## [X.Y.Z] - YYYY-MM-DD` headings in `CHANGELOG.md`, and `--check` flags drift in them. Add the dated changelog heading before running it; it skips both values while the changelog has no heading for the version.
- `scripts/refresh_a2_manifest.py` gains `--rehash-only` (re-pin the sha256 of edited test files without collecting), scrubs `PYTEST_ADDOPTS` when it collects (a shell-level `-q` made it drop every manifest node), and refuses to reconcile against an empty collection.

## [2.24.0] - 2026-11-30

Adds `/rforge:announce` (45 commands) and a local CI mirror, and trims the pull request CI matrix.

### Added

- `/rforge:announce` and `lib/announce.py`: draft release posts for LinkedIn, Bluesky and Mastodon and check them against the release tag (version, exports, new-since, numbers with opt-in `--run`, citation, install line, length, style, optional `--network`). Never posts and never writes to the package repo. 44 to 45 commands. Packages that export through `exportPattern()` get MANUAL results instead of a false FAIL, and a failing `git archive` under `--run` exits with code 2 and an error message instead of a traceback (PRs #144, #148, #149).
- `scripts/local-ci.sh`: runs the slow CI jobs locally (pytest per venv, strict docs build, `test-all.sh`, dogfood and e2e) from the tree it lives in. It unsets `PYTEST_ADDOPTS`, whose `-q` otherwise breaks the A2 manifest tests (PR #145).
- `/rforge:announce` entries in `docs/REFCARD.md`, and command counts updated to 45 across the README, docs and site description.

### Changed

- Pull requests into `dev` run the test job on Python 3.11 and 3.15 instead of all four; pushes, release PRs into `main` and manual runs keep 3.11, 3.12, 3.13 and 3.15 (PR #145).

## [2.23.1] - 2026-11-18

Docs-only patch: an ADHD-friendly redesign of the documentation site. No command, flag or
library behavior changes (44 commands).

### Added

- A documented ADHD design system: `docs/reference/adhd-design-system.md` and a rewritten
  `docs/stylesheets/extra.css` (light and dark tokens, 17px body text, 68ch measure, opt-in
  `.adhd-tldr`, `.adhd-meta`, `.adhd-next` and `.adhd-steps` components, focus ring, reduced
  motion, 44px touch targets). `scripts/check_docs_adhd.py` is an advisory checker for the
  page pattern and is not part of any gate.
- A "What do you want to do?" card grid, a "which command?" flowchart and a 5-minute path on
  the home page and quickstart. A "Jump to a command" index and per-family TL;DR on `commands.md`.

### Changed

- Navigation: Learn and Reference are regrouped into labelled sections (at most seven items
  each) and the site description says 44 commands. Theme features `toc.follow`, `navigation.path`
  and `navigation.footer` are on.
- Pages carry a TL;DR, a time line and a closing "Next steps" block: 17 tutorials, 11 guides, 10
  top-level pages and the A2-frozen pages (additive only). The advisory checker counts on the
  54 hand-written pages: TL;DR 41 to 50, time line 24 to 47, next-step block 11 to 45.
- `CLAUDE.md` and `AGENTS.md` replace the "Don't write custom CSS" rule with the design-system rule.
- Body text is 17px (was 14px) and tables are 0.75rem.
- The home page "What's new" section describes the current release; it listed v2.20.1 fixes under the current version. The older notes are collapsed under their own versions.

### Known limits

- `reference/docaudit.md` is generated and has no TL;DR, time line or next steps; fixing that needs
  a change to the generator.
- A few old quickstart anchors (the mid-page "Next steps" and some troubleshooting and
  performance headings) are no longer headings, so deep links to them no longer resolve.

## [2.23.0] - 2026-11-17

### Behavior change

- Previously-incomplete `development.mode` and Quarto sites are now audited by `--site`, so a
  `/rforge:docs:check --site ... --fail-on warn|error` run that used to exit 2 as `incomplete` can now
  complete and fail on real findings. Pass the source `url` plus the development prefix as `--site`.

### Added

- `/rforge:docs:check --site` audits Quarto (`.qmd`) articles and pkgdown
  development-mode sites (#111): `.qmd`, `.Rmd` and `.rmd` articles map to
  `articles/*.html` (nested ones included), and `development.mode` (`auto`,
  `default`, `release`, `devel`, `unreleased`) resolves from the pinned
  `DESCRIPTION` version with pkgdown 2.2.1's rule. The stage records the mode
  and the assumed pkgdown rule version.
- Site stages carry `content_freshness: "unverified"` and `deploy_layout: "unverified"`,
  and a clean text report reads `no findings; site content freshness and deploy layout
  unverified`: a complete stage means route presence only. The workflow and script
  scan that guards the deploy layout is best effort and not exhaustive; the marker is a
  fixed property of the stage, not a result of the scan. Known residuals (not patched):
  an allowlisted program that loads a script (`awk -f`, `sed -f`), `gh repo sync` and
  other `gh` subcommands that update content, and deploy credentials in a workflow with
  read-only `contents`.
- Differential tests against pkgdown 2.2.1 (`package_vignettes`, `dev_mode_auto`,
  `as_pkgdown` mode and Bootstrap resolution) in `tests/differential/`. They run
  by hand where R, pkgdown, the R `quarto` package and the Quarto CLI exist,
  skip elsewhere and are not part of the A2 gate.

### Changed

- `--site` must equal the source `url` plus the development prefix (`<dst>/` for
  `devel` only); the audit never appends it. A mismatching base, a Bootstrap 3
  devel site, an unknown mode or destination, or an absent or unparseable pinned
  `DESCRIPTION` version (for every mode) is `incomplete` before any request.
- Configuration discovery follows pkgdown (first existing file, no merge) and
  reads `inst/_pkgdown.yml`/`.yaml`; any non-root configuration is still an
  overlay and keeps the stage incomplete.
- Workflows are scanned at the pinned SHA, not the working tree, and a job-level
  `uses:` (reusable workflow) in any workflow is unverifiable even with `--ref`
  (a generically named reusable workflow can deploy the site). `PKGDOWN_DEV_MODE` is still refused. The pre-network stop is a
  structured condition instead of a substring match on "development".
- Article exclusions follow pkgdown's rules: `^tutorials` applies to the
  directory part only, and `.md`/`.Rmarkdown` files are ignored, not unsupported.
  Non-HTML articles (`pkgdown: extension: pdf`, Quarto `format: pdf`) and
  the route-changing keys `output_file`/`output-file`, `output_ext`/`output-ext`,
  `output_dir`/`output-dir` and `knit` are refused and no longer yield a false `site-missing-page` or
  `site-unreleased-page`. Root redirects and general overrides are follow-up #123.
- A2 live smoke pins its real sites to commits. medfit and probmed must now be
  audited complete with checked routes, HTTP requests, zero missing routes and no
  warn/error findings (the observation fails otherwise; medfit is re-pinned to
  `20fecf7`: `6d226fb`, which matches the live site, plus the `.rforge.yaml`
  `docs.site.nonpublishing-branches` declaration for its `qc-results` push; the commit is on the
  origin branch `feature/rforge-pin-qc-results`), and glue (`template.package`) is the real site that must stay
  incomplete. Required A2 nodes changed: `test_release_mode_and_destination`
  (devel/destination now supported; two refusal cases added), and the bodies of
  `test_unsupported_layout_retains_supported_routes[quarto|extension]`,
  `test_site_cli_thresholds[*-unsupported]` and
  `test_destination_and_workflow_mode_integration[workflow-dev]`. The A2
  manifest and acceptance evidence need re-attestation for this candidate.

### Fixed

- `docs:check --site` no longer reports a false `complete` in seven cases found by the
  adversarial review of this change: non-ASCII paths (`git ls-tree` output is now read
  NUL-separated, so `vignettes/café.Rmd` and a package in a `café/` subdirectory are
  expected); `---` inside a front-matter value (front matter is parsed by delimiter
  lines, closed by `---` or `...`); symlinked vignettes (refused, never read as content);
  directory-level `_metadata.yml`, `_quarto-*.yml`, nested `_quarto.yml` and `_output.yml`
  (refused; pkgdown's behavior for them was not rendered); `PKGDOWN_DEV_MODE` in a local
  composite action or a root/package `.Renviron`/`.Rprofile`, and a deploy below the site
  root (`deploy_to_branch(subdir = )`, a Pages `target-folder`) now stay incomplete;
  deeply nested YAML, malformed workflow structure (null job, list `jobs`, string step,
  `with:` null) and YAML alias bombs return an incomplete stage with a specific reason
  instead of raising or hanging.
- `docs:check --site` decides that a repository is a pkgdown site from a pkgdown config for
  the package at the pinned ref (any of the six config locations), not only from workflow
  wording. A Pages `target-folder` deploy therefore stays incomplete when build and deploy
  are in separate workflows, or the build is in a local composite action, and neither names
  pkgdown. Tradeoff: a pkgdown package with an unrelated `target-folder` deploy (for example
  a coverage report) is reported incomplete. A workflow that names pkgdown still counts when
  there is no config file.
- `docs:check --site` detects its route-moving signals from the parsed YAML where YAML is the
  format, and from tolerant text only for R and shell code. A quoted, single-quoted, escaped,
  flow-mapping, aliased or differently cased `target-folder` key (and the peaceiris
  `destination-dir` input) in a workflow or local action, `PKGDOWN_DEV_MODE` in any case or
  split across `paste0()` parts, a quoted or backticked `subdir` argument, an `as-is` or
  differently cased article key, and a workflow that only mentions `PkgDown` or uses
  `setup-pkgdown` are now caught. Names built any other way are still not detected.
- `docs:check --site` follows the scripts a `run:` step executes (`Rscript`, `R -f`/`CMD BATCH`,
  `bash`/`sh`, `python`, `source`, `./x`, `make`, R `source()`/`system()`), read at the pinned
  ref up to five levels and 40 files, and applies the run-body detections to each, so
  `run: Rscript scripts/deploy.R` with a `deploy_to_branch(subdir = )` call inside is no longer
  `complete`. In a pkgdown repository a script reference that cannot be scanned (missing,
  symlinked, outside the repository, absolute, dynamic, binary, oversized, over a cap) is
  `incomplete` with "script reference unsupported", for every workflow that may publish.
  Tier 1 always counts (pkgdown wording, a Pages or deploy action, `deploy_to_branch`/`gh-pages`,
  `pages`/`id-token` write, a checkout given a secret, an explicit-branch `git push` such as
  `git push origin HEAD:site`, and a command that names a remote target: `rsync`/`scp` to a host,
  `aws s3 sync|cp|mv` to `s3://`, `netlify`/`firebase deploy`, `vercel`, `surge`). Tier 2 counts
  only when the pinned tree tracks the pkgdown destination (`destination:`, default `docs/`, plus
  any destination a build call names; a directory holding only `.gitkeep`/`.keep`/`.gitignore`/
  `.gitattributes` is untracked, while `.nojekyll` or a submodule counts): `contents: write`, a
  default-branch or refspec-less `git push`, a push action, or no `permissions:` key. A repository
  declares branches that never carry site files in `.rforge.yaml` `docs.site.nonpublishing-branches`
  (read at the pinned ref); a push to one is tier 2. A reusable workflow shares capability with its
  caller, and an unresolvable callee counts as capable. Read-only workflows are relaxed, and the
  reason names the tier and the evidence. `make` follows `include`, `-include` and `sinclude`. A clean
  readable script never blocks. A signal inside an R comment still blocks. A command that builds or
  stages the destination counts as tier 1 whether or not the tree tracks it yet (`git add`/`git commit`
  naming it, `git add -A`/`.` after a pkgdown build, `git subtree push`, `git worktree add`, `cp`/`mv`/
  `rsync` into it), so a workflow that generates `docs/`, force-adds and pushes it is strict; a push of
  `data/history.csv` stays tier 2. A workflow that stages everything (`git add .`/`-A`/`-u`,
  `git commit -a`, an auto-commit action) and pushes the default branch is treated as publish capable
  and is an incomplete reason: the audit does not try to prove it builds no site (a `tee`, a download,
  an extraction or a script that writes `docs/` cannot be enumerated away); named pathspecs outside the
  destination stay tier 2; a stage is named only when every pathspec is a plain literal path outside the
  destination (a wildcard only below a literal first directory, as in `man/*.Rd`), so pathspec magic (`:(top)docs`), `--pathspec-from-file` and index-changing git plumbing
  (`update-index`, `read-tree`, `commit-tree`, `checkout-index`, `apply`, `am`, `stash`) stage everything
  and an unknown form fails closed; a workflow that stages everything and runs a program whose name is computed
  (such as a push through `$(command -v git)`) is tier 1 even with no visible push. Build output can also reach the staging workflow from another
  workflow: a workflow that stages and pushes is tier 1 when it downloads build output
  (`download-artifact`, `gh run|release download`, `curl`/`wget` of an archive, a `workflow_run`
  trigger), when any other workflow in the repository builds the site, or when anything it reaches
  could not be resolved (a failed script or action reference, a cap, `eval(parse())`, a document
  render, any executable outside a short allowlist of benign utilities such as `python -m <module>`,
  `python -c`, `uv run <tool>`, `node` or an unlisted binary: the build may hide behind it); with none of these
  it stays tier 2. Every such reference is then an incomplete reason for that workflow only. Known gaps (documented, not fixed): scripts fetched at runtime, a
  script that pushes from a no-signal workflow, site files that reach a staging workflow by a route the scan cannot read
  (a custom action fetching from another repository, a submodule update, a checkout of another ref)
  with no build, download or unresolved reference anywhere in the repository, unlisted
  executables and `knit`/`render` in a workflow that cannot publish (wrapper options such as `env --` are parsed
  first, a repo-relative path is read even with an allowlisted basename, a literal absolute path outside the system
  bin directories is opaque, and so is a wrapper option that changes what runs or where: `env -S`/`-C`, `sudo -D`/`-i`/`-s`; a `gh api` write, `gh workflow run`,
  `gh pr merge` and `gh release create|upload|edit|delete` are a publish signal) (an opaque build in any workflow that may
  publish, a Pages deploy included, is an incomplete reason), a Python or shell script
  that builds the site through a module it imports, actions from other repositories (beyond the
  fail-closed reusable-workflow rule), manual deploys, and a site branch mislabeled in
  `docs.site.nonpublishing-branches`. That key is an unverified maintainer declaration in the same
  trust class as `site.allowlist`: the engine cannot see what a branch serves without a live GitHub
  Pages API call, which the offline default forbids, so a mislabeled site branch yields a wrong
  `complete`. Disposition: accepted and documented; the site stage reports
  `nonpublishing_branches_honored` and the text report prints an info line whenever a push was
  classified tier 2 because of the declaration, so the exemption is visible to the reader.
- `docs:check --site` counts a sitemap entry only when it is a `loc` that is a direct child
  of a `url` in the sitemaps.org 0.9 namespace. A `loc` inside an image/video/xhtml
  extension element, nested elsewhere or outside a `url` no longer satisfies an expected
  route. A `urlset` with no namespace or another namespace is incomplete with a specific
  reason instead of being counted. Each `url` must carry exactly one nonempty `loc`: a `url` with two
  (an unrelated page before the expected one), none or an empty one makes the sitemap incomplete
  (`malformed sitemap entry`) instead of letting the extra `loc` satisfy a route.
- The A2 live-smoke observation records `deploy_layout` for each site run, and the shared
  soundness predicate (producer and verifier) requires `deploy_layout: "unverified"` on every
  supported site run, so evidence that omits the qualification is not release evidence.
- The A2 verifier requires the rendered-docs evidence to name exactly the seven configured pages
  (), each once, each inspected with a valid hash; an unnamed, duplicated,
  extra or missing page is not rendered-docs evidence.

---

## [2.22.2] - 2026-10-31

### Added

- Source-only Codex adapter 0.2.0 adds `rforge-lint`, reusing the existing lint
  engine with fresh-process, installed-source and CI-environment evidence. No
  engine or Claude command-surface change; installation and fresh-session
  verification remain separate.

### Changed

- Limit embedded A2 platform evidence to `main` and PRs targeting `main`, keeping
  expensive release runs out of ordinary dev CI.
- The lint regression retains dependency libraries when adding its fixture
  library and exercises dependencies available only through `R_LIBS_USER`.
- Fast CI pins pytest 8.4.2, loads A2 options before parsing, and supplies the
  checkout on `PYTHONPATH`; that change left the A2 manifest content as it was.
- Lint command and quality guide distinguish CI parity from loaded-session
  results, diagnose stale installed namespaces, and recommend explicit testthat
  namespaces in helpers.
- The A2 release gate requires `ubuntu-24.04` and `macos-15` instead of
  `ubuntu-24.04` and `macos-14`, because GitHub retires the macOS 14 runner image
  on 2026-11-02 (#115, #117). The platform set stays exactly two, `validate_review`
  is unchanged, and the v2.22.0 and v2.22.1 acceptance evidence recorded on
  `macos-14` stays valid.
- The A2 workflows pin `pytest==8.4.2` like fast CI: an unpinned install resolved
  pytest 9.2.0, which changes the manifest's parameter IDs.
- `actions/upload-artifact` 4 to 7 (#109) and `actions/download-artifact` 4 to 8
  (#118); a throwaway workflow verified the same-run pattern download, the
  cross-run `run-id` download with its digest check, and an identical two-artifact
  directory layout.
- Dependabot targets `dev` (`target-branch`); the setting takes effect once this
  release reaches `main`, because Dependabot reads the default branch's config.

### Fixed

- `pytest tests/`, the gate command that `verify_a2_release.py` requires, no longer
  fails under pytest 8.4.2 with `no option named 'a2_release'`: `--a2-release` is
  registered in `tests/conftest.py` so it exists before `tests/a2/conftest.py`
  reads it (#116, #117).

---

## [2.22.1] - 2026-10-25

### Changed

- `docs:check --run-examples` compares documented whole numbers of up to six digits exactly. Before, `[1] 100` matched an actual `[1] 101` because a bare integer got a tolerance of 1, so stale counts passed as clean. This revises the A2 spec's literal tolerance for integers; decimals, scientific notation and seven-digit or longer integers are unchanged (#105).

---

## [2.22.0] - 2026-10-25

> `/rforge:docs:check` gains two opt-in stages: `--site URL [--ref REF]` (audits a deployed pkgdown site over HTTP)
> and `--run-examples [--examples-budget-seconds N]` (replays README examples in a guarded R process). Accepted on
> ubuntu-24.04 and macos-14 against a locked R 4.6.1 toolchain. No command-surface change (44); `test-all.sh` 47 checks.

- A2 (`/rforge:docs:check --site`, `--run-examples`) accepted and merged to dev (PR #99): 662 required acceptance nodes passed on ubuntu-24.04 and macos-14 on the frozen candidate, six candidate-bound observations and the aggregate verifier passed. The adversarial review is attested, and `--site` live smoke covers one supported deployed site (r-hub/cranlogs); packages that use pkgdown development mode or `.qmd` articles are reported incomplete.

- Add explicit A2 status, command/check count, unchanged feature version and agent prohibition assertions; close D05 local coverage while keeping platform/release acceptance pending.

- Prevent pre-spawn guardian exceptions from signaling an unowned checkpoint PGID; allocate the workload handle before spawning. Preserve README assertion counts, valid partial checkpoints, and authenticated lifecycle evidence when replay preparation or execution raises an ordinary exception. Add acceptance regressions; interruption propagation and release gates remain unchanged.

- Repair A2 guardian cleanup after repeated liveness-probe failure with the parent absent; preserve direct-child handles through pending launch interruptions and close the pin-construction cleanup gap. Native regressions cover all three failures; release acceptance remains pending.

- Add Python 3.15 to the general CI test matrix. Per the 2026-10-23 Python policy amendment, A2 platform and aggregate jobs select latest stable Python 3 and record the exact interpreter; reject prerelease/unsupported runtime evidence. R/dependency locks and both-platform acceptance remain required.

- Keep generated dataclass reference defaults stable on Python 3.15 by comparing against the public `dataclasses.MISSING` sentinel, preserving compatibility with earlier Python versions.

- Reserve README replay process-group identity with a parent-owned, unreaped pin through the final possible group signal. The guardian still launches/reaps R and owns normal termination; emergency cleanup no longer trusts checkpoint PIDs. Assign workload membership atomically with POSIX spawn and use an isolated bootstrap to prevent project-local launcher replacement or delayed group-join deadline escapes. Mask launch interruptions until child ownership is assigned. Add native before/after-reap crash, corrupt-PID, parent-loss, interruption, and pin lifetime regressions. Both-platform acceptance remains pending.

- Bound emitted UTF-8 diagnostic tails to 1 MiB even for malformed bytes; verify mixed checkpoint preservation and duplicate rejection. Normal CI and release evidence now share the locked A2 Ubuntu/macOS platform workflow; aggregate acceptance stays separate and fail closed.

- Fail closed on malformed README replay checkpoint records instead of raising `KeyError`; reject duplicate assertion identities. Expanded acceptance covers README selection/options, native session isolation, distinct deadlines, exact combined output accounting, guardian death, and verifier inventory/runtime binding. Release evidence remains pending.

- Correct A2 site route filtering to exclude underscore-prefixed article filenames rather than parent directories; pinned pkgdown 2.2.1 build verifies nested routes and exclusions.

### Added (A2 implementation in progress)

- Opt-in docs audit site/source comparison and supervised README replay. Release acceptance and both-platform evidence remain pending.
- A2 remediation: guardian-visible evaluate text during running expressions; aggregate acceptance requires retrieved, hash-bound observation artifacts and their producer run identity.

### Added

- Personal Codex adapter with `rforge-check` and `rforge-docs-check` skills,
  reusing the local Rforge engines. Includes a local catalog and setup guide;
  installation and runtime acceptance remain separate.

### Changed

- Codex verification records now cover fresh-session missing/older-engine
  rejection, engine/package paths containing spaces, and controlled Python 3.9
  rejection. Preserve the unexplained restricted-session check termination and
  static-audit limits; writing formats remain deferred.

### Fixed

- Codex pilot 0.1.1: default CRAN-style checks and explicit strict flavor
  orchestration; docs scope isolation and comparison-ref guidance. Unsupported
  changed-baseline checks and stale engines are reported explicitly.
- Package checks reject missing/malformed structured evidence and nonzero R
  exits; retain real check logs in explicit temporary directories and expose
  `check.log_paths`, `output_format`, and `incomplete`.
- Documentation CLI adds mutually exclusive `--package-only` scope control,
  preventing hybrid/manifest expansion without changing existing defaults.

---

## [2.21.0] - 2026-10-11

> `/rforge:docs:check` is now a deterministic content audit (`lib/docaudit.py`): calls and signatures in
> README/vignettes against the exports, plus scannability, `--since` coverage and `docs.allowlist`. Docs gap-fill,
> a merged Quick Start and `/rforge:finish` version fixes. No command-surface change (44); `test-all.sh` 47 checks.

### Changed (behavior)

- **`/rforge:docs:check` is now a deterministic content audit** (`lib/docaudit.py`), not an improvised
  prompt. It checks the calls and signatures in `README` and `vignettes/` against the exports.
  Dropped promises, none of which the old prompt could verify: NEWS.md completeness, running examples,
  cross-package API-contract consistency, vignette cross-references, and the unenforced `claude_md_budget`
  warning (the key is now documented as reserved).
- With no argument it audits **the package you are in** (walks up to `DESCRIPTION`), not the whole ecosystem; use
  `--eco` for the sweep. `--detailed` now means "also print `info` findings".

### Added

- `lib/docaudit.py` (public module, no R): `signature-named-arg` (error), `signature-names` and
  `signature-arity` (warn), `scannability` (info), `coverage` (warn, with `--since <tag>` only), `--fail-on
  none|warn|error`, `--eco`, `--detailed`, and `docs.allowlist` in `.rforge.yaml`. The text report states its scope
  and ends with `INCOMPLETE`/`NOT AUDITED` rather than `no findings` when the audit could not finish. Unrecognized R binding forms are listed under "Known limitations" in the Docs audit guide.
- Orchestrator `DOCS_AUDIT` intent (read-only auto-run of the default invocation).
- Dev-only replay harness (`tests/harness/`) measuring recall and precision against real documentation history;
  `test-all.sh` 45 -> 47 checks.

### Documentation

- `docs/QUICK-START.md` removed: `quickstart.md` is now the single Quick Start (TL;DR and Uninstall added, nav and
  all links repointed). The old "How It Works" and "Pattern Recognition" sections were v1 text and were not carried over.
- Command cards no longer list seven commands that do not exist (`advise`, `docs:workflow`, `site:check`,
  `site:deploy`, `deps-sync`, `deps:graph`, `r:universe`) and now list the seven that were missing (`capture`,
  `complete`, `health`, `r:deps-sync`, `r:install`, `r:site`, `r:tidy`); `r:tidy` added to the REFCARD.
- New [Ecosystem analysis](docs/guides/ecosystem-analysis.md) guide, a "Fix a docs:check finding" tutorial, docs-audit
  and session-boundary workflow diagrams, and daily-loop / session sections in the quickstart.

### Fixed

- `lib.rstatus.build_recap` no longer reports false version drift when `.STATUS`'s `version:`
  carries annotations after the number (`0.7.0 (released 2026-10-10 …)`): only the leading
  version token is compared against DESCRIPTION's `Version`, and the drift report shows that
  token (#84).
- `/rforge:finish` overrides `.STATUS`'s `version:` only on real drift, so a `--write` no longer
  strips the annotations from a `version:` line that already matches DESCRIPTION.
- `/rforge:finish` still adds `version:` from DESCRIPTION when an existing `.STATUS` has none
  (the drift-only override above had stopped doing so); the rule now lives in
  `lib.rstatus.version_overrides`.

---

## [2.20.1] - 2026-09-23

> `lib.status` reads the frontmatter `.STATUS` dialect and takes `phase` only from
> a `phase:` key; `/rforge:restore` counts NEWS entries under `##` subsections;
> MediationVerse doctrine in the Command Guides. No command-surface change (44).

### Added

- MediationVerse doctrine subsections in the Command Guides
  (`docs/guides/cran-submission.md`, `dev-cycle.md`, `s7-review.md`): the
  ecosystem-specific CRAN, S7 and testing guidance retired from savant's
  research-only skills, kept separate from the generic advice (#76).

### Fixed

- `lib.status` now reads the `key: value` frontmatter `.STATUS` dialect every
  mediationverse R package uses, not only the emoji-section template. Before,
  none of the 7 packages parsed, and the progress figure was scraped from any
  `N%` in the prose, so every package reported a wrong number (mediationverse
  showed 100% while BLOCKED at 92%). Hybrid files parse from both halves; the
  prose-percentage fallback runs only when there is no `progress:` key (#75).
- `lib.status` no longer takes `phase` from the prose of a `key: value`
  `.STATUS`. It used the first `Phase X:` anywhere in the file, which in that
  dialect is always an old history note (rforge's own `.STATUS` reported
  "4 orchestrator rewrite (last craft-parity item)"; medfit, medsim and
  missingmed were affected too). Frontmatter files now take `phase` only from a
  `phase:` key; the emoji dialect keeps the prose scan (#82).
- `lib.rstatus.parse_news_header` (used by `/rforge:restore`) reported 0 NEWS
  entries for R-convention NEWS files that group bullets under `##`
  subsections (`# pkg 0.4.0` → `## New features`): the top section ended at
  the first header of any level. It now ends at the next header of the same
  or higher level, or at a deeper header naming a release (`## [0.3.0]`), so
  a `# Changelog` wrapper still scopes to nothing rather than the whole
  history (#78).

### Internal

- `AGENTS.md` added as a copy of `CLAUDE.md` for agents that read `AGENTS.md`.
  `scripts/version_sync.py` stamps and gates its command-count heading (#77),
  and a new `test-all.sh` check requires its body to match `CLAUDE.md` (#80;
  45 checks).
- `lib.rstatus` docstring (and the generated `docs/reference/rstatus.md`) no
  longer claims `lib.status` cannot read `key: value` files, which #75 made
  false; it now says why `rstatus` keeps its own parser (#81).

## [2.20.0] - 2026-08-01

> `/rforge:restore` + `/rforge:finish` (R-package session-boundary commands, PR #71).
> **44 commands** (new: `restore`, `finish`). pytest 592, test-all 44/44.

### Added

- **`/rforge:restore`** — recap a single R package's state (DESCRIPTION, NEWS.md, git,
  `.STATUS` if present); read-only except an explicitly-confirmed `.STATUS` scaffold offer.
- **`/rforge:finish`** — sync a single R package's `.STATUS` from its current state;
  dry-run by default, `--write` applies only after a shown diff + explicit confirmation.
  Redundant-edit guard refuses a timestamp-only bump; version-drift check corrects
  `.STATUS`'s `version:` mirror against DESCRIPTION (never the reverse).
- **`lib/rstatus.py`** — new reader/differ module backing both commands: DESCRIPTION (via
  `lib.discovery.read_description`), NEWS.md top-section parsing, a dedicated `.STATUS`
  `key:value` parser (distinct from `lib.status.parse_status_file`'s unrelated emoji-box
  grammar), git snapshot, and `apply_updates()` — the safe-by-construction way to build a
  diff's intended state (carries every field forward from current, overrides only what's
  passed).
- New "Session Boundary" doc family: `docs/guides/session-boundary.md`,
  `docs/reference/rstatus.md`, `docs/commands.md` entries.

### Fixed (found via 4-agent adversarial review before merge)

- A critical data-loss bug in `finish.md`'s own usage example — constructing the intended
  `.STATUS` state as a bare `RStatus(...)` left every unset field at `None`, which
  `diff_rstatus` reported as a real change (not caught by the redundant-edit guard, since
  it's not a timestamp-only diff). Fixed at the API level via `apply_updates()`.
- `parse_rstatus` never reset its continuation scope on a blank line, silently absorbing
  trailing freeform `.STATUS` prose into the last-matched field.
- NEWS.md header regex matched newlines in its whitespace class, letting a bare `#` header
  swallow past blank lines into the next content line.

## [2.19.0] - 2026-07-16

> Evidence-based `r:urlcheck` 403 triage + `r:rhub` dispatch bugfix (#66) +
> tidyverse-conventions audit (#65). **42 commands** (new: `r:tidy`). pytest 558,
> test-all 44/44.

### Added

- **`r:urlcheck` evidence-based 403 triage** (#67) — replaces the hardcoded
  `"doi.org" in url` heuristic (G4, v2.14.0) with probing: for each 403, probe
  the site root, then re-probe the URL; classify `dead`/`real_403` (gate) vs
  `bot_blocked`/`transient` (advisory), emitting per-item `evidence`. `doi.org`
  keeps a no-network fast path. New envelope fields `advisory`/`advisory_count`
  (additive; `doi_blocked_count` preserved for back-compat). Scope limit: this
  reduces **local preflight noise only** — CRAN's own URL check uses R's user
  agent and cannot be configured; it does not fix CRAN URL NOTEs.
- **`--tidy`/`--set-lintr` on `r:lint`** (#65) — runs the tidyverse lintr
  preset (`object_name_linter("snake_case")`, `brace_linter`,
  `spaces_inside_linter`, `trailing_whitespace_linter`, `semicolon_linter` —
  `tidyverse_linters()` was removed in lintr 3.x, verified live against 3.4.0)
  alongside the default preset; report shows only the additional tidy-only
  findings, grouped by file. `--set-lintr` writes a `.lintr` activating the
  preset permanently.
- **`r:tidy` command** (#65, new — 41→42 commands) — tidyverse-conventions
  audit, four advisory stages that never block: the tidy lint preset,
  `tidydesc` (`usethis::use_tidy_description()` preview via a scratch-dir
  copy, or applied for real with `--fix`), `roxygen_completeness` (new
  pure-Python `lib/tidyaudit.py` — flags `@export`'d functions missing
  `@examples`/`@return`/`@family`), and `news_header` (top `NEWS.md` entry
  format + version-vs-`DESCRIPTION` check). `--fix` also runs the existing
  `r:style` (styler).

### Fixed

- **`r:rhub` dispatch bug** (#66) — `rhub::rhub_check()`'s first parameter is
  `gh_url` (verified live against installed rhub — the function has no `path`
  parameter at all), not the local package path the snippet was passing
  positionally; every dispatch failed with a `gh_url must be an HTTP or HTTPS
  URL` error. Fixed via `setwd()` into the package directory instead.
  `rc_submit()` does **not** have this bug — its first parameter really is
  `path` (verified live before assuming symmetry with `rhub_check()`).
- **`r:rhub` swallowed stderr** (#66) — `_invoke_r` now folds stderr into the
  returned text on a non-zero exit, so a real R error surfaces in the envelope
  instead of an empty-looking failure that required a manual `Rscript` re-run
  to diagnose.

### Changed

- **`r:rhub` docs** (#66) — notes that the `linux` preset platform builds
  R-devel from source (~20+ min) vs. a fast `ubuntu-latest (devel)` entry in
  a package's own `R-CMD-check.yaml` (~2-3 min); recommends reserving the full
  preset for the final pre-submission pass.

## [2.18.0] - 2026-06-30

> Creative doc enhancements + CI/staleness fixes. **41 commands** (no surface change).
> New in-site pages: changelog, glossary, command cards, contributor guide, example
> sessions. CI fix: remove `cache: pip` from `setup-python` (no requirements.txt),
> add pillow+cairosvg for social card generation. Stale refs cleaned from
> `install.sh` and `package.json`. pytest 524, test-all 44/44.

### Added

- **In-site changelog** (`docs/changelog.md`) — version history summary with links
  to the full GitHub CHANGELOG.
- **Glossary** (`docs/glossary.md`) — A–Z terminology covering all rforge concepts.
- **Command quick-reference cards** (`docs/command-cards.md`) — commands grouped by
  purpose in compact tables.
- **Contributor guide** (`docs/contributing.md`) — setup, testing, PR workflow.
- **Example session transcripts** (`docs/tutorials/example-sessions.md`) — 5 real
  transcripts showing rforge in day-to-day use.
- **Command decision tree** (Mermaid flowchart on `docs/index.md`) — helps users
  pick the right command.
- **Tarball-check workflow diagram** (`docs/workflows/index.md`) — visual overview
  of the v2.17.0 tarball-stage flow.
- **404 page** (`docs/404.md`) — friendly fallback with nav links.
- **Social cards** — OG image previews via Material `social` plugin (all pages).
- **Symptom/fix admonitions** — consistent `!!! warning "Symptom"` / `!!! success "Fix"`
  pattern across every troubleshooting section.

### Fixed

- **CI: `setup-python` `cache: pip` error** (`ci.yml`, `docs.yml`). The project has
  no `requirements.txt`/`pyproject.toml`, so the cache key lookup errored. Removed
  `cache: pip` from all three setup-python steps.
- **CI: social card deps** (`ci.yml`, `docs.yml`). Added `pillow` + `cairosvg` to
  docs dependency install — required by the Material social plugin.
- **Stale MCP ref in `install.sh`** — `scripts/install.sh` still told users to
  `npx rforge-mcp configure` (deprecated since v1.3.0). Replaced with accurate
  Python 3.10+ / R 4.0+ requirement hints.
- **Stale Node.js metadata in `package.json`** — removed non-existent `"main": "index.js"`
  and misleading `"engines": {"node": ">=18.0.0"}` (zero JS files in the repo).
- **Admonition accuracy** (`docs/index.md`) — "rforge does not build packages" was
  false; rforge wraps `r:build` / `r:cycle`. Reworded to "orchestrates and automates
  your build cycle."

### Changed

- **"Where rforge fits" diagram** (`docs/index.md`) — teal/amber palette matching
  the site theme; added diff-aware feedback loop; updated feature list to v2.18.0.
- **REFCARD accessibility note** — added screen-reader hint after the ASCII box.

## [2.17.0] - 2026-06-30

> Implements `PROPOSAL-winbuilder-fallback-and-tarball-check.md` — two fixes
> surfaced during medrobust v0.4.0 CRAN-prep. **41 commands** (no surface change;
> one new cran-prep stage + winbuilder fallback logic). pytest 524, test-all 44/44.

### Added

- **`r:cran-prep` `tarball-check` stage** (`lib/rcmd.py`, `lib/rsnippets.py`).
  Builds a source tarball via `devtools::build()`, inspects it for vignette/build
  artifacts (`.quarto/`, `_freeze/`, `.html`, `*_files/`), then runs
  `rcmdcheck::rcmdcheck(tarball, --as-cran, --run-donttest)`. Catches the class
  of failures CRAN and win-builder see but a source-tree `devtools::check()`
  hides (it pre-builds vignettes into `inst/doc/` before R CMD check runs, masking
  missing `VignetteBuilder` entries and artifact leaks). **Blocks `ready`** on
  errors/warnings/real NOTEs; suspicious tarball contents surface as advisory
  messages.
- **`check_build_hygiene` tarball inspection** (`lib/cranlint.py`). When
  `cran-prep` passes the built tarball path, `check_build_hygiene` now also
  scans the tarball contents (pure-stdlib `tarfile`) for build artifacts that
  `.Rbuildignore` failed to exclude — the delta between "what the dev thinks is
  excluded" and "what actually ships." New `tarball_build_artifact` finding code;
  degrades to `tarball_unreadable` advisory on a corrupt tarball.

### Fixed

- **`r:winbuilder` silent failure when `lib.rcmd` is not importable**
  (`commands/r/winbuilder.md`). The command previously called
  `python3 -m lib.rcmd --kind winbuilder` with no fallback; if the plugin's
  `lib/` was not on `PYTHONPATH` (e.g. invoked from an R package directory), it
  failed with `ModuleNotFoundError` and produced no useful output. The command
  now detects `lib.rcmd` availability and falls back to `devtools::check_win_*()`
  directly in R, with a `🟡` warning that the fallback path was used. Also
  clarifies that the argument must be a **package directory**, not a `.tar.gz`
  (devtools rejects tarball paths).

### Changed

- `r:cran-prep` default stage sequence now includes `tarball-check` between the
  strict/incoming check passes and the Tier-4 advisory stages.

---

## [2.16.0] - 2026-06-21

> pkgdown deploy leak guard (issue #52), built spec→TDD→adversarial-review.
> **41 commands** (no surface change; three additive `r:site` flags). New public
> module `lib/sitelint.py`. pytest 509, test-all 44/44.

### Added

- **`lib/sitelint.py` — pkgdown leak detector.** `check_site_leaks(path)` scans
  the pkgdown render surface (root `*.md`, non-`.Rd` files in `man/`, and
  `vignettes/` — aggressively in `vignettes/articles/**`, with top-level rendered
  vignettes auto-trusted) minus a core allowlist ∪ `.rforge.yaml` `site.allowlist`
  (path-aware), tagging each hit `tracked`/`untracked`/`modified`/`ignored` from
  `git` HEAD ∪ working tree. Pure-stdlib; advisory envelope (never blocks). CLI:
  `python3 -m lib.sitelint <path>`.
- **`r:site --check-leaks`** — standalone read-only lint surfacing stray files
  pkgdown would publish.
- **`r:site --deploy [--branch gh-pages] [--force]`** — clean-ref pkgdown deploy.
  Builds from a `git worktree add --detach HEAD` checkout (shares `.git`+remote so
  `deploy_to_branch` works, and excludes untracked working-dir files), runs the
  leak gate first (hard-abort on a committed non-allowlisted file; `--force`
  overrides), prints a "files pkgdown will publish" preview. Recommend-only:
  MUTATING + NETWORK, never auto-run.
- **`r:cran-prep` Tier-4 `site-leaks` advisory stage** — surfaces strays during
  CRAN prep; never blocks a `ready` verdict.

### Fixed

- Pre-release adversarial review caught + fixed a blocker (scan read the working
  tree while deploy publishes HEAD — a committed-then-deleted scratch file could
  leak) plus path-vs-basename allowlist collisions, an incomplete publish preview,
  a missing orchestrator recommend-only boundary (now gate-enforced), a
  decode-safe `git` regression, and temp-dir cleanup.
- **Deploy worktree uses a NAMED temp branch, not `--detach`** (found by the
  end-to-end smoke test): `deploy_to_branch` does `checkout --orphan` then returns
  to `git_current_branch()`, which a detached HEAD lacks → the worktree stayed on
  `gh-pages` and pkgdown's own worktree-add collided. Cleanup now removes the temp
  branch too.

### Note

- The full end-to-end `deploy_to_branch` path is validated by a manual smoke test
  (real build + push to a local bare `origin`): the published `gh-pages` contains
  the site and **excludes the untracked scratch file** — the #52 guarantee holds
  in a real deploy. The unit suite mocks the R call; a `_git_worktree_head`
  regression test pins the named-branch invariant.

---

## [2.15.0] - 2026-06-21

> Hardening and de-cluttering of `lib/rcmd.py` from a code review (P1–P4), built
> TDD-first from an approved spec. **41 commands** (no surface change); the
> `python3 -m lib.rcmd` CLI and every envelope key are byte-identical.
> pytest 470+, test-all 44/44.

### Security

- **`--platforms` allow-list validation** (`lib/rhub.py`; `_run_rhub`). The
  R-hub `--platforms` list is now validated against `ALLOWED_RHUB_PLATFORMS`
  (a frozenset superset of every `_RHUB_PRESETS` token) **before** any R call.
  An unknown or injection-shaped token (e.g. `x"); cat(1); ("`) returns a clean
  `{"kind":"rhub","status":"error",...}` envelope instead of reaching `Rscript` —
  closing an R-injection vector.

### Changed

- **Bounded timeouts on the quick `Rscript` calls** (`lib/rcmd.py`; `_invoke_r`).
  `_invoke_r` gained a `timeout` kwarg (default `None` keeps the long kinds —
  check/test/coverage/revdep — unbounded). `_r_version_key` (15s) and the R-hub
  dispatch (120s) now pass a bound; a `subprocess.TimeoutExpired` surfaces as
  exit code 124 / `{"timed_out": true}` and folds to `status:"error"` with a
  "Rscript timed out" message.

### Internal

- **Extracted `s7runtime` R into a shipped `lib/r/s7runtime.R`** — the embedded
  S7 runtime-introspection program (`s7_runtime_report(pkg_path)`, four stable
  return keys) now lives in a real `.R` script `source()`d by the snippet, not an
  inline Python f-string. Establishes the `lib/r/*.R` script convention.
- **Split `rcmd.py` → `lib/rsnippets.py` + `lib/rhub.py`** (behavior-preserving).
  Snippet builders + CRAN env constants moved to `rsnippets`; the seven R-hub
  names moved to `rhub`. Both are **internal** modules (no `docs/reference/`
  page). `rcmd.py` re-exports the names it still references; the rhub dispatch is
  a lazy import to keep the module graph acyclic. No surface change (41 commands).

---

## [2.14.0] - 2026-06-19

> Eight CRAN pre-submission gap-fills across `lib/cranlint.py` and `lib/rcmd.py`,
> each built TDD-first from an approved spec. **41 commands** (no surface change).
> pytest 435+, test-all 43/43.

### Added

- **G2 — DESCRIPTION `Date` staleness** (`lib/cranlint.py`; `lint_description`).
  New `description_date_stale` advisory finding when the `Date:` field is absent or
  more than 30 days old relative to today. Surfaces via the `description` Tier 4
  stage in `/rforge:r:cran-prep` (non-blocking).

- **G3 — `check_planning_consistency` DESCRIPTION drift** (`lib/cranlint.py`).
  New `check_planning_consistency` Tier 4 function detects CRAN-rejected boilerplate
  (`DESCRIPTION` still says "What the Package Does" / "A Short Description") and
  URL-in-title violations. Non-blocking advisory.

- **G5 — testthat edition check** (`lib/cranlint.py`; wired into `r:cran-prep`).
  New `check_test_config` Tier 4 function warns when `Config/testthat/edition` is
  absent (edition 2 default — CI snapshot failures) or explicitly `"2"`. Surfaced as
  the `test_config` stage row in `/rforge:r:cran-prep` (non-blocking advisory).

- **G4 — doi.org 403 URL classification** (`lib/rcmd.py`; `normalize("urlcheck")`).
  doi.org URLs returning 403 (firewall block, not real breakage) are now classified
  separately as `doi_blocked_count` — status becomes `warn` (not `error`). Real
  broken URLs still produce `error`. See `urlcheck.doi_blocked_count` in the envelope.

- **G1 — win-builder `--platform` kwarg** (`lib/rcmd.py`; `r:winbuilder`).
  `/rforge:r:winbuilder` now accepts `--platform devel|release|oldrelease|all`.
  Default `all` submits all three win-builder flavours in one call. (Multi-platform
  R-hub dispatch moved to the dedicated `/rforge:r:rhub` command — see Fixed below.)

- **G6 — `--run-donttest` in strict/incoming** (`lib/rcmd.py`; confirmed present).
  `--run-donttest` is already set whenever `strict=True`, `flavor` is set, or
  `incoming=True` — confirmed and covered by tests.

- **G7 — sequential incoming passes** (`lib/rcmd.py`; `r_snippet("check", incoming=True)`).
  `_R_CHECK_DEPENDS_ONLY_` and `_R_CHECK_SUGGESTS_ONLY_` are mutually exclusive in
  rcmdcheck. The `incoming=True` path now runs two sequential `rcmdcheck::rcmdcheck()`
  calls (pass 1 + pass 2) in one R process and merges `errors/warnings/notes` via
  `c(r1$X, r2$X)` — both dependency perspectives captured in one `check (incoming)`
  stage row. Adds `_CRAN_CHECKS_REGISTRY` (versioned env-var bundles keyed by R
  version) and `_r_version_key()` helper. Backward-compat: plain `r_snippet("check")`
  output is byte-identical.

- **G8 — PDF manual skip advisory** (`lib/rcmd.py`; `normalize("check")`).
  When R CMD check emits a "skipping PDF manual" / "LaTeX not found" message (no
  LaTeX on the build host), a `pdf_manual_skipped` finding is now surfaced as an
  advisory in the envelope — prompting the user to rely on win-builder for the PDF
  manual instead of treating the skip as silent.

### Fixed

- **`r:rhub` headless dispatch overhaul** (`lib/rcmd.py`, `commands/r/rhub.md`).
  The command was non-functional: `rhub::rhub_check()` with no `platforms=` arg
  opened an interactive console menu and hung headlessly, and `rhub::rhub_setup()`
  was called on every invocation (a spurious git commit each run). It now:
  - Passes platforms **explicitly** (never `NULL`); defaults to the `cran-submission`
    preset (`linux, windows, macos-arm64, atlas`) — new `--platforms`/`--preset` flags.
  - **Never** calls `rhub_setup()`; a Python-side pre-flight hard-stops with
    `rhub_yaml_missing` when `.github/workflows/rhub.yaml` is absent.
  - Hard-blocks known-broken platforms (`macos`, macos-13 runner retired Dec 2025)
    and advises (non-blocking) on missing `pak-version: stable` (r-lib/pak #887) and
    broken default-config platforms.
  - Adds `--rc-mode` (`rhub::rc_submit()` on RC shared runners) and opens the GitHub
    Actions URL (built from the git remote) in the browser.
  - Removes the stale `r:winbuilder --platform rhub` sub-path (same hang bug, second
    entry point). New `tests/test_rcmd_rhub.py` (18 tests).

---

## [2.13.0] - 2026-06-13

> Two diff-aware/ecosystem features, each built TDD-first from an approved spec and
> hardened by a pre-merge adversarial review (which caught BLOCKERs the green gates
> missed). **41 commands** (no surface change — both add flags/families, no new
> command). pytest 416, test-all 42/42.

### Added

- **Cross-package S7 contract checks** (`lib/s7review.py`; `r:s7-review --eco`, no
  new flag). The ecosystem-only `cross-package-contract` family — candidate B
  sub-item 1, the **static, ecosystem-scoped sibling** of v2.12.0's runtime
  `method_undeclared_dependency`. `--eco` now builds an ecosystem-wide registry of
  every S7 class binding → defining package (`build_class_registry`), then flags a
  `method(generic, C)` that dispatches on a **sibling** package's class C when:
  (1) that package isn't declared in this package's `Imports`/`Depends`/`LinkingTo`
  (`cross_package_undeclared_contract` — C never resolves at the consumer's load,
  the method silently never dispatches); or (2) it IS declared but no declared
  provider exports C (`cross_package_unexported_class`). Static and **name-based**
  (resolves on the R binding `method(g, C)` references, not the `@name` string;
  can't do the runtime object-identity `--runtime` uses), so deliberately
  conservative: flags only when no declared, exporting provider can exist, and
  **suppresses** the export check when a provider's NAMESPACE is absent or uses
  `exportPattern()` (export set unknowable → no false positive). Multi-dispatch
  `method(g, list(A, B))` checks each class; `class_*` base helpers and `pkg::`
  explicit refs are skipped. Surfaced in the `--eco` rollup `by_family`; automatic
  (inherently needs the ecosystem), silent when no cross-package S7 dispatch
  exists. Reachability is **re-export-aware**: a class reached through a declared
  re-exporting facade (`importFrom` + `export`) is correctly clean, not flagged.
  Hardened by a 3-lens pre-merge adversarial review that caught 2 BLOCKERs + 2
  IMPORTANTs the green gates missed — re-export false positive; `=`-assigned
  classes (`Foo = new_class()`) invisible to the registry → genuine contracts
  silently missed (the `_CALL_RE` binding fix also restores `check_naming`'s
  bound-vs-`@name` check for `=`); multi-line `export()` parsed as the empty set
  → false unexported (now balanced-paren, multi-line aware); and the `run_eco`
  pre-loop registry build guarded so a malformed package can't abort the sweep —
  all fixed + re-verified. +19 pytest cases. Spec:
  `SPEC-s7-cross-package-contracts-2026-06-13.md`. (Candidate B sub-item 2 — full
  R6/S4 convention checking — parked.)

- **Diff-aware baseline caching** (`lib/changed.py`; `r:check`/`r:test`/`r:lint`
  `--changed` + new `--no-cache` flag). The last v2.11.0 `--changed` follow-up
  (`[uncommitted]` tagging shipped v2.12.0). Each `--changed` run does two engine
  passes: a HEAD run and a **baseline** run in a detached worktree at
  `merge-base(HEAD, --base)` — and for `kind=check` that baseline is `R CMD check`
  per package, costing minutes. A package's baseline finding list is a **pure
  function** of `(merge-base SHA, kind, package, engine flags)`, so it is now cached
  **per package** under `~/.rforge/baseline-cache/<repo-id>/<sha>-<keyhash>.json`.
  A repeat `--changed` run with an unchanged merge-base reuses each package's
  baseline and re-runs **only** the packages not yet cached — so an ecosystem
  cascade where the changed-package set *grows* (edit pkgA, then pkgB, then pkgC)
  reuses every package already baselined, and when the whole set is cached no
  detached worktree is created at all. **Self-invalidating** — new commits on
  `--base` move the merge-base SHA → new key → automatic miss; no manual
  invalidation. The key includes the package and engine flags precisely *because*
  an under-keyed cache would serve an under-covering baseline and mis-tag
  pre-existing findings as `[introduced]`. **LRU prune** to the 20 newest entries
  per repo (by mtime, on write). New `--no-cache` (bypass read+write, e.g. after an
  R-engine upgrade that changes the immutable-tree baseline) and
  `python3 -m lib.changed --clear-cache`. `lib/changed.py` stays R-free: a generic
  `cached_baseline(items, run_item, key_item)` helper takes opaque items + injected
  callbacks (rcmd supplies the per-package decomposition) and owns only repo-id +
  SHA + file IO + prune; `scope_check` is now caching-agnostic (it takes a pluggable
  `baseline` provider). Advisory throughout — a cache failure degrades to a normal
  uncached baseline; nothing here raises (incl. an unresolvable HOME — `_cache_root`
  resolves home the raise-proof `expanduser` way, falling back to the temp dir, NOT
  `Path.home()` which raises in container/scratch-CI uids). +17 pytest cases
  (cache roundtrip/miss/corrupt/prune/clear/repo-id, per-package partial-hit +
  all-hits-skip + use_cache-false + worktree-fail, scope_check injected-baseline /
  None-fallback / default-uncached, CLI, dict-finding hit==miss equivalence,
  never-raises-on-unresolvable-HOME). Hardened by a 4-lens pre-merge adversarial
  review of the initial whole-baseline design (1 BLOCKER unresolvable-HOME crash +
  2 IMPORTANT tmp-leak/premature-version-label + 2 MINOR, all fixed + re-verified)
  before the per-package generalization. Spec:
  `SPEC-diff-aware-baseline-caching-2026-06-13.md`.

---

## [2.12.0] - 2026-06-13

> Three recommendations from a doc gap analysis, built TDD-first and hardened by a
> 3-dimension pre-release adversarial review. **41 commands** (no surface change).

### Added

- **Diff-aware `[uncommitted]` tag** (`lib/changed.py`; refines `r:check`/`r:test`/`r:lint`
  `--changed`, no new flag). v2.11.0's two-run `--changed` tags findings `[introduced]`
  (new on this branch vs the merge-base) vs `[pre-existing]`; it deferred
  uncommitted-change tagging. This refines it: an `[introduced]` finding whose file has
  **uncommitted** changes (per new `uncommitted_files()` → `git status --porcelain`) is
  re-tagged **`[uncommitted]`**, so you can tell "I caused this with edits I haven't
  committed yet" from committed branch work. File-level, **no third check run** (a
  finding-precise version would need a clean-HEAD run, tripling cost): all introduced
  findings in a dirty file tag `[uncommitted]`. String findings (R CMD check messages
  with no file) stay `[introduced]`; `[pre-existing]` is never re-tagged; a finding is
  never both. `[uncommitted]` is a **subset of introduced** — `--fail-on introduced`
  (default) still fails on it (it's your work). Advisory: a git failure yields no
  refinement (never raises). +8 pytest cases (real-git e2e + `uncommitted_files` units +
  `--fail-on` on uncommitted-only). Spec: `SPEC-diff-aware-uncommitted-tag-2026-06-13.md`.

- **`docs/commands.md` sync-gate** (`tests/_check_commands_doc.py`, wired into
  `tests/test-all.sh`; 41→42 checks). A pure-stdlib presence check closing the last
  drift-prone documentation surface: (1) **command coverage** — every non-stub command
  file (`commands/**/*.md`, excluding the v2.0.0 rename stubs) has a matching
  `### /rforge:<name>` section, and every such section has a backing command file (both
  directions); (2) **flag coverage** — every real CLI flag declared in a command's
  frontmatter `arguments:` is documented as `--<name>` in that command's section.
  Positionals (`package`/`path`/`context`/`task_id`/`function`/`name`) and lib-only
  forwarded args are excluded, but a positional name genuinely exposed as a slash flag
  (e.g. `/rforge:impact --package`) is still covered. Core logic is importable; a pytest
  self-test (`tests/test_commands_doc.py`, 12 cases) feeds it fixtures to prove the gate
  catches missing flags/sections/orphans (not vacuous). Spec:
  `SPEC-commands-doc-sync-gate-2026-06-13.md`.

- **`r:s7-review` `method_undeclared_dependency`** runtime finding (closes the
  cross-package check deferred in v2.11.1; no new flag). The `--runtime`
  `method-dispatch` family now flags a method dispatching on an S7 class that *does*
  resolve but whose providing package (`attr(class, "package")`) is set, differs from
  this package, and is **not** in `DESCRIPTION` `Imports`/`Depends`/`LinkingTo` —
  typically a `Suggests`-only class. At a site without that package the dispatch class
  never registers, so the method silently never fires (a real correctness/CRAN bug).
  Extends the v2.11.1 per-signature loop in the `s7runtime` engine (`lib/rcmd.py`):
  declared deps are parsed R-side once from the loaded DESCRIPTION, with an always-allow
  set (the package itself + `base`/`methods`/`stats`/`utils`/`graphics`/`grDevices`/
  `datasets`/`tools`/`S7`); the three per-signature outcomes are mutually exclusive
  (unresolvable → `method_on_missing_class`; resolvable + undeclared package →
  `method_undeclared_dependency`; resolvable + declared → clean). Engine emits
  structured `{generic, class, package}`; consumer (`lib/s7review.py`) maps them into
  advisory `source: "runtime"` findings. +3 pytest cases (real-R e2e with two installed
  helper packages — one declared, one not — plus consumer-mapping + normalize units).
  Spec: `SPEC-s7-undeclared-dependency-2026-06-13.md`.

### Fixed

- **`docs/commands.md` flag drift surfaced + fixed by the new gate** — 10 undocumented
  command flags added to their sections: `/rforge:quick --package`,
  `/rforge:detect --format`, `/rforge:cascade --detailed`,
  `/rforge:impact --package`/`--change-type`/`--affected-exports`,
  `/rforge:release --detailed`, `/rforge:docs:check --detailed`,
  `/rforge:complete --no-cascade`, `/rforge:next --context`.

### Fixed (pre-release adversarial review)

A 3-dimension adversarial review caught issues the green gates missed:

- **BLOCKER — diff-aware `[uncommitted]` cross-package collision.** The file match
  was basename/suffix-fuzzy, so a *committed clean* finding in `pkgB/R/utils.R` was
  mis-tagged `[uncommitted]` when an unrelated `pkgA/R/utils.R` was dirty. Now findings
  are rebased to repo-relative coordinates and matched **exactly** against
  `git status --porcelain -z` (the `-z` form also fixes spaced/quoted paths).
- **IMPORTANT — sync-gate multi-line stripping.** `_check_commands_doc.py` only stripped
  the first line of a `\`-continued `python3 -m lib.*` invocation, which could promote a
  positional name to a required flag. Now tracks continuation state.
- Plus: quoted-name handling + `--flag` prefix-collision (`--base` vs `--base-dir`) in the
  sync-gate; the s7 base-package allowlist now derives from
  `installed.packages(priority="base")`; `next`/`quick` `argument-hint` aligned to `--flags`.

---

## [2.11.1] - 2026-06-13

### Added

- **`r:s7-review` `method_on_missing_class`** runtime finding (closes the family
  deferred in v2.11.0). The `--runtime` `method-dispatch` family now flags a method
  whose dispatch signature references an S7 class with **no resolvable namespace
  binding** (e.g. an inline `new_class()` left in a `method()` call) — an unreachable
  method, the runtime sibling of `dead_generic`. The v2.11.0 "not decidable from the
  registry alone" deferral was refuted empirically: each `S7_method` carries
  `attr(., "signature")` (its dispatch class objects), so resolvability is decidable.
  Base-type methods and imported classes are guarded against false positives. Lands in
  the `s7runtime` engine (`lib/rcmd.py`) + consumer (`lib/s7review.py`); R-gated e2e
  test. Spec: `SPEC-s7-method-missing-class-2026-06-13.md`. No command-count change.

---

## [2.11.0] - 2026-06-13

> Bundles three follow-up features — diff-aware `[introduced]`/`[pre-existing]`
> tagging (P0 completion), `r:s7-review --eco`/`--runtime`, and the
> `r:use-data`/`r:use-citation` scaffolders — each built TDD-first from an
> approved spec, then hardened by a pre-release adversarial review.
> **39 → 41 commands.**

### Added

- **`r:use-data` + `r:use-citation`** (scaffolding v2 — completes the `r:use-*`
  family; **39 → 41 commands**). Same contract as the v2.10.0 scaffolders:
  dry-run by default, `--write` applies, pure-stdlib (no R). **`r:use-data`**
  documents a package dataset — appends a roxygen stub to `R/data.R` (`@title`,
  `@format` with a `\describe{}` skeleton, `@source`, and the trailing
  `"<name>"` documented-data idiom) and patches `DESCRIPTION`
  (`LazyData: true` / `Depends: R (>= 2.10)`) through the shared
  constraint-preserving DCF writer (`deps_sync._read_field_specs` /
  `_rewrite_field` — existing version floors survive, regression-locking the
  v2.10.0 fix on the new path). It **never fabricates the `.rda`** (the data is
  the user's) — it emits the exact `usethis::use_data(<name>)` reminder — and a
  collision guard skips duplicate `\name` docs. **`r:use-citation`** scaffolds
  `inst/CITATION` from `DESCRIPTION` (`Title`/`Authors@R`→`person()`/`Version`)
  as a `bibentry(bibtype = "Manual", ...)`; the year comes from `Date:` if
  present, else a `<YEAR>` TODO — **never a wall-clock date** (determinism).
  `--write` writes the file, `--force` to clobber; unparseable authors degrade
  to a `# TODO` block + warn (never raises). Both land in `lib/scaffold.py`
  (12 new tests). Spec: `SPEC-r-scaffolding-v2-2026-06-13.md`.
- **`r:s7-review --eco` + `--runtime`** (v2 sibling of the v2.10.0 static checker) —
  two composable flags, no new command. **`--eco`** runs the 5 static families
  across **every package** in the ecosystem manifest and aggregates one
  `s7review-eco` envelope (per-package breakdown + roll-up by family, ordered by
  the manifest's `manifest_order`); pure-stdlib, a parse-failure package degrades
  to a per-package `warn` without aborting the sweep. **`--runtime`** adds an
  R-backed pass — a new **`s7runtime` engine in `lib/rcmd.py`** (`pkgload::load_all`
  + S7 runtime introspection) contributing two new families: **`method-dispatch`**
  (`dead_generic` — an S7 generic with zero registered methods) and
  **`validator-runtime`** (`validator_not_enforcing` — a validator whose body is a
  constant no-op that can never reject input). The runtime families carry
  `source: "runtime"`; static findings keep `source: "static"`. All R routes
  through `lib.rcmd` (the only R-touching module); `s7runtime` is read-only and
  added to `SAFE_AUTORUN`. The flags compose (`--eco --runtime`). `--runtime`
  degrades to advisory `warn` stages ("runtime pass skipped: …") when R / S7 is
  unavailable — the static result is always intact, exit 0 always (mirrors
  `runiverse` offline degradation). Spec: `SPEC-r-s7-review-eco-2026-06-13.md`.
- **diff-aware `--changed` tagging** (P0 completion) — completes the v2.10.0
  scope-only `--changed` flag on `r:check`/`r:test`/`r:lint`. Each finding is now
  tagged **`[introduced]`** (new on your branch) vs **`[pre-existing]`** (already
  present at the fork point), computed honestly via a second baseline run in a
  detached worktree checked out at `git merge-base(HEAD, --base)` (`--base`
  default: `dev`). New `merge_base()` + `run_baseline()` in `lib/changed.py`
  (guaranteed worktree cleanup in a `finally`) wake the previously dormant
  `scope_check()`; `lib/rcmd.run_changed` wires them in with a per-kind runner.
  New **`--fail-on`** flag (default `introduced`) exits non-zero iff ≥1 introduced
  finding, so CI fails only on regressions you caused — not pre-existing debt;
  `--fail-on none` is advisory. No command-count change (flags). Spec:
  `SPEC-diff-aware-tagging-2026-06-13.md`.

### Changed

- `--changed` baseline now runs in a real merge-base detached worktree instead of
  the scope-only fallback. The fallback (real status, no tagging) is preserved
  when no merge-base / baseline worktree is available — no regression of v2.10.0.

### Fixed (pre-release adversarial review)

A multi-agent adversarial review caught three bug-classes the green gates missed:

- **`r:use-citation` emitted invalid R** for the standard `Authors@R` idioms —
  a flat regex truncated `person(role = c("aut", "cre"))` (fired on the repo's
  own fixture), and interpolated `Title`/`Version` weren't escaped (a `"` in the
  title broke the literal). Now the `Authors@R` value is re-emitted verbatim and
  every interpolated value routes through `_r_string()`. New tests assert the
  generated CITATION actually parses under `Rscript`.
- **diff-aware tagging mis-tagged shifted lint findings** — `tag_findings` keyed
  on the raw line number, so inserting a blank line above a pre-existing lint
  tagged it `[introduced]` (a false positive). Dict findings now key on
  `(file, message, linter)`, line-shift-immune.
- **`r:s7-review` advertised a non-working family** — `method_on_missing_class`
  was a hardcoded-empty placeholder listed as a runtime finding. Removed the dead
  code path and marked it deferred in the command help + spec.
- Plus: dead `_CHANGED_SCOPE_ONLY` constant removed, s7 test fixtures fixed to
  actually load under S7 (real-R runtime path now has a regression test), and
  `use-data`'s collision guard now matches indented doc lines.

---

## [2.10.0] - 2026-06-13

> Bundles three roadmap features — an S7 convention checker, diff-aware checks,
> and a scaffolding theme — each built TDD-first from an approved spec.
> **35 → 39 commands.**

### Added

- **`r:s7-review`** (#26) — S7 convention checker. New pure-stdlib
  `lib/s7review.py` (`cranlint` archetype) statically checks five families —
  naming, validators, methods, legacy-OOP leftovers, class docs — and emits an
  advisory warn-only envelope (never blocks). `--eco` deferred to a follow-up;
  R-backed runtime checks deferred to a v2 sibling. +1 command.
- **Scaffolding theme** — `r:use-test`, `r:use-package`, `r:use-vignette` for
  **existing** packages. Dry-run by default; writes only with `--write`. New
  `lib/scaffold.py` + `lib/usethis_infra.py`; `r:use-package` **reuses**
  `deps_sync`'s DESCRIPTION-patch writer (`_apply_patch`) and `scan_usage` for
  the Imports-vs-Suggests call. +3 commands.
- **diff-aware `--changed`** (P0) — new `lib/changed.py` (git-diff →
  changed-files → owning packages via `discovery.find_r_packages`); `--changed`
  **scopes** `r:check`/`r:test`/`r:lint` to the package(s) touched on the branch
  and reports their genuine full status. No command-count change (flags).
  `[introduced]`/`[pre-existing]` finding tagging is **deferred** until a
  merge-base checkout is wired (see `commands/r/check.md`) — `--changed` is
  scope-only for now.

### Changed

- Test gates rise: `tests/test-all.sh` **36 → 41 checks**; `pytest` **232 → 298**
  (new `test_s7review`/`test_scaffold`/`test_changed` + rcmd flag cases). New
  `docs/reference/{s7review,changed,scaffold}.md` (auto-generated, `--check`
  gated).

### Fixed (pre-release adversarial review)

- An adversarial review before the release caught three bug-classes the gates
  missed (fixed in the same release): a diff-aware `--changed` **silent
  false-negative** (it had compared HEAD against itself, reporting `ok` even
  with real `R CMD check` errors — now honest scope-only); a `deps_sync`
  `--write` bug that **dropped version constraints** on untouched deps (also
  affected `r:deps-sync`); and four `r:s7-review` **false positives** (the
  parser hadn't masked comments/strings, flagging idiomatic `new_property()`).

---

## [2.9.0] - 2026-06-12

> Rewrites the single agent (`agents/orchestrator.md`), which had been stale
> since v1.3.0: it delegated to 13 `rforge_*` MCP tools (43 references) removed
> when rforge-mcp was absorbed into pure-Python `lib/` modules. The rewrite
> delegates via `python3 -m lib.*` envelopes instead. Last craft-parity item
> (Phase 4). No command-surface change — still 35 commands, still 1 agent.

### Changed

- **Orchestrator agent rewritten** — `agents/orchestrator.md` now delegates via
  `python3 -m lib.*` envelopes (run through Bash) instead of the removed
  `rforge_*` MCP tools. Adds `name`/`description` frontmatter, an intent→lib
  mapping over **7 intents** (CODE_CHANGE incl. `lib.deps impact` / NEW_FUNCTION /
  BUG_FIX / DEPS_AUDIT / QUALITY / CRAN_READINESS / ECOSYSTEM_HEALTH), a strict
  read-only/recommend-only safety boundary (mirrors "never auto-submit": every
  file-writing or network command — `document`/`cran-prep`/`style`/`build`/
  `submit`/`winbuilder`/`rhub`/`urlcheck`/`revdep`/`--write` — is recommended,
  never auto-run), correct `--format json` flags, and per-module envelope
  synthesis (modules don't share one schema).

### Added

- Three `tests/test-all.sh` guards (**33 → 36 checks**): no removed rforge-mcp
  refs in any agent file (`rforge_`/`mcp__rforge`; regression lock for the bug
  this release fixes), orchestrator carries `name`+`description` frontmatter, and
  a recipe validator (`tests/_check_agent_engines.py`) asserting every `--kind`
  is a **real** `lib.rcmd` engine, is **safe to auto-run** (read-only — the gate
  rejects mutating kinds like `document`/`cran-prep` in auto-run recipes, in both
  `--kind x` and `--kind=x` forms), every `lib.<module>` it names exists, and
  every recipe command **actually parses** (no argparse usage error — catches
  wrong flag ordering / missing required args that token checks miss).
- **`Ecosystem.manifest_order`** (issue #20) — `lib.discovery` now exposes the
  manifest's package names in *declared* order (empty in the zero-manifest case)
  via the dataclass field and `to_dict()`, so consumers like `/rforge:status` can
  render in a curated order rather than disk/alphabetical. Closes the PR #17
  follow-up gap where manifest order was discarded after enrichment.

### Documentation

- **Orchestrator agent docs** — new [`orchestrator.md`](docs/orchestrator.md) guide
  (4-step flow, 7-intent table, safety boundary, synthesis) + a worked-examples
  [cookbook tutorial](docs/tutorials/orchestrator-cookbook.md), a REFCARD section,
  an architecture.md refresh (pre-v2.9.0 "pattern recognition" → intent
  recognition), and mkdocs nav entries.
- **`commands.md` count drift fixed** — the header now renders
  `{{ rforge.command_count }}` (was a stale literal "33"; drift-proof like the
  other v2.8.0-macro'd surfaces), and three category subtotals were corrected to
  match the actual entries (Ecosystem 5→6, R Dev Cycle 9→8, R Quality 5→4; now
  sum to 35).
- **Inline help completed** — added `argument-hint` frontmatter to the 10 `r:`
  commands that lacked it (`load`/`document`/`test`/`build`/`install`/`site`/
  `lint`/`spell`/`urlcheck`/`style`), so `/help` shows usage hints for every
  non-stub command. `r:site` carries its four boolean flags; the rest `[package]`.

> Makes docs render the current version/command-count from a single source of
> truth (`package.json`) so they stop drifting (the 33→35 staleness root-caused
> in `5267825`). Two Python-native layers: a `mkdocs-macros` render layer and a
> `version_sync.py --check` CI gate. No command-surface change — still 35 commands.

### Added

- **`scripts/version_sync.py`** — pure-stdlib sync tool (matches `gen_lib_reference.py`
  style). Reads `version` from `package.json` and `command_count` from
  `mkdocs.yml extra.rforge.command_count`, then syncs the derived surfaces
  (`mkdocs.yml extra.rforge.version`, `.claude-plugin/plugin.json`, `package.json`
  + `README.md` count strings, `CLAUDE.md` command-count heading). `--check` is a
  CI drift gate (exit 1 on drift), `--dry-run` previews; wired into both
  `tests/test-all.sh` and `.github/workflows/ci.yml`. New tests in
  `tests/test_version_sync.py` (7 cases).
- **mkdocs-macros render layer** — `mkdocs-macros-plugin` enabled in `mkdocs.yml`
  with an `extra.rforge` namespace (`version`/`prev_version`/`release_date`/
  `command_count`); installed in `docs.yml` CI. ~10 user-facing docs now render the
  current version/count via `{{ rforge.version }}` / `{{ rforge.command_count }}`
  macros (historical "introduced-in vX.Y.Z" refs left literal). See
  `docs/specs/SPEC-mkdocs-version-macros-2026-06-12.md`.

### Changed

- Release runbook (`CLAUDE.md`): after bumping `package.json`, run
  `python3 scripts/version_sync.py` to propagate version/count; mkdocs docs are no
  longer hand-edited for the current version/count.

---

## [2.7.0] - 2026-06-11

> Adds an **R-universe early-access tier** to `r:submit` — verify your package's
> fast-channel build is green while CRAN's slower review runs. CRAN submission
> stays explicit and never automatic.

### Added

- **`r:submit --universe`** (`lib/runiverse.py`) — new opt-in flag that verifies the package's
  [R-universe](https://r-universe.dev) early-access build. R-universe rebuilds from your GitHub
  repo within minutes and serves CRAN-like binaries, so users can install the new version
  (`install.packages("<pkg>", repos = "https://<owner>.r-universe.dev")`) while CRAN review runs
  in parallel. The flag auto-detects the universe from the git `origin` remote (override with
  `--universe-name <owner>`), reads the public R-universe API, and reports per-platform build
  status. **Read-only** — R-universe builds on `git push`, so it never uploads; and the R-universe
  status appears as an **advisory** line in the CRAN checklist that never blocks the (still manual)
  CRAN handoff. New public, pure-stdlib module `lib/runiverse.py` (`urllib`-only; no `gh`/R).
  Degrades to a `warn` envelope when offline or unregistered (prints one-time setup guidance);
  never raises. See `docs/specs/SPEC-r-submit-runiverse-early-access-2026-06-11.md`. Command count
  unchanged at 35 (a flag, not a new command).

---

## [2.6.0] - 2026-06-10

> Collapses four roadmapped minors into one release — cran-incoming hardening,
> ecosystem-manifest discovery, `r:deps-sync`, and `r:submit` — that accumulated
> on `dev` since v2.2.0.

### Added

- **Ecosystem manifest discovery** (`lib/discovery.py`): `detect_ecosystem()` optionally reads an ecosystem manifest (e.g. `ECOSYSTEM-MANIFEST.yaml`) located via a new `manifest:` key in the root `.rforge.yaml`, and enriches discovered packages with curated metadata (`role`, `repo`, `cran`, `status_file`). Matching is by package name (case-insensitive). Mismatches surface as `Ecosystem.drift` (`manifest_only` / `disk_only`). New public API: `Manifest`, `ManifestEntry`, `Drift`, `parse_manifest()`, `read_manifest()`.
- **Vendored YAML-subset parser** — `parse_manifest()` reads top-level scalars + a `packages:` list of flat maps with inline-comment stripping, keeping `discovery.py` stdlib-only (no PyYAML). See `docs/specs/SPEC-ecosystem-manifest-discovery-2026-06-10.md`.
- **Manifest surfaced in output**: `/rforge:detect` text output shows a `manifest:` header field, an inline `role` per package, and a `⚠️  Manifest drift` block. `/rforge:status` adds a (conditional) `Role` column and the same drift block. Both render the extra detail only when a manifest is configured — zero-manifest output is byte-for-byte unchanged.
- **`r:deps-sync`** (`lib/deps_sync.py`) — new pure-Python per-package command that reconciles `DESCRIPTION` against actual code usage. Scans `R/`/`tests/`/`vignettes/` + `NAMESPACE` for namespace usage (`pkg::`, `library()`, `@importFrom`, …) and reports **missing** (used, undeclared → Imports), **misclassified** (in Suggests but used unconditionally in `R/` → Imports — the static sibling of `r:check --strict`'s noSuggests pass), **missing_suggests** (tests/vignettes-only), and **unused** findings, plus a suggested patch. Report-only by default; `--write` applies the unambiguous changes. Commands 33 → 34.
- **`r:submit`** (`lib/ghrelease.py`) — new per-package command wrapping the moment of CRAN submission: gate on `cran-prep` `ready` → build the tarball → cut a GitHub **pre-release** (not "Latest") of it + `cran-comments.md` → print the CRAN submit checklist (**never auto-submits**). `r:submit --promote` flips the pre-release to a full release on acceptance (`gh release edit --prerelease=false --latest`). Plain `v<version>` tags promoted in place; `gh` is a soft dependency with a printed manual-recipe fallback. Sidesteps the r-pkgs anti-pattern of tagging a final release pre-acceptance. Commands 34 → 35.

### Changed

- `Ecosystem` gains `manifest_path` and `drift` fields (both default to the empty/zero-manifest case); `Package` gains an optional `manifest` field. `Ecosystem.to_dict()` includes both. Zero behavior change when no manifest is configured.
- `lib/status.py`: `PackageStatus` gains `role`; `EcosystemStatus` gains `drift`; both `to_dict()`s include the new fields. `aggregate_status()` passes manifest role + drift through from discovery.

---

## [2.3.0] - 2026-06-10

> ⚠️ **Behavior change.** `r:cran-prep` now runs two strict Suggests-withholding
> check passes **by default** and **blocks the `ready` verdict** when they fail.
> A package that reports 🟢 `ready` today under `--as-cran` alone can turn 🔴 if
> it uses a `Suggests` package unconditionally (the medfit 0.2.1 class). This is
> intended — CRAN's post-acceptance noSuggests flavor would bounce it anyway —
> but it is not patch-safe, hence the minor bump.

### Added

- **CRAN-incoming strict check passes** (`lib/rcmd.py`): `r:check --strict` runs
  both Suggests-withholding flavors as distinct stage rows — `check (noSuggests)`
  (`_R_CHECK_DEPENDS_ONLY_=true`) and `check (suggests-only)`
  (`_R_CHECK_SUGGESTS_ONLY_=true`) — each with `--run-donttest` (runs
  `\donttest{}` examples). `r:check --incoming` implies `--strict` and adds a
  third `check (incoming)` row (`_R_CHECK_CRAN_INCOMING_*`, confirmed against R
  Internals §8). Mechanism: `rcmdcheck(args=, env=)` — no `devtools`, no
  subprocess-layer change.
- **`lib/cranlint.py`** — new pure-stdlib (no R) analysis module with three
  advisory checks wired into `r:cran-prep`: `lint_description` (DESCRIPTION
  incoming nits — non-`Authors@R`/no `cph`, weak `Title`, `Description` prose,
  stale `Date`), `check_build_hygiene` (planning/dev docs that would ship in the
  tarball, each with the exact `.Rbuildignore` regex to add), and
  `check_planning_consistency`. These surface as the `description`,
  `build-hygiene`, and `docs-consistency` stages and **never block** `ready`.
- **Tier 1b manual-build check** — `r:cran-prep` verifies the PDF reference
  manual builds; emits a `warn` (never a blocker) when LaTeX is absent.
- **Failure hint** on a strict-pass error: move the package to `Imports`, or
  guard with `requireNamespace()` in code AND `skip_if_not_installed()` in tests.
- **E2E regression proof** — `tests/fixtures/suggestbug.{before,after}` +
  `tests/test_regression_suggests_e2e.py` (opt-in via `RFORGE_E2E`) prove the
  noSuggests pass catches the medfit bug class with the real R toolchain.

### Changed

- `r:cran-prep` default sequence now includes `check (noSuggests)`,
  `check (suggests-only)`, `description`, `build-hygiene`, and `docs-consistency`
  (plus opt-in `check (incoming)` via `--incoming`).
- `r_snippet`/`run("check", …)` gained internal `flavor`/`incoming` selectors;
  `lib.rcmd` argparse gained `--incoming`.

---

## [2.2.0] - 2026-06-02

### Added

- **5 new `r:` CRAN-submission commands**: `r:revdep` (reverse-dependency check via `revdepcheck`), `r:goodpractice` (advisory best-practice bundle), `r:winbuilder` (async dispatch to win-builder via `devtools`), `r:rhub` (async dispatch to R-hub v2 via `rhub`), `r:cran-prep` (full CRAN-readiness gate: document→lint→spell→urlcheck→test→coverage→check(--as-cran)→revdep + generates `cran-comments.md` with a `ready`/`warn`/`blocked` verdict).
- **`r:check` NOTE classifier**: each R CMD check NOTE is now classified as `spurious` (expected on first CRAN submission) or `real` (needs attention) in the `notes_classified` field of the envelope.
- **`render_cran_comments`** pure-Python function in `lib/rcmd.py` generates `cran-comments.md` from check + revdep envelopes.
- **28 → 33 commands** total.
- **Tutorial**: `docs/tutorials/cran-submission-with-rforge.md` — per-package CRAN gate walkthrough.

### Changed

- `r:check`: envelope now includes `check.notes_classified` (list of `{text, kind, reason}` dicts).
- `lib/rcmd.py`: new CRAN-submission engine kinds (`revdep`, `goodpractice`, `winbuilder`, `rhub`, `cran-prep`); `OPTIONAL_ENGINES` and `INSTALL_HINT` extended; `_status_for` + `normalize` updated; `dispatched` status added for async kinds.

---

## [2.1.0] - 2026-05-31

### Added

- **`lib/rcmd.py`** — new pure-Python module that runs lower-level R engines (`rcmdcheck`, `pkgbuild`, `roxygen2`, `testthat`, `pkgload`, `covr`, `pkgdown`, `lintr`, `spelling`, `urlchecker`, `styler`) and normalizes JSON output to a common envelope. CLI: `python3 -m lib.rcmd --kind <kind> --path <path>`. Never uses `devtools`.
- **12 new `r:` commands** (`r:load`, `r:document`, `r:test`, `r:coverage`, `r:build`, `r:install`, `r:site`, `r:cycle`, `r:lint`, `r:spell`, `r:urlcheck`, `r:style`) — total 16 → **28** commands.
- **`r:cycle`** — orchestrates `document → test → check` in sequence, stopping at the first hard error.
- **`r:site`** flags: `--preview`, `--strict`, `--articles-only`, `--devel`.
- **`docs/reference/rcmd.md`** — auto-generated API reference for `lib/rcmd.py`.

### Changed

- **`r:check`** — retrofitted to drive its report from `python3 -m lib.rcmd --kind check`. No longer calls `R CMD check` directly.

---

## [2.0.0] - 2026-05-12

> **Breaking change:** 3 of 16 commands renamed to align with craft's hybrid
> namespacing. The other 13 commands are unchanged. See
> [`docs/migration/v2.0.0-rename.md`](docs/migration/v2.0.0-rename.md) for
> the full mapping table and a `sed` recipe to update local scripts.

### Changed (BREAKING)

- `/rforge:doc-check` → `/rforge:docs:check` — aligns with craft's `docs:` namespace.
- `/rforge:ecosystem-health` → `/rforge:health` — shorter daily-use name; no sub-namespace needed for a single command.
- `/rforge:rpkg-check` → `/rforge:r:check` — R-specific commands get an `r:` prefix.

### Added

- **`docs/migration/v2.0.0-rename.md`** — single-page migration tutorial with mapping table and POSIX `sed` recipes for macOS + Linux.
- **Rename-error stubs** at the 3 old filenames (`commands/doc-check.md`, `commands/ecosystem-health.md`, `commands/rpkg-check.md`). Typing an old name in Claude Code produces a verbatim error message pointing at the new name plus a link to the migration tutorial. Stubs ship through the v2.x line; slated for removal in v3.0.0.
- **`rename_stubs_present` test** in `tests/test-all.sh` — asserts each stub exists, retains its old slash-command name in frontmatter, contains a `RENAMED` marker, and references its new name. Wording-tolerant (key-string match, not exact prose).

### Internal

- New `commands/docs/` and `commands/r/` subdirectories for the renamed commands; explicit `name:` frontmatter added to the two files that lacked it (`commands/health.md` and `commands/r/check.md`) so the colon-namespaced names resolve.
- Cross-reference sweep across `docs/commands.md`, `docs/quickstart.md`, `docs/configuration.md`, the `description-sync` skill, `commands/complete.md`, and `commands/impact.md`.

---

## [1.3.0] - 2026-05-11

> **Path B complete** — `rforge-mcp` is fully absorbed into the plugin via
> pure-Python `lib/` ports. With this release, the plugin no longer has any
> runtime dependency on the MCP server. The `data-wise/rforge-mcp` repo will
> be archived separately post-merge per `docs/migration/v1.3.0-post-merge-checklist.md`.

### Added — Path B Phase B.1: discovery + deps ported to `lib/`

- **`lib/discovery.py`** — pure-Python R ecosystem detector. Walks the filesystem
  for `DESCRIPTION` files, classifies layouts as `single | ecosystem | hybrid`,
  preserves MCP-compatible `mode` field (`minimal | standard | full`) for
  side-by-side validation. Exposes `detect_ecosystem()` API and an
  `argparse` CLI (`python3 -m lib.discovery --path . --format {text,json}`).
- **`lib/deps.py`** — dependency-graph + impact analysis, ported from
  `rforge-mcp` `tools/deps/{deps,impact}.js`. Builds DAG from
  `Imports`/`Depends`/`Suggests`/`LinkingTo`, computes topological layers
  (leaves first), detects cycles, identifies blockers. `analyze_impact()`
  estimates direct/indirect dependents, risk level, work hours, and
  generates change-type-aware recommendations. CLI subcommands:
  `python3 -m lib.deps [--path .] [--format {text,json}] [graph|impact ...]`.
- **`tests/test_lib_discovery.py` + `tests/test_lib_deps.py`** — 32 pytest cases
  covering DESCRIPTION parsing edge cases (continuation lines, version
  constraints, `R` filtering), FS traversal (hidden-dir handling, no descent
  into packages), classification rules, graph construction, cycle detection,
  impact heuristics, and blockers.

### Added — Path B Phases B.2 + B.3: status + init ported to `lib/`

- **`lib/status.py`** — pure-Python port of `rforge-mcp`'s `status` tool. Reads
  `DESCRIPTION` + `.STATUS` files and computes ecosystem health score.
  Faithful port: same algorithm, same field names, no R subprocess. CLI:
  `python3 -m lib.status [--path .] [--format text|json]`. (B.2)
- **`lib/init.py`** — pure-Python port of `rforge-mcp`'s `init` tool. Writes
  `~/.rforge/context.json` (global per-user state, matches MCP). Idempotent.
  CLI: `python3 -m lib.init [--path .] [--quick] [--format text|json]`. (B.3)
- **`commands/init.md`** — first-class `/rforge:init` command (B.3 makes init
  a real, addressable tool).
- **`docs/reference/{status,init}.md`** — auto-generated API reference from
  module introspection; kept in sync by `scripts/gen_lib_reference.py --check`.

### Changed

- **`commands/detect.md`, `commands/deps.md`, `commands/impact.md`** — invoke
  the new `lib/` Python modules via Bash instead of the `rforge_*` MCP tools.
  Both subprocess CLI usage and Python API documented.
- **`commands/{status,quick,thorough}.md`** now dispatch
  `python3 -m lib.status` instead of the MCP tool. `thorough.md` simplified
  to point users at `R CMD check` / `devtools::test()` / `covr` directly.
- **`commands/analyze.md`** — last two inline `rforge_status` / `rforge_detect`
  references swapped for the `lib/` CLIs.
- **`scripts/gen_lib_reference.py`** now generates references for `lib.status`
  and `lib.init` alongside `lib.discovery` and `lib.deps`.
- **`tests/test-all.sh`**: `lib_pytest` and `lib_cli_smoke` runners now
  exercise all four `lib/` modules (discovery + deps + status + init). Total
  checks remain 23 — coverage grew within existing runners.

### Scope notes

- **Status port is faithful, not aspirational.** The original SPEC called for
  a 4-mode (default/debug/optimize/release) status contract with R subprocess
  support. Wave 1 research surfaced that the MCP server's `status` tool had
  no modes and ran no R subprocess — it's a `.STATUS` file reader with a
  health-score heuristic. The 4-mode design is descoped to v1.4.0 pending
  real-user input on what depth is wanted.
- **`mcpServers.rforge` cleanup.** Users with `~/.claude/settings.json`
  referencing the now-archived `rforge-mcp` binary should remove that entry
  manually. We don't auto-edit user settings.

### Removed

- N/A — the plugin no longer depends on `rforge-mcp` at runtime, but no
  rforge-side files are deleted in v1.3.0. (The `data-wise/rforge-mcp` repo
  itself is archived separately after this PR merges.)

### Notes

- Non-breaking: existing users with `rforge-mcp` installed keep working; new
  users get pure-Python analysis with no peer dependency.
- B.1 was validated side-by-side against MCP server output on the
  mediationverse ecosystem (5 packages); algorithmic parity confirmed.

---

## [1.2.0] - 2026-05-09

> **Note:** v1.2.0 was developed across multiple sessions on `dev`. The list
> below captures the full scope of the upcoming release, including post-merge
> polish (rename-debt cleanup, MCP decoupling, version-sync hardening). Tagged
> release date will reflect the final ship date.

### Changed — MCP server is now optional (decoupling)

- **`package.json`** — removed `peerDependencies.rforge-mcp`. The plugin no
  longer requires `rforge-mcp` to be installed. Existing users with the MCP
  server keep all functionality; new users can install plugin standalone via
  marketplace, npm, or Homebrew without hitting the long-standing 404 from
  `rforge-mcp` not being on the npm registry.
- **`README.md`** — "Part 1: Install RForge MCP Server" reframed as optional.
- Plugin commands work via Claude Code's built-in tools (Read, Bash, etc.).
  MCP integration provides typed I/O for users who want it; not required for
  core functionality.

### Changed — Rename debt cleanup (post-extraction)

- All user-facing install instructions now use the `rforge` formula and plugin
  name (was `rforge-orchestrator`, the pre-extraction monorepo name).
- All `Data-Wise/claude-plugins` URLs in current-install contexts replaced
  with `Data-Wise/rforge`.
- Plugin install path: `~/.claude/plugins/rforge` (was `rforge-orchestrator`).
- Migration section in `README.md` and `MCP-MIGRATION.md` retain the old name
  intentionally (documents the rename for users on the old install).
- `scripts/install.sh` + `scripts/uninstall.sh`: `PLUGIN_NAME` now `rforge`.
  Comments document the legacy `rforge-orchestrator` cleanup path.

### Changed — Version-sync hardening

- **`tests/test-all.sh`** — the `versions_match` test now asserts all 4 version
  sources agree: `plugin.json`, `marketplace.json/metadata`,
  `marketplace.json/plugins[0]`, `package.json`. Previously only the first two
  were compared; `package.json` drifted from 1.1.0 → 1.2.0 unnoticed in the
  initial PR. Negative-tested by injecting a fake mismatch.

### Fixed — broken internal links

- 9 broken internal links in `docs/` and `README.md` from the monorepo
  extraction (paths like `../../docs/MODE-USAGE-GUIDE.md`,
  `../../KNOWLEDGE.md`) removed. Documents that survived the extraction now
  link to surviving siblings only.

### Added — Craft-Parity Foundations (Phases 1 + 2)

Brings rforge's plugin architecture to parity with craft for the
foundation layers — installable via the Claude Code marketplace, hook-aware
on every Write/Edit, and shipping its first autonomous validation skill.

#### Marketplace + Config

- **`.claude-plugin/marketplace.json`** — enables one-shot install via
  `/plugin marketplace add Data-Wise/rforge`. Mirrors craft's structure.
- **`.claude-plugin/config.json`** — user-configurable options stub with
  R-specific defaults: `cran_mirror` (cloud.r-project.org), `vignette_engine`
  (knitr::rmarkdown), `r_version_pin` (>= 4.1.0), `claude_md_budget` (600).

#### R-Aware Hooks

- **`.claude-plugin/hooks/pretooluse.py`** — PreToolUse hook with four rules:
  - **Block** edits to roxygen-generated `man/*.Rd` files (exit 2).
  - **Warn** on `R/*.R` edits — reminder to keep NAMESPACE/DESCRIPTION in sync.
  - **Warn** when `DESCRIPTION` `Version:` isn't SemVer-compatible.
  - **Warn** on writes outside the current worktree (port of craft's rule).
- **`.claude-plugin/hooks/README.md`** — wiring + testing reference.

#### Skills Layer

- **`.claude-plugin/skills/validation/description-sync.md`** — first
  autonomous validator. Checks that `DESCRIPTION` `Version:` matches the
  top entry of `NEWS.md` / `CHANGELOG.md` and flags non-SemVer bumps.
  Pure shell — no R or devtools required.

### Changed

- **`plugin.json`** — version 1.1.0 → 1.2.0; description tightened.
- **`README.md`** — adds a marketplace install section.

### Notes

- Phase 3 (command namespacing, breaking) and Phase 4 (discovery engine)
  remain in separate worktrees.
- Pre-existing blocker `npm install` failing on `rforge-mcp@>=0.1.0` (404)
  is unrelated to this release and tracked separately.

---

## [1.1.0] - 2025-12-26

### Added - R Package Commands

Migrated R-specific commands from user commands into the plugin:

#### New Commands (2 total)
- **`/rforge:rpkg-check`** - Run R CMD check on package with smart output parsing
- **`/rforge:ecosystem-health`** - Check health across R package ecosystem

### Changed
- **Total commands:** 13 → 15
- **Plugin installed via symlink** for easier development

---

## [1.0.0] - 2024-12-23

### Added - Initial Release

#### Commands (13 total)
- **`/rforge:analyze`** - Quick analysis with auto-delegation (< 30 seconds)
- **`/rforge:quick`** - Ultra-fast analysis using only quick tools (< 10 seconds)
- **`/rforge:thorough`** - Comprehensive analysis with background R processes (2-5 minutes)
- **`/rforge:detect`** - Auto-detect R package project structure
- **`/rforge:deps`** - Build and visualize dependency graph
- **`/rforge:impact`** - Analyze change impact across ecosystem
- **`/rforge:cascade`** - Plan coordinated updates across packages
- **`/rforge:doc-check`** - Check documentation drift and inconsistencies
- **`/rforge:release`** - Plan CRAN submission sequence
- **`/rforge:capture`** - Quick capture ideas and tasks
- **`/rforge:complete`** - Mark tasks complete with documentation cascade
- **`/rforge:next`** - Get ecosystem-aware next task recommendation
- **`/rforge:status`** - Ecosystem-wide status dashboard

#### Agents
- **orchestrator** - Auto-delegation for RForge MCP tools

#### Features
- Auto-delegation to RForge MCP tools
- Parallel execution of multiple MCP calls
- Live progress updates
- Smart result synthesis
- ADHD-friendly output

---

## Version History Summary

| Version | Date | Major Changes |
|---------|------|---------------|
| **1.2.0** | 2026-05-09 | Marketplace install, R-aware PreToolUse hook, first validation skill |
| **1.1.0** | 2025-12-26 | Added rpkg-check and ecosystem-health commands |
| **1.0.0** | 2024-12-23 | Initial release: 13 commands, 1 agent |

---

**Last Updated:** 2026-05-09
**Maintained By:** Data-Wise
**License:** MIT
