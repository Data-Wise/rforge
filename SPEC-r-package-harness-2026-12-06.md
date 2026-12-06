# SPEC: rforge agent harness for R packages

Status: draft for adversarial review (2026-12-06). Decisions: `GRILL-r-package-harness-2026-12-06.md` (D1 to D8).
Research and the medfit comparison: `RESEARCH-r-package-harness-2026-12-06.md`. No code is written by this spec.

## 1. Objective

Give rforge two commands that review and implement an agent harness (agents, skills, an orchestrator, a pointer in
`CLAUDE.md` and `AGENTS.md`) for any R package, new or existing, for Claude Code and Codex, so that the lessons of the
medfit harness (PRs #618-#621) apply to every package without copying medfit text into packages where it is false.

| Command | Role | Writes |
|---|---|---|
| `/rforge:harness:review [path]` | Read-only audit of a package's harness; drift and gap report | nothing |
| `/rforge:harness:setup [path]` | Plan and, with `--write`, apply a harness; the only writer | files inside `path` only; never commits or pushes |

Backed by a new public module `lib/harness.py` (`python3 -m lib.harness review|setup`) and shipped templates under
`lib/harness_templates/`.

### Success looks like

- A new package gets a working `core` harness in one command and `review` reports it clean.
- An existing package (for example probmed) gets a `stats` harness without losing a file it already had.
- A later `review` names every divergence: a hand-edited generated file, a stale record, a Claude/Codex mismatch,
  an unfilled package slot, a missing ignore entry.
- Every gating check has a test that fails when its defect is planted.

### Non-goals

- Website generation, CI files, hooks, schedules, or scripts inside the target package.
- Editing medfit or any other package repository from rforge's own development (they are fixtures and pilots only).
- Committing, pushing, branching, or opening a PR in the target repo.
- Porting rforge commands to Codex (the `openai/` adapter keeps its own scope).
- Auto-adopting existing hand-written agents or fixing foreign files.
- Judging harness quality by LLM inside the exit code.

## 2. Boundaries

Always: dry-run by default; print the full plan (create, update, skip, foreign) before any write; write only under the
package path given; US English; no absolute home paths in anything written or reported.

Ask first: any write (`--write`), `--adopt <file>`, a profile or runtime change on an existing harness, setting a push
authority above `ask`.

Never: overwrite a file whose hash header no longer matches; write where harness paths have uncommitted changes; write
a `commands/` directory; commit or push; read or write outside the package path; grant push authority the
`.rforge.yaml` block does not state.

## 3. Design

### 3.1 Rendered layout

`setup` renders these for each requested runtime. `.claude/` is the Claude Code copy and `.agents/skills/` is the
Codex copy of skills; agents are Claude-only files (Codex stage prompts are embedded in the Codex orchestrator, as in
medfit's tracked copy).

| Path | Kind | Profiles |
|---|---|---|
| `.claude/skills/<pkg>-orchestrator/SKILL.md` and `references/tools.md` | generated | core, stats |
| `.claude/agents/<pkg>-implementer.md`, `<pkg>-gates.md`, `<pkg>-docs.md` | generated | core, stats |
| `.claude/agents/<pkg>-oracle-qa.md` | generated | stats |
| `.claude/skills/<pkg>-risk-tier/SKILL.md` | slot (stub) | core, stats |
| `.claude/skills/<pkg>-oracle-check/SKILL.md` | slot (stub) | stats |
| `.agents/skills/<same skills>` | generated or slot, rendered from the same templates | when `codex` in runtimes |
| `CLAUDE.md` and `AGENTS.md`: region between `<!-- rforge-harness:begin -->` and `<!-- rforge-harness:end -->` | generated region | core, stats |
| `.gitignore` entry `_agents_workspace/`; `.Rbuildignore` entries `^\.claude$`, `^\.agents$`, `^_agents_workspace$` (and `^AGENTS\.md$` if absent) | generated lines | core, stats |
| `.rforge.yaml` `harness:` block | parameters (created if absent, never rewritten) | core, stats |

Skill and agent file names carry the package name read from `DESCRIPTION` (`Package:`).

### 3.2 Generated-file header and the update rule

Every generated file has, directly after its closing frontmatter `---` (frontmatter stays first), one line:

`<!-- rforge-harness: template=<id> version=<n> body-sha256=<hex> -->`

`body-sha256` is the SHA-256 of the entire file with that one header line removed and line endings normalized to LF,
so an edit to the frontmatter (for example `description:`) counts as a hand edit. Update rule: `setup` rewrites a generated file only if the stored
hash equals the hash of the current body (no hand edit anywhere in the file); otherwise it reports `EDITED` with a 3-way diff
(last-template render, current file, new render) and leaves the file. A file in a target path with no header is
`FOREIGN`: untouched and listed.

### 3.3 Runtime blocks

Templates mark runtime-specific text with `<!-- claude-only:start -->` ... `<!-- claude-only:end -->` and
`<!-- codex-only:start -->` ... `<!-- codex-only:end -->` (the grammar medfit's Codex copy already uses); unmarked text is
shared. Rendering removes the other runtime's blocks and keeps the markers around the retained ones. Two separate
checks use them: `runtime-block` (a copy contains only its own runtime's blocks, markers are balanced and not nested)
and `runtime-drift` (normalize a Claude/Codex pair by deleting all marked blocks, the `description:` line and the
generated header line, then diff; expect no output). This is medfit's D-D policy made mechanical.

### 3.4 `.rforge.yaml` `harness:` block

```yaml
harness:
  profile: core            # core | stats
  runtimes: [claude, codex]
  base_branch: dev
  plan_dir: planning
  workspace: _agents_workspace
  commands:
    test: "Rscript -e 'devtools::test()'"
    check: "R CMD check --as-cran <tarball>"
    lint: "Rscript -e 'lintr::lint_package()'"
  stale:
    code: [R/, src/, data/, tests/, DESCRIPTION, NAMESPACE]
    ignore_roxygen_lines: true
  push_authority:
    claude: ask            # ask | standing
    codex: ask
```

Defaults are written by `setup`; `push_authority` defaults to `ask` for every runtime. `standing` is rendered as the
medfit rule (push the branch the orchestrator created and open the PR after every required report passes with a
matching `Source:` and a clean leak scan; ask before merge). The existing `.rforge.yaml` reader is a YAML subset
(`discovery`): the block must parse with it, or `lib/harness.py` ships its own reader for this block (decided in T1).

### 3.5 Contract rendered into the generated files

Taken from the medfit orchestrator and generalized:

- Stage reports are files in `<workspace>/<task>/{implementer,qa,gates,docs}.md`; the last two lines are
  `Source: <git sha>` then `Verdict: PASS` or `Verdict: FAIL`; a missing, duplicated or reworded line is a failed stage.
- A staleness table per report is generated from `stale.code`; `ignore_roxygen_lines` controls whether `#'` lines count.
- Phase 0 triage answers trivia directly and stops; Phase 5 refuses a stale PASS; every stage is required (fail closed);
  retry once; never merge; a leak scan of the diff and PR body precedes any push (secrets, absolute home paths, emails,
  literal destructive git text).
- The orchestrator stops at Phase 0 while a slot still contains the sentinel `TODO(rforge-harness)` (fail closed on an
  unfilled package slot).
- Entry-point directive in the pointer region: advisory, with its reason, limited to plan-task and code work.

### 3.6 Review checks (`lib/harness.py review`)

Each finding has `id`, `severity` (`error`, `warn`, `info`), `path`, `message`. Checks:

| id | Severity | What it checks |
|---|---|---|
| `structural` | error | agent/skill frontmatter has `name` and `description`; names match file names; the orchestrator references only existing agents and skills; no `commands/` directory in the harness |
| `placeholder` | error | no unsubstituted `{{...}}` token and no unresolved template path in a written file |
| `home-path` | error | no absolute home path in any harness file or the pointer region |
| `template-drift` | warn (info when the file has no header) | stored hash differs from the body (hand edit), or template version is behind rforge's |
| `foreign` | info | a file in target paths with no header |
| `record-drift` | warn | the pointer's change table lacks a row for a first-parent commit on `base_branch` (fall back to `HEAD`) that touched harness paths, excluding commits that touch only the pointer files; matched by PR number in the subject or by short hash, one row per PR or squash commit; the plan-directory pointer names a plan that does not exist or is marked complete |
| `runtime-drift` | error | normalized `.claude` and `.agents` skill pairs differ outside the allowed blocks |
| `contract` | error (`warn` on a headerless legacy file) | each named section (heading) of a stage file or the orchestrator contains the promised text outside code fences and HTML comments and not negated; a stage file lacks the `Source:`/`Verdict:` text, or the orchestrator lacks the Phase 5 stale check, the leak scan, the triage phase or the entry-point directive |
| `push-authority` | error | the rendered push rule per runtime disagrees with `harness.push_authority` (for example a Codex copy that never asks while `codex: ask`) |
| `slot-unfilled` | warn | a slot file still has `TODO(rforge-harness)` |
| `ignore-entries` | warn | `.gitignore` or `.Rbuildignore` entries missing |
| `block-missing` | error when any generated file (one with a header) exists or the block is present but invalid (unknown profile, unknown runtime, bad enum, path escaping the package); `info` (`legacy-harness`) when a harness exists with no header and no block | block validity |
| `runtime-block` | error | a runtime copy holds the other runtime's block, or markers are unbalanced or nested |

A package with no harness is not an error: `review` reports `kind: harness`, `status: none` and names `setup` as the next
step (the full plan is `setup`'s output). A hand-written harness with no headers and no block (medfit today) is *legacy*:
`block-missing` is `info`, `push-authority` is skipped, `contract` findings are `warn`, template findings are `info`. If a required file cannot be read, the text report ends `INCOMPLETE` (never "no findings"); if nothing was
inspected, `NOT AUDITED`. `--fail-on` (none, warn or error) sets the exit code; `--eco` runs the review over the packages
discovery finds under the path (read-only, one envelope each plus a summary table).

### 3.7 Advisory checklist (not gating)

The command body carries a short checklist the reviewing agent answers with evidence and labels `advisory`:
should-trigger and should-not-trigger prompts for each skill description (including near misses owned by other
skills), whether any slot text is placeholder prose, and whether the verification tier a docs-only change would receive
is weaker than the harness's own final-gates contract (medfit F11). These never change the exit code.

### 3.8 Setup behavior

`setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--reason TEXT] [--write] [--format text|json]`

1. Read `DESCRIPTION` (must exist) and `.rforge.yaml`; resolve parameters (an existing block wins, flags fill gaps).
2. Refuse (nonzero, no writes) if the path is not an R package, if rendering would write a `home-path`, if a target
   resolves (after `realpath`) outside the package or is a symlink, or if a target path is dirty or ignored-but-present
   (`git status --porcelain --ignored` on those paths) with content that differs from what setup would write. A dirty
   target identical to the planned content is `SKIP`, so a second run after an uncommitted first run is idempotent.
   Containment and dirtiness are re-checked immediately before each write.
3. Build the plan: `CREATE`, `UPDATE` (hash matches), `EDITED` (hash differs, reported only), `FOREIGN`, `SKIP`
   (identical). `--new` defaults the profile to `core` and prints the three things a person must do next: fill the
   slots, review the `.rforge.yaml` block, commit.
4. Without `--write`, print the plan and stop. With `--write`, apply it; append one row to the pointer's change table
   (`Date | Change | Target | Reason`) only when the plan has at least one `CREATE` or `UPDATE` (`--reason` is required
   then); then run `review` on the result and report its findings (expected: `slot-unfilled` warnings only).
5. `--adopt FILE` adds a header to one foreign file whose content equals a template render, otherwise refuses.
6. Idempotent: a second `setup --write` reports all `SKIP`.

### 3.9 Wiring inside rforge

`agents/orchestrator.md` gains a `HARNESS` intent row: `review` auto-runs (read-only); `setup` is recommend-only.
Docs: `docs/reference/harness.md` (generated), `docs/guides/harness.md`, `docs/commands.md` sections for both commands,
`mkdocs.yml` nav, `docs/lib-modules.md`, the module and command lists in `CLAUDE.md` and `AGENTS.md`, the command count
(46 to 48) through `version_sync.py`, CHANGELOG `[Unreleased]`, and the A2 hash re-pin.

## 4. Acceptance criteria (feature level)

1. `review` on a path with no harness returns `status: none` and exits 0; on the medfit snapshot (legacy: no block, no
   headers, `codex-only:start/end` markers) returns no `error` finding, and a planted contract defect adds a `contract`
   finding that the clean snapshot lacks.
2. `setup` dry-run writes nothing (tree byte-identical afterwards) and prints the plan.
3. `setup --write --profile core` on a bare package fixture creates exactly the `core` files, ignore lines and block, and
   an immediate `review --fail-on error` exits 0.
4. A second `setup --write`, committed or not, makes no change and appends no history row.
5. A hand-edited generated file is reported `EDITED` and left byte-identical; `review` reports `template-drift`.
6. A foreign file is never modified by `setup`; `--adopt` on a non-matching file refuses.
7. `setup` refuses on a differing dirty or ignored target, on a symlink or path escaping the package, and on a render that
   would contain a home path.
8. Every gating check in 3.6 fails a test when its defect is planted (the expected finding set is asserted in full), and
   passes on the clean render.
9. `.claude` and `.agents` copies of a rendered package differ only inside marked blocks and the `description:` line.
10. `push_authority` defaults to `ask`; `standing` renders the medfit rule; a mismatch is a `push-authority` error.
11. No file written by `setup`, and no report, contains an absolute home path (scanned on all fixtures).
12. `test-all.sh`, the pytest suite (including A2) and the docs build pass in the PR's tree with counts quoted.

## 5. Test strategy

Fixtures under `tests/fixtures/harness/`: `bare` (a package with `DESCRIPTION` only), `medfit-snapshot` (a sanitized
copy of the medfit harness files: no absolute paths, no secrets, package text otherwise unchanged), and rendered
`core` and `stats` trees produced by `setup` during the test. A planted defect is a one-line mutation of a clean tree,
applied by the test, that must raise exactly the named finding; the clean tree must raise none. The plan lists each
check with its mutation. End to end: render into a temporary git repository, run the rendered staleness commands through
a real `git` sequence (commit, change a tracked `R/` file, confirm the stale report is identified), and run `--write`
against a repository whose harness path is dirty.

## 6. Open questions for adversarial review

1. Does a hash header plus a reported 3-way diff suffice for hand-edited generated files, or should setup offer a merge?
2. Can the `.rforge.yaml` YAML-subset reader carry the nested `harness:` block, or is a second reader cleaner?
3. Is `.agents/skills` still the Codex discovery path, and do Codex runs read `AGENTS.md` regions?
4. Does a `stats` oracle-slot stub risk a package running with an empty oracle (mitigated by the Phase 0 sentinel stop)?
5. Release shape: one minor release (v2.26.0, 48 commands) or review first, setup later?
