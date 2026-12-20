# rforge plugin — project-specific notes

> Local AGENTS.md for the rforge plugin — a copy of `CLAUDE.md` for agents that read
> `AGENTS.md` (Codex et al.). Keep the two in sync: edit `CLAUDE.md`, then mirror here.
> Follows the global `~/.claude/CLAUDE.md` (Codex: `~/.codex/AGENTS.md`); this file only
> captures rforge-specific patterns that don't apply to other dev-tools repos.

## Codex verification checkpoint — 2026-10-22

The native adapter is `openai/rforge-openai` (0.1.1), integrated into `dev`
through PR #92 (`fe8c8ef`). The durable engine/catalog checkout is
`/Users/davood/projects/dev-tools/rforge` and its `openai` directory;
retired pilot worktrees are not prerequisites. Report the actual engine ref.
Both skills were discovered in a fresh session and exercised on isolated medfit.
Static API checks do not establish example, pkgdown or live-site correctness;
those require separate web-write/build/browser evidence. Fresh-session
missing/older-engine rejection was verified with installed 0.1.1 on a synthetic
package and the v2.21.0 engine. Fresh sessions also verified space-containing
engine/package paths and rejection when restricted to Python 3.9. Static
variadic-signature limits and an unexplained restricted-session check termination
remain; see the spec for evidence and unexercised edge cases.
Do not expand this adapter into website generation or a full Claude command port.

## Current state (2026-12-19)

**v2.33.1 (2026-12-20, patch, 50 commands, no command-surface change):** `docs:check --standard` reads `site.profile` from a strict YAML parse (flow style, quoted keys, anchors audited; duplicate keys, merge keys, explicit tags, wrong types stay INCOMPLETE, #276, PR #293) and the emoji rule scans indented list prose, escaped backticks and multi-line spans, with favicon containment (#278, PR #292; leftovers in #294). Records: `.STATUS`, CHANGELOG `[2.33.1]`.

**v2.33.0 (2026-12-20, minor, 50 commands, no command-surface change):** `/rforge:docs:check --standard` (#262, PRs #275 and #277) checks one package site against the Yazd site standard (`yazd-standard v1`) through internal modules `lib/_sitestd.py` and `lib/_sitemarks.py`, bundled `lib/sitestd_assets/`, and `lib.discovery.read_site_profile`; opt-in via `site.profile: mediationverse`, strict PyYAML is the authority, missing or ambiguous input is INCOMPLETE. Known gaps: #276 (false INCOMPLETE on exotic YAML), #278 (Markdown edges in the warn-only emoji rule). Records: `.STATUS`, CHANGELOG `[2.33.0]`.

**v2.32.0 (2026-12-19, minor, 50 commands, no command-surface change):** `/rforge:r:cran-prep` returns `blocked` and exits 1 when the reverse-dependency check fails or is incomplete (#243, PR #267; `--no-revdep` does not block). `--check` reads one strict fenced `rforge-cran` block (`read:`, `not-run:`) and no longer parses prose; the draft ends with a `TODO` block that keeps the audit incomplete, and a missing block is the `no-declaration` warning (#252, PR #265; follow-ups #264, #266). `--tag` exports from the tree object, not `git archive` (#257, #258, PR #263). `/rforge:badges` follows the 2026-12-18 standard badge set. Docs gap fixes in PR #268. Records: `.STATUS`, CHANGELOG `[2.32.0]`.

**v2.31.0 (2026-12-17, released, minor, 50 commands, no command-surface change):** `/rforge:r:cran-prep --tag TAG` prepares from an exact local tag (isolated archive, git replacement refs ignored, R started inside the extracted tree) and `--check [--check-log FILE]` audits an existing `cran-comments.md` through the internal module `lib/_crancomments.py` (log freshness, source commit, day counts, read dates, declared `Not run` platforms); CRAN prose statements are listed as `manual-claim` notes, not judged. A failed audit, an R-hub or winbuilder run that returns without dispatching, and a raised engine error each keep stages, receipts, logs and source in the envelope, and the first two stop `ready` (#165, PR #248). Known gaps are in the PR body. Records: `.STATUS`, CHANGELOG `[2.31.0]`.

**v2.30.0 (2026-12-17, released, minor, 50 commands, no command-surface change):** `/rforge:r:rhub --preset numerics` runs `linux`, `atlas`, `nold` and `mkl` (#231; the `mkl` advisory `rhub_mkl_weak_evidence`, and `rhub_rc_mode_ignores_platforms` when `--rc-mode` drops a platform list); an explicit `--platforms` now overrides `--preset` (#235, behavior change); `--platforms clang23` is accepted (#234); the test suite keeps temp trees for failed tests only (#228); the guardian heartbeat-cadence test allows a 3 s gap (#236). Records: `.STATUS`, CHANGELOG `[2.30.0]`.

**v2.29.1 (2026-12-16, released, patch, 50 commands, no command-surface change):** macbuilder approval binds to the builder flavor and `--preview` is refused on a submit (#214); `r:cran-status --save-baseline` skips a `PENDING` run (#215); the real-R CI job runs in parallel (#218) and one unit test no longer probes the network (#219). Records: `.STATUS`, CHANGELOG `[2.29.1]`.

**v2.29.0 (2026-12-13, released, minor, 50 commands)** adds `/rforge:badges` for offline README audits, optional live checks and reviewed dashboard sync. See `docs/guides/badges.md`.

**v2.28.0 (2026-12-11, released, minor, 49 commands; two new commands):** `/rforge:harness:review` (PR A, merged) and `/rforge:harness:setup` (PR B, #206) over public module `lib/harness.py`: audit, then plan or write an R package's agent harness (dry run by default, never overwrites an edited file, git calls hardened). Records: `.STATUS`, CHANGELOG `[2.28.0]`.

**v2.27.0 (2026-12-07, minor, 47 commands, no command-surface change):** `/rforge:r:cran-prep --submission-holds` (opt-in, network, advisory; PR #194) reads CRAN's public incoming-queue, package and archive pages through the internal `lib/_cransubmit.py` and warns on a queued tarball, a package published under 48 hours or 30 days ago, or a version that does not increase; the 1-2 month spacing is CRAN's guidance, so 30 to 59 days is info only; unreadable pages are `incomplete`; the kind stays out of `SAFE_AUTORUN`. `python3 -m lib._cransubmit policy [--save]` diffs CRAN's policy page against a saved snapshot and checks five pinned anchor phrases. Docs fixes: home-page What's new, migration-page ADHD pattern (#195-#197). Records: `.STATUS`, CHANGELOG `[2.27.0]`.

**v2.26.0 (2026-12-06, minor, 47 commands; two new commands):** `/rforge:r:cran-prep` gains an advisory Tier 4 `cran-tests` stage (#163, PRs #183-#188; `--no-cran-tests` skips it; recommend-only): it builds the tarball, runs `tests/testthat.R` with `NOT_CRAN`/`CI` removed and a JUnit reporter injected, and reports files run, filtered out, all-skipped and tests skipped via `lib/r/cran-tests.R` and internal `lib/_crantests.py`; a `real-r-tests` CI job runs the real-R tests. `/rforge:r:macbuilder` (#161) submits to CRAN's macOS builder only after a preview and an explicit yes, bound to a manifest digest re-verified at upload; never auto-run. `/rforge:r:cran-status` (#160, PRs #168-#173) reads CRAN's check pages, joins flavors to OS and CPU, classifies failures and diffs against a saved baseline via public `lib/cranstatus.py` over five internal `_cran*` modules; exit 0 clean or no regression, 1 failing or regression, 2 incomplete, 3 not on CRAN; `--save-baseline` never advances past a regression without `--accept`. Records: `.STATUS`, CHANGELOG `[2.26.0]`.

**v2.25.0 (2026-12-01, minor, 45 commands, no command-surface change):** `/rforge:docs:check --release-docs` (#121) adds opt-in advisory release-docs drift rules via the new internal module `lib/_docrelease.py`; CI is shortened with pytest-xdist groups and two 3.11 shards on dev pushes (#158); `scripts/goal-check.sh` checks the local-first CI goals (read-only). Records: `.STATUS`, CHANGELOG `[2.25.0]`.

**v2.24.0 (2026-11-30, minor, 45 commands):** `/rforge:announce` (PRs #144, #148, #149) drafts LinkedIn, Bluesky and Mastodon posts for an R package release and checks them against the release tag via the new public module `lib/announce.py` (never posts, never writes to the package repo; `--run`/`--network` opt-in; `exportPattern()` packages get MANUAL, not FAIL). `scripts/local-ci.sh` mirrors the slow CI jobs locally and PRs into `dev` run Python 3.11 + 3.15 (PR #145); it unsets `PYTEST_ADDOPTS` because a shell `-q` breaks the A2 collect step. After editing a hashed `tests/a2` file, update its sha256 in `tests/a2/required.json` (several groups pin it). Records: `.STATUS`, CHANGELOG `[2.24.0]`.

**v2.23.1 (2026-11-18, patch, 44 commands, no command-surface change):** docs-only ADHD-friendly redesign of the docs site (PRs #129-#139): documented design system (`docs/reference/adhd-design-system.md`, rewritten `docs/stylesheets/extra.css`, advisory `scripts/check_docs_adhd.py`), regrouped Learn/Reference nav, TL;DR + time line + next-step block on tutorials/guides/top-level pages, home-page card grid and 5-minute quickstart. A2-frozen pages changed additively. Records: `.STATUS`, CHANGELOG `[2.23.1]`.

**v2.23.0 (2026-11-17, minor, 44 commands, no command-surface change):** `/rforge:docs:check --site` audits Quarto articles and pkgdown `development.mode` sites (#111, PR #124); `--site` must equal the source `url` plus the dev prefix; site stages carry `content_freshness` and `deploy_layout` = `unverified`; A2 live smoke pins medfit/probmed to commits; previously-incomplete sites can now fail `--fail-on`. Records: `.STATUS`, CHANGELOG `[2.23.0]`.

**v2.22.2 (2026-10-31, patch, 44 commands, no command-surface change):** the A2 release gate requires `ubuntu-24.04` and `macos-15` (GitHub retires the macOS 14 image 2026-11-02; #115/#117), `pytest tests/` works under pytest 8.4.2 (#116), A2 workflows pin `pytest==8.4.2`, `upload-artifact` 7 and `download-artifact` 8, Dependabot targets `dev`, and the source-only Codex adapter 0.2.0 adds `rforge-lint` (#113). Records: `.STATUS`, CHANGELOG `[2.22.2]`.

**v2.22.1 (2026-10-25, patch, 44 commands, no command-surface change):** `--run-examples` compares documented bare integers of up to six digits exactly (#105/#106); decimals, scientific notation and longer integers keep the spec tolerance. Records: `.STATUS`, CHANGELOG `[2.22.1]`.

**v2.22.0 (2026-10-25, minor, 44 commands, no command-surface change):** `/rforge:docs:check --site URL [--ref REF]` and `--run-examples` stages (A2), accepted on ubuntu-24.04 and macos-14 (662 required checks, candidate-bound observations, aggregate verifier). Opt-in; default stays offline. Records: `.STATUS`, CHANGELOG `[2.22.0]`.

**v2.21.0 (released 2026-10-11 — minor, 44 commands, no command-surface change):** `/rforge:docs:check` is now a deterministic content audit (`lib/docaudit.py`, release A1): `signature-named-arg` (error), `signature-names`/`signature-arity` (warn), `scannability` (info), `coverage` (warn, `--since TAG` only); `--eco`, `--detailed`, `--fail-on none|warn|error`, `docs.allowlist` in `.rforge.yaml`; text reports end `INCOMPLETE`/`NOT AUDITED` instead of "no findings" when the audit could not finish. Dev-only replay harness `tests/harness/`; orchestrator `DOCS_AUDIT` row; Docs audit guide. Also #85/#86 (`/rforge:finish` version drift, #84) and a docs gap-fill (#89, #90). `test-all.sh` 47 checks. A2 (`--site`, `--run-examples`) is a separate later plan. Records: `.STATUS`, CHANGELOG `[2.21.0]`.

**v2.20.1 (released 2026-09-23 — patch, no command-surface change):** `lib.status` reads the frontmatter `.STATUS` dialect the R packages use (#75); `lib.rstatus.parse_news_header` counts NEWS entries under `##` subsections (#78); MediationVerse doctrine in the Command Guides (#76); `AGENTS.md` mirror of this file, gated by `version_sync.py` (#77) and a `test-all.sh` body check (#80, 45 checks); `test-all.sh` warns on missing dev deps (#79); `lib.rstatus` docstring no longer says `lib.status` can't read `key: value` files (#81); `lib.status` takes `phase` only from a `phase:` key in frontmatter files (#82). Records: `.STATUS` `recent:`, CHANGELOG `[2.20.1]`.

**v2.20.0 (released — on `main`) — `/rforge:restore` + `/rforge:finish` session-boundary commands:** R-package session-boundary commands modeled on craft's and savant's own restore/finish, designed so a future root-level dispatcher can re-route R-package repos to these rforge-native versions. `/rforge:restore` recaps a single package's state (DESCRIPTION/NEWS.md/git/`.STATUS`), read-only. `/rforge:finish` syncs `.STATUS` from what actually happened — dry-run by default, redundant-edit guard (won't write a diff whose only change is the `updated:` timestamp), version-drift check against DESCRIPTION. New `lib/rstatus.py` module (`parse_rstatus`/`read_rstatus`/`apply_updates`/`diff_rstatus`/`build_recap`). Built spec→worktree→4-agent adversarial review before merge, which caught a critical data-loss bug: the command's own usage example built `RStatus(...)` from scratch instead of carrying forward the current file's untouched fields, so any `--write` would have silently blanked everything not explicitly overridden — fixed via a new `apply_updates()` carry-forward helper (**pattern**: any diff/sync command that constructs an "intended" state from a partial override set must start from the current state and merge, never construct bare — a bare-dataclass "intended" object silently defaults every unset field, and the redundant-edit guard alone won't catch it since it's not a timestamp-only diff). Also fixed a bare-`#` NEWS-header regex bug and missing control-char sanitization in the same review. 42→44 commands. pytest 592, test-all 44/44 (592 vs the 44-check test-all.sh gate — don't confuse the two counts).

**v2.19.0 — urlcheck 403 triage + rhub bugfix + tidy audit:** Evidence-based `r:urlcheck` 403 triage (#67) replaces the hardcoded `doi.org` heuristic with root-then-URL probing, classifying `dead`/`real_403` (gate) vs `bot_blocked`/`transient` (advisory). `r:rhub` dispatch bugfix (#66) — `rhub::rhub_check()`'s first param is `gh_url`, not a local path (verified live against installed rhub); fixed via `setwd()`; `_invoke_r` now folds stderr into failures instead of silently dropping them. New `r:tidy` command + `r:lint --tidy`/`--set-lintr` (#65) — tidyverse-conventions audit (lint preset, DESCRIPTION normalization preview/`--fix`, roxygen completeness, NEWS.md header currency), new pure-Python `lib/tidyaudit.py`. 41→42 commands. pytest 558, test-all 44/44.

**v2.18.0 — creative doc enhancements + CI/staleness fixes:** New in-site pages (changelog, glossary, command cards, contributor guide, example sessions, 404 page, decision tree diagram, social cards, symptom/fix admonitions). CI fix: removed `cache: pip` from `setup-python` (no `requirements.txt`); added `pillow`+`cairosvg` for social cards. Stale refs cleaned from `install.sh` and `package.json`. "Where rforge fits" diagram updated to teal/amber palette with diff-aware feedback loop. 41 commands (no surface change). pytest 524, test-all 44/44.

**v2.16.0 — pkgdown deploy leak guard (issue #52):** new public module `lib/sitelint.py` (`check_site_leaks` — scans the pkgdown render surface: root `*.md`, non-`.Rd` `man/`, `vignettes/` aggressively in `articles/**` with top-level rendered vignettes auto-trusted; minus core allowlist ∪ `.rforge.yaml` `site.allowlist`, path-aware; candidates from git HEAD ∪ working tree; advisory, never blocks). Three additive `r:site` flags: `--check-leaks` (read-only lint), `--deploy [--branch] [--force]` (clean-ref pkgdown deploy via `git worktree add -b <tmp> HEAD` — shares `.git`+remote so `deploy_to_branch` works **and** excludes untracked files; recommend-only, MUTATING+NETWORK). `r:cran-prep` gains a Tier-4 `site-leaks` advisory stage. 41 commands (no new command). Built spec→TDD (workflow)→C-RISK resolution (archive non-functional; worktree mandatory)→Phase-5 adversarial review (1 blocker + 3 important + minors, all fixed)→**end-to-end smoke test PASSED** (real build+push to a local bare origin; untracked scratch excluded — caught the `--detach`→named-branch deploy bug). pytest 510, test-all 44/44. Lesson [[feedback_smoke_test_mocked_network_paths]].

**v2.15.0 — `lib/rcmd.py` review remediation (P1–P4):** `--platforms` allow-list validation (closes an R-injection vector), bounded timeouts on the quick `Rscript` calls, `s7runtime` R extracted to a shipped `lib/r/s7runtime.R`, and `rcmd.py` split into internal `rsnippets`/`rhub` modules. No surface change (41 commands); CLI byte-identical. See CHANGELOG `[2.15.0]`.

**v2.13.0 — 41 commands, 1 agent.** Two diff-aware/ecosystem features:
**per-package diff-aware baseline caching** (`lib/changed.py`) — `r:check`/`r:test`/`r:lint --changed` cache the merge-base baseline **per package** under `~/.rforge/baseline-cache/`, keyed by `(repo, merge-base SHA, kind, package, engine flags)`; self-invalidating, LRU-20, `--no-cache` + `python3 -m lib.changed --clear-cache`. And **cross-package S7 contracts** (`lib/s7review.py`) — `r:s7-review --eco`'s `cross-package-contract` family (`cross_package_undeclared_contract` / `cross_package_unexported_class`; name-based, re-export-aware), the static sibling of v2.12.0's `method_undeclared_dependency`. B2 (full R6/S4 convention checking) **parked** — low ecosystem value. Pattern reinforced: [[feedback_adversarial_review_prose_contracts]].

### Release history — architecture deltas only (release mechanics live in CHANGELOG + git)

- **v2.33.1** — `--standard` profile parse (#276) and emoji/favicon rules (#278); no surface change. 50 commands.
- **v2.33.0** — `docs:check --standard` (#262, `lib/_sitestd.py`, `lib/_sitemarks.py`, `lib/sitestd_assets/`); 50 commands.
- **v2.28.0** — `/rforge:harness:review` (PR #202) and `/rforge:harness:setup` (PR #206), public module `lib/harness.py`, `lib/harness_templates/`, hardened git calls; 47 to 49 commands.
- **v2.27.0** — opt-in `r:cran-prep --submission-holds` + CRAN policy watch (`lib/_cransubmit.py`, #194); docs fixes (#195-#197). 47 commands.
- **v2.26.0** — `/rforge:r:cran-status` (#160, `lib/cranstatus.py`), `/rforge:r:macbuilder` (#161, `lib/r/macbuilder.R`), the `cran-tests` stage in `r:cran-prep` (#163, `lib/_crantests.py`, `lib/r/cran-tests.R`), CI `real-r-tests` job. 45→47 commands.
- **v2.25.0** — `docs:check --release-docs` (#121, `lib/_docrelease.py`); xdist groups + dev-push shards (#158); `scripts/goal-check.sh`. 45 commands.
- **v2.24.0** — `/rforge:announce` release-post drafts + accuracy gate (`lib/announce.py`; PRs #144/#148/#149); `scripts/local-ci.sh`; dev PRs run Python 3.11 + 3.15 (PR #145). 45 commands.
- **v2.23.1** — docs-only ADHD-friendly site redesign: design system, regrouped nav, page pattern on tutorials/guides/top-level pages (PRs #129-#139). 44 commands.
- **v2.23.0** — `--site` audits Quarto and `development.mode` sites with `deploy_layout`/`content_freshness` markers (#111, PR #124); A2 manifest 831 nodes. 44 commands.
- **v2.22.2** — A2 gate on `ubuntu-24.04` + `macos-15` (#115/#117), `pytest tests/` gate fix (#116), artifact actions 7/8, Codex adapter 0.2.0 `rforge-lint` (#113). 44 commands.
- **v2.22.1** — exact short-integer comparison in `--run-examples` (#105/#106). 44 commands.
- **v2.22.0** — `/rforge:docs:check --site`/`--run-examples` (A2) with candidate-bound two-platform acceptance (PR #99). 44 commands.
- **v2.21.0** — `/rforge:docs:check` content audit (`lib/docaudit.py`, A1) + dev-only replay harness `tests/harness/`; `/rforge:finish` version-drift fix (#84/#85/#86); docs gap-fill (#89/#90). 44 commands, 47 `test-all.sh` checks.
- **v2.20.1** — `lib.status` frontmatter dialect + `phase:`-key-only (#75/#82); NEWS `##`-subsection count (#78); MediationVerse doctrine (#76); `AGENTS.md` mirror + gates (#77/#80); test-all dev-dep warning (#79). 44 commands.
- **v2.20.0** — `/rforge:restore` + `/rforge:finish` session-boundary commands (PR #71/#72); new `lib/rstatus.py`; `apply_updates()` carry-forward helper closing a pre-merge adversarial-review data-loss finding. 42→44 commands.
- **v2.19.0** — evidence-based `r:urlcheck` 403 triage (#67); `r:rhub` dispatch bugfix + stderr-capture (#66); `r:tidy` command + `r:lint --tidy`/`--set-lintr` + `lib/tidyaudit.py` (#65). 41→42 commands.
- **v2.18.0** — creative doc enhancements (changelog, glossary, command cards, contributor guide, example sessions, social cards, decision tree, symptom/fix admonitions, 404) + CI fix (`cache: pip` removed, pillow+cairosvg) + stale ref cleanup.
- **v2.17.0** — winbuilder fallback + tarball-check stage (medrobust v0.4.0 CRAN-prep).
- **v2.16.0** — pkgdown deploy leak guard (issue #52), `lib/sitelint.py`, `r:site --check-leaks/--deploy`.
- **v2.15.0** — `lib/rcmd.py` review remediation (P1–P4: injection vector fix, timeouts, module split).
- **v2.14.0** — CRAN gap-fill bundle (PR #47, G1–G8: DESCRIPTION Date/boilerplate/testthat-edition/doi-403 lints, `r:winbuilder --platform devel|release|oldrelease|all`, `--run-donttest`, sequential incoming, PDF-skip) + `r:rhub` overhaul (PR #48: explicit `platforms=`, no `rhub_setup()`, `_RHUB_PRESETS`, `--platforms`/`--preset`/`--rc-mode`) + docs audit/Command-Guides tier (`docs/guides/*`). test-all 43/43.

- **v2.12.0** — `commands.md` sync-gate (`tests/_check_commands_doc.py`); diff-aware `[uncommitted]` tag; `r:s7-review method_undeclared_dependency`.
- **v2.11.1** — `r:s7-review method_on_missing_class` (unreachable-method runtime finding; object-identity resolution).
- **v2.11.0** — diff-aware `[introduced]`/`[pre-existing]` tagging (merge-base detached-worktree baseline, `--fail-on`); `r:s7-review --eco`/`--runtime` (new `s7runtime` engine); `r:use-data`/`r:use-citation` (→41 commands).
- **v2.10.0** — `r:s7-review` (`lib/s7review.py`); scaffolding `r:use-test`/`use-package`/`use-vignette` (`lib/scaffold.py`); diff-aware `--changed` scope-only (`lib/changed.py`). 35→39 commands.
- **v2.9.0** — Phase 4 (last craft-parity item): `agents/orchestrator.md` rewrite to `python3 -m lib.*` delegation with a read-only-auto-run / recommend-only boundary + 3 agent guards.
- **v2.8.0** — single-source version/count: mkdocs-macros + `scripts/version_sync.py --check` gate (see Version sync).
- **v2.7.0** — `r:submit --universe` R-universe early-access (`lib/runiverse.py`; pure-stdlib, read-only).
- **v2.6.0** — `r:submit` GitHub pre-release + CRAN handoff (`lib/ghrelease.py`; never auto-submits).
- **v2.5.0** — `r:deps-sync` DESCRIPTION<->usage reconciliation (`lib/deps_sync.py`).
- **v2.4.0** — ecosystem-manifest discovery (`lib/discovery.py` reads `.rforge.yaml` `manifest:`).
- **v2.3.0** — CRAN-incoming hardening: `r:check --strict`/`--incoming` + `lib/cranlint.py` advisory stages.
- **v2.2.0** — 5 CRAN-submission commands + `r:check` NOTE classifier (`notes_classified`).
- **v2.1.0** — 12 `r:` dev-cycle + quality commands (`lib/rcmd.py`); `r:check` retrofitted onto it.
- **v2.0.0** — sub-namespacing (`docs:check`, `r:check`, `health`).
- **v1.3.0** — absorbed `rforge-mcp` into pure-Python `lib/*` (see "rforge-mcp is gone" below).

**Roadmap** (`.STATUS`): craft-parity **COMPLETE**; the pkgdown deploy leak guard (#52) shipped in v2.16.0. Open issues (2026-11-18, all unscheduled): #123 `docs:check --site` root redirects and per-document output overrides, #122 optional rendered readability/accessibility stage, #121 release-docs drift rules for `docs:check`, #120 ADHD pkgdown design kit (overlaps the v2.23.1 site redesign; check before building), #114 decide whether `/rforge:finish` gets an opt-in `--pr` step, #112 verified Quarto/pkgdown website audit and update skill, #98 CI trigger hygiene across the R packages, #74 shiny app lifecycle commands, #73 submission-status state file after `r:rhub`/`r:winbuilder`. Older rforge-native candidates (all low-priority): `contract_drift` (S7 cross-package 3rd family — candidate, deferred from v2.13.0 B1); full R6/S4 convention checking (B2 — parked); R-universe `sensitivity` follow-up (add to `data-wise.r-universe.dev` once public). Issues #9 (rename ergonomics — closed resolved-by-time 2026-06-21) and #46 (CRAN gap-fill — closed, shipped v2.14.0) are done. Cadence: approved spec → TDD → pre-merge adversarial review → end-to-end smoke test for network/deploy paths → release; multi-feature bundles built in one worktree by sequential implementer agents.

## Branch architecture

Multi-branch (craft-style): `main` (PR only) ← `dev` (integration) ← `feature/*` (worktrees for larger work). See global CLAUDE.md for the full pattern — rforge follows it exactly.

**GitHub-side (differs from the global note that `dev` is unprotected):** since 2026-09-23 the
repo has "Automatically delete head branches" on, and `dev` carries a deletion-only ruleset
(`protect-dev-from-deletion`, id 23890292 — blocks deletion only, no push/PR/review rules).
The ruleset is load-bearing, not redundant: release PRs use `dev` as their head, and GitHub
auto-deletes an unprotected head branch on merge, so removing it would delete `dev` at the next
`dev→main` release. Merged `feature/*` branches are deleted by GitHub; clean up local ones only.

## Version sync (4 sources, no bump-version.sh)

Version bumps are manual edits across **4 files**:

- `.claude-plugin/plugin.json` → `"version"`
- `.claude-plugin/marketplace.json` → `metadata.version` AND `plugins[0].version` (both must match)
- `package.json` → `"version"`

After bumping, also update:

- `CHANGELOG.md` — convert `[Unreleased]` to `[X.Y.Z] - YYYY-MM-DD` **before** running `version_sync.py`, which reads that heading (and the one beneath it) to stamp `mkdocs.yml` `prev_version` and `release_date`
- `tests/a2/test_docs.py` — update the package-version literal it asserts (and `assert commands == N` after a command-count bump), then run `python3 scripts/refresh_a2_manifest.py --rehash-only` to re-pin its sha256 in `tests/a2/required.json` (several groups pin it; never hand-edit the hashes)
- Live-version doc refs in `docs/REFCARD.md` header, `docs/README.md` (Plugin Version, Documentation Version), tree-diagram comments showing "(vX.Y.Z)" in `README.md`, `docs/index.md`, `docs/README.md`, `docs/REFCARD.md`
- ASCII box version inside `docs/REFCARD.md` (easy to miss — the version sits between box-drawing characters)

`tests/test-all.sh` includes a "All 4 version sources agree" check — that gate must pass.

**As of v2.8.0 — `scripts/version_sync.py` propagates version + command_count.**
After bumping `package.json` `"version"` (the source of truth), run
`python3 scripts/version_sync.py` to sync the derived surfaces:
`mkdocs.yml` `extra.rforge.version` (plus `prev_version`/`release_date`, taken from
the `## [X.Y.Z] - YYYY-MM-DD` headings in `CHANGELOG.md`; skipped while the
changelog has no dated heading for the version), `.claude-plugin/plugin.json` (`version` +
`NN commands` in `description`), `package.json` description count, `README.md`
footer + tagline, and the `## Command-file conventions (all NN commands)`
heading in both CLAUDE.md and AGENTS.md (a mirror of CLAUDE.md — edit CLAUDE.md,
then copy). `command_count` lives in `mkdocs.yml extra.rforge.command_count`
(hardcoded-for-v1, CI-validated). The mkdocs docs (REFCARD, index, installation,
tutorials, workflows) now render current version/count via `{{ rforge.version }}` /
`{{ rforge.command_count }}` macros — **do not hand-edit those**; bump the source
and re-run the script. `marketplace.json` version stays a manual edit (above).
`python3 scripts/version_sync.py --check` is wired into both `tests/test-all.sh`
and `.github/workflows/ci.yml` — CI fails on drift.

## lib/ Python package convention

The `lib/` directory is a Python package (has `__init__.py`). Modules use relative imports.

- **Run modules as a package**: `python3 -m lib.<module>` (e.g., `python3 -m lib.discovery`)
- **Never**: `python3 lib/<module>.py` — breaks relative imports
- **Public modules** (with `docs/reference/` pages): `discovery`, `deps`, `status`, `init`, `rcmd`, `cranlint`, `deps_sync`, `ghrelease`, `runiverse`, `s7review`, `changed`, `scaffold`, `sitelint`, `tidyaudit`, `rstatus`, `docaudit`, `announce`, `cranstatus`, `harness`, `badges`
- **Adding a public module** touches more than the module: `scripts/gen_lib_reference.py` `MODULES`, the `mkdocs.yml` nav (an orphan `docs/reference/<mod>.md` fails `test-all.sh` and `mkdocs build --strict`), `docs/lib-modules.md`, `tests/cli/automated-tests.sh` `PUBLIC_MODULES`, the list above (copy to `AGENTS.md`), and the hard-coded `test-all.sh` check count in `CLAUDE.md`, `AGENTS.md` and `docs/contributing.md`.
- **R-universe module** (`runiverse`, v2.7.0): pure-stdlib (`urllib`-only, no R, no `gh`), like the analysis modules. Backs `r:submit --universe` — `verify()` reads the R-universe API and reports per-platform early-access build status; **read-only** (never uploads) and degrades to a `warn` envelope offline/unregistered (never raises).
- **CRAN-lint module** (`cranlint`, v2.3.0): pure-stdlib (no R), like the analysis modules. `lint_description`/`check_build_hygiene`/`check_planning_consistency`/`check_test_config`/`run_all` emit advisory envelopes; the first three wire into `r:cran-prep` as the `description`/`build-hygiene`/`docs-consistency` Tier 4 stages (never block `ready`); `check_test_config` wires into `r:test` as a pre-flight advisory. CLI: `python3 -m lib.cranlint <lint|build-hygiene|docs-consistency|check_test_config> <path>`. **G7 update protocol:** on each R major.minor release, audit R Internals §8 for new `_R_CHECK_*` env vars and update `_CRAN_CHECKS_REGISTRY` in `lib/rcmd.py` with a new versioned key (e.g. `"R4.6"`).
- **R-runner module** (`rcmd`, v2.2.0): unlike the analysis modules (pure-stdlib, no R), `rcmd` shells out to `Rscript` running lower-level R engines (`rcmdcheck`/`pkgbuild`/`roxygen2`/`testthat`/`pkgload`/`covr`/`pkgdown`/`lintr`/`spelling`/`urlchecker`/`styler`/`revdepcheck`/`goodpractice`/`rhub`) which emit JSON; it normalizes to one envelope. Backs the `r:` dev-cycle / quality / CRAN-submission commands. The `devtools` engine is used only by `r:winbuilder`.
- **Internal modules** (no reference page, subject to refactor): `formatters`, `rsnippets`, `rhub`, `_docrelease` (v2.25.0, the `--release-docs` rules called from `docaudit`), `_crantests` (#163, the `cran-tests` stage: runs `lib/r/cran-tests.R`, interprets its one result line, never blocks `ready`), `_sitemarks` (#262, marks, favicons, emoji and the badge call used by `_sitestd`), `_sitestd` (#262, the opt-in `--standard` stage: bundled `lib/sitestd_assets/`, `yazd-standard v1`; reads `site.profile` through `discovery.read_site_profile`; advisory, offline), `_cransubmit` (the opt-in `--submission-holds` stage and the CRAN policy watch; network read of CRAN's public pages, advisory, never in SAFE_AUTORUN) — used from command prompts / `rcmd`; if importing externally, copy don't reuse. `rsnippets` (extracted v2.15.0) holds the R snippet builders (`r_snippet`, `_guard`, `_r_named_char`, `_r_version_key`) + CRAN env constants; `rhub` (extracted v2.15.0) holds the R-hub dispatch (`_RHUB_PRESETS`, `ALLOWED_RHUB_PLATFORMS`, `_check_rhub_yaml`, `_rhub_preflight`, `_run_rhub`). `rcmd` re-exports the rsnippets names it references and lazy-imports `rhub._run_rhub` inside `run()` to keep the module graph acyclic (`rcmd`→`rhub`→`rcmd` only inside functions).
- **`lib/r/*.R` script convention** (v2.15.0): long R programs that a snippet would otherwise embed as a Python f-string ship as real `.R` files under `lib/r/` and are `source()`d by the snippet (e.g. `lib/r/s7runtime.R` → `s7_runtime_report(pkg_path)`, sourced by `rsnippets.r_snippet("s7runtime", …)`). They ship in the package `files:` list (libexec) and are parse-checked in `tests/test-all.sh` (R-optional). Keep the script's return keys stable — the caller serializes them to the envelope verbatim.
- **Auto-generated reference docs**: `docs/reference/{discovery,deps,status,init,rcmd,cranlint,deps_sync,ghrelease,runiverse,s7review,changed,scaffold}.md` are produced by `scripts/gen_lib_reference.py`
- **CI gate**: `scripts/gen_lib_reference.py --check` compares regenerated output against committed files; any drift fails CI

## Command-file conventions (all 50 commands)

Every `commands/*.md` has structured frontmatter:

```yaml
---
name: rforge:<slash-path>
description: One-line description (appears in /help)
argument-hint: Plain-text hint (single string, optional)
arguments:
  - name: <flag>
    description: <what>
    required: false
    type: string | boolean
    default: ...
---
```

The `arguments:` array is the machine-readable spec; the `## Usage` body is the human equivalent. **Keep them in sync** when adding/removing flags. Frontmatter flag names are hyphenated (`check-leaks`); `tests/_check_commands_doc.py` requires `--<name>` literally in the command's `docs/commands.md` section (`package`, `path`, `name` and similar positionals are exempt).

**v2.0.0 rename-error stubs:** `commands/{doc-check,ecosystem-health,rpkg-check}.md` are stubs that emit a verbatim "Renamed to /rforge:..." message. Slated for removal in v3.0.0. Don't add normal command-file content to them.

## Test gates

Both must pass before any PR:

- `bash tests/test-all.sh` — **47 checks** (versions, hook compile + behavior, manifests parse, skills valid, lib pytest, lib CLI smoke incl. `rcmd`/`cranlint`/`runiverse`/`s7review`/`changed`, lib reference docs in sync, **version/count sync (`version_sync.py --check`)**, **AGENTS.md body mirrors CLAUDE.md**, **commands.md sync (`_check_commands_doc.py`)**, **mkdocs nav integrity (every nav file exists + no orphaned guide/tutorial/reference page)**, rename stubs/targets, command-name uniqueness, migration recipe E2E, **agent guards: no `rforge_` MCP refs / orchestrator frontmatter / real `lib.rcmd` engines**)
- `PYTHONPATH="$PWD" python3 -m pytest tests/a2 tests/harness tests/test_*.py -q` — **1500+ test cases** (discovery, deps, status, init, rcmd, cranlint, deps_sync, ghrelease, runiverse, s7review, changed, scaffold, **version_sync**)
- **Python ≥3.10 environment:** system `python3` is 3.9 and fails 3 of 47
  `test-all.sh` checks (pytest, mkdocs parse, nav) from environment alone. Use a
  venv with pytest, pytest-xdist, pyyaml, mkdocs-material, mkdocs-macros-plugin,
  pillow and cairosvg (`uv venv ~/.venvs/rforge-dev --python 3.12`). `test-all.sh`'s
  `lib_pytest` runs only 4 named test files; the full suite uses the A2-first
  command above in CI. CI pins pytest 8.4.2 to preserve existing A2 manifest
  node IDs and supplies the checkout on PYTHONPATH.
- **Local CI mirror:** `scripts/local-ci.sh [--quick] [--no-docs]` runs the slow
  CI jobs (pytest per venv, strict docs build, `test-all.sh`, dogfood, e2e) from
  the tree it lives in; run it in the worktree the PR ships from. It runs pytest
  with pytest-xdist (`-n` up to 8, `--dist loadgroup`; `tests/conftest.py` splits the
  wall-clock a2 tests into two `serial-timing` groups), runs the venvs concurrently,
  takes `--serial` to disable xdist, and writes `.local-ci/evidence.json` (HEAD,
  dirty flag, per-step rc, seconds and pytest counts) to quote in a PR body. It unsets
  `PYTEST_ADDOPTS`: a shell-level `-q` doubles the A2 collect step's `-q`, so
  `--collect-only` prints counts instead of node IDs and the manifest tests (and
  `scripts/refresh_a2_manifest.py`) fail. PRs into `dev` run Python 3.11 and 3.15
  in CI; pushes to `dev` run 3.11 as two `--shard I/2` jobs (`tests/conftest.py`); other pushes, release PRs and manual runs run all four.

## Homebrew tap quirks (rforge-specific)

`data-wise/tap/rforge` uses **dual stable + head** distribution (most tap plugins are stable-only). Manifest entry includes BOTH `version`/`sha256` AND `head:` so users can `brew install` (stable) or `brew install --HEAD` (track main).

After every `/craft:release` Step 10a:

1. `/craft:release` sed-edits `Formula/rforge.rb` with new url + sha256
2. **Also update** `~/projects/dev-tools/homebrew-tap/generator/manifest.json` (rforge entry) to match
3. Verify: `cd ~/projects/dev-tools/homebrew-tap && python3 generator/generate.py rforge --diff` → must report `IDENTICAL`

Failing to update the manifest creates drift — any later regeneration would strip the stable url+sha256.

## R-aware PreToolUse hook (`.claude-plugin/hooks/pretooluse.py`)

Diagnostic, not adversarial. Fires on every Write/Edit. 4 rules:

1. **BLOCK** hand-edits to `man/*.Rd` (regenerate via `devtools::document()`)
2. **WARN** on `R/*.R` edits (NAMESPACE/DESCRIPTION may need sync)
3. **WARN** on non-SemVer `DESCRIPTION` Version bumps
4. **WARN** on writes outside the active worktree

Only rule 1 blocks. Hook contract: reads JSON via stdin (NOT env vars). Tested by 7 cases in `tests/test-all.sh`. Rd test fixtures therefore must be created via Bash or `git show`, not Write/Edit.

## Docs conventions

- **Specs and plans live at the repo root** (`BRAINSTORM-*.md`, `GRILL-*.md`, `SPEC-*.md`, `PROPOSAL-*.md`; shipped ones move to `archive/specs/`). There is no `docs/specs/`, so craft's `/craft:plan` detection, which searches there, must also look at the root.
- **Three doc tiers** (v2.13.0+): `docs/commands.md` (terse per-command, gated by `_check_commands_doc.py`) -> `docs/guides/*` (exhaustive per-family **Command Guides**) -> `docs/tutorials/*` (task walkthroughs). `test-all.sh` gates nav-orphans: every `docs/{guides,tutorials,reference}/*` page must appear in `mkdocs.yml` nav.
- **Material admonitions** for ADHD-friendliness: `!!! tip "TL;DR (30 seconds)"` on major pages; `!!! warning "Symptom"` + `!!! tip "Fix"` for troubleshooting pairs; `!!! note "Expected behavior in vX.Y.Z+"` for clarifying quirks. Custom CSS lives in one place: `docs/stylesheets/extra.css`, the ADHD design system documented in `docs/reference/adhd-design-system.md` (tokens, `.adhd-tldr`/`.adhd-meta`/`.adhd-next`/`.adhd-steps` opt-in components, dark mode, reduced motion). Extend that file and page; do not add per-page CSS or inline styles. Prefer Material's admonition types (note/tip/warning/danger/success/info/abstract) with the design-system classes. `python3 scripts/check_docs_adhd.py` is an advisory checker (TL;DR, time line, longest paragraph, next-step block); it is not a gate.
- **Verification trap** when curl-grepping deployed pages: HTML entities + `<code>`-tag fragmentation + box-drawing characters all break naive regexes. If a deploy "looks broken," parse the `<article>` body with `re.sub(r'<[^>]+>', ' ', body)` before searching. Details in `reference_rforge_doc_conventions.md`.

## rforge-mcp is gone — don't reach for it

The `rforge-mcp` prototype was absorbed into the plugin in v1.3.0 via pure-Python `lib/` modules. It was a local-only working directory at `~/projects/dev-tools/mcp-servers/rforge/` — **never on GitHub, never on npm**. The `npm link` symlink was dropped 2026-05-11 and the source dir was tombstoned with `DEPRECATED.md`.

SPEC documents (e.g., `archive/specs/SPEC-mcp-absorb-2026-05-10.md`) reference `data-wise/rforge-mcp` as if it were public — those are historical artifacts, not action-guidance. See `docs/migration/v1.3.0-post-merge-checklist.md` for the rewritten "what archival actually meant" doc.

## Release pipeline observations

Per the global rules (see `## Pre-PR & Release Checklist` in `~/.claude/CLAUDE.md`), with these rforge-specific addenda:

- **Docs deploy on push to main is automatic** (`.github/workflows/docs.yml` triggers on `push: branches: [main]`). To force-deploy from `dev` between releases: `gh workflow run docs.yml --ref dev`.
- **No `bump-version.sh`** — manual 4-source edit per the version-sync section above.
- **Tap manifest sync** must follow every release per the Homebrew section above. Three gotchas (v2.16.0, see `reference_homebrew_tap_drift`): (1) the tap repo may be checked out on a *feature branch* — stash → `checkout main` → apply formula+manifest → push → restore the original branch; (2) `brew upgrade` can't run from the agent sandbox (no PTY) — verify via `brew audit` + raw formula + `generate.py --diff IDENTICAL`, then have the user run `brew upgrade` themselves; (3) `generate.py rforge --diff` is **IDENTICAL** again (the old bin.mkpath drift is resolved).
- **`Closes #N` needs the default branch.** Putting `Closes #N` in a `feature→dev` PR does NOT auto-close the issue (GitHub only auto-closes on merge to `main`). Either repeat the keyword in the `dev→main` release PR, or `gh issue close N` manually post-release — and verify issue state as a release-done check.
- **End-to-end smoke test for network/deploy paths.** Mocked unit tests validate intent, not integration (see `feedback_smoke_test_mocked_network_paths`). Before shipping a MUTATING+NETWORK path (e.g. `r:site --deploy`), run a real throwaway-repo smoke test (bare repo as origin).
- **GitHub Pages CDN** propagates in 30–90s for `meta` descriptions and most content; rarely longer.

## Memory pointers

For details not in this file, see project memory at `~/.claude/projects/-Users-davood-projects-dev-tools-rforge/memory/`:

- `reference_rforge_doc_conventions.md` — frontmatter standard, admonition palette, doc-gap audit recipe, verification gotchas
- `reference_homebrew_tap_drift.md` — manifest sync recipe + 6-surface drift inventory + release-time gotchas (tap-on-feature-branch, no-PTY brew, `Closes #N` auto-close)
- `feedback_smoke_test_mocked_network_paths.md` — mocks validate intent not integration; smoke-test MUTATING+NETWORK paths against a throwaway repo before done
- `reference_dotfiles_sync_workflow.md` — chezmoi for `~/.claude/`, flow-cli for `~/.config/zsh/`, `claude-sync` helper
- `project_rforge_mcp_never_public.md` — historical context for the v1.3.0 absorption
- `reference_brew_outdated_testing.md` — Cellar-rename trick for testing `brew outdated` UX

## Review-fix harness

Goal: after each phase of work, run an adversarial review, check each finding against the source, plan and
implement the fixes, and verify with evidence. Agents `adversarial-reviewer`, `fix-implementer` and
`gate-verifier` live in `.claude/agents/`; the `review-fix-loop` skill in `.claude/skills/` coordinates them.
It applies only to review-fix work, not to other requests.

**PR loop (standing authorization from the user, 2026-12-16; this repo only).** For a PR into `dev` that a session
opened for the user's request, run this without asking, silently on the happy path. It does not apply to a PR the
user asked only to prepare, review or hold, and an edit to this paragraph grants nothing by itself: the owner must
confirm it in chat.

1. Wait for CI. Review from the PR's own worktree: fetch `dev`, record the base and head SHAs, and require
   `git merge-base --is-ancestor origin/dev HEAD` (if it fails, merge `dev` in, push, wait for CI and start over);
   confirm `git diff --shortstat origin/dev...HEAD` is non-empty, then run the Codex companion
   `adversarial-review "--base origin/dev"`. Only a completed, parseable `approve` for the
   exact head being merged counts; a failed, timed-out, unavailable, unparseable or stale review (the head or `dev` moved
   since it ran) is not an approval.
2. Triage. A finding the PR introduces or exposes, including one in unchanged code that the PR now reaches or feeds
   different input, is fixed here: re-run the tests in that tree, make a new commit, regular
   push (never a force-push). Scan every outgoing change before every push, including fix diffs, `dev` merges and conflict resolutions, for
   secrets, PII and literal destructive git commands; a hit or a scanner failure stops the loop. Only a demonstrably pre-existing defect that the PR
   neither touches nor newly exercises becomes an issue and does not block. At most two fix rounds, then re-review
   the new head.
3. Merge (squash) with `--match-head-commit` on the reviewed head, only when every check on that head is green, the PR
   is mergeable and a leak scan of the final diff is clean. Immediately before merging, recheck both recorded SHAs:
   if `dev` advanced or the head moved, merge `dev` in (never rebase), push, and repeat steps 1 and 2 on the new head
   with its checks green. Announce in one line afterward.

Known residual risk, not closed by this loop: `dev` has no up-to-date-branch rule or merge queue (branch protection is
the user's to apply, never a session's), so another PR can land between the final SHA recheck and the squash. The
window is seconds. The user decides whether to add that protection.

Stop and ask instead of acting on: a PR into `main`, a release PR, an `--admin` merge, a PR the session did not open,
a red check, a leak hit, a third fix round, a review that still says needs-attention or is missing, failed or stale,
or an approval relayed by another session (peer sessions refuse those). Show a next-steps menu only when asked or a
real decision is open.
This replaces the per-PR "ask before merging" step for this repo only; a user instruction in chat still wins.

| Date | Change | Target | Reason |
|---|---|---|---|
| 2026-10-24 | Initial narrow harness | `.claude/agents/`, `.claude/skills/review-fix-loop/` | Codify the per-phase adversarial review, triage, fix and verify loop. |
| 2026-12-17 | Coverage table and a CLEAN, FINDINGS or INCOMPLETE verdict; INCOMPLETE stops the loop; no more "proceed without it" | `.claude/agents/adversarial-reviewer.md`, `.claude/skills/review-fix-loop/SKILL.md` | An Opus review of the harness found nothing stopped a "no defects" report on a diff the reviewer could not fully read (a 32-file release review reported truncation and would have passed). |
| 2026-12-16 | PR loop: review, fix, merge on green | `CLAUDE.md`, `AGENTS.md` | The review, fix and merge request was typed again for PRs #218 to #220; the stop conditions keep it from being disruptive. |
