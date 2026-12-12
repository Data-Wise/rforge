# PLAN: rforge agent harness for R packages

Source spec: `SPEC-r-package-harness-2026-12-06.md`. Decisions: `GRILL-r-package-harness-2026-12-06.md`.
Task state lives in this file (rforge keeps plans at the repo root). Nothing below is implemented; this plan is filed
for review. Revision 4 (2026-12-10) follows SPEC revision 4 (scope cut for v1). Home paths are written with `~`.

## Overview

Two commands and one module: `/rforge:harness:review` (read-only), `/rforge:harness:setup` (the only writer), and
`lib/harness.py` with shipped templates. Delivery is two PRs into `dev`, each leaving the repo green:

- **PR A (Phases 1-2):** templates, renderer, `review`. Command count 47 to 48.
- **PR B (Phase 3-4):** `setup`, end-to-end tests, docs and release records. Command count 48 to 49.

Both PRs merge into `dev`; the release is one minor, v2.28.0 with 49 commands. The version bump and `dev` to `main` release
are separate and are not part of this plan.

Command counts (47 to 48 to 49) are relative to `dev` at v2.27.0 (2026-12-10); T11 and T15 still read the live count from
`mkdocs.yml` `command_count` before editing, in case another command lands first.

## Architecture decisions

- One module, `lib/harness.py`, public (reference page, nav, lib-modules, CLAUDE.md/AGENTS.md lists, `PUBLIC_MODULES`).
  Templates are data under `lib/harness_templates/` (inside the shipped `lib/` entry of `package.json` `files`).
- Pure functions first (render, hash, normalize, check), then I/O (read tree, write tree), so every check is testable on
  an in-memory or temporary tree.
- House envelope (`kind`, `status`, `findings`, `plan`, `messages`), `--format text|json`, `--fail-on`, text report
  ends `INCOMPLETE` or `NOT AUDITED` as `docaudit` does.
- Dry-run default and `--write`, never commit or push, same stance as `/rforge:finish` and `lib/scaffold.py`.
- A check is only accepted with a planted-defect test and a clean-tree test next to it (see "Test plan").

## Dependency graph

```
T1 config reader ─┐
T2 renderer/hash ─┼─> T3 core templates ─> T4 stats templates ─┐
                  │                                             ├─> T9 medfit snapshot ─> T10 --eco ─> T11 review cmd+docs
T5 review core ───┴─> T6 drift checks ─> T7 contract checks ───┘                              (PR A)
                       T8 deferred (record-drift, see SPEC 7)
T12 plan builder (needs T2,T3,T6) ─> T13 writer ─> T14 --new/--adopt ─> T15 setup cmd+docs ─> T16 e2e (PR B)   T17 handoff (after PR B merges)
```

## Verification commands (used by every task)

- Focused: `PYTHONPATH="$PWD" python3 -m pytest tests/test_harness*.py -q` (Python 3.10 or newer; system 3.9 is not enough).
- Gates before each PR, in the worktree the PR ships from: `bash tests/test-all.sh`, then
  `scripts/local-ci.sh` (evidence in `.local-ci/evidence.json`), then the A2-first pytest command from `CLAUDE.md`.
  Quote counts in the PR body.

## Phase 1: Foundation

### T1: Strict `harness:` reader (S)

**Description:** Write the strict reader decided in SPEC 3.4 in `lib/harness.py` (no spike: `discovery`'s reader cannot carry
nested maps, flow lists or quoted scalars). Subset: `harness:` at column 0, two-space maps, bare or double-quoted scalars,
flow and block lists; other top-level keys skipped as opaque and never rewritten. Reject tabs, anchors, tags, duplicate keys,
a byte-order mark, multi-line scalars, and values containing `{{`, `<!--`, `-->`, a newline or a control character. Validate
values (profile, runtimes, push-authority enum, no absolute or `..` paths in `plan_dir`, `workspace`, `stale.code`).
**Acceptance:** valid block returns a typed config; each invalid value or unsupported syntax returns a `block-missing`
finding with the field name; absent block returns `None` (not an error); an existing `site:` block in the same file is not
disturbed; when PyYAML is installed every valid fixture parses identically.
**Verification:** `tests/test_harness_config.py`; planted defects in the test plan rows C1-C9.
**Dependencies:** none. **Files:** `lib/harness.py`, `tests/test_harness_config.py`, `tests/fixtures/harness/rforge-yaml/`.
**Scope:** S. **Output:** none to decide; record deviations under "Decisions made during build".

### T2: Renderer, header hash and runtime blocks (M)

**Description:** Pure functions: `render(template, params, runtime)`, `with_header(text, kind, template_id, version)`,
`file_sha256` (CRLF normalized to LF, final-newline presence kept, only the header's own 64 hex digits zeroed, exact unique
match), `region_sha256` (`begin` through `end` line inclusive with the begin marker's digits zeroed, minus the lines between
the `table` markers), `parse_header` (one header per file, position by file type: after the closing `---`, or line 1 for
`references/tools.md`; rejects BOM, duplicates, malformed fields), `parse_region` (begin line through end line, terminator excluded; table interior opaque),
`strip_blocks(text)` (the normalizer used by `runtime-drift`, which also drops the multi-line `description:` value and
collapses blank runs), `slug(package)` (SPEC 3.1), placeholder detection (`{{rforge:NAME}}` only). Frontmatter stays first;
the generated and slot header is the line after the closing `---`.
**Acceptance:** render is deterministic (twice, same bytes); a hand edit anywhere, including `description:`, `template=` and
`version=`, changes the hash comparison result; a CRLF conversion alone does not; removing the final newline does; a
change to the table interior does not change the region hash, and an edit to region text or to the region's `template=`/`version=` does; the Codex render has no `claude-only` text and the Claude render has no `codex-only` text; an unknown placeholder
raises; `RMediation` and `data.table` slug as specified.
**Verification:** `tests/test_harness_render.py` (rows R1-R13, byte fixtures for BOM, CRLF, missing final newline, duplicate
header, the `references/tools.md` header position, and a region with CRLF, trailing whitespace on the `end` line and a
padded table).
**Dependencies:** none. **Files:** `lib/harness.py`, `tests/test_harness_render.py`. **Scope:** M.

### T3: Core templates (M)

**Description:** Write `lib/harness_templates/core/`: orchestrator skill (Phase 0 triage with the slot-sentinel stop,
Phase 1 prepare, Phase 2 implement, Phase 3 gates, Phase 4 docs and final gates, Phase 5 integrate with the stale-report
check, leak scan and push rule per runtime, data passing, `Source:`/`Verdict:` contract, staleness table from
`stale.code`, error handling, test scenarios), `implementer`, `gates`, `docs` agents, `references/tools.md`, the
`CLAUDE.md`/`AGENTS.md` pointer region (goal, entry-point directive with its reason, authority statement, hand-maintained change-table markers),
and the slot stub (`risk-tier`, `kind=slot` header, no hash). Rendered text passes markdownlint (SPEC 3.5). Generalized from the medfit files read in `RESEARCH-...`; no medfit-specific text.
**Acceptance:** rendering with a fixture config yields files with no `{{`, no home path, and none of the forbidden terms
(`medfit`, `lavaan`, `OpenMx`, `sem_mutate`, `tests/sim`, `check-local.sh`); each SKILL.md under 500 lines; frontmatter has
`name` and `description` (the orchestrator description opens by calling itself the entry point and carries follow-up trigger
phrases).
**Verification:** `tests/test_harness_templates.py` (rows T3a-T3c); a manual read of the rendered orchestrator against the
medfit orchestrator's phases (checklist in the PR body).
**Dependencies:** T2. **Files:** `lib/harness_templates/core/**`, `tests/test_harness_templates.py`. **Scope:** M
(many small files, one reviewable unit).

### T4: Stats templates (S)

**Description:** `lib/harness_templates/stats/`: `oracle-qa` agent (refuses `PASS` unless the slot declares a check: a non-empty
list item under `## Checks` without the sentinel) and `oracle-check` slot stub, plus the orchestrator's
QA stage text (a conditional block included only for `stats`). Same forbidden-term rule.
**Acceptance:** `core` render has no QA stage and no oracle files; `stats` render has both; the staleness table lists
`qa.md` only for `stats`.
**Verification:** `tests/test_harness_templates.py` (rows T4a-T4b).
**Dependencies:** T3. **Files:** `lib/harness_templates/stats/**`. **Scope:** S.

### Checkpoint 1: foundation
- [ ] Config, renderer and templates tested; focused tests green; templates render for both profiles and both runtimes.
- [ ] Forbidden-term and home-path scans pass on every render.

## Phase 2: Review (read-only)

### T5: Review core and envelope (M)

**Description:** `review(path)`: read the package, report `status: none` (naming `setup` as the next step) when no harness
exists, run `structural` (including pointer-marker and slug checks), `placeholder`, `home-path`, `block-missing` (including legacy mode), `runtime-block`, `agents-size`, `header-invalid` and `artifact-missing` (expected-path manifest per profile, runtimes and slug) and `--expect <profile>` (profile
equality, every manifest path present, `legacy`/`none` an error, default `--fail-on error`); envelope, text and JSON formatters, `INCOMPLETE` and
`NOT AUDITED`, `--fail-on`, CLI `python3 -m lib.harness review`.
**Acceptance:** a never-raises contract (unreadable file becomes an `INCOMPLETE` report, not an exception); exit codes copy
`docaudit.exit_code` (`--fail-on none` is 0; `INCOMPLETE` or `NOT AUDITED` is 2 for `warn` and `error`; `status: none` is 0);
mode (`legacy` or `headered`) is computed once per package; nothing is written (tree hash identical before and after);
symlinks leaving the package are not followed; `--expect` owns AC16.
**Verification:** `tests/test_harness_review.py` rows V1-V6 and the read-only test (V0).
**Dependencies:** T1, T2. **Files:** `lib/harness.py`, `tests/test_harness_review.py`. **Scope:** M.

### T6: Drift checks (S)

**Description:** `template-drift` (file hash and region hash), `foreign`, `slot-unfilled`, `ignore-entries` over the files and the header.
**Acceptance:** each finding has the severity in SPEC 3.6 for the package's mode; a headerless file outside the manifest is `foreign`/`info`; at an expected path it is `header-invalid` (T5), never silently legacy.
**Verification:** rows V7-V10 and R5-R8. **Dependencies:** T5, T3. **Files:** `lib/harness.py`, tests. **Scope:** S.

### T7: Contract checks (M)

**Description:** `contract`, `push-authority`, `runtime-drift`, `slot-drift` (using `strip_blocks`). `contract` parses the stage
files, orchestrator and pointer region into headed sections. Headered harness: the current manifest shipped with rforge (never the one the
file's own `version=` names; a version above the shipped one or below the supported minimum makes the review `INCOMPLETE` with
the migration step, and in v1 only version 1 exists) lists the canonical sentences; each named section must contain each as a whole standalone line, verbatim, exactly once, in manifest
order, outside code fences and HTML comments (`Source:` before `Verdict:`, the Phase 5 stale check, the leak scan, the triage
phase, the entry-point directive, the `stats` oracle rule). No negation parsing; a negated, reworded, duplicated, commented-out or deleted sentence fails the match. Legacy harness: a
loose per-section keyword set. Severity follows the package's mode, never the individual file's header: a file whose header
was deleted from a headered harness is `header-invalid` (error) and its content is still checked at headered severity. This is tamper-evidence, not
semantics; the advisory checklist covers meaning.
**Acceptance:** a hand-edited orchestrator that removes, duplicates, comments out or negates the stale check is an error even
when the hash header was rewritten to match (the check reads content, not the header); a Codex copy that never asks while
`codex: ask` is an error; deleting one header from a headered harness raises `header-invalid` and leaves `contract` an error; editing `version=` and rehashing does not weaken the check (X1); slot copies never trip
`runtime-drift`.
**Verification:** rows V11-V16, V11b-V11d, V13b, CO1, X1, V8b, H1-H4, AM1, PM1, V16b. **Dependencies:** T5, T3, T4. **Files:** `lib/harness.py`, tests. **Scope:** M.

### T8: Deferred (change history and `record-drift`)

Cut from v1 after the round 4 review (SPEC 7): no `record-drift` check, no automatic change-table rows, no `--reason`, no
bootstrap reconciliation. The change-table markers stay in the pointer region as hand-maintained text that rforge never parses.
The task number is kept so references in the Review log stay valid. If it returns, the first design question is how a row is
tied to the commit that setup's files first appear in.

### T9: Medfit snapshot fixture and acceptance AC1 (S)

**Description:** Copy, read-only from medfit's `origin/dev`, the harness files (`.claude/agents`, `.claude/skills`,
`.agents/skills`, the "Agent Harness" section of `CLAUDE.md`, `AGENTS.md`) into `tests/fixtures/harness/medfit-snapshot/`,
sanitized (absolute home paths replaced by `~`, no secrets; scan recorded in the PR body). Record the source commit hash.
**Acceptance:** `review --fail-on error` on the snapshot exits 0 with only `info`/`warn` findings (legacy mode: no block, no
headers, no region markers, medfit's `codex-only:start/end` markers); with one planted defect (row S1) the finding set gains
a `contract` finding for that file. The snapshot proves only that the loose legacy keyword set is satisfiable by real text;
the strict canonical set is not expected to match medfit. A recorded spike (outside the repository, read-only) runs `review`
on an unsanitized copy of medfit's harness files and its findings are quoted in the PR body, because the sanitized snapshot
hides the `home-path` findings a real medfit review would raise.
**Verification:** `tests/test_harness_snapshot.py`; leak scan of the fixture. Cross-repo rule: reading medfit is allowed;
nothing is written to medfit.
**Dependencies:** T5-T7. **Files:** `tests/fixtures/harness/medfit-snapshot/**`, test. **Scope:** M (fixture size, one file of
test code).

### T10: Ecosystem mode (S)

**Description:** `--eco`: discover packages with a bounded, containment-aware discovery in `lib/harness.py` (depth 4, 500
directories, no directory symlinks; `lib.discovery` drops unreadable `DESCRIPTION` files and swallows permission errors, so it
cannot be reused), record each skipped or unreadable item and each exhausted limit (a depth or directory cap reached while eligible directories
remain) as a diagnostic, run `review` on each package, print a table (package, status,
errors, warns, infos). One package failing to read does not stop the rest and marks the summary `INCOMPLETE`.
**Acceptance:** two-package fixture, one with a planted error: summary shows both; exit code follows the worst package; an unreadable
`DESCRIPTION`, an unreadable directory or a skipped symlink marks the summary `INCOMPLETE` (exit 2); an empty or failed
discovery is `NOT AUDITED`, never `status: none`.
**Verification:** rows V19-V20, V22-V26. **Dependencies:** T5. **Files:** `lib/harness.py`, tests. **Scope:** S.

### T11: `review` command, docs and cascade for PR A (M)

**Description:** `commands/harness/review.md` (frontmatter `arguments:`, usage, the advisory checklist of SPEC 3.7),
`docs/commands.md` section with every `--flag`, `docs/reference/harness.md` via `scripts/gen_lib_reference.py`, `mkdocs.yml`
nav, `docs/lib-modules.md`, `scripts/gen_lib_reference.py` `MODULES`, `tests/cli/automated-tests.sh` `PUBLIC_MODULES`, `CLAUDE.md` and `AGENTS.md` lists,
orchestrator `HARNESS` row (review auto-runs), command count 47 to 48: the canonical `mkdocs.yml` `command_count`, then
`version_sync.py`, and the literal in `tests/a2/test_docs.py` (`assert commands == 47` becomes `== 48`; line 35 at v2.27.0); CHANGELOG `[Unreleased]`; then the A2
re-pin (`scripts/refresh_a2_manifest.py --rehash-only`, after the edits to hashed files); `test-all.sh` check count if it
changes.
**Acceptance:** `bash tests/test-all.sh` passes; `_check_commands_doc.py` passes; `mkdocs build --strict` passes.
**Verification:** the Gates command set; counts in the PR. **Dependencies:** T5-T10. **Files:** about 10 doc and config files.
**Scope:** M (touches many files, each small; one cascade). Records for PR A ship here: CHANGELOG `[Unreleased]`, `.STATUS`
and the `CLAUDE.md` state entry, and any `test-all.sh` check-count text (`CLAUDE.md`, `AGENTS.md`, `docs/contributing.md`) if the count changes.

### Checkpoint 2: PR A ready
- [ ] E2E for the phase: `python3 -m lib.harness review` on `bare`, `medfit-snapshot` and a planted-defect copy, transcripts
      quoted in the PR body (rule `e2e-before-pr`).
- [ ] Gates green with counts; PR A opened into `dev`; not merged.

## Phase 3: Setup

### T12: Plan builder, no writes (M)

**Description:** `plan_setup(path, profile, runtimes, adopt)` returns `CREATE`/`UPDATE`/`EDITED`/`FOREIGN`/`SKIP` rows from
the tree and the renders, plus refusals (not an R package; a target that is a symlink or resolves outside the package; a
dirty or ignored-but-present target whose content differs from the planned content, via `git status --porcelain
--ignored`; a render that would contain a home path; a `--profile` or `--runtimes` flag that disagrees with the block; any read or write path whose `realpath` escapes the package, checked before the first read; a target with more than one hard link; a path component or pointer file that is a symlink; malformed pointer markers; a pointer file that is a symlink out of the package). Rows also include `KEPT` (existing slot) and `ORPHAN` (headered file of a profile no longer requested).
Rendering happens in memory before the dirtiness check (containment is checked before any read); a dirty target identical to the rendered bytes is `SKIP`. The legacy pointer heading is found by parsing ATX headings outside code fences.
**Acceptance:** the plan is a pure function of the tree; dry-run CLI output equals the plan; tree byte-identical afterwards.
**Verification:** rows P1-P10. **Dependencies:** T2, T3, T4, T6. **Files:** `lib/harness.py`, tests. **Scope:** M.

### T13: Writer (M)

**Description:** Apply a plan with `--write`: render files with headers; create the `.rforge.yaml` `harness:` block if absent
(never rewrite an existing one); add `.gitignore` and `.Rbuildignore` lines idempotently; write the `CLAUDE.md` and `AGENTS.md`
pointer regions (create the file only if absent; append when there is no `begin` marker and no `Agent Harness` heading; rewrite
only when the stored region hash matches, leaving the table interior byte for byte). Before each rename setup compares the
bytes read at plan time with the current bytes (best effort; a concurrent edit between comparison and rename is a documented
window). Writes use a temp file and rename; a failure after the first file stops, deletes nothing, writes no backup file, and
reports exactly which files were written, and a rerun converges. Then run `review` on the result and print its findings.
**Acceptance:** AC3, AC4 (idempotent), AC5 (EDITED untouched), AC11 (no home path), AC15 (a rerun after a partial write converges).
**Verification:** rows W1-W8. **Dependencies:** T12. **Files:** `lib/harness.py`, tests. **Scope:** M.

### T14: `--new` and `--adopt` (S)

**Description:** `--new` defaults to `core` and prints the three next actions; `--adopt FILE` adds a header only when the
file equals a template render, otherwise refuses with a diff summary.
**Acceptance:** AC6.
**Verification:** rows W9-W11. **Dependencies:** T13. **Files:** `lib/harness.py`, tests. **Scope:** S.

### T15: `setup` command, docs and cascade for PR B (M)

**Description:** `commands/harness/setup.md`, `docs/commands.md` section, Command Guide `docs/guides/harness.md` (new package,
retrofit runbook, drift report reading, the probmed pilot checklist), nav, `HARNESS` row note (setup recommend-only), count
48 to 49 (`mkdocs.yml`, `version_sync.py`, the `tests/a2/test_docs.py` literal `assert commands == 48`), CHANGELOG, A2 re-pin, `CLAUDE.md`/`AGENTS.md`
mirror, a `.STATUS` and `CLAUDE.md` state entry for each PR.
**Acceptance:** same doc gates as T11.
**Verification:** Gates command set. **Dependencies:** T14. **Files:** about 8. **Scope:** M.

### T16: End-to-end and cross-tree evidence (M)

**Description:** In a temporary git repository: `setup --write --profile stats`, commit, change a tracked `R/` file, and
evaluate the rendered staleness commands with real `git` (they must identify the stale `qa.md`); `setup --write` against a
dirty target path (must refuse, tree unchanged); `review` after each step. Also a `bare` to `core` to `stats` upgrade in which the test edits the `profile:` line of the block by hand (no flag), then runs `setup --write`.
**Acceptance:** AC2-AC4, AC7, AC9, AC10, AC12 pass in one scripted run whose transcript goes in the PR body.
**Verification:** `tests/test_harness_e2e.py`; the script runs under `tests/cli/automated-tests.sh`.
**Dependencies:** T13, T14. **Files:** tests only. **Scope:** S.

### Checkpoint 3: PR B ready
- [ ] E2E transcript quoted; Gates green with counts; PR B opened into `dev`; not merged.

## Phase 4: Records and handoff

### T17: Handoff (XS)

**Description:** Records (`.STATUS`, CHANGELOG, `CLAUDE.md` state entry) ship inside each PR (T11, T15), so no records work
waits on a merge. After PR B merges, and only if the user asks: a follow-up issue for the probmed pilot (a user-started
session in that repo, `stats` profile) and one for a later CI/hook drift check (SPEC non-goal).
**Acceptance:** `scripts/version_sync.py --check` passes in both PRs; issues are filed only when asked.
**Dependencies:** PR B merged by the user. **Scope:** XS.

## Test plan (every gating check can fail)

Mutation rows run on a single-runtime (`claude`) fixture unless the row says otherwise, so a shared-text edit does not also trip
`runtime-drift`. Each row: a clean tree raises nothing beyond the `slot-unfilled` baseline; the planted defect raises its named finding, and the test asserts the full
finding set. A mutation to a generated file is followed by a `rehash` helper (it rewrites the header to match the new
content) unless the row tests the hash itself, so one defect trips one check. Where a row legitimately trips two checks, the
row lists both.

| Row | Check | Planted defect (one mutation of the clean tree) | Expected |
|---|---|---|---|
| C1 | config | `profile: fancy` | `block-missing` naming `profile` |
| C2 | config | block-style `push_authority:` with `claude: always` on its own line | `block-missing` naming the field (enum), not a syntax error |
| C3 | config | `plan_dir: /abs/path` or `../x` | `block-missing` |
| C4 | config | `runtimes: [claude, gemini]` | `block-missing` naming `runtimes` |
| C5 | legacy | no block, no headers, no region markers (medfit snapshot) | `block-missing` is `info` (`legacy-harness`), not error |
| C6 | reader | flow list `[claude, codex]`, quoted scalar containing a colon-space and a hash, block list | parsed values equal PyYAML's (when installed) |
| C7 | reader | a tab indent, an anchor, a duplicate key, a byte-order mark | `block-missing` naming the syntax, never a silent skip |
| C8 | reader | `commands.test: "x <!-- y"`, `{{x}}`, a value with a newline escape | `block-missing` (value rendered into prompts) |
| C9 | reader | `site:` and `docs:` blocks around the `harness:` block | other blocks untouched and ignored |
| R1 | render | edit one rendered body line, or only the `description:` frontmatter line | stored hash mismatch detected (both) |
| R1b | render | change only the header `version=` or `template=` | hash mismatch detected (both fields are inside the hash) |
| R2a | render | Codex render with a `claude-only` block left in | `runtime-block` error |
| R2b | render | change one shared sentence in one copy, then `rehash` | normalized diff nonempty (`runtime-drift`) |
| R2c | render | delete an `:end` marker | `runtime-block` error (unbalanced) |
| R3 | render | template with the reserved `{{rforge:unknown}}` token | render raises / `placeholder`; a plain `{{x}}` (rlang) is not a placeholder |
| R4 | render | render twice | identical bytes (fails if a timestamp leaks in) |
| R9 | hash | convert a generated file to CRLF; separately delete its final newline | CRLF alone: hash verifies; missing final newline: hash mismatch |
| R10 | hash | `references/tools.md` (no frontmatter) | header on line 1; hash verifies; header moved is `header-invalid` |
| R11 | region | edit the region's `template=` or `version=` | `template-drift` warn (covered by the region hash) |
| R13 | region | CRLF line endings; trailing whitespace after the `end` marker; a reflow of one generated sentence | CRLF and the trailing whitespace: hash verifies; the reflow: hash mismatch, `EDITED` |
| R12 | region | edit the table interior arbitrarily (HTML, extra columns, padding, a pipe) | no finding and no hash change; `setup` rewrites the region and preserves the interior byte for byte (W13) |
| R5 | region | append a row between the `table` markers | stored region hash still matches, no `template-drift` |
| R6 | region | edit one generated sentence inside the region | `template-drift` warn (region hash mismatch); setup reports `EDITED` |
| R7 | region | delete or duplicate a `begin`, `end` or `table` marker, or nest them | `structural` error; setup refuses |
| R8 | slug | `Package: RMediation`, `data.table`, an empty or 41-character name | `rmediation`, `data-table`, refusal |
| T3a | templates | insert `lavaan` into a template | forbidden-term test fails |
| T3b | templates | insert an absolute macOS home-directory path into a template | home-path test fails |
| T3c | templates | SKILL.md grows past 500 lines | size test fails |
| T4a | templates | `core` render includes `oracle-qa` | profile test fails |
| T4b | templates | `stats` render without the `qa.md` staleness row | table test fails |
| T4c | templates | `oracle-qa` render without the refuse-PASS-without-a-declared-check sentence | template test fails |
| T4d | templates | any render fed to markdownlint | no findings (a mutation adding a fence without a blank line fails) |
| V0 | read-only | `review` that writes a file | tree-hash test fails |
| V1 | structural | delete an agent referenced by the orchestrator | `structural` error |
| V2 | structural | remove `description:` from a skill | `structural` error |
| V3 | placeholder | leave `{{rforge:pkg}}` in a file | `placeholder` error |
| V4 | home-path | add an absolute home path to an agent | `home-path` error |
| V5 | status none | package with no harness | `status: none`, names `setup`, exit 0 |
| V6 | incomplete | make one file unreadable (mode 000) | report ends `INCOMPLETE`; exit 2 for `--fail-on warn` and `error`, 0 for `none` |
| V7 | template-drift | edit a generated body | `template-drift` warn |
| V8 | foreign | add a headerless agent | `foreign` info, file untouched |
| V8b | header-invalid | single-runtime fixture (`runtimes: [claude]`); delete the header from one generated file | `header-invalid` error, no `contract` or `runtime-drift` finding while the prose is intact; deleting also the stale sentence adds `contract` error (strict, not legacy) |
| H1 | header-invalid | change `kind=generated` to `kind=slot` in a generated file | `header-invalid` error (wrong kind); the file is not exempted from `template-drift`/`runtime-drift` |
| H2 | header-invalid | change `template=` to another valid id | `header-invalid` error (wrong template id) |
| H3 | header-invalid | duplicate the header, move it below line 2, or prepend a BOM | `header-invalid` error each |
| H4 | expect | `review --expect core` on a legacy snapshot, on a bare package, and on a rendered `core` harness | error on the first two (default `--fail-on error`), clean on the third |
| PM1 | expect | `review --expect stats` on a rendered `core` harness | `block-missing` error (profile differs) |
| AM1 | artifact-missing | delete one expected generated file (and, separately, the whole `.agents` copy while `codex` is in `runtimes`) | `artifact-missing` error naming each path; `--expect` also fails |
| CO1 | contract | swap the order of two canonical sentences in one section | `contract` error (order) |
| X1 | contract | set `version=` to 0 and rehash, then delete the stale sentence; separately set `version=` to 2 and rehash | first: `template-drift` warn plus `contract` error (current manifest applies); second: report `INCOMPLETE`, exit 2 for `warn`/`error` |
| PA1 | push-authority | render with no `push_authority` stated | both runtimes render the ask rule (default `ask`) |
| PA2 | push-authority | render with `claude: standing` | the Claude copy renders the medfit standing rule and the Codex copy still asks; `review` is clean |
| V9 | slot | leave `TODO(rforge-harness)` in a slot | `slot-unfilled` warn |
| V10 | ignore | drop `.Rbuildignore` entry | `ignore-entries` warn |
| V11 | contract | delete the Phase 5 stale-check paragraph, then `rehash` | `contract` error (content, not header) |
| V11b | contract | duplicate the stale-check paragraph | `contract` error |
| V11c | contract | wrap the stale-check paragraph in an HTML comment or code fence | `contract` error |
| V11d | contract | rewrite it as "do not run the leak scan" | `contract` error (canonical sentence no longer present once) |
| V12 | contract | reword `Verdict:` line in the implementer | `contract` error |
| V13 | contract | remove the leak-scan step | `contract` error |
| V13b | contract | delete the entry-point directive sentence inside the pointer region, then fix the region hash | `contract` error naming the region (content, not hash) |
| V14 | push-authority | `claude: ask` in config, `standing` text rendered | `push-authority` error |
| V15 | push-authority | Codex copy that omits the ask rule while `codex: ask` | `push-authority` error |
| V16 | runtime-drift | change one shared sentence in the `.agents` copy only | `runtime-drift` error |
| V16b | slot-drift | fill the `.claude` risk-tier slot only | `slot-drift` warn, no `runtime-drift`, no `template-drift` |
| L1 | legacy | an absolute home path in a medfit-snapshot agent | finding set differs from the clean snapshot by exactly one `home-path` warn; the same defect in a headered harness adds one `home-path` error to its clean baseline |
| L2 | legacy | divergent `.claude` and `.agents` skill pair in legacy mode | baseline plus one `runtime-drift` warn; headered is `error` |
| L3 | legacy | a valid `harness:` block present, every header deleted | headered mode (block alone), no `block-missing`; one `header-invalid` error per expected file and `contract` at headered severity |
| V21 | agents-size | `AGENTS.md` over 24 KiB | `agents-size` warn |
| V22 | eco | an unreadable `DESCRIPTION` in a nested package | summary `INCOMPLETE`, exit 2 for `warn`/`error`, diagnostic names the path |
| V23 | eco | a directory symlink pointing outside the root | not followed; diagnostic recorded; summary `INCOMPLETE` |
| V24 | eco | empty discovery (no `DESCRIPTION` found), or the root unreadable | `NOT AUDITED` (exit 2), never `status: none` |
| V25 | eco | more than 500 directories, a clean package found early, unvisited directories remain | summary `INCOMPLETE` (exit 2), diagnostic names the cap |
| V26 | eco | a package below depth 4 | summary `INCOMPLETE`, diagnostic names the depth cap |
| NA1 | incomplete | single-package review where nothing could be inspected | report ends `NOT AUDITED`, exit 2 for `warn`/`error`, 0 for `none` |
| SO1 | slot-unfilled | sentinel text present in the orchestrator, slots filled | no `slot-unfilled` (only slot paths are scanned) |
| SO2 | slot-unfilled | `stats` oracle-check slot with the sentinel deleted and no `## Checks` item | `slot-unfilled` warn (no declared check) |
| V19 | eco | one of two packages has an error | summary lists both, exit nonzero |
| V20 | eco | one package unreadable | summary `INCOMPLETE`, other still reported |
| S1 | snapshot | remove `Source:` text from one medfit agent | finding set gains `contract` (`warn`, loose legacy set) for that file; unmodified snapshot has none |
| P1 | plan | dirty `.claude/agents` path with differing content | setup refuses, no write |
| P2 | plan | directory with no `DESCRIPTION` | setup refuses |
| P3 | plan | config makes a render contain a home path | setup refuses |
| P4 | plan | hand-edited generated file | row `EDITED`, not `UPDATE` |
| P5 | plan | foreign file | row `FOREIGN` |
| P6 | plan | dry-run | tree hash unchanged |
| P7 | plan | second run after write, committed or not | all `SKIP` |
| P8 | plan | `--profile stats` (or `--runtimes`) flag disagreeing with the block | refuses, message names the block; a hand-edited block to `stats` yields `CREATE` rows for the oracle files |
| P12 | plan | malformed pointer markers, or `AGENTS.md` symlinked out of the package | refuses |
| P13 | plan | a `stats` harness whose block is hand-edited to `core` | `ORPHAN` rows only for the stats-only files (`oracle-qa` agent, `oracle-check` slot); shared core files `SKIP`; nothing touched |
| P14 | plan | a read target (for example `.rforge.yaml`) that is a symlink out of the package; a target with two hard links; `AGENTS.md` symlinked or hard-linked to `CLAUDE.md` | refuses before any read for each; the message tells the person to add the region by hand |
| P15 | plan | legacy `## Agent Harness` heading, and the same words inside a code fence | heading found: pointer row `FOREIGN (legacy pointer section)`; fenced text ignored |
| P9 | plan | a target path that is a symlink out of the package, or whose `realpath` escapes it | refuses |
| P10 | plan | a target present but git-ignored with differing content | refuses; identical content is `SKIP` |
| P11 | plan | a dirty target identical to the planned content | `SKIP` (idempotent after an uncommitted write) |
| W1 | write | bare package, `core` | exact file set, ignore lines, block, review exit 0 |
| W2 | write | run twice without committing | second run no changes |
| W3 | write | existing `.rforge.yaml` with `site:` | `site:` byte-identical |
| W5 | write | existing `.gitignore` lacking the entry | line added once |
| W6 | write | write fails midway (read-only directory) | stops, deletes nothing, reports exactly which files were written; no `.bak` files exist |
| W12 | write | existing slot filled by hand | baseline-relative: no new finding, `KEPT`, byte-identical afterwards |
| W13 | write | region present with hand-written table interior, then a generated sentence changes in a new template | region rewritten, interior preserved byte for byte, baseline-relative findings |
| W14 | write | region appended to an existing hand-written `CLAUDE.md` that has other sections | the other sections byte-identical; region present once |
| W15 | write | simulate a failure after the first of several files, then rerun | second run completes the plan, written files `SKIP`, no `.bak` file |
| W16 | write | a file changes between plan and rename | setup stops, reports what was written, replaces nothing further |
| W7 | write | EDITED file | byte-identical after |
| W8 | write | scan every written file and report | no home path |
| W9 | new | `--new` | profile `core`, three next actions printed |
| W10 | adopt | foreign file equal to a render | header added |
| W11 | adopt | foreign file that differs | refused |
| M1 | migration | generated file rendered by an older shipped template (hash matches) | in v1 only version 1 exists: row kept as the migration contract; `review` reports `template-drift` warn, and `setup` plans `UPDATE` when the hash matches and `EDITED` otherwise |
| M2 | migration | same, but hand-edited | row `EDITED`, untouched |
| I1 | ignore | render `.Rbuildignore` lines and test them against `.claude`, `.agents`, `_agents_workspace`, `AGENTS.md` with `re`; `git check-ignore` for `.gitignore` | every path matched; removing a line fails the test |
| I2 | installed copy | copy `lib/` (with templates) to a temp directory and run `python3 -m lib.harness review` from another cwd | works; fails if a template path is cwd-relative or missing from the copy |
| E1 | e2e | real `git` change to tracked `R/` after QA report | rendered stale check names `qa.md` |
| E2 | e2e | dirty target path | refused, tree unchanged |

A test that cannot fail is not accepted: each planted row is paired with a clean-tree assertion in the same test file, and
the PR body lists the rows run and their red/green results.

## Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Templates drift from medfit as medfit evolves | Medium | `review` fixture is a dated snapshot with its source commit; template version bump rule in the guide |
| Generated text grows medfit-specific words | Medium | forbidden-term test (T3a) |
| Hash header hides a content regression (header rewritten) | High | `contract` reads content, not the header (V11) |
| Setup writes into a repo with active work | High | refuse on dirty target paths; dry-run default; never commit |
| `.Rbuildignore` omission causes an R CMD check NOTE | Medium | `ignore-entries` check and setup lines |
| `standing` push authority granted by default | High | default `ask`; `standing` only from the block (V14) |
| The strict reader accepts what PyYAML rejects or the reverse | Medium | rows C6-C9 and a PyYAML parity test; unsupported syntax is an error, never a skip |
| Cascade edits conflict between PR A and PR B | Low | PR B rebases on PR A; count and A2 re-pin repeated per PR |
| A symlinked or git-ignored target escapes the clean-tree guard | High | `--ignored` status, `realpath` containment, revalidation before each rename (P9, P10) |
| Hash hides frontmatter edits or normalization hides marker leaks | High | file hash covers every byte except the hash digits; region hash excludes only table rows; separate `runtime-block` check (R1, R1b, R2a, R5, R6) |
| Deleting a header downgrades findings (fail-open) | High | legacy is one harness-level state; a deleted header yields `foreign` plus strict `contract` (V8b, L3) |
| Incomplete review passes CI | High | exit 2 on `INCOMPLETE` or `NOT AUDITED` unless `--fail-on none` (V6, AC12); `--eco` uses its own diagnosing discovery (V22-V24) |
| A swapped or wrong header changes which checks run | High | expected-path manifest and `header-invalid` (H1-H3); `--expect` for the all-signals-removed case (H4) |
| A file picks a weaker contract by editing `version=` | High | the current manifest applies to every headered file; unsupported versions are `INCOMPLETE` (X1); historical manifests deferred (SPEC 7) |
| Setup races or aliases escape the preflight | High | containment check of every read and write path before any read, no symlinks or extra hard links, rendered-bytes comparison, compare-and-swap before rename (P14, W15, W16); the remaining concurrent-edit window is documented, descriptor anchoring deferred |
| Phrase checks accept disabled or negated instructions | Medium | canonical verbatim sentences, exactly once per section, outside fences and comments (V11b-d); no negation parsing; semantics stay in the advisory checklist |
| Markdown tooling or a markdownlint hook rewrites a generated file | Medium | renders are markdownlint-clean (T4d); an unexpected hash mismatch is reported as `EDITED`, never auto-fixed |
| Plugin installed from a cache where templates are missing or cwd differs | Medium | package-relative template path and the installed-copy test (I2); `lib/` is already in `package.json` `files` |
| Line endings (CRLF) or Windows paths change hashes | Low | hash normalizes to LF; Windows is out of scope (stated in the guide) |
| Hosted CI differs from local | Medium | `scripts/local-ci.sh` plus quoted hosted CI results before asking for merge |

## Review log

Codex adversarial review, 2026-12-06, of commit `0a5166e` (static: no tests were run; Codex read the four documents and the
rforge and medfit files they cite, and changed nothing). Each finding was checked against the files before the SPEC and PLAN
were changed. All ten were accepted; none was rejected. Findings 3 and 4 are PLAUSIBLE (not reproduced), the rest CONFIRMED.

| # | Sev | Finding | Check | Change |
|---|---|---|---|---|
| 1 | P1 | The hash excluded frontmatter, so a `description:` edit passed the guard and setup could erase it | Confirmed from SPEC 3.2 | Hash covers the whole file except the header line (LF-normalized); row R1 covers a `description:`-only edit; SPEC 3.2 |
| 2 | P1 | Normalization deleted the block R2 meant to detect, and headers differ between copies | Confirmed from SPEC 3.3 and row R2 | New `runtime-block` check; `runtime-drift` also drops header lines; rows R2a-R2c; marker grammar now medfit's `codex-only:start/end` |
| 3 | P1 | Phrase grep accepts disabled or example text | Plausible; true of the design | `contract` parses headed sections, ignores fences and comments, rejects negation; rows V11b-V11d; semantics stay in the advisory checklist |
| 4 | P1 | Porcelain status omits ignored files; symlinks escape lexical path checks | Plausible; `git status` ignores ignored paths by default | `--ignored`, `realpath` containment, revalidation before each rename; rows P9-P11 |
| 5 | P2 | medfit has no `harness:` block and uses different markers, so AC1 contradicted `block-missing` | Confirmed: medfit `.rforge.yaml` has only `site:`; its markers are `<!-- codex-only:start -->` | Legacy mode (SPEC 3.6): `block-missing` is `info`, `contract` is `warn`; AC1 rewritten; rows C5, S1; T9 checks the phrase set against medfit text |
| 6 | P2 | A2 re-pin alone leaves `tests/a2/test_docs.py` asserting 46 commands | Confirmed: line 35 `assert commands == 46` | T11 and T15 list `mkdocs.yml` `command_count`, the `test_docs.py` literal and `gen_lib_reference.py` `MODULES` before the re-pin |
| 7 | P2 | A second write sees the first run's uncommitted targets; an unconditional history row breaks idempotence | Confirmed from SPEC 3.8 steps 2 and 4 | A dirty target identical to the plan is `SKIP`; a row is appended only when the plan has `CREATE` or `UPDATE`; AC4; rows P7, P11, W2 |
| 8 | P2 | "Exactly one finding" conflicts with mutations that also trip hash or runtime drift; missing cases | Confirmed from the test-plan preamble | Rows assert the full finding set, use a `rehash` helper; added R1b, C4, V17b, V18b, M1, M2, I1, I2 |
| 9 | P2 | A PR number cannot tell several commits of one PR apart; recording commits are themselves harness history | Confirmed from T8 | Unit is the first-parent commit (one row per PR or squash commit); pointer-only commits are exempt; rows V17, V17b |
| 10 | P2 | PR A promised a setup plan before T12; T17 needed both PRs merged | Confirmed from T5, T12, T17 | `status: none` only names `setup`; records ship in each PR; T17 is a post-merge handoff |

Also added from the review's "not examined" list: migration (M1, M2), ignore-rule effectiveness (I1), installed-copy template
location (I2), and an LF-normalization note. Windows and CRLF behavior remain out of scope.

### Round 2: static re-review, 2026-12-10

A read-only reviewer re-read SPEC revision 1 against the repository (static; no tests run) and found 13 issues; the ten
marked blockers were spot-checked (reader, exit-code, count) and folded into SPEC revision 2. Lower-severity items were
folded where cheap and otherwise carried to SPEC 6. A Codex adversarial review of revision 2 follows (round 3, below).

| # | Blocker | Change |
|---|---|---|
| 1 | `discovery` has no reader for the nested block | Strict own reader decided in SPEC 3.4 and T1; rows C6-C9; value rejection list; PyYAML parity test |
| 2 | A whole-file hash cannot verify the pointer region; slots have no header | Region hash in the `begin` marker excluding table rows; `kind=slot` header without hash; T2; rows R5-R7, W12, W13 |
| 3 | Slot pairs trip `runtime-drift` once filled | Slots excluded from `runtime-drift`; new `slot-drift` warn; V16b |
| 4 | `contract` severity depends on the file's header (fail-open) | One harness-level mode; deleted header stays strict; V8b, L3 |
| 5 | The 3-way diff cannot be built; `template=`/`version=` outside the hash | 2-way diff; no `.bak`; the hash covers everything but its own digits; R1b rewritten; M1 rewritten |
| 6 | Exit code on `INCOMPLETE` | Copies `docaudit.exit_code`; V6; AC12 |
| 7 | Negation parsing flags the template's own text; T9 claims the phrase set matches medfit | Verbatim canonical set for headered, loose keyword set for legacy; no negation parsing; T7, T9, S1 |
| 8 | `--profile` upgrade conflicts with "block is never rewritten" | Existing block wins; a disagreeing flag refuses; profile change is a hand edit; P8, P13, T16 |
| 9 | Stale counts and file list | 47 to 48 to 49, v2.28.0; macbuilder caveat removed; `MODULES`, `PUBLIC_MODULES` and the `test_docs.py` literal listed |
| 10 | The sanitized medfit snapshot hides real legacy findings | Legacy severities for `home-path`, `runtime-drift`, `record-drift` (L1, L2, V17c); recorded spike on an unsanitized copy |

GRILL and RESEARCH keep their 2026-12-06 counts (46 commands) as dated records; the counts there are superseded by this plan.

### Round 3: Codex adversarial review of revision 2, 2026-12-10

Codex reviewed commit `f20e1ee` (static, no tests run) and returned nine findings (six P1, three P2). Spot checks against the
repository confirmed three before any change: `lib/discovery.py` returns `None` for an unreadable `DESCRIPTION` and swallows
`PermissionError` while walking; T8's `git log` example had no branch and no `--first-parent`; L3 expected `block-missing` on a
valid block. All nine were accepted and folded into SPEC revision 3.

| # | Sev | Finding | Change |
|---|---|---|---|
| 1 | P1 | No binding between a header's kind or template id and its path; removing all signals looks like legacy | Expected-path manifest, `header-invalid`, `review --expect`; rows H1-H4, V8b, L3 |
| 2 | P1 | `--eco` discovery drops unreadable items and follows symlinks | Own bounded containment-aware discovery with diagnostics; `NOT AUDITED` for empty discovery; V22-V24, AC14 |
| 3 | P1 | Region digest excludes marker metadata and table interior text; formatters strand updates | Digest covers `begin` through `end` with only the digits and table interior excluded; data-only table; `--reason` escaping; R11, R12, W14 |
| 4 | P1 | Older renders fail a changed contract sentence; whole-line and order rules; oracle behavior untested | Versioned manifests keyed to the header; whole standalone lines in order; declared-check definition; `slot-unfilled` scans slot paths only; M1, SO1, SO2 |
| 5 | P1 | AC3 cannot pass on untracked output; first row precedes its commit; T8 command omitted branch | Bootstrap-commit exemption and `info` `bootstrap`; `--first-parent <base_branch>`; AC3, V17e-V17g |
| 6 | P1 | Reads before containment, rename races, hard links, history-row retry, heading match | Preflight of all paths, alias rules, final-bytes comparison, compare-and-swap, plan-digest row, parsed headings; P14, P15, W15, W16, AC15 |
| 7 | P2 | `references/tools.md` header position, BOM, CRLF, final newline | One header location per file type; normalization rules; R9, R10 |
| 8 | P2 | Test-table contradictions and gaps | V8b, L3, P13, R3, V3, C2, L1, L2, W12, W13 fixed; added NA1, V13b, SO1, SO2; T16 passes `--reason`; PR A records assigned to T11 |
| 9 | P2 | Host facts: 32 KiB cap configurable; name limits | Stated in SPEC 3.1 and 3.2; 40-character slug limit labeled as rforge's own |

### Round 4: Codex adversarial review of revision 3, 2026-12-10

Codex reviewed commit `041114b` (static) and returned eight findings (five P1, three P2). Correction recorded here: the
revision 3 commit contained the SPEC changes and the test-plan rows but not the revision 3 edits to tasks T1-T16 (a script
failed to write them), so part of finding 8 (tasks still describing revision 2) was true of the committed file. Revision 4
applies those task edits together with the changes below. The reviewer's recommendation to cut scope was accepted by the user.

| # | Sev | Finding | Change |
|---|---|---|---|
| 1 | P1 | `--expect` does not enforce the profile or artifacts; conflicts with `status: none` exit 0 | Profile equality, every manifest path present (`artifact-missing`), default `--fail-on error`; rows H4, PM1, AM1; AC16 |
| 2 | P1 | The file selects its own contract by `version=` | Current manifest only; unsupported versions `INCOMPLETE`; historical manifests deferred; X1, AC8 |
| 3 | P1 | Retry identity and exactly-once history rows undefined | Deferred: no automatic history rows, no `--reason`; retry promise is convergent file writes only (W15, AC15) |
| 4 | P1 | Rename races; hard-linked pointers split on rename | Setup refuses symlinked and hard-linked targets (P14); window documented; descriptor anchoring deferred (SPEC 7) |
| 5 | P1 | Bounded discovery returns partial success | Exhausted depth or directory caps are `INCOMPLETE`; V25, V26 |
| 6 | P2 | A marker cannot identify a setup commit | Deferred with `record-drift` and bootstrap reconciliation (SPEC 7, T8) |
| 7 | P2 | Unhashed table admits changes; escape and CRLF undefined | Table interior is opaque hand-maintained text, never parsed or written; region bounds and CRLF specified (R12, R13) |
| 8 | P2 | Tasks and tests diverge | Task edits applied; single-runtime fixture rule; rows CO1, PA1, PA2 added; AC owners set (T5 owns AC16, T13 AC15); T11 and T15 name the A2 literal moves |

### Round 5: Codex code review of PR A, 2026-12-10

Codex statically reviewed the PR A code and returned eight findings. Findings 1, 4 and 7 were confirmed by the coordinator; the
rest were each reproduced with a failing test before the fix. Tests live in `tests/test_harness_hardening.py` unless noted.

| # | Sev | Check | Change |
|---|---|---|---|
| 1 | Blocker | The CI hardcoded-path grep over `commands agents lib` matched the home-path detector | The detector regex is built from pieces; `test_ci_hardcoded_path_grep_is_clean` mirrors the grep |
| 2 | High | Symlinked `.claude/skills`, `.claude`, and an ecosystem `DESCRIPTION` were listed or opened before containment | `_Reader` checks the resolved path before `listdir`/`isdir`; discovery checks `DESCRIPTION`; an external target is `unreadable`/a diagnostic and marks the report INCOMPLETE; three symlink tests |
| 3 | High | Comment openers mid-line, duplicate headings, fenced push rules and fenced `## Checks` were credited | One Markdown-aware line parse (`_usable_lines`) for the contract, push-rule and declared-check predicates; each heading instance is checked alone; four mutation tests |
| 4 | High | `parse_known_args` ignored `--fail-onn error` and exited 0 | `parse_args`; two CLI tests |
| 5 | Medium | `harness<TAB>:` was not recognized; tabs on blank or comment lines in the block passed | Key regex accepts tab before the colon; tabs rejected on every line of the block (`tests/test_harness_config.py`) |
| 6 | Medium | Marker parsing, placeholder, home-path and contract checks inspected the table interior the hash excludes | `region_outside_table()` feeds every pointer content check; marker scan skips the interior (a duplicate `table:begin` stays an error); R12 tests through `review()` |
| 7 | Medium | The medfit snapshot `AGENTS.md` was untracked (global gitignore) | Force-added; `test_snapshot_files_listed_in_source_md_are_tracked` uses `git ls-files`. No other fixture or template file was ignored |
| 8 | Medium | `plan_dir: "drafts: current"` rendered invalid YAML frontmatter | Rejected at config validation and in `render_harness` (chars `:#"'[]{}&*!|>%@,` and controls); renders without those characters stay byte-stable; PyYAML frontmatter test |

## Decisions made during build

### Phase 1 (T1, T2)

- Region hash end: SPEC 3.2 says the hash runs through the last character of the `end` line; R13 says trailing whitespace after the `end` marker still verifies. R13 wins: the region ends at the end marker's `-->`. Trailing whitespace on the begin line and on the table marker lines is inside the hash (an edit).
- New finding id `config-unreadable` (unreadable, non-UTF-8, directory, or symlink escaping the package), not in the SPEC 3.6 table; with `unreadable` it maps to INCOMPLETE.
- The reader rejects unknown keys inside the block, empty `runtimes`, empty `stale.code` and duplicate runtimes (SPEC silent). A BOM with no `harness:` block returns `(None, [])`; with a block it is an error.
- The reader does not emulate YAML 1.1 coercion: bare yes/on/numbers stay strings. Bare `null`/`~` and single-quoted scalars are rejected. C6 passes only because fixtures avoid coerced values. Syntax errors stop at the first; value-validation errors are all reported.
- `parse_header` and `parse_region` return `(obj | None, {"code","message"} | None)`, not finding dicts; T5 wraps them (`header-invalid`, `structural`). A header line is any line whose stripped text starts with `<!-- rforge-harness: `, even inside a code fence, so templates must never show the header form at the start of a line. Region markers are column 0 only.
- `strip_blocks` and `render` raise `ValueError` (unbalanced blocks, unknown token, non-string parameter); `render` collapses the blank line left where a block was removed and forces a final newline when a block at EOF was removed.
- Public additions beyond the requested names: `Header`, `Region`, `check_runtime_blocks`, `stamp_region`, `HarnessConfig.to_dict()`, constants. `HarnessConfig` is flat; `push_authority` is a property.
- Finding-level halves of R2a/R2c, R5-R7, R11, R12 were deferred to T5/T6/T12/T13.

### Phases 2-4 (T3-T10)

- Stats-only markers are stripped in every render, including the core profile.
- Finding ids `config-unreadable` and `unreadable` map to INCOMPLETE, never to a pass.
- Legacy mode requires a file whose name ends in a known role; a missing pointer region is `artifact-missing` in headered mode.
- `_HOME_RE` counts a leading `~/` as a home path.
- `--eco` discovery is `lib/harness.py`'s own: it does not descend into packages, skips hidden directories and every directory symlink, is bounded (depth 4, 500 directories), and records each skipped item and exhausted limit as a diagnostic that marks the summary INCOMPLETE. Known `--eco` limits: a package nested inside another package is not found; a package under a hidden directory or behind a symlink is not found; with a cap hit, the packages beyond it are not reviewed.
- T5-T7 shipped as one commit.
- The real medfit path is `~/projects/r-packages/active/medfit`; the acceptance tests use the committed snapshot fixture `tests/fixtures/harness/medfit-snapshot`.

### Phase 5 (T11)

- Command count 47 to 48 only; the release version stays 2.27.0. `marketplace.json` descriptions carry the count and are not owned by `version_sync.py`: edited by hand.
- `docs/reference/harness.md` contains literal `{{rforge:NAME}}`, which mkdocs-macros parses as Jinja: `scripts/gen_lib_reference.py` now wraps a generated page in a raw block when it contains `{{` or `{%`, and the Command Guide is wrapped by hand.
- `setup` is documented only as planned in PR A. PR B (below) documents it as shipped.

### PR B (T12-T15)

- Dirty or ignored refusal applies only to files setup would rewrite (UPDATE, an appended region, an adopted header); EDITED, FOREIGN and KEPT never trigger it. A dirty file identical to the render is SKIP.
- P13: when a stats block is edited to core, the orchestrator and the pointer region are UPDATE (rewritten); stats-only files become ORPHAN.
- `.gitignore` variant rule: an equivalent existing entry counts; only missing entries are appended.
- `^AGENTS\.md$` is planned for `.Rbuildignore` only when `AGENTS.md` is absent.
- An existing `harness:` block gives SKIP and is never rewritten; changing profile or runtimes is a hand edit of the block. A disagreeing flag is `flag-disagrees`.
- `--new` refuses any existing harness, legacy included (`new-on-harness`).
- `review` is not run after a partial or incomplete write.
- `apply_setup(_before_replace=...)` is a test seam called before each file's pre-write check (concurrent-edit tests).
- Git hardening: one `_git` helper (core.fsmonitor=false, empty hooksPath, GIT_CONFIG_NOSYSTEM, GIT_ATTR_NOSYSTEM, GIT_OPTIONAL_LOCKS=0, GIT_DIR/WORK_TREE/INDEX_FILE dropped). Reviews found `fsmonitor=false` is not enough (clean filters, textconv, merge drivers, includes, promisor remotes, `insteadOf`, a separate `config.worktree`), and a denylist kept missing families, so the dirty check is an ALLOWLIST and fails closed: only `git config` runs before the guard; local and worktree keys outside the allowlist (or an unreadable `config.worktree`) give `untrusted-git-config`, naming the first keys, never values, and nothing is written. Git LFS repos (`filter.lfs`) are therefore refused in v1. Helper env also sets GIT_NO_LAZY_FETCH, GIT_TERMINAL_PROMPT=0 and LC_ALL=C. Submodules: `git status --ignore-submodules=all` (+ `diff.ignoreSubmodules=all`, `status.submoduleSummary=false`), and a target that is or sits inside a gitlink (`git ls-files -s`, run after the guard) is refused with the gitlink path. Final hardening round for v1. The dirty check is never skipped instead, which would weaken the overwrite protection.
- No `--reason` and no change history in v1 (SPEC section 7).
- Command count 48 to 49; the version stays 2.27.0.

### Round 6: Codex code review of PR B (`setup`), 2026-12-11

Codex statically reviewed the PR B code (HEAD `7bf081f`) and returned ten findings. Each was reproduced with a failing test
first (run against the pre-fix library); tests live in `tests/test_harness_setup_round5.py` (named for the review round of
PR B) and `tests/test_harness_setup_write.py` (W1). Findings 1 and 6 were also reproduced by the coordinator.

| # | Sev | Check | Change |
|---|---|---|---|
| 1 | P1 | A flow-mapping or marker-bearing `.rforge.yaml` got a block appended and became invalid YAML | `_block_append_problem` admits only plain block-style documents; otherwise `config-append` with the block text |
| 2 | P1 | Porcelain paths are toplevel-relative; nested packages never matched | Prefix from `rev-parse --show-prefix` stripped; entries outside the package ignored |
| 3 | P1 | Only existing files reached the gitlink check; a locally deleted tracked file was recreated | Gitlink check on every destination; `ls-files` on creates gives `tracked-deletion` |
| 4 | P1 | A failed `rev-parse` or `core.bare=true` meant "no git" and skipped the dirty check | `.git` entry found by `os.path`; discovery failure or bare checkout gives `git-unavailable` |
| 5 | P2 | `AGENTS.md` written before `.Rbuildignore`; a retry computed different exclusions | Write order: `.rforge.yaml`, ignore files, the rest, pointer files last; every interruption prefix converges to the same bytes |
| 6 | P2 | A FIFO target hung the planner | `non-regular-file` in `_walk_target`; `S_ISREG` check in `_Reader`, config read and discovery; tests run in a subprocess with a timeout |
| 7 | P2 | A CRLF headerless file equal to the render was adopted and rewritten to LF | `--adopt` refuses it (`adopt`, "line endings") |
| 8 | P2 | Home-path scan covered renders only; EDITED diffs repeated a home path | Added bytes of every write scanned (`home-path`); diffs and adopt summaries redacted to `<home>` |
| 9 | P2 | `  ## Agent Harness` not recognized | CommonMark ATX rule: 0-3 leading spaces, optional closing run |
| 10 | P2 | W1 derived its expected file set from the plan | Literal path sets for core and stats, one and two runtimes |
