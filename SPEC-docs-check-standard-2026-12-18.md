# SPEC: `docs:check --standard` (mediationverse site standard)

Status: draft for owner review (2026-12-18); reconciled with the Yazd and badge decisions D1 to D29 on 2026-12-19 (see `SPEC-yazd-site-standard-2026-12-19.md`). Issue: #262. PR 1 is built in two parts, 1a and 1b (`PLAN-standard-check-pr1-2026-12-19.md`).
Reviews folded in: Fable and agy `gemini-4-neon-xhigh`, both read-only, 2026-12-18.

## Goals

Goal: `/rforge:docs:check --standard` tells a mediationverse package owner, offline and without false-clean results, whether a site matches the standard.

Done when (each is checkable):
1. PR 1: every phase-1 rule has a planted-defect test that fails without the rule, and a conforming fixture that passes; the documentation in the Documentation section ships in the same PR.
2. Missing PyYAML, unparseable YAML, SVG, PNG or webmanifest, or an unsupported repo layout reports INCOMPLETE, never clean.
3. `--standard` never changes `harness:review` status or exit code before PR 4, and the command count stays 50.
4. PR 3: sync is a separate surface, previews per-file sha256, writes only for a matching digest, and ends with an empty second diff.

Non-goals: pixel-level theme checks, editing `_pkgdown.yml` in place, and any package outside the opted-in profile.

## Decisions already made by the owner

- The stylesheet ships bundled in rforge; rforge's bundled copy owns the reference after the D3 merge, and medfit's file is only the starting snapshot (D21).
- No font files are bundled (Inter and Fira Code are SIL OFL; D20). Marks are bundled only after the artwork is on a pushed ref with a stated license, so provenance is reachable (D20). Mark checks (viewBox, PNG size, webmanifest) need no bundled marks.
- The standard carries its own bundle version, `yazd-standard vN`, shown in every finding (D28).
- Only the Inside treatment with the shipped tokens is approved (D24).
- `--standard` requires PyYAML and reports INCOMPLETE without it (never clean).
- Sync (`--write`) lives on a separate surface, not on `docs:check`. Command count stays 50 through phase 1; a sync command would make it 51.

## Shape

New opt-in flag `--standard` on `/rforge:docs:check`, offline and source-only, independent of `--site` (no `--ref` coupling). New internal module `lib/_sitestd.py` (underscore prefix, so no reference-page cascade) and `lib/sitestd_assets/` with a manifest (source repo, commit, sha256 per file). Every finding reports the bundle version.

## Config

Profile in `.rforge.yaml` as nested mappings, not flow style and not "block scalars":

```yaml
site:
  profile: mediationverse
  layout: B
```

`lib/discovery.py` reads `.rforge.yaml` with a hand parser that only handles block lists (`_read_allowlist`, line ~308). Extend it for these two scalar keys, or reuse PyYAML when present. Keep the existing `site.allowlist` working. Duplicate keys and YAML 1.1 coercion (`on`, `no`) must not silently pass: detect duplicates and report them.

## PyYAML availability (agy)

Stock system Python and the `real-r-tests` CI job lack PyYAML, and `package.json` declares no Python dependencies. Plan: `--standard` reports INCOMPLETE when it is missing; add PyYAML to the CI job that tests it and to the docs install notes; the test for the missing case runs with PyYAML blocked.

## Phase 1 checks (read-only, PR 1)

1. Stylesheet: compare the bytes OUTSIDE explicit begin/end markers to the bundled sha256. Normalize CRLF; missing, duplicated, or reordered markers are an error.
2. Template keys: assert an ALLOWED set of `template` keys, not one banned key. Cover `template.bslib.preset`, `template.bslib.bootswatch`, `template.theme`, `template.package`, `template.includes`, plus `light-switch: true` and `lightswitch` in the navbar `right:` list. Handle all six `CONFIG_CANDIDATES` and overlays (`lib/_docsite.py:214`), and `.Rbuildignore` for `_pkgdown.yml` and `pkgdown/`.
3. Logo width: the issue names no file or key. Resolve in review before coding; until then not implemented.
4. SVG marks: parse with `xml.etree`, reject DTD/ENTITY and files over a size cap (`lib/_docsite.py:16`), handle namespaces, require a positive exact `viewBox` of `-30 0 460 460`. Unparseable is an error.
5. Favicons: PNG size via IHDR with `struct` (a truncated PNG is an error); webmanifest via `json`, including subpath icons.
6. Emoji and maintainer links (`warn` only): fixed codepoint table that includes `\uFE0F`, ZWJ sequences and flags, with code blocks stripped; an explicit denylist from the profile for maintainer links. State which files are scanned.
7. Badge audit: call `badges.audit(path, local=True)` the way `lib/harness.py:1815` does; never reimplement it. Expect the same badge findings if both commands run.

Scope guards (agy): `docaudit.audit()` auto-runs `--eco` and refuses repos without a `DESCRIPTION` (`lib/docaudit.py:864,994-1031`). The hub (`mediationverse`) does have a `DESCRIPTION` and a `pkgdown/extra.scss` (verified 2026-12-19), so `docaudit` does not refuse it; for README badges it is exempt by role (D13), while its stylesheet is checked. PR 1 rejects `--eco --standard` until PR 4.

## PR plan

| PR | Scope | Size |
|---|---|---|
| 1 | `_sitestd.py`, assets and manifest, profile reader, `--standard` in `docaudit`, planted-defect test per rule, PyYAML-missing test, docs (`commands/docs/check.md`, `docs/commands.md`, `docs/guides/docs-audit.md`, REFCARD, command cards, CHANGELOG) | M-L |
| 2 | Navbar and article rules: at most 8 left items, at most 7 links per group, each article in exactly one menu, index group names equal menu names; recognize pkgdown built-ins (`reference`, `articles`, `news`, `intro`, `search`, `github`, `lightswitch`); fail INCOMPLETE on a navbar without explicit `structure`/`components` | M |
| 3 | Sync on a separate surface, see below | L |
| 4 | `--eco` over the manifest, and an advisory line in `/rforge:harness:review` | S |

PR 4 note: `lib/harness.py` is stdlib-only. Gate the call on `site.profile` and keep PyYAML failures from changing harness `incomplete` status or exit code (`lib/harness.py:1814-1823`).

## PR 3: sync (separate surface)

- "All-or-nothing" is not possible with several `os.replace` calls. Use a staged apply: write all files to temp names, verify, rename in order, and on a mid-batch failure restore from kept backups and report `partial`, like `lib/harness.py:3188-3225`.
- Preview shows a per-file sha256 diff; apply is bound to that preview's digest (the `badges` model asks with `input()` at `lib/badges.py:984`, which fails in CLI/agent calls, so use `--write` plus the digest instead).
- Refuse a dirty tree, `main`, and a symlinked `pkgdown/`.
- Editing `_pkgdown.yml` must preserve comments (`yaml.safe_dump` would wipe them); replace whole bundled files and leave `_pkgdown.yml` to a reported manual fix: the sidebar is report-only and sync never writes that file (D22).
- Refreshing the reference is an rforge PR with a bundle version bump (D21); packages adopt it through previewed patches, one PR per repo, targeting each repo's `dev` and applied only after the owner approves adoption (D23, D24). The manifest records source commit and sha256.
- Bare-repo smoke test before release (MUTATING path).

## Tests (new, per phase)

PR 1: planted defect per rule plus a conforming fixture; PyYAML missing gives INCOMPLETE and `harness.review()` stays exit 0; duplicate YAML keys; overlays; `template.bslib.bootswatch`; SVG DTD and billion-laughs, namespaced and zero `viewBox`; truncated PNG; CSS CRLF and malformed markers; emoji `\uFE0F`/ZWJ with code blocks excluded; non-package hub repo.
PR 2: mixed opted-in and unconfigured packages under `--eco` (PR 4).
PR 3: mid-batch failure gives `partial`, digest mismatch, dirty and `main` refusal, symlinked `pkgdown/`, manifest sha256 self-check, byte preservation, empty second diff.

## Documentation (create and update)

Documentation ships in the same PR as the behavior it describes, never after. `lib/_sitestd.py` is an internal module, so it gets no reference page and no `lib-modules.md` entry (the public-module cascade does not apply).

**Create (PR 1a)**

| File | Content |
|---|---|
| `docs/guides/site-standard.md` | The Command Guide for `--standard`: what it checks, rule ids and severities, the profile in `.rforge.yaml`, the INCOMPLETE cases (PyYAML missing, bad YAML, unsupported layout), the bundle version, what is not enforced (logo width, sidebar), and how to read a finding. Uses the ADHD design-system page pattern (TL;DR, time line, next-step block). |
| `mkdocs.yml` nav entry | Under the Command Guides group, next to `guides/docs-audit.md`; `test-all.sh` fails on an orphan page. |
| `docs/tutorials/` walkthrough (PR 1b) | "Bring a package site to the standard": run the check, read one finding, fix it, re-run to clean. Only after the rules it uses exist. |

**Update (PR 1a unless noted)**

| File | Change |
|---|---|
| `commands/docs/check.md` | `--standard` in the frontmatter `arguments:` and the `## Usage` body, kept in sync; the `--eco --standard` rejection. |
| `docs/commands.md` | The `--standard` flag literally (`tests/_check_commands_doc.py` requires `--<name>`). |
| `docs/guides/docs-audit.md` | A short section and a link to the new guide. |
| `docs/REFCARD.md`, `docs/command-cards.md` | The flag on the `docs:check` entries. |
| `docs/configuration.md` | The `site.profile` and `site.layout` keys, with `site.allowlist` unchanged. |
| `docs/guides/badges.md` | A note that `--standard` calls the same audit and that rows 1, 2, 6 and 9 are not evaluable offline (C1). PR 1b. |
| `docs/installation.md` | PyYAML as a requirement for `--standard`, and the INCOMPLETE behavior without it. |
| `CHANGELOG.md` and `docs/changelog.md` | `[Unreleased]` entry; both files mirror. |
| `CLAUDE.md` and `AGENTS.md` | Only the facts that change (the flag, the module list is unchanged because `_sitestd` is internal); edit CLAUDE.md, then copy to AGENTS.md. |
| `README.md` | Only if it lists `docs:check` flags. |

**Written standard (outside this repo).** The standard's rule text belongs in `mediation-planning/standards/site/` (D26). rforge keeps the draft in `SPEC-yazd-site-standard-2026-12-19.md`; this session writes nothing there. Each rule in the guide carries an id, a severity and the evidence behind it, so the guide and the future standard stay in step.

**Keeping it current.** Run `python3 scripts/check_docs_adhd.py` (advisory) on the new guide, `python3 tests/_check_commands_doc.py`, `bash tests/test-all.sh` (nav and count gates) and `mkdocs build --strict`. A rule added later updates the guide, the changelog and the planted-defect test in one commit. Each bundle version bump (`yazd-standard vN`) updates the guide's version line and the CHANGELOG.

**Done when:** the guide renders under `mkdocs build --strict`, every updated file above is touched or recorded as already current (`git log -1 -- <file>`), and `grep -rn -- "--standard" docs commands` shows the flag in each place the table names.

## A2 and counts

`--standard` is additive and does not touch the frozen A2 spec. Edit `tests/a2/test_docs.py` only if a pinned file changes, then run `python3 scripts/refresh_a2_manifest.py --rehash-only`. PR 1 keeps 50 commands; PR 3 may make it 51 (then `version_sync.py` cascade and docs counts apply).

## Open items

1. Logo width rule: which file and key. Not enforced until the owner names one.
2. Provenance: resolved by D20 (no fonts; marks after a pushed, licensed source). The stylesheet is Data-Wise's own medfit file.
3. Hub layout: resolved (the hub is a pkgdown site with a `DESCRIPTION`; D13 exempts it from README badge rows only).
