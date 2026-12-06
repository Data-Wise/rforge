# PLAN: rforge agent harness for R packages

Source spec: `SPEC-r-package-harness-2026-12-06.md`. Decisions: `GRILL-r-package-harness-2026-12-06.md`.
Task state lives in this file (rforge keeps plans at the repo root). Nothing below is implemented; this plan is filed
for review. Home paths are written with `~`.

## Overview

Two commands and one module: `/rforge:harness:review` (read-only), `/rforge:harness:setup` (the only writer), and
`lib/harness.py` with shipped templates. Delivery is two PRs into `dev`, each leaving the repo green:

- **PR A (Phases 1-2):** templates, renderer, `review`. Command count 46 to 47.
- **PR B (Phase 3-4):** `setup`, end-to-end tests, docs and release records. Command count 47 to 48.

A version bump and release (`dev` to `main`) are separate and are not part of this plan.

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
                       T8 record-drift (needs git) ─────────────┘
T12 plan builder (needs T2,T3,T6) ─> T13 writer ─> T14 --new/--adopt ─> T15 setup cmd+docs ─> T16 e2e ─> T17 records (PR B)
```

## Verification commands (used by every task)

- Focused: `PYTHONPATH="$PWD" python3 -m pytest tests/test_harness*.py -q` (Python 3.10 or newer; system 3.9 is not enough).
- Gates before each PR, in the worktree the PR ships from: `bash tests/test-all.sh`, then
  `scripts/local-ci.sh` (evidence in `.local-ci/evidence.json`), then the A2-first pytest command from `CLAUDE.md`.
  Quote counts in the PR body.

## Phase 1: Foundation

### T1: Read the `harness:` block (S)

**Description:** Decide the reader. Try `discovery`'s YAML-subset reader on a fixture `.rforge.yaml` with the full block
from SPEC 3.4 (nested maps, flow list `[claude, codex]`, block list). If it parses correctly, reuse it; otherwise add a
small reader for the `harness:` block in `lib/harness.py`. Validate values (profile, runtimes, push authority enum,
no absolute or `..` paths in `plan_dir`, `workspace`, `stale.code`).
**Acceptance:** valid block returns a typed config; each invalid value returns a `block-missing` finding with the field name;
absent block returns `None` (not an error); an existing `site:` block in the same file is not disturbed.
**Verification:** `tests/test_harness_config.py`; planted defects in the test plan rows C1-C3.
**Dependencies:** none. **Files:** `lib/harness.py`, `tests/test_harness_config.py`, `tests/fixtures/harness/rforge-yaml/`.
**Scope:** S. **Output:** the reader decision is recorded in this file under "Decisions made during build".

### T2: Renderer, header hash and runtime blocks (M)

**Description:** Pure functions: `render(template, params, runtime)`, `with_header(text, template_id, version)`,
`body_sha256`, `parse_header`, `strip_blocks(text)` (the normalizer used by `runtime-drift`), placeholder detection.
Frontmatter stays first; the header is the line after the closing `---`.
**Acceptance:** render is deterministic (twice, same bytes); a hand edit changes the hash comparison result; the Codex
render has no `claude-only` text and the Claude render has no `codex-only` text; an unknown placeholder raises.
**Verification:** `tests/test_harness_render.py` (rows R1-R4).
**Dependencies:** none. **Files:** `lib/harness.py`, `tests/test_harness_render.py`. **Scope:** M.

### T3: Core templates (M)

**Description:** Write `lib/harness_templates/core/`: orchestrator skill (Phase 0 triage with the slot-sentinel stop,
Phase 1 prepare, Phase 2 implement, Phase 3 gates, Phase 4 docs and final gates, Phase 5 integrate with the stale-report
check, leak scan and push rule per runtime, data passing, `Source:`/`Verdict:` contract, staleness table from
`stale.code`, error handling, test scenarios), `implementer`, `gates`, `docs` agents, `references/tools.md`, the
`CLAUDE.md`/`AGENTS.md` pointer region (goal, entry-point directive with its reason, authority statement, change table),
and the two slot stubs (`risk-tier`). Generalized from the medfit files read in `RESEARCH-...`; no medfit-specific text.
**Acceptance:** rendering with a fixture config yields files with no `{{`, no home path, and none of the forbidden terms
(`medfit`, `lavaan`, `OpenMx`, `sem_mutate`, `tests/sim`, `check-local.sh`); each SKILL.md under 500 lines; frontmatter has
`name` and `description` (the orchestrator description opens by calling itself the entry point and carries follow-up trigger
phrases).
**Verification:** `tests/test_harness_templates.py` (rows T3a-T3c); a manual read of the rendered orchestrator against the
medfit orchestrator's phases (checklist in the PR body).
**Dependencies:** T2. **Files:** `lib/harness_templates/core/**`, `tests/test_harness_templates.py`. **Scope:** M
(many small files, one reviewable unit).

### T4: Stats templates (S)

**Description:** `lib/harness_templates/stats/`: `oracle-qa` agent and `oracle-check` slot stub, plus the orchestrator's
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

**Description:** `review(path)`: read the package, report `status: none` with the would-apply plan when no harness exists,
run `structural`, `placeholder`, `home-path`, `block-missing`; envelope, text and JSON formatters, `INCOMPLETE` and
`NOT AUDITED`, `--fail-on`, CLI `python3 -m lib.harness review`.
**Acceptance:** a never-raises contract (unreadable file becomes an `INCOMPLETE` report, not an exception); exit codes follow
`--fail-on`; nothing is written (tree hash identical before and after).
**Verification:** `tests/test_harness_review.py` rows V1-V6 and the read-only test (V0).
**Dependencies:** T1, T2. **Files:** `lib/harness.py`, `tests/test_harness_review.py`. **Scope:** M.

### T6: Drift checks (S)

**Description:** `template-drift`, `foreign`, `slot-unfilled`, `ignore-entries` over the files and the header.
**Acceptance:** each finding has the severity in SPEC 3.6; a headerless file is `foreign`/`info`, not an error.
**Verification:** rows V7-V10. **Dependencies:** T5, T3. **Files:** `lib/harness.py`, tests. **Scope:** S.

### T7: Contract checks (M)

**Description:** `contract`, `push-authority`, `runtime-drift` (using `strip_blocks`). `contract` greps the rendered stage
files and orchestrator for the structural phrases the templates promise (`Source:` before `Verdict:`, the Phase 5 stale
check, the leak scan, the triage phase, the entry-point directive).
**Acceptance:** a hand-edited orchestrator that removes the stale check is an error even when the hash header was
rewritten to match (the check reads content, not the header); a Codex copy that never asks while `codex: ask` is an error.
**Verification:** rows V11-V16. **Dependencies:** T5, T3, T4. **Files:** `lib/harness.py`, tests. **Scope:** M.

### T8: Record drift (S)

**Description:** `record-drift` from `git log --format=%h%x09%s -- <harness paths>` against the pointer's change table
(PR number or short hash present in a row), plus the plan-directory pointer (plan file missing or marked complete).
Read-only git only; a non-git directory is `INCOMPLETE`, not an error.
**Acceptance:** a commit touching `.claude/agents` with no row is a `warn`; squash-merge hashes unknown at write time are
matched by PR number in the commit subject.
**Verification:** rows V17-V18 using a temporary git repository. **Dependencies:** T5. **Files:** `lib/harness.py`, tests.
**Scope:** S.

### T9: Medfit snapshot fixture and acceptance AC1 (S)

**Description:** Copy, read-only from medfit's `origin/dev`, the harness files (`.claude/agents`, `.claude/skills`,
`.agents/skills`, the "Agent Harness" section of `CLAUDE.md`, `AGENTS.md`) into `tests/fixtures/harness/medfit-snapshot/`,
sanitized (absolute home paths replaced by `~`, no secrets; scan recorded in the PR body). Record the source commit hash.
**Acceptance:** `review --fail-on error` on the snapshot exits 0 with only `info`/`warn` findings (it is hand-written and
unmarked); the same run on the snapshot with one planted defect (row S1) exits nonzero.
**Verification:** `tests/test_harness_snapshot.py`; leak scan of the fixture. Cross-repo rule: reading medfit is allowed;
nothing is written to medfit.
**Dependencies:** T5-T7. **Files:** `tests/fixtures/harness/medfit-snapshot/**`, test. **Scope:** M (fixture size, one file of
test code).

### T10: Ecosystem mode (S)

**Description:** `--eco`: discover packages with `lib.discovery`, run `review` on each, print a table (package, status,
errors, warns, infos). One package failing to read does not stop the rest and marks the summary `INCOMPLETE`.
**Acceptance:** two-package fixture, one with a planted error: summary shows both; exit code follows the worst package.
**Verification:** rows V19-V20. **Dependencies:** T5. **Files:** `lib/harness.py`, tests. **Scope:** S.

### T11: `review` command, docs and cascade for PR A (M)

**Description:** `commands/harness/review.md` (frontmatter `arguments:`, usage, the advisory checklist of SPEC 3.7),
`docs/commands.md` section with every `--flag`, `docs/reference/harness.md` via `scripts/gen_lib_reference.py`, `mkdocs.yml`
nav, `docs/lib-modules.md`, `tests/cli/automated-tests.sh` `PUBLIC_MODULES`, `CLAUDE.md` and `AGENTS.md` lists, orchestrator
`HARNESS` row (review auto-runs), command count 46 to 47 (`version_sync.py`), CHANGELOG `[Unreleased]`, A2 re-pin
(`scripts/refresh_a2_manifest.py --rehash-only` after editing a hashed file), `test-all.sh` check count if it changes.
**Acceptance:** `bash tests/test-all.sh` passes; `_check_commands_doc.py` passes; `mkdocs build --strict` passes.
**Verification:** the Gates command set; counts in the PR. **Dependencies:** T5-T10. **Files:** about 10 doc and config files.
**Scope:** M (touches many files, each small; one cascade).

### Checkpoint 2: PR A ready
- [ ] E2E for the phase: `python3 -m lib.harness review` on `bare`, `medfit-snapshot` and a planted-defect copy, transcripts
      quoted in the PR body (rule `e2e-before-pr`).
- [ ] Gates green with counts; PR A opened into `dev`; not merged.

## Phase 3: Setup

### T12: Plan builder, no writes (M)

**Description:** `plan_setup(path, profile, runtimes, adopt)` returns `CREATE`/`UPDATE`/`EDITED`/`FOREIGN`/`SKIP` rows from
the tree and the renders, plus refusals (not an R package, dirty target path via `git status --porcelain`, render that would
contain a home path, existing harness with a different profile and no explicit flag).
**Acceptance:** the plan is a pure function of the tree; dry-run CLI output equals the plan; tree byte-identical afterwards.
**Verification:** rows P1-P8. **Dependencies:** T2, T3, T4, T6. **Files:** `lib/harness.py`, tests. **Scope:** M.

### T13: Writer (M)

**Description:** Apply a plan with `--write`: render files with headers, create `.rforge.yaml` `harness:` block if absent
(never rewrite an existing one), add `.gitignore` and `.Rbuildignore` lines idempotently, write the `CLAUDE.md` and
`AGENTS.md` pointer regions (create the file only if absent), append the change-table row (`--reason` required), then run
`review` and print its findings. Writes use a temp file and rename; a failure after the first file rolls back files written
in this run (or reports exactly which were written).
**Acceptance:** AC3, AC4 (idempotent), AC5 (EDITED untouched), AC11 (no home path).
**Verification:** rows W1-W8. **Dependencies:** T12. **Files:** `lib/harness.py`, tests. **Scope:** M.

### T14: `--new` and `--adopt` (S)

**Description:** `--new` defaults to `core` and prints the three next actions; `--adopt FILE` adds a header only when the
file equals a template render, otherwise refuses with a diff summary.
**Acceptance:** AC6.
**Verification:** rows W9-W11. **Dependencies:** T13. **Files:** `lib/harness.py`, tests. **Scope:** S.

### T15: `setup` command, docs and cascade for PR B (M)

**Description:** `commands/harness/setup.md`, `docs/commands.md` section, Command Guide `docs/guides/harness.md` (new package,
retrofit runbook, drift report reading, the probmed pilot checklist), nav, `HARNESS` row note (setup recommend-only), count
47 to 48, CHANGELOG, A2 re-pin, `CLAUDE.md`/`AGENTS.md` mirror.
**Acceptance:** same doc gates as T11.
**Verification:** Gates command set. **Dependencies:** T14. **Files:** about 8. **Scope:** M.

### T16: End-to-end and cross-tree evidence (M)

**Description:** In a temporary git repository: `setup --write --profile stats`, commit, change a tracked `R/` file, and
evaluate the rendered staleness commands with real `git` (they must identify the stale `qa.md`); `setup --write` against a
dirty target path (must refuse, tree unchanged); `review` after each step. Also a `bare` to `core` to `stats` upgrade.
**Acceptance:** AC2-AC4, AC7, AC9, AC10 pass in one scripted run whose transcript goes in the PR body.
**Verification:** `tests/test_harness_e2e.py`; the script runs under `tests/cli/automated-tests.sh`.
**Dependencies:** T13, T14. **Files:** tests only. **Scope:** S.

### Checkpoint 3: PR B ready
- [ ] E2E transcript quoted; Gates green with counts; PR B opened into `dev`; not merged.

## Phase 4: Records and handoff

### T17: Records (S)

**Description:** `.STATUS`, CHANGELOG, `CLAUDE.md` "Current state" entry in the standing style after both PRs merge; a
follow-up issue for the probmed pilot (user-started session in that repo, `stats` profile) and one for a later CI/hook drift
check (SPEC non-goal).
**Acceptance:** `scripts/version_sync.py --check` passes; issues filed only when the user asks.
**Dependencies:** both PRs merged by the user. **Scope:** S.

## Test plan (every gating check can fail)

Each row: a clean tree raises nothing; the planted defect raises exactly the named finding and nothing else new.

| Row | Check | Planted defect (one mutation of the clean tree) | Expected |
|---|---|---|---|
| C1 | config | `profile: fancy` | `block-missing` naming `profile` |
| C2 | config | `push_authority: {claude: always}` | `block-missing` naming the field |
| C3 | config | `plan_dir: /abs/path` or `../x` | `block-missing` |
| R1 | render | edit one rendered body line | stored hash mismatch detected |
| R2 | render | Codex render with a `claude-only` block left in | normalizer diff nonempty |
| R3 | render | template with `{{unknown}}` | render raises / `placeholder` |
| R4 | render | render twice | identical bytes (fails if a timestamp leaks in) |
| T3a | templates | insert `lavaan` into a template | forbidden-term test fails |
| T3b | templates | insert an absolute macOS home-directory path into a template | home-path test fails |
| T3c | templates | SKILL.md grows past 500 lines | size test fails |
| T4a | templates | `core` render includes `oracle-qa` | profile test fails |
| T4b | templates | `stats` render without the `qa.md` staleness row | table test fails |
| V0 | read-only | `review` that writes a file | tree-hash test fails |
| V1 | structural | delete an agent referenced by the orchestrator | `structural` error |
| V2 | structural | remove `description:` from a skill | `structural` error |
| V3 | placeholder | leave `{{pkg}}` in a file | `placeholder` error |
| V4 | home-path | add an absolute home path to an agent | `home-path` error |
| V5 | status none | package with no harness | `status: none`, exit 0 |
| V6 | incomplete | make one file unreadable (mode 000) | report ends `INCOMPLETE`, exit follows `--fail-on` |
| V7 | template-drift | edit a generated body | `template-drift` warn |
| V8 | foreign | add a headerless agent | `foreign` info, file untouched |
| V9 | slot | leave `TODO(rforge-harness)` in a slot | `slot-unfilled` warn |
| V10 | ignore | drop `.Rbuildignore` entry | `ignore-entries` warn |
| V11 | contract | delete the Phase 5 stale-check paragraph and re-hash the file | `contract` error (content, not header) |
| V12 | contract | reword `Verdict:` line in the implementer | `contract` error |
| V13 | contract | remove the leak-scan step | `contract` error |
| V14 | push-authority | `claude: ask` in config, `standing` text rendered | `push-authority` error |
| V15 | push-authority | Codex copy that omits the ask rule while `codex: ask` | `push-authority` error |
| V16 | runtime-drift | change one shared sentence in the `.agents` copy only | `runtime-drift` error |
| V17 | record-drift | commit touching `.claude/agents` with no table row | `record-drift` warn |
| V18 | record-drift | plan pointer names a deleted plan | `record-drift` warn |
| V19 | eco | one of two packages has an error | summary lists both, exit nonzero |
| V20 | eco | one package unreadable | summary `INCOMPLETE`, other still reported |
| S1 | snapshot | remove `Source:` text from one medfit agent | `contract` error; unmodified snapshot has none |
| P1 | plan | dirty `.claude/agents` path | setup refuses, no write |
| P2 | plan | directory with no `DESCRIPTION` | setup refuses |
| P3 | plan | config makes a render contain a home path | setup refuses |
| P4 | plan | hand-edited generated file | row `EDITED`, not `UPDATE` |
| P5 | plan | foreign file | row `FOREIGN` |
| P6 | plan | dry-run | tree hash unchanged |
| P7 | plan | second run after write | all `SKIP` |
| P8 | plan | different profile without flag | refuses with message |
| W1 | write | bare package, `core` | exact file set, ignore lines, block, review exit 0 |
| W2 | write | run twice | second run no changes |
| W3 | write | existing `.rforge.yaml` with `site:` | `site:` byte-identical |
| W4 | write | `--write` without `--reason` | refuses |
| W5 | write | existing `.gitignore` lacking the entry | line added once |
| W6 | write | write fails midway (read-only directory) | reports or rolls back; no partial silent state |
| W7 | write | EDITED file | byte-identical after |
| W8 | write | scan every written file and report | no home path |
| W9 | new | `--new` | profile `core`, three next actions printed |
| W10 | adopt | foreign file equal to a render | header added |
| W11 | adopt | foreign file that differs | refused |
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
| YAML-subset reader cannot carry the block | Low | T1 decides; own reader is the fallback |
| Cascade edits conflict between PR A and PR B | Low | PR B rebases on PR A; count and A2 re-pin repeated per PR |
| Hosted CI differs from local | Medium | `scripts/local-ci.sh` plus quoted hosted CI results before asking for merge |

## Review log

(Filled in after the Codex adversarial review of this plan; each finding is checked against the files before the plan is
changed.)

## Decisions made during build

(None yet.)
