# Plan: `docs:check --standard`, PR 1 (read-only checker) — #262

Status: draft for owner review (2026-12-19). No code yet. Branch `feature/standard-check`, based on `dev` at `fcf29bb`.
Specs: `SPEC-docs-check-standard-2026-12-18.md` (checker), `SPEC-yazd-site-standard-2026-12-19.md` (identity), `SPEC-badge-sync-standard-2026-12-19.md` (badges).

## Assumptions (correct me now)

1. PR 1 is split so each PR is reviewable: **1a** (this plan's tasks T1 to T6) and **1b** (T7 to T9). The companion spec says "M-L" for one PR.
2. The bundled stylesheet is built from medfit's `pkgdown/extra.scss` at `main` plus the two D3 additions (badge-paragraph rule, reduced motion). No font files are bundled (D20).
3. Marks are not bundled in 1a or 1b: D20 blocks them until the artwork is on a pushed ref. The mark *checks* (square `viewBox`, PNG size, webmanifest) need no bundled marks and stay in 1b; an exact-mark comparison waits.
4. rforge's bundled stylesheet owns the reference (D21); the companion spec's "medfit authors it" and its maintainer refresh script are superseded and are edited in T1.
5. The `--standard` badge call stays as the spec says (`badges.audit(path, local=True)`), with the C1 limit stated in the finding: rows 1, 2, 6 and 9 are `not evaluable offline`.
6. No `main`/`master` or `--eco` interaction: `--eco --standard` is rejected until PR 4.

## Tasks (vertical slices, TDD: planted-defect test first)

- [ ] **T1 Reconcile the companion spec with D1 to D29.**
  - Acceptance: `SPEC-docs-check-standard-2026-12-18.md` states D20, D21, D22, D24, D27, D28 where it contradicts them (medfit authors; sidebar; marks; versioning); the open items 1 to 3 are resolved or moved.
  - Verify: `grep -n "medfit authors\|refresh" SPEC-docs-check-standard-2026-12-18.md`.
  - Files: `SPEC-docs-check-standard-2026-12-18.md`.
- [ ] **T2 Bundle the reference stylesheet and its manifest.**
  - Acceptance: `lib/sitestd_assets/extra.scss` (markers per the Yazd spec's code-style block) and `manifest.json` (source repo, commit, sha256, `bundle: yazd-standard v1`); a self-check test recomputes the sha256.
  - Verify: `python3 -m pytest tests/test_sitestd_assets.py -q`.
  - Files: `lib/sitestd_assets/*`, `tests/test_sitestd_assets.py`, `package.json` `files:` list.
- [ ] **T3 Profile reader.**
  - Acceptance: `site.profile` and `site.layout` read from `.rforge.yaml` as block mappings; `site.allowlist` still works; duplicate keys are reported; no profile means `--standard` is a no-op with a clear message.
  - Verify: `python3 -m pytest tests/test_discovery.py -q` plus new cases.
  - Files: `lib/discovery.py`, `tests/test_discovery.py`.
- [ ] **T4 `lib/_sitestd.py` skeleton and the INCOMPLETE contract.**
  - Acceptance: envelope with `bundle` version in every finding; missing PyYAML, unparseable YAML or an unsupported layout gives INCOMPLETE; a non-package hub (no DESCRIPTION) is handled explicitly, not by `docaudit`'s refusal.
  - Verify: PyYAML-blocked test; hub fixture test; `harness.review()` exit code unchanged.
  - Files: `lib/_sitestd.py`, `tests/test_sitestd.py`.
- [ ] **T5 Rule 1: stylesheet outside the markers.**
  - Acceptance: planted defects fail (edited core, missing, duplicated or reordered markers, CRLF normalized); a conforming fixture passes; package-local block edits are ignored.
  - Files: `lib/_sitestd.py`, `tests/test_sitestd.py`, `tests/fixtures/sitestd/`.
- [ ] **T6 Rule 2: template keys, all six `CONFIG_CANDIDATES` and overlays.**
  - Acceptance: allowed-set check for `template.*`, `light-switch`, `lightswitch`; planted `bootswatch` fails; `.Rbuildignore` entries checked.
  - Then wire `--standard` into `docaudit` (flag, `--eco` rejection, text and JSON output). T6b closes the documentation. PR 1a ends here.
  - Files: `lib/docaudit.py`, `commands/docs/check.md`, `docs/commands.md`, `docs/guides/docs-audit.md`.
- [ ] **T6b Documentation (create and update), per the spec's Documentation section.**
  - Acceptance: `docs/guides/site-standard.md` created with its nav entry; the update table's files touched or recorded as already current; CHANGELOG and `docs/changelog.md` mirror; `CLAUDE.md` and `AGENTS.md` match.
  - Verify: `python3 tests/_check_commands_doc.py`, `mkdocs build --strict`, `bash tests/test-all.sh`, `python3 scripts/check_docs_adhd.py docs/guides/site-standard.md`.
  - Files: see the spec.
- [ ] **T7 (1b) Rules 4 and 5: SVG, PNG, webmanifest parsing** with the spec's hostile-input cases (DTD, entity expansion, truncated PNG).
- [ ] **T8 (1b) Rule 6: emoji and maintainer links (warn).**
- [ ] **T9 (1b) Rule 7: badge call** with the C1 `not evaluable offline` marking; parity test against `/rforge:badges`. Also the tutorial and the `docs/guides/badges.md` note from the spec's Documentation section.

## Risks

- **A2 pins:** if a hashed `tests/a2` file changes, run `python3 scripts/refresh_a2_manifest.py --rehash-only`.
- **Command count and docs cascade:** PR 1 keeps 50 commands; the flag still touches the command card, `commands.md` and the guide (`_check_commands_doc.py` needs `--standard` literally).
- **Rule 3 (logo width)** has no file or key; it stays unimplemented and is reported as `not enforced` until the owner names one.
- **CI hardcoded-path grep:** no `/Users/` or `/home/` literals under `lib/`; run both greps from `ci.yml` before the PR.

## Verification before the PR

`bash tests/test-all.sh`, `PYTHONPATH="$PWD" python3 -m pytest tests/a2 tests/harness tests/test_*.py -q`, `scripts/local-ci.sh` from this worktree, and one end-to-end run of `--standard` on a copy of a conforming site and on a copy with one planted defect, with the transcript in the PR body.
