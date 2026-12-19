# SPEC: cran-prep tagged export, structured block, draft location

Status: draft for owner review (2026-12-18). No code yet.
Issues: #257, #258 (PR A); #252, #255, #256 (PR B); #254 (PR C). Related: #243 (separate, revdep exit code).
Reviews folded in: Fable read-only review and agy `gemini-4-neon-xhigh` read-only review, both 2026-12-18. Findings marked (agy) were spot-checked only where noted.

## Goals

Goal: `r:cran-prep --tag` and `--check` never report a clean result for a source tree or a `cran-comments.md` that they did not actually verify.

Done when (each is checkable):
1. PR A: the exported tag tree equals the committed bytes (a test with `export-ignore` and `export-subst` proves it), and every `.git` alias and case collision is refused.
2. PR B: no prose is parsed for platforms or dates; only the `rforge-cran` block is. No block gives `not_run: null`, never `[]`. The `render_cran_comments` then `audit` round trip is `incomplete`, never `ok`.
3. PR C: the tagged draft path stays inside `~/.rforge/cran-prep/`, a rerun overwrites it, and an existing `cran-comments.md` is never overwritten.
4. Each PR: the full suite passes in its own worktree with counts quoted, a planted-defect test failed before the fix, and the Codex review of the exact head returns approve.

Non-goals: the revdep exit code (#243), a live CRAN end-to-end run, and parsing free-form prose.

## Decisions already made by the owner

- Replace the prose parser for `Not run:` and read dates with ONE strict, visible fenced block. No second parser beside it.
- Legacy prose `Not run:` outside the block gives a `warn` (exit 1).
- The block stays visible in `cran-comments.md` (no HTML-comment variant, no sidecar).
- #255 and #256 are closed as superseded (comment on #252 records the plan).
- Order: A, then B, then C. B ships as a minor release (envelope change).

## PR A: tagged export from the tree object (#257, #258)

Problem (reproduced): `git archive` applies `export-ignore` and `export-subst`, so `--tag` can audit a tree that differs from the tag.

Design, in `lib/_crancomments.py::release_tree`:
1. Replace `git archive` with `git ls-tree -r -z <commit>` plus `git cat-file --batch`. Both keep `--no-replace-objects`.
2. The existing `git()` helper uses `text=True` and `.strip()` (verified). It cannot carry NUL output or binary blobs. Add a bytes helper for these two calls; leave the text helper for the rest.
3. Accept regular modes `100644` and `100755` only. Reject symlinks (`120000`), submodules (`160000`), and any object whose type is not `blob`.
4. Path guard, applied to every component before any write:
   - reject empty, `.`, `..`, absolute paths, backslashes, NUL;
   - reject a component equal to `.git` after `casefold()`, stripping trailing dots and spaces, and removing Unicode ignorable characters (for example `.\u200cgit`); reject `git~N` short names;
   - reject two paths that collide after `casefold()` (for example `R/a.R` and `R/A.R`), because the owner may run on a case-insensitive filesystem;
   - after each directory is created, assert `not lexists(dir/".git")`.
5. Document that raw blobs skip eol and ident conversion, so the audited tree is the committed bytes.

Tests (new): `test_tag_export_ignores_export_ignore`, `test_tag_export_blob_bytes_ignore_export_subst`, `test_tag_export_rejects_dotgit_variants` (parametrized: `.GIT`, `.Git`, `.git.`, `.\u200cgit`, `GIT~1`, `.`), `test_tag_export_rejects_symlink_and_submodule`, `test_tag_export_case_collision_blocks`, `test_tag_export_binary_blob_roundtrip`, `test_tag_export_blob_level_git_replace_ignored`.
Closes: #257, #258. Size: M.

## PR B: strict `rforge-cran` block (#252, #255, #256)

Format (fence at column 0, info string `rforge-cran`, one block per file, closed key set):

````
```rforge-cran
read: 2026-12-03
not-run: r-release-macos-x86_64
```
````

Rules:
- Keys: `read` (one ISO date), `not-run` (zero or more, one exact CRAN flavor name per line). No codenames, numbers, or OS words.
- Unknown key, unclosed fence, duplicate key, or second block gives `malformed-block` and status `incomplete`.
- A name not on the CRAN flavors page gives `unknown-platform`.
- `read` is checked against the check-log floor and against the future; this replaces `_date_state` and the prose `stale-date`/`undated`/`ambiguous-date` rules.
- No block: `not_run` is `null` plus a `no-declaration` note (never `[]`). Offline audits also give `null`.
- Other fenced blocks (R CMD check logs, `## Not run:` from Rd examples) are ignored by the block parser and skipped by the legacy scan (agy).
- Legacy prose `Not run:` outside any fence gives `legacy-not-run` (`warn`). Prose is never parsed for gaps or dates.
- One unconditional `manual-review` note covers all prose; an `ok` verdict is worded as "structure only".
- Keep: `older-than-check`, `source-mismatch`, `missing-comments`, `cran-unavailable`, `day-count` (best-effort warning).
- Delete: `_platform_only`, `_not_run`, `_MAC`, `_PLATFORM_WORDS`, `_PAGE`/`_ROW_COUNT` claim detection.

Issues found by the agy review that this spec must settle (open, resolve before coding):
1. `render_cran_comments` is offline ("report only observed results", `lib/rcmd.py:1047`). It must NOT emit a fake `read:` date or an empty `not-run:` (that claims zero skipped flavors). Proposal: emit the block with `read:` and `not-run:` left as an explicit `TODO` marker that the audit reports as `incomplete`, never `ok`, so a re-run blocks `ready` until the owner fills it. Check against `tests/test_rcmd.py:622` (ordering after `## Reverse dependencies`).
2. `manual_claims` (`lib/_crancomments.py:203`) loses its source when prose parsing goes. Decide: drop it from the envelope or keep a reduced version; list it in the schema-change notes.
3. `rows` is unused (`lib/_crancomments.py:235-237`), so a `not_on_cran` 404 skips `flavors_html` and breaks `--check` for first-time CRAN submissions. Fix in this PR; add a test.
4. `live=True` with `cran-unavailable` returns `[]` today (`lib/_crancomments.py:306`); change to `null` to match the no-declaration rule.
5. Envelope change `not_run` list to `null` breaks consumers that iterate it. Grep consumers, update them, document in CHANGELOG as a minor-release change.
6. Existing 28 tests in `tests/test_crancomments.py` and the guide example (`docs/guides/cran-submission.md:316-323`) change.

Tests (new): `test_block_exact_flavors_map`, `test_block_unknown_flavor_warns`, `test_block_malformed_is_incomplete` (unclosed, duplicate, unknown key, two blocks), `test_no_block_not_run_is_null`, `test_offline_not_run_is_null`, `test_legacy_prose_not_run_warns`, `test_prose_never_yields_gap_or_date_verdict` (the #255 rows, `Ventura`, `13`, `All 13 flavors are OK`), `test_read_date_stale_or_future`, `test_other_fences_ignored`, `test_render_then_audit_roundtrip_is_incomplete_not_ok`, `test_new_package_404_does_not_skip_flavors`.
Closes: #255 and #256 (already closed), and the #252 audit bullets. Size: M-L.

## PR C: draft location and writes (#254)

Decision: tagged-mode draft goes to `~/.rforge/cran-prep/<package>/<tag>-<commit12>/cran-comments.md`. Deterministic path, survives reboot, leaves the working tree untouched. (The Fable claim that an in-package `.rforge/` would be excluded from the tarball is from memory and untested; this design does not depend on it.)

Safety requirements (agy):
1. Validate `<package>` against the DESCRIPTION name pattern (`lib/_cranio.py:75` already does; `find_package()` does not) and sanitize `<tag>`: git tags may contain `/` (`release/v1.0` passes `lib/_crancomments.py:28`). Encode the tag into a single path component and assert the resolved path stays under `~/.rforge/cran-prep/`.
2. `Path.home()` raises `RuntimeError` when `$HOME` is unset; catch it and return a clear error (compare `lib/changed.py:290-307`).
3. Atomic write via `mkstemp` plus `os.replace`, with `chmod` to the existing file's mode or `0644` (`mkstemp` forces `0600`). Refuse symlinked directories. For `<root>/cran-comments.md` keep the no-overwrite guarantee of `_publish_new` (`os.link`); do not switch that path to a bare `os.replace`.
4. `preflight()` (`lib/_crancomments.py:83-88`): the `elif` lets a writable existing file inside a read-only directory pass, then `mkstemp(dir=root)` fails after remote builds were dispatched. Check directory writability whenever a temp file will be created there. Add `is_file()` before `read_text` (a FIFO would hang).
5. Tagged mode writes outside the package, so the message "Existing comments preserved" (`lib/rcmd.py:1357`) becomes misleading; reword per case.
6. After an R-hub or winbuilder dispatch blocker, skip the `cran-comments.md` write. Today this still exits 0 (`status="warn"`, `lib/rcmd.py:1596`); state in the spec that the exit code is unchanged here and tracked under #243. Earlier blockers (`noSuggests`, `tarball-check`, `revdep`) still dispatch and overwrite; list them as a known gap or fix them in this PR (owner choice).
7. Tests must isolate `HOME`: the `private_tempdir` fixture patches only `tempfile.tempdir` (`tests/test_crancomments.py:16-21`). Add a `monkeypatch.setenv("HOME", ...)` fixture.

Tests (new): `test_tagged_draft_goes_to_state_dir_deterministic`, `test_tagged_rerun_overwrites_draft_not_real_file`, `test_draft_refuses_symlinked_state_dir`, `test_untagged_write_is_atomic_and_keeps_mode`, `test_dispatch_blocker_skips_comments_write`, `test_traversal_package_name_rejected`, `test_slash_tag_single_component`, `test_home_unset_clear_error`, `test_readonly_root_writable_file_preflight`, `test_fifo_target_rejected`.
Closes: #254 and the #252 write bullets. Size: S-M.

## Left open on #252 after A, B, C

`evidence()` measured-branch `KeyError`, `root.parent` log pick in `audit`, `_crantests` ordering, a live CRAN end-to-end run of `--check` and `--tag`.

## Verification before each PR

Full suite in the PR's own worktree (`bash tests/test-all.sh`, the A2-first pytest command, `scripts/local-ci.sh`), counts quoted in the PR body, the two CI hardcoded-path greps from `ci.yml`, a planted-defect run for each new check, then the PR loop in CLAUDE.md.
