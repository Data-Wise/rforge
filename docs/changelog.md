# 📝 Changelog

!!! tip "TL;DR (30 seconds)"
    - **What:** One-paragraph summaries of each rforge release, newest first.
    - **Why:** See what changed before you upgrade, or why a behavior moved.
    - **How:** Scan the version headings; open the full file for every detail.
    - **Next:** [Installation](installation.md) shows how to upgrade.

⏱️ **2 minutes** • 🟢 Beginner • ✓ newest first
{ .adhd-meta }

Release history for the RForge plugin.

The full changelog lives in the repository:
[`CHANGELOG.md`](https://github.com/Data-Wise/rforge/blob/main/CHANGELOG.md).

---

## Unreleased

`/rforge:docs:check --standard` now warns when a site has no light/dark switch, does not load the standard's fonts, or has no brand mark, logo or favicon set, and errors when package CSS overrides a core token. A run with `--fail-on warn` can now fail a site that passed. It also reports `incomplete`, instead of blocking or passing, for a config or stylesheet that is not a regular file, is over 5 MiB, or repeats a key, and it checks PNG files in favicon subfolders.

---

## 2.33.1 — 2026-12-20

A patch release with no command-surface change. `/rforge:docs:check --standard` now reads `site.profile` from a strict YAML parse, so flow style, quoted keys, block scalars and anchors are audited instead of returning a false INCOMPLETE (duplicate keys, merge keys, explicit tags, wrong types and invalid YAML stay INCOMPLETE). The emoji rule scans indented list prose, ignores escaped backticks, and handles code spans that cross lines; a favicon symlink that leaves `pkgdown/favicon` is a containment error. A BOM before a fence and nested list items no longer hide emoji, and a symlink loop in the audited tree no longer raises `RuntimeError` on Python 3.11 and 3.12.

---

## 2.33.0 — 2026-12-20

`/rforge:docs:check --standard` (#262) checks a package site against the Yazd site standard: stylesheet core, template keys, `.Rbuildignore`, brand marks, favicons, emoji and the offline badge audit. Opt-in through `site.profile: mediationverse`; incomplete input is reported as INCOMPLETE, never clean. 50 commands.

---

## 2.32.0 — 2026-12-19

`/rforge:r:cran-prep` returns `blocked` and exits 1 when the reverse-dependency check fails or is incomplete. `--check` reads one fenced `rforge-cran` block instead of prose, `--tag` builds from the commit's tree object, and `/rforge:badges` follows the 2026-12-18 standard badge set. 50 commands.

---

## 2.31.0 — 2026-12-17

`/rforge:r:cran-prep --tag TAG` prepares from an exact local release tag, and `--check`
audits an existing `cran-comments.md` without judging its CRAN statements. A failed audit or
a remote build that did not dispatch now stops the verdict at `warn`. 50 commands.

---

## 2.30.0 — 2026-12-16

A new `numerics` preset for `/rforge:r:rhub` (`linux`, `atlas`, `nold`, `mkl`), with an
advisory that a green `mkl` run is weak evidence. With both `--preset` and `--platforms`,
your `--platforms` list now wins (it was silently dropped before), `--rc-mode` says when
it drops a platform list, and `--platforms clang23` is accepted. 50 commands.

---

## 2.29.1 — 2026-12-16

Two safety fixes in the CRAN tooling. `/rforge:r:macbuilder` now binds your
approval to the builder flavor and refuses `--preview` on a submit, and
`/rforge:r:cran-status --save-baseline` no longer saves a `PENDING` run over
the saved baseline. CI also runs the real-R tests in parallel. 50 commands.

---

## 2.29.0 — 2026-12-13

The 50th command, [`/rforge:badges`](guides/badges.md), checks README badges
offline. Add `--live` to check public services or `--sync` to preview edits.
In ecosystem mode, the preview shows package status and development checks
in separate tables. Harness reviews now include badge advice without
changing the verdict.

---

## 2.28.0 — 2026-12-11

Adds the R package agent harness: `/rforge:harness:review` (a read-only audit) and `/rforge:harness:setup`
(the only writer, dry run by default), with git calls hardened against repository-configured commands.
49 commands.

---

## 2.27.0 — 2026-12-07

Adds an opt-in `r:cran-prep --submission-holds` check of CRAN's submission rules (a tarball already
in an incoming queue, the 48-hour settle time, the 1-2 month spacing guidance, a version that does
not increase) and a CRAN policy-change watch. Otherwise docs only. 47 commands.

---

## 2.26.0 — 2026-12-06

Adds `/rforge:r:cran-status` (CRAN check results by flavor, OS and CPU, with a baseline diff) and
`/rforge:r:macbuilder` (a guarded submit to CRAN's macOS builder), plus an advisory `cran-tests`
stage in `r:cran-prep` that reports which tests run in CRAN mode, and advisory locale-collation stages (`locale-use`, `locale-emul`, #162). CI gains a job that runs the
real-R tests. 47 commands.

---

## 2.25.0 — 2026-12-01

Adds `/rforge:docs:check --release-docs`, an opt-in check that reports release documentation
drifting from the package's own version and changelog (#121). CI is faster: pytest runs in
parallel with pytest-xdist, pushes to `dev` run as two shards on Python 3.11, and
`scripts/local-ci.sh` writes `.local-ci/evidence.json`. 45 commands.

---

## 2.24.0 — 2026-11-30

Adds `/rforge:announce`, which drafts LinkedIn, Bluesky and Mastodon posts for an R package
release and checks every claim against the release tag (it never posts), plus
`scripts/local-ci.sh` to run the slow CI jobs locally. Pull requests into `dev` now run Python
3.11 and 3.15 in CI. 45 commands.

---

## 2.23.1 — 2026-11-18

Docs-only patch: an ADHD-friendly redesign of the documentation site. A documented design
system, regrouped navigation, and a TL;DR, time line and next-step block on tutorials, guides
and top-level pages, plus a home-page card grid and a 5-minute quickstart path. No command-surface
change (44 commands).

---

## 2.23.0 — 2026-11-17

`/rforge:docs:check --site` now audits Quarto (`.qmd`) articles and pkgdown
`development.mode` sites (#111). `--site` must equal the source `url` plus the
development prefix, and every site stage carries `content_freshness` and
`deploy_layout` markers set to `unverified`: a complete stage means route presence
only. Sites that were previously reported incomplete can now complete and fail
`--fail-on`. No command-surface change (44 commands).

---

## 2.22.2 — 2026-10-31

The A2 release gate now requires `ubuntu-24.04` and `macos-15`, because GitHub
retires the macOS 14 runner image on 2026-11-02. `pytest tests/`, the gate's
required command, works under the pinned pytest 8.4.2 again, and the artifact
actions moved to `upload-artifact` 7 and `download-artifact` 8. The source-only
Codex adapter 0.2.0 adds `rforge-lint`. No command-surface change.

---

## 2.22.1 — 2026-10-25

`/rforge:docs:check --run-examples` now compares documented whole numbers of up
to six digits exactly, so a stale count such as `[1] 100` against `[1] 101` is a
mismatch instead of a pass. Decimals, scientific notation and longer integers are
unchanged. No command-surface change (44 commands).

## 2.22.0 — 2026-10-25

`/rforge:docs:check` gains opt-in `--site URL [--ref REF]` (deployed pkgdown site
audit over HTTP) and `--run-examples` (guarded README example replay) stages.
Incomplete stages exit 2 instead of reporting clean; accepted on ubuntu-24.04
and macos-14. No command-surface change (44 commands).

## 2.21.0 — 2026-10-11

`/rforge:docs:check` is now a static content audit (`lib/docaudit.py`): calls and
signatures in README/vignettes are checked against the exports (errors for
arguments that do not exist, warnings for stale listings and arity),
with scannability, `--since` coverage, `--eco`, `--fail-on` and a
`docs.allowlist`. Docs gap-fill (command cards, ecosystem guide, tutorial),
a single Quick Start, and `/rforge:finish` version-drift fixes (#84). 44 commands.

## 2.20.1 — 2026-09-23

`.STATUS` parsing fixes in `lib.status` (frontmatter dialect, `phase:` key
only) and the `/rforge:restore` NEWS count under `##` subsections;
MediationVerse doctrine in the Command Guides. 44 commands.

## 2.20.0 — 2026-08-01

`/rforge:restore` + `/rforge:finish` (PR #71) — R-package session-boundary
commands: recap a single package's state and sync `.STATUS` from what
actually happened, dry-run by default. New `lib/rstatus.py` module.
44 commands.

## 2.19.0 — 2026-07-16

Evidence-based `r:urlcheck` 403 triage (#67) + `r:rhub` dispatch bugfix (#66,
`rhub::rhub_check()`'s first param is `gh_url`, not a local path) + new
`r:tidy` tidyverse-conventions audit command and `r:lint --tidy` (#65).
42 commands.

## 2.18.0 — 2026-06-30

Creative doc enhancements (in-site changelog, glossary, command cards,
contributor guide, example sessions, 404 page, social cards, command
decision tree, symptom/fix admonitions) + CI fix (`cache: pip` removed,
pillow+cairosvg for social cards) + stale ref cleanup. 41 commands.

## 2.17.0 — 2026-06-30

Winbuilder fallback + tarball-check stage. `r:cran-prep` gains a blocking
`tarball-check` stage, `check_build_hygiene` inspects the built tarball for
leaked artifacts, and `r:winbuilder` detects `lib.rcmd` availability,
falling back to `devtools::check_win_*()`. 41 commands.

## 2.16.0 — 2026-06-21

Pkgdown deploy leak guard (issue #52). New `lib/sitelint.py` —
`check_site_leaks` scans the pkgdown render surface; `r:site --deploy`
push-deploys `gh-pages` via a clean worktree. `r:cran-prep` Tier 4 gains
a `site-leaks` advisory stage.

## 2.15.0 — 2026-06-11

`lib/rcmd.py` review remediation (P1–P4): `--platforms` allow-list
validation, bounded timeouts, `s7runtime` R extracted to `lib/r/s7runtime.R`,
`rcmd.py` split into internal `rsnippets`/`rhub` modules. No surface change.

## 2.14.0 — 2026-06-07

CRAN gap-fill bundle (PR #47, G1–G8) + `r:winbuilder --platform` +
`r:rhub` overhaul (explicit `platforms=`, `_RHUB_PRESETS`) + docs audit.

## 2.13.0 — 2026-05-30

Diff-aware per-package baseline caching (`lib/changed.py`) and
cross-package S7 contracts (`lib/s7review.py --eco`). 41 commands.

## 2.12.0 — 2026-05-24

Commands.md sync-gate; diff-aware `[uncommitted]` tag; S7
`method_undeclared_dependency`.

## 2.11.x — 2026-05-22

Diff-aware `[introduced]`/`[pre-existing]` tagging; S7 `--eco`/`--runtime`
mode; `r:use-data`/`r:use-citation`. 41 commands.

## 2.10.0 — 2026-05-20

S7 review (`lib/s7review.py`); scaffolding commands (`r:use-test`,
`r:use-package`, `r:use-vignette`); diff-aware `--changed` scope.
35 → 39 commands.

## 2.9.0–2.1.0 — 2026-05

Phase 4 (craft-parity), version sync single-source, R-universe,
GitHub pre-release, deps-sync, ecosystem manifest, CRAN-incoming,
5 CRAN-submission commands, check NOTE classifier, 12 dev-cycle commands,
sub-namespacing.

## 2.0.0 — 2026-04

Sub-namespacing (`docs:check`, `r:check`, `health`).

## 1.3.0 — 2026-04

Absorbed `rforge-mcp` into pure-Python `lib/*` modules. No MCP server needed.

## 1.2.0–1.0.0 — 2026-03–2026-04

Initial plugin releases with MCP server architecture (deprecated).

---

## Next steps

- [Installation](installation.md): upgrade or reinstall the plugin.
- [Quick Start](quickstart.md): try the newest commands.
- [Troubleshooting](troubleshooting.md): fix problems after an upgrade.
