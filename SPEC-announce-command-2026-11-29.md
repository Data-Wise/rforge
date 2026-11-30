# SPEC: `/rforge:announce` — release-announcement drafts with an accuracy gate

**Status:** approved 2026-11-29; revised after Codex adversarial review
**Date:** 2026-11-29
**Branch:** `feature/announce`
**Source:** `RESEARCH-package-announcement-2026-11-29.md` section 7 and its appendix
(`announce_gate.py`, validated on RMediation 1.11.2 and medfit 0.21.3).

## Problem

Announcing an R package release on LinkedIn, Bluesky and Mastodon invites the
errors that matter most to a methods audience: a wrong version, a function
claimed as new that already shipped, a number in an example that the package no
longer prints, a citation that does not match `inst/CITATION`. The gate script
caught one real overclaim (medfit `nie()`/`nde()` listed as new since 0.3.2) and
one parser bug during this session. It lives in a scratchpad today.

## Goal

1. `lib/announce.py`: a public, pure-stdlib module that checks a drafts file
   against a package's git tag and returns the standard JSON envelope.
2. `commands/announce.md`: `/rforge:announce <package> --tag vX.Y.Z` drafts the
   three posts from NEWS.md + README at the tag, then runs the gate and reports.

## Non-goals

- Never posts, schedules or calls any social-media API. Drafts are a local file.
- Never writes to the package repo (reads via `git show <tag>:<path>` only).
- No emoji, ever, in drafts, templates or reports (gate enforces it).
- No auto-publishing integrations (research doc section on Buffer/Typefully
  stays advisory text, not code).

## Interface

```
python3 -m lib.announce check <posts.md> --repo PATH --tag vX.Y.Z
        [--prev-tag vA.B.C] [--pkg-dir DIR] [--run] [--network] [--format json|text]
```

`--run` is opt-in: code blocks are executed only with `--run` (300 s timeout;
a timeout is a FAIL). Without it `numbers` is MANUAL and the text report says
the code was not run. `--no-run` is accepted as a no-op for compatibility.
An unknown `--tag` is a usage error (exit 2).

```
```

Exit 0 when no FAIL; 1 when any FAIL; 2 on usage error. MANUAL never fails.

Drafts file format (unchanged from the validated script): `## LinkedIn (body)`,
`## LinkedIn (first comment)`, `## Bluesky ...`, `## Mastodon ...` sections.

## Checks (ported 1:1; each emits pass | fail | manual)

| id | What | Source of truth |
|---|---|---|
| version | every `X.Y.Z` near the package name equals the tag | tag |
| exports | every `name()` cited is exported | `NAMESPACE` at tag |
| new-since | items under "New since" not exported at `--prev-tag` | `NAMESPACE` at prev tag |
| numbers | numbers in `# comment` lines reproduce when the code block runs | `pkgload::load_all` on `--pkg-dir` (R optional; absent R -> manual) |
| citation | author, year, title match | `inst/CITATION` at tag |
| install | `pak`/`@vX` install line names the tag | tag |
| length | Bluesky 300, Mastodon 500, LinkedIn 3000 chars | platform limits |
| style | slop-word list, emoji, em dash | fixed lists |
| network (opt) | CRAN / r-universe version, URLs 200, tag on origin | live |

`--prev-tag` defaults to the previous CRAN version when `--network`, else the
tag before `--tag` in `git tag --sort=-v:refname`.

## Command behavior (`commands/announce.md`)

1. Read NEWS.md section for the tag, README example chunk, `inst/CITATION`.
2. Draft the posts into `announce/<pkg>-<version>-posts.md` **in the current
   (rforge-invoking) working dir, not the package repo**, following the
   research doc's structure: problem hook, code example with real output,
   3 "new since" items, one limitation, install, cite, hashtags.
3. Run `python3 -m lib.announce check` and show the table.
4. Loop: fix FAIL items in the draft, re-run, until 0 FAIL. List MANUAL items
   for the user. Stop; the user posts.

Read-only auto-run classification: `check` without `--run` and `--network` is SAFE_AUTORUN;
with `--network` it is NETWORK (recommend-only in the orchestrator).

## Tests (TDD)

- Fixture: tiny git repo built in `tmp_path` with two tags (`v0.1.0` exports
  `a`; `v0.2.0` exports `a`, `b`), `inst/CITATION`, NEWS.md.
- One test per check: a passing draft and a planted-defect draft
  (wrong version, unexported fn, `a()` claimed new, wrong title, 301-char
  Bluesky, emoji, em dash). Planted defects are the positive control.
- Citation regression: title followed by "(R package version 0.21.3)".
- `numbers` skipped (manual) when `Rscript` is absent; R-backed test marked skip.
- CLI: exit codes 0/1/2, `--format json` envelope keys.

## Surfaces touched (public-module checklist from CLAUDE.md)

`lib/announce.py`, `tests/test_announce.py`, `commands/announce.md`,
`docs/commands.md`, `scripts/gen_lib_reference.py` MODULES,
`docs/reference/announce.md` (generated), `mkdocs.yml` nav, `docs/lib-modules.md`,
`tests/cli/automated-tests.sh` PUBLIC_MODULES, CLAUDE.md/AGENTS.md module list,
command count 44 -> 45 via `version_sync.py`, CHANGELOG `[Unreleased]`.

## E2E before PR

Run `check` on the real medfit 0.21.3 drafts (expect 0 FAIL) and on
`medfit-planted-title.md` (expect citation FAIL). Quote both in the PR.

## Resolved questions

1. Drafts go to `announce/` under the invoking working dir.
2. Sentences with a number outside a code block are listed as MANUAL claims.

## Codex review changes (2026-11-29)

- `new-since` compares against `--prev-tag`, else the version named in the
  "New since" header; a renamed or changed name is MANUAL, not FAIL.
- `exports` reads comma lists, ignores `S3method`, and is MANUAL without NAMESPACE.
- Citation is checked per entry (author, year, pages, title).
- Install lines must name this package and the release tag.
- Unknown sections get a MANUAL length entry; emoji range includes U+2B00-2BFF and U+FE0F.
- Auto-run class: SAFE_AUTORUN only without `--run` and `--network`.
