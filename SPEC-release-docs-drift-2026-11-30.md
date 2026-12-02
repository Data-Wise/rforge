# SPEC: release-docs drift rules for `/rforge:docs:check` (#121)

**Status:** decisions made, implementation in progress. **Date:** 2026-11-30. **Issue:** #121.
**Engine:** `lib/docaudit.py` (extend it; no second engine, per #111 and #112).

## Problem

A release can ship documentation that still describes the previous state, and nothing catches it. The medfit 0.17.0
audit (findings F1 to F5, F9) found, only by hand: README headings and rows naming the previous release or
"(development version)" for shipped work; the shipped NEWS entry saying "unreleased"; articles calling a released
feature unreleased; status files naming the previous release as current. No existing check compares those version
words to `DESCRIPTION`.

## Scope

An **opt-in** rule set in `docs:check`, advisory (warn or info, never error), default run unchanged (offline, no
network, no writes). Not a replacement for human release review: it only catches the stale-wording class above.

**Out of scope:** the optional `pkgdown::check_pkgdown()` surfacing (needs R and the pkgdown site stage; separate
follow-up), rewriting any doc, and rforge's own plugin docs (that is `version_sync.py`'s job).

## Interface

- New flag `--release-docs` on `/rforge:docs:check` and `python3 -m lib.docaudit` (opt-in, boolean, default false).
- New check ids, added to `OPT_IN_CHECKS`: `release-version-agree`, `release-news-heading`, `release-news-wording`,
  `release-prose-wording`, `release-status-version`.
- Findings use the existing shape (`check`, `severity`, `file`, `line`, `function` empty, `arg` empty, `message`)
  and the existing suppression: `docs.allowlist` in `.rforge.yaml` by file or by (file, check) pair.
- Reported only when `--release-docs` is given; the text report says so, and a run that could not read a needed
  input ends INCOMPLETE rather than "no findings" (the A1 contract).

## Inputs (all local, read-only)

`DESCRIPTION` `Version` (V); git tags (is `vV` or `V` a tag, via `git tag --list`); `NEWS.md`; `README.md`/`README.Rmd`;
`inst/CITATION`; articles and vignettes already scanned by `doc_files`; status files `.STATUS` and `CLAUDE.md`.

## Rules

| id | Fires when | Severity |
|---|---|---|
| `release-version-agree` | README or CITATION states a version-like string next to the package name that is not V. CITATION that derives from `meta$Version` is exempt. | warn |
| `release-news-heading` | `NEWS.md` has no heading for V (heading shape as in `lib/rstatus.parse_news_header`: `# <pkg> X.Y.Z`). | warn |
| `release-news-wording` | A tag for V exists and the **current entry only** (the section under V's heading, up to the next version heading) contains "development version" or "unreleased". Historical entries are never scanned. | warn |
| `release-prose-wording` | A tag for V exists and README or an article says "development version" or "unreleased" outside code fences, quotes and the allowlist. | warn |
| `release-status-version` | A status file's current-version line names a version that is neither V nor the latest tag. | info |

Gating on a tag: both wording rules (`release-news-wording`, `release-prose-wording`) fire only when a tag for V exists,
because before the tag the current entry and the README legitimately describe a development version.
`release-news-heading` and `release-version-agree` do not need a tag.

## False-positive guards (acceptance, one fixture each)

1. Historical NEWS entry saying "development version" (medfit NEWS 0.15.0 shape): no finding.
2. Quoted text (`"development version"` in quotes or a blockquote) and code fences: no finding.
3. Dev tree, no tag for V: wording rules silent; `release-news-heading` still fires if the heading is missing.
4. CITATION deriving from `meta$Version`: no `release-version-agree` finding.
5. Allowlisted file or (file, check) pair: suppressed and counted in `suppressed`, as today.
6. Install-context line ("install the development version from GitHub"): no wording finding. Added during
   implementation after a read-only smoke run on probmed and medrobust (README, README.qmd, vignette) flagged
   such lines; they stay true after a release. A line mentioning install, GitHub, r-universe, devtools, remotes
   or pak is exempt. Trade-off: a stale claim on a line that also mentions one of those words is missed.

## Tests and docs

- New file `tests/test_docaudit_release.py` (not under `tests/a2`, so no A2 manifest change): per rule a planted-defect
  fixture that fails, a clean fixture that passes, plus the five guards above.
- `commands/docs/check.md` frontmatter and `## Usage`, `docs/commands.md` (`--release-docs` literal), the Docs audit
  guide, `docs/reference/docaudit.md` (regenerate), CHANGELOG `[Unreleased]`, `AGENTS.md` mirror if `CLAUDE.md` changes.
- Gates: `tests/test-all.sh`, the commands-doc sync gate, `scripts/gen_lib_reference.py --check`, full local suite.

## Risks

- **A2/A1 frozen areas.** `lib/docaudit.py` is the A1 engine and `tests/a2`, `tests/harness` pin behavior. The new
  rules sit behind a flag and new check ids, so default output must stay byte-identical; add a test asserting a default
  run's findings are unchanged on an existing fixture. Re-attestation is needed only for `_docsite` changes, which this
  does not touch.
- **Wording false positives** are the main product risk; hence warn-only, the allowlist, and tag gating.

## Decisions (2026-11-30)

1. **Flag shape:** opt-in `--release-docs`; the default run is unchanged.
2. **Status files:** only the `version:` key in `.STATUS` frontmatter and a `**Version:** X.Y.Z` line in `CLAUDE.md`
   when present; any other status prose is not checked.
3. **Status drift severity:** info (hidden unless details are requested).
4. **`pkgdown::check_pkgdown()`:** deferred to a separate issue; this change stays pure-stdlib and offline.
