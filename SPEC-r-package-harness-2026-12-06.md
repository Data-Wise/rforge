# SPEC: rforge agent harness for R packages

Status: revision 2 (2026-12-10), for a second Codex adversarial review. Revision 1 (2026-12-06) folded round 1 (ten Codex
findings, see the plan's Review log). Revision 2 folds ten blockers from a static re-review on 2026-12-10 (plan Review log,
round 2). Decisions: `GRILL-r-package-harness-2026-12-06.md` (D1 to D8). Research and the medfit comparison:
`RESEARCH-r-package-harness-2026-12-06.md`. No code is written by this spec.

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
- Merging a hand-edited generated file with a new template (a file is refreshed by deleting it and running `setup`).

## 2. Boundaries

Always: dry-run by default; print the full plan (create, update, skip, foreign) before any write; write only under the
package path given; US English; no absolute home paths in anything written or reported.

Ask first: any write (`--write`), `--adopt <file>`, a profile or runtime change on an existing harness (a hand edit of the
`harness:` block), setting a push authority above `ask`.

Never: overwrite a file whose hash no longer matches; write where harness paths have uncommitted changes; write
a `commands/` directory; commit or push; read or write outside the package path; grant push authority the
`.rforge.yaml` block does not state; write backup files (`.bak`, `.orig`) next to harness files, because Claude and Codex
would discover them as agents or skills.

## 3. Design

### 3.1 Rendered layout

`setup` renders these for each requested runtime. `.claude/` is the Claude Code copy and `.agents/skills/` is the
Codex copy of skills; agents are Claude-only files (Codex stage prompts are embedded in the Codex orchestrator, as in
medfit's tracked copy).

| Path | Kind | Profiles |
|---|---|---|
| `.claude/skills/<slug>-orchestrator/SKILL.md` and `references/tools.md` | generated | core, stats |
| `.claude/agents/<slug>-implementer.md`, `<slug>-gates.md`, `<slug>-docs.md` | generated | core, stats |
| `.claude/agents/<slug>-oracle-qa.md` | generated | stats |
| `.claude/skills/<slug>-risk-tier/SKILL.md` | slot (stub) | core, stats |
| `.claude/skills/<slug>-oracle-check/SKILL.md` | slot (stub) | stats |
| `.agents/skills/<same skills>` | generated or slot, rendered from the same templates | when `codex` in runtimes |
| `CLAUDE.md` and `AGENTS.md`: region between `<!-- rforge-harness:begin ... -->` and `<!-- rforge-harness:end -->` | generated region | core, stats |
| `.gitignore` entry `_agents_workspace/`; `.Rbuildignore` entries `^\.claude$`, `^\.agents$`, `^_agents_workspace$`, `^CLAUDE\.md$`, `^<plan_dir>$` (and `^AGENTS\.md$` if absent) | generated lines | core, stats |
| `.rforge.yaml` `harness:` block | parameters (created if absent, never rewritten) | core, stats |

`<slug>` is the `Package:` field of `DESCRIPTION` lowercased, with every run of characters outside `[a-z0-9]` replaced by
one `-` and leading and trailing `-` removed (`RMediation` gives `rmediation`, `data.table` gives `data-table`). If the
slug is empty or longer than 40 characters, `setup` refuses and `review` reports a `structural` error. Skill and agent
`name:` fields equal the file or directory name.

### 3.2 Headers and the update rule

Each harness file carries one header line. Three kinds exist.

**Generated file.** The header is one line directly after the closing frontmatter `---` (frontmatter stays first):

`<!-- rforge-harness: kind=generated template=<id> version=<n> body-sha256=<hex> -->`

`body-sha256` is the SHA-256 of the entire file, line endings normalized to LF, in which only the 64 hex digits of this
header's own `body-sha256` value are replaced by 64 zeros. Every other byte counts, so an edit to the frontmatter
(`description:`), to `template=`, or to `version=` is a hand edit. `setup` rewrites a generated file only if the stored hash
equals the hash of the current file computed this way; otherwise it reports `EDITED` with a 2-way diff (current file against
the new render) and leaves the file. There is no 3-way diff because old template versions are not shipped. To take a new
template over a hand-edited file, delete the file and run `setup`.

**Slot file** (package-specific prose that setup never overwrites once it exists):

`<!-- rforge-harness: kind=slot template=<id> version=<n> -->`

A slot has no hash. `setup` creates a missing slot from its stub and reports an existing slot as `KEPT`. Slots are never
`EDITED`, are excluded from `template-drift` and `runtime-drift`, and a filled slot is not an error. A file in a target path
with no header is `FOREIGN`: untouched and listed.

**Pointer region** in `CLAUDE.md` and `AGENTS.md`. A hand-edited file holds the region, so the whole-file hash does not apply:

```
<!-- rforge-harness:begin template=<id> version=<n> region-sha256=<hex> -->
... generated text ...
<!-- rforge-harness:table:begin -->
| Date | Change | Target | Reason |
| ... rows appended by setup or by hand ... |
<!-- rforge-harness:table:end -->
... generated text ...
<!-- rforge-harness:end -->
```

`region-sha256` is the SHA-256, LF-normalized, of every line strictly between the `begin` and `end` marker lines, excluding
the lines strictly between the two `table` marker lines (the table markers themselves are hashed). Adding a row therefore
does not change the hash; editing the generated text does. Exactly one `begin` and one matching `end` per file, in order,
with the table markers inside, is required: any other arrangement (missing, duplicated, nested, unordered) is a
`structural` error in `review` and a refusal in `setup`. `setup` rewrites a region only when its stored hash matches, and
preserves the table content verbatim across the rewrite; otherwise the region is `EDITED` (2-way diff, untouched). A file
with no `begin` marker gets a region appended at the end (the file is created only if absent), except when it already has a
heading containing `Agent Harness` (case-insensitive): that is a legacy pointer section, reported `FOREIGN` and left alone.

Codex reads `AGENTS.md` whole (one file per directory, merged root to working directory, 32 KiB combined cap), so the
markers are inert text there; `agents-size` (3.6) warns when `AGENTS.md` approaches the cap.

### 3.3 Runtime blocks

Templates mark runtime-specific text with `<!-- claude-only:start -->` ... `<!-- claude-only:end -->` and
`<!-- codex-only:start -->` ... `<!-- codex-only:end -->` (the grammar medfit's Codex copy already uses); unmarked text is
shared. Rendering removes the other runtime's blocks and keeps the markers around the retained ones. Two separate
checks use them: `runtime-block` (a copy contains only its own runtime's blocks, markers are balanced and not nested)
and `runtime-drift` (normalize a Claude/Codex pair of generated files by deleting all marked blocks, the `description:` value
(it may span several lines) and the header line, collapsing runs of blank lines, then diff; expect no output). This is
medfit's D-D policy made mechanical. Slot pairs are excluded from `runtime-drift` because their content is package prose;
`slot-drift` (3.6) compares them as a warning only.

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
matching `Source:` and a clean leak scan; ask before merge).

**Reader (decided).** `discovery`'s reader handles only a `manifest:` path and one block list, so `lib/harness.py` ships
its own strict reader for the `harness:` block. Subset: top-level key `harness:` at column 0; two-space indented maps;
scalars bare or double-quoted; flow lists of scalars; block lists. It rejects tabs, anchors and aliases, YAML tags,
duplicate keys, a byte-order mark, multi-line scalars, and any value containing `{{`, `<!--`, `-->`, a newline or a control
character (those values are rendered into agent prompts). All other top-level keys (`site:`, `docs:`, `manifest:`) are
skipped as opaque indented text and never rewritten. Unsupported syntax inside the `harness:` block is a `block-missing`
error, never a silent skip. When PyYAML is installed, tests cross-check the reader against it on every valid fixture.

**Precedence.** An existing block wins; flags only fill gaps. A `--profile` or `--runtimes` flag that disagrees with the
block makes `setup` refuse and name the block. A profile or runtime change is a hand edit of the block followed by
`setup --write`, which then creates the added files; files of a profile no longer requested are reported `ORPHAN` and left.

### 3.5 Contract rendered into the generated files

Taken from the medfit orchestrator and generalized:

- Stage reports are files in `<workspace>/<task>/{implementer,qa,gates,docs}.md`; the last two lines are
  `Source: <git sha>` then `Verdict: PASS` or `Verdict: FAIL`; a missing, duplicated or reworded line is a failed stage.
- A staleness table per report is generated from `stale.code`; `ignore_roxygen_lines` controls whether `#'` lines count.
- Phase 0 triage answers trivia directly and stops; Phase 5 refuses a stale PASS; every stage is required (fail closed);
  retry once; never merge; a leak scan of the diff and PR body precedes any push (secrets, absolute home paths, emails,
  literal destructive git text).
- The orchestrator stops at Phase 0 while a slot named in its own slot list (the explicit paths of the slot files, not a
  search of the tree) still contains the sentinel `TODO(rforge-harness)`; the sentinel appears in the orchestrator text only
  inside the instruction that names it, which the check excludes. Fail closed on an unfilled package slot.
- The `stats` oracle-qa agent refuses `Verdict: PASS` unless the oracle-check slot declares at least one check.
- Entry-point directive in the pointer region: advisory, with its reason, limited to plan-task and code work.
- Rendered text is markdownlint-clean (the user's hooks auto-fix MD031/MD032, which would turn a generated file into a hand
  edit); a template test lints every render.

### 3.6 Review checks (`lib/harness.py review`)

Each finding has `id`, `severity` (`error`, `warn`, `info`), `path`, `message`.

**Mode is one harness-level state.** `legacy` means no file in the harness paths has any rforge header, there is no
`harness:` block and no `begin` marker (medfit today). Anything else is `headered`. Mode is computed once per package; a
file whose header was deleted from a headered harness does not become legacy. It is `foreign` (info) and its content is
still checked at headered severity.

| id | Headered | Legacy | What it checks |
|---|---|---|---|
| `structural` | error | error | agent/skill frontmatter has `name` and `description`; names match file names; the orchestrator references only existing agents and skills; no `commands/` directory in the harness; pointer markers well formed (3.2); slug valid |
| `placeholder` | error | error | no unsubstituted `{{rforge:NAME}}` token and no unresolved template path in a written file (other `{{x}}` text, such as rlang curly-curly, is not a placeholder) |
| `home-path` | error | warn | no absolute home path in any harness file or the pointer region |
| `template-drift` | warn | skipped | stored hash differs from the file (hand edit), or `version=` is behind rforge's shipped version |
| `foreign` | info | info | a file in target paths with no header |
| `record-drift` | warn | skipped (info `legacy-harness`) | the pointer's change table lacks a row for a first-parent commit on `base_branch` (when `base_branch` is missing, report `info` and use `HEAD`) that touched harness paths (the files in 3.1; the workspace directory is excluded), excluding commits that touch only the pointer files; matched by PR number (whole-token match, `#123` or `(#123)`) in the subject or by short hash, one row per PR or squash commit; the plan-directory pointer names a plan file that does not exist or whose first heading line contains `Status: complete`. A shallow clone, a non-git directory, or untracked or ignored harness paths make the check `incomplete`, never clean |
| `runtime-drift` | error | warn | normalized `.claude` and `.agents` generated pairs differ outside the allowed blocks (3.3); slots excluded |
| `slot-drift` | warn | skipped | normalized `.claude` and `.agents` slot copies differ |
| `contract` | error | warn | strict sentence set for headered, loose keyword set for legacy (below) |
| `push-authority` | error | skipped | the rendered push rule per runtime disagrees with `harness.push_authority` (for example a Codex copy that never asks while `codex: ask`) |
| `slot-unfilled` | warn | warn | a slot file still has `TODO(rforge-harness)` |
| `ignore-entries` | warn | warn | `.gitignore` or `.Rbuildignore` entries missing |
| `block-missing` | error | info (`legacy-harness`) | block validity: unknown profile, unknown runtime, bad enum, a path that escapes the package, unsupported syntax (3.4) |
| `runtime-block` | error | error | a runtime copy holds the other runtime's block, or markers are unbalanced or nested |
| `agents-size` | warn | warn | `AGENTS.md` larger than 24 KiB (Codex's combined cap is 32 KiB) |

**`contract` is tamper-evidence, not semantics.** Headered files are checked against a canonical sentence set shipped with
the templates: each named section (heading) of a stage file or the orchestrator must contain each of its canonical
sentences verbatim, exactly once, outside code fences and HTML comments. The set covers the `Source:`/`Verdict:` lines, the
Phase 5 stale check, the leak scan, the triage phase, the entry-point directive and the `stats` oracle rule. No negation
parsing is attempted: a negated, reworded, duplicated, commented-out or deleted sentence no longer matches, so it is an
error. Legacy files use a loose set: per section, case-insensitive presence of fixed keywords (for example `stale` with
`Source:`, `leak`, `triage`), which medfit's own text can satisfy. Meaning stays in the advisory checklist (3.7).

A package with no harness is not an error: `review` reports `kind: harness`, `status: none` and names `setup` as the next
step (the full plan is `setup`'s output). If a required file cannot be read, the text report ends `INCOMPLETE` (never "no
findings"); if nothing was inspected, `NOT AUDITED`. **Exit code** copies `docaudit.exit_code`: `--fail-on none` always
exits 0; for `warn` and `error`, `INCOMPLETE` or `NOT AUDITED` exits 2 before severity is compared, otherwise exit 1 when the
highest severity reaches the threshold; `status: none` exits 0. `--eco` runs the review over the packages discovery finds
under the path (read-only, one envelope each plus a summary table). `review` never follows a symlink outside the package.

### 3.7 Advisory checklist (not gating)

The command body carries a short checklist the reviewing agent answers with evidence and labels `advisory`:
should-trigger and should-not-trigger prompts for each skill description (including near misses owned by other
skills), whether any slot text is placeholder prose, whether the verification tier a docs-only change would receive
is weaker than the harness's own final-gates contract (medfit F11), and whether a deleted sentinel hides a filler slot.
These never change the exit code.

### 3.8 Setup behavior

`setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--reason TEXT] [--write] [--format text|json]`

1. Read `DESCRIPTION` (must exist) and `.rforge.yaml`; resolve parameters (3.4 precedence).
2. Refuse (nonzero, no writes) if the path is not an R package, if rendering would write a `home-path`, if a target
   resolves (after `realpath`) outside the package or is a symlink, if a pointer file has malformed markers, if a flag
   disagrees with the block, or if a target path is dirty or ignored-but-present (`git status --porcelain --ignored` on
   those paths) with content that differs from what setup would write. A dirty target identical to the planned content
   is `SKIP`, so a second run after an uncommitted first run is idempotent. In a non-git directory the dirtiness check is
   skipped and the plan says so. When `path` is not the git toplevel, setup warns that Claude Code and Codex discover
   harness files from the working directory up to the repository root. Containment and dirtiness are re-checked
   immediately before each write (best effort, not atomic).
3. Build the plan: `CREATE`, `UPDATE` (hash matches), `EDITED` (hash differs, reported only), `FOREIGN`, `KEPT` (slot),
   `ORPHAN`, `SKIP` (identical). `--new` defaults the profile to `core` and prints the three things a person must do next:
   fill the slots, review the `.rforge.yaml` block, commit.
4. Without `--write`, print the plan and stop. With `--write`, apply it; append one row to the pointer's change table
   (`Date | Change | Target | Reason`) only when the plan has at least one `CREATE` or `UPDATE` (`--reason` is required
   then, including on the first run); then run `review` on the result and report its findings (expected: `slot-unfilled`
   warnings only). A write that fails midway stops, deletes nothing, and reports exactly which files were written.
5. `--adopt FILE` adds a generated header to one foreign file whose content equals a template render, otherwise refuses.
6. Idempotent: a second `setup --write` reports all `SKIP` or `KEPT`.

### 3.9 Wiring inside rforge

`agents/orchestrator.md` gains a `HARNESS` intent row: `review` auto-runs (read-only); `setup` is recommend-only.
Docs: `docs/reference/harness.md` (generated), `docs/guides/harness.md`, `docs/commands.md` sections for both commands,
`mkdocs.yml` nav, `docs/lib-modules.md`, `scripts/gen_lib_reference.py` `MODULES`, `tests/cli/automated-tests.sh`
`PUBLIC_MODULES`, the module and command lists in `CLAUDE.md` and `AGENTS.md`, the command count through
`version_sync.py` (47 to 48 with PR A, 48 to 49 with PR B), the literal `assert commands == N` in `tests/a2/test_docs.py`,
CHANGELOG `[Unreleased]`, and the A2 hash re-pin. Release: both PRs merge into `dev`, then one minor release (v2.28.0,
49 commands).

## 4. Acceptance criteria (feature level)

1. `review` on a path with no harness returns `status: none` and exits 0; on the medfit snapshot (legacy: no block, no
   headers, no region markers, `codex-only:start/end` markers) returns no `error` finding, and a planted contract defect adds a
   `contract` finding that the clean snapshot lacks.
2. `setup` dry-run writes nothing (tree byte-identical afterwards) and prints the plan.
3. `setup --write --reason <text> --profile core` on a bare package fixture creates exactly the `core` files, ignore lines and
   block, and an immediate `review --fail-on error` exits 0.
4. A second `setup --write`, committed or not, makes no change and appends no history row.
5. A hand-edited generated file (including its `description:`, `template=` or `version=`) is reported `EDITED` and left
   byte-identical; `review` reports `template-drift`. Adding a change-table row does not change the region hash; editing
   region text does.
6. A foreign file is never modified by `setup`; `--adopt` on a non-matching file refuses. A filled slot stays `KEPT`.
7. `setup` refuses on a differing dirty or ignored target, on a symlink or path escaping the package, on a flag that
   disagrees with the block, on malformed pointer markers, and on a render that would contain a home path.
8. Every gating check in 3.6 fails a test when its defect is planted (the expected finding set is asserted in full), and
   passes on the clean render. Deleting one header from a headered harness leaves `contract` an error.
9. `.claude` and `.agents` generated copies of a rendered package differ only inside marked blocks, the `description:` value
   and the header line; slot copies are exempt from `runtime-drift`.
10. `push_authority` defaults to `ask`; `standing` renders the medfit rule; a mismatch is a `push-authority` error.
11. No file written by `setup`, and no report, contains an absolute home path (scanned on all fixtures).
12. `--fail-on warn` or `error` exits 2 on an `INCOMPLETE` or `NOT AUDITED` report; `--fail-on none` exits 0.
13. The `harness:` reader accepts every fixture PyYAML accepts in the supported subset and rejects tabs, anchors,
    duplicate keys and values containing `{{`, `<!--`, `-->` or a newline.
14. `test-all.sh`, the pytest suite (including A2) and the docs build pass in the PR's tree with counts quoted.

## 5. Test strategy

Fixtures under `tests/fixtures/harness/`: `bare` (a package with `DESCRIPTION` only), `medfit-snapshot` (a sanitized
copy of the medfit harness files: no absolute paths, no secrets, package text otherwise unchanged), and rendered
`core` and `stats` trees produced by `setup` during the test. A planted defect is a one-line mutation of a clean tree,
applied by the test, that must raise exactly the named finding; the clean tree must raise none. The plan lists each
check with its mutation. End to end: render into a temporary git repository, run the rendered staleness commands through
a real `git` sequence (commit, change a tracked `R/` file, confirm the stale report is identified), and run `--write`
against a repository whose harness path is dirty. Because the snapshot is sanitized, a recorded spike runs `review`
on an unsanitized read-only copy of medfit's harness files (kept outside the repository) to show what a real legacy
review reports before the legacy severities are frozen.

## 6. Carried items and open questions

Decided in revision 2: hash plus a 2-way diff, no merge (Q1); a second strict reader (Q2); `.agents/skills` is the Codex
discovery path and `AGENTS.md` is read whole, regions are inert text (Q3, verified against current Codex documentation by
the 2026-12-10 re-review; the plan records the source); the oracle stub risk is handled by the Phase 0 stop plus the
oracle-qa refusal (Q4); one release, v2.28.0 with 49 commands (Q5).

Still open for the second Codex review:

1. Is the region-hash rule (3.2) implementable with a Markdown tool that reflows or re-indents a file, and does the table
   exclusion leave a way to hide edits (for example inside the table markers)?
2. Does classifying legacy as one harness-level state leave a path where deleting every header of a headered harness
   downgrades findings (a harness with a `harness:` block but no headers)?
3. Is exact-once verbatim matching of canonical sentences robust to a template edit in a later version (the stored
   `version=` against the shipped sentence set)?
4. Which Claude and Codex name-format limits apply to the slug (not confirmed against current documentation)?
5. Should `record-drift` treat the initial `setup` commit as owed a row, given that setup itself appends the first row?
6. `AGENTS.md` is often a symlink to `CLAUDE.md`: is "never follow a symlink outside the package" enough, and what does
   `setup` do when both pointer files are the same file?
