# SPEC: rforge agent harness for R packages

Status: revision 4 (2026-12-10), scope cut for v1. Revision 1 (2026-12-06) folded round 1 (ten Codex
findings, see the plan's Review log). Revision 2 folded ten blockers from a static re-review on 2026-12-10 (round 2).
Revision 3 folded nine findings from a Codex review of revision 2 (round 3). Revision 4 folds a Codex review of revision 3
(round 4) by cutting scope: automatic history rows, historical contract manifests and bootstrap reconciliation are deferred
(section 7), and the remaining findings are fixed. Decisions: `GRILL-r-package-harness-2026-12-06.md` (D1 to D8). Research and the medfit comparison:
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
- Writing or checking a change history: `setup` never appends change-table rows, `review` has no `record-drift` check, and there
  is no `--reason` flag (section 7).
- Verifying a file against an older template version's contract (section 7).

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
`name:` fields equal the file or directory name. The 40-character limit is rforge's own (the Agent Skills standard allows 64
and Claude agent names 256); skill name equals directory name by the standard, agent `name:` equals file name by rforge
convention.

### 3.2 Headers, ownership and the update rule

**Header location, one per file type.** A file with frontmatter (agents, `SKILL.md`): the header is the single line directly
after the closing `---`. A file without frontmatter (`references/tools.md`): the header is line 1. Exactly one header per
file. A byte-order mark, a duplicate header, a header at another position, or a malformed field is a `header-invalid` error
(3.6). `.gitignore` and `.Rbuildignore` lines are checked by presence and carry no header.

**Generated file:**

`<!-- rforge-harness: kind=generated template=<id> version=<n> body-sha256=<hex> -->`

`body-sha256` is the SHA-256 of the file text after CRLF is normalized to LF (the presence or absence of the final newline is
kept), with only the 64 lowercase hex digits of the header's own `body-sha256` value replaced by 64 zeros (the match must be
exact and unique). Every other byte counts, so an edit to the frontmatter, to `template=`, or to `version=` is a hand edit,
and a file whose line endings were converted to CRLF still verifies. `setup` always writes LF. `setup` rewrites a generated
file only if the stored hash equals the hash of the current file computed this way; otherwise it reports `EDITED` with a
2-way diff (current file against the new render) and leaves the file. There is no 3-way diff because old template versions
are not shipped. To take a new template over a hand-edited file, delete the file and run `setup`.

**Slot file** (package-specific prose that setup never overwrites once it exists):

`<!-- rforge-harness: kind=slot template=<id> version=<n> -->`

A slot has no hash. `setup` creates a missing slot from its stub and reports an existing slot as `KEPT`. Slots are never
`EDITED`, are excluded from `template-drift` and `runtime-drift`, and a filled slot is not an error.

**Expected ownership.** For a profile, the runtimes and the slug, the templates ship a manifest of expected paths, each with
its expected `kind` and `template` id. A file at an expected path whose header is missing, duplicated, malformed, of the
wrong `kind`, or of the wrong `template` id is `header-invalid` (error in headered mode); a swap of `kind` therefore cannot
change which checks apply. A file in a harness path that is not in the manifest and has no header is `FOREIGN`: untouched
and listed (info). Removing every ownership signal (no header, no block, no marker) is indistinguishable from a legacy
harness, so `review --expect core|stats` asserts that a harness of that profile must be present: the block's profile must equal the one given, every manifest path must exist with a
valid header (`artifact-missing`, `header-invalid`), and a `legacy` or `none` result is a `block-missing` error. `--expect` makes
`--fail-on error` the default; `--fail-on none` stays available as an explicit diagnostic override.

**Pointer region** in `CLAUDE.md` and `AGENTS.md`. A hand-edited file holds the region, so the whole-file hash does not apply:

```
<!-- rforge-harness:begin template=<id> version=<n> region-sha256=<hex> -->
... generated text ...
<!-- rforge-harness:table:begin -->
Change history, maintained by hand. rforge never parses or writes this text.
<!-- rforge-harness:table:end -->
... generated text ...
<!-- rforge-harness:end -->
```

`region-sha256` is the SHA-256 of the text from the first character of the `begin` line through the last character of the
`end` line (its line terminator excluded), after CRLF is normalized to LF, with the 64 hex digits of the `begin` marker's
own `region-sha256` value replaced by 64 zeros and the lines strictly between the two `table` markers removed. The marker
metadata (`template=`, `version=`) and the table markers are covered. The table interior is opaque free text: it is never
parsed, validated or written by rforge, `setup` preserves it byte for byte across a region rewrite, and no check reads it.
Whitespace changes outside the table, for example a formatter reflow of the generated text, make the region `EDITED` and are
never auto-fixed; the remedy is to delete the region and run `setup`. Exactly one `begin` and one matching `end` per file, in
order, with the two table markers inside, is required; any other arrangement (missing, duplicated, nested, unordered) is a
`structural` error and a refusal. `setup` rewrites a region only when its stored hash matches; otherwise the region is
`EDITED`. A file with no `begin` marker gets a region appended at the end (the file is created only if absent), except when it
has a legacy pointer section: an ATX heading outside code fences (parsed, not grepped) containing `agent harness`
(case-insensitive). That section is listed in the plan as `FOREIGN (legacy pointer section)` and left alone.

Codex reads `AGENTS.md` whole (one file per directory, merged root to working directory; the 32 KiB combined cap is the
default and is configurable), so the markers are inert text there; `agents-size` (3.6) warns when `AGENTS.md` passes 24 KiB.
`review` reads a symlinked `AGENTS.md` that resolves to `CLAUDE.md` inside the package once. `setup` refuses to write through
any symlink or hard-linked pointer file (renaming over one splits the link); the person adds the region by hand.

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
- The orchestrator stops at Phase 0 while a slot named in its own slot list (explicit paths of the slot files, not a search of
  the tree) still contains the sentinel `TODO(rforge-harness)`. `slot-unfilled` scans only the slot paths, never the
  orchestrator, so the sentinel's mention in the orchestrator needs no exclusion. Fail closed on an unfilled package slot.
- The `stats` oracle-qa agent refuses `Verdict: PASS` unless the oracle-check slot declares at least one check. A declared
  check is a non-empty list item under a `## Checks` heading of the slot that does not contain the sentinel.
- Entry-point directive in the pointer region: advisory, with its reason, limited to plan-task and code work.
- Rendered text is markdownlint-clean (the user's hooks auto-fix MD031/MD032, which would turn a generated file into a hand
  edit); a template test lints every render.

### 3.6 Review checks (`lib/harness.py review`)

Each finding has `id`, `severity` (`error`, `warn`, `info`), `path`, `message`.

**Mode is one harness-level state.** `legacy` means no file in the harness paths has any rforge header, there is no
`harness:` block and no `begin` marker (medfit today). Anything else is `headered`. Mode is computed once per package; a
file whose header was deleted from a headered harness does not become legacy: it is `header-invalid` (error) and, with its
content, still checked at headered severity.

| id | Headered | Legacy | What it checks |
|---|---|---|---|
| `structural` | error | error | agent/skill frontmatter has `name` and `description`; names match file names; the orchestrator references only existing agents and skills; no `commands/` directory in the harness; pointer markers well formed (3.2); slug valid |
| `header-invalid` | error | skipped | a file at an expected path has a missing, duplicate, malformed, mispositioned, wrong-kind or wrong-template header, or a byte-order mark (3.2) |
| `artifact-missing` | error | skipped | a path in the expected-path manifest (files, pointer regions, ignore entries excluded) does not exist |
| `placeholder` | error | error | no unsubstituted `{{rforge:NAME}}` token and no unresolved template path in a written file (other `{{x}}` text, such as rlang curly-curly, is not a placeholder) |
| `home-path` | error | warn | no absolute home path in any harness file or the pointer region |
| `template-drift` | warn | skipped | stored hash differs from the file or region (hand edit), or `version=` differs from rforge's shipped version |
| `foreign` | info | info | a file in target paths outside the manifest with no header |
| `runtime-drift` | error | warn | normalized `.claude` and `.agents` generated pairs differ outside the allowed blocks (3.3); slots excluded |
| `slot-drift` | warn | skipped | normalized `.claude` and `.agents` slot copies differ |
| `contract` | error | warn | the current sentence manifest for headered files, a loose keyword set for legacy (below) |
| `push-authority` | error | skipped | the rendered push rule per runtime disagrees with `harness.push_authority` (for example a Codex copy that never asks while `codex: ask`) |
| `slot-unfilled` | warn | warn | a slot file has `TODO(rforge-harness)`, or the `stats` oracle-check slot has no declared check (3.5); only slot paths are scanned |
| `ignore-entries` | warn | warn | `.gitignore` or `.Rbuildignore` entries missing |
| `block-missing` | error | info (`legacy-harness`) | block validity: unknown profile, unknown runtime, bad enum, a path that escapes the package, unsupported syntax (3.4); with `--expect`, a `legacy` or `none` result or a different profile is an error |
| `runtime-block` | error | error | a runtime copy holds the other runtime's block, or markers are unbalanced or nested |
| `agents-size` | warn | warn | `AGENTS.md` larger than 24 KiB (Codex's default combined cap is 32 KiB) |

**`contract` is tamper-evidence, not semantics.** Every headered file is checked against the *current* sentence manifest
shipped with rforge, whatever its own header says: the file cannot choose a weaker contract by editing `version=`. Each named
section (heading) of a stage file, the orchestrator or the pointer region must contain each canonical sentence as a whole
standalone line, verbatim, exactly once, in the manifest's order, outside code fences and HTML comments. The set covers the
`Source:`/`Verdict:` lines, the Phase 5 stale check, the leak scan, the triage phase, the entry-point directive and the
`stats` oracle rule. No negation parsing is attempted: a negated, reworded, duplicated, commented-out or deleted sentence no
longer matches, so it is an error. A header whose `version=` is not the shipped version is reported by `template-drift`; a
version above the shipped one, or below the minimum rforge supports, makes the review `INCOMPLETE` with the migration step
(delete the file and run `setup`). In v1 the shipped version, the minimum and the only manifest are all version 1. Legacy
files use a loose set: per section, case-insensitive presence of fixed keywords, which medfit's own text can satisfy but a
disabled instruction can also satisfy; meaning stays in the advisory checklist (3.7).

A package with no harness is not an error without `--expect`: `review` reports `kind: harness`, `status: none` and names
`setup` as the next step (the full plan is `setup`'s output); `status: none` means confirmed absence. If a required file cannot
be read, the text report ends `INCOMPLETE` (never "no findings"); if nothing was inspected, `NOT AUDITED`. **Exit code**
copies `docaudit.exit_code`: `--fail-on none` always exits 0; for `warn` and `error`, `INCOMPLETE` or `NOT AUDITED` exits 2
before severity is compared, otherwise exit 1 when the highest severity reaches the threshold; `status: none` exits 0 unless
`--expect` was given. `review` never follows a symlink outside the package.

**`--eco` discovery** is `lib/harness.py`'s own, because `lib.discovery` drops unreadable `DESCRIPTION` files, swallows
permission errors and bounds traversal silently. It is bounded (depth 4, 500 directories) and does not follow directory
symlinks. It records every unreadable directory, unreadable `DESCRIPTION`, skipped symlink and *exhausted limit* (a depth or
directory cap reached while eligible directories remain unvisited) as a diagnostic that marks the summary `INCOMPLETE`. A
failed or empty discovery is `NOT AUDITED`, never `status: none`. One envelope per package plus a summary table; the exit
code is the worst of the packages and of the discovery.

### 3.7 Advisory checklist (not gating)

The command body carries a short checklist the reviewing agent answers with evidence and labels `advisory`:
should-trigger and should-not-trigger prompts for each skill description (including near misses owned by other
skills), whether any slot text is placeholder prose, whether the verification tier a docs-only change would receive
is weaker than the harness's own final-gates contract (medfit F11), and whether a deleted sentinel hides a filler slot.
These never change the exit code.

### 3.8 Setup behavior

`setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--write] [--format text|json]`

1. Read `DESCRIPTION` (must exist) and `.rforge.yaml`; resolve parameters (3.4 precedence).
2. Containment preflight, before any read or write of a target and with no writes: resolve (`realpath`) every path setup will
   read or write; refuse if one escapes the package, if any path component or pointer file is a symlink, or if a target has
   more than one hard link. Refuse if the path is not an R package.
3. Render every file in memory. Then refuse (no writes) if rendering would write a `home-path`, if a pointer file has
   malformed markers, if a flag disagrees with the block, or if a target path is dirty or ignored-but-present
   (`git status --porcelain --ignored` on those paths) with content that differs from the bytes setup would write. A dirty
   target identical to the rendered bytes is `SKIP`, so a second run after an uncommitted first run is idempotent. In a non-git
   directory the dirtiness check is skipped and the plan says so. When `path` is not the git toplevel, setup warns that Claude
   Code and Codex discover harness files from the working directory up to the repository root.
4. Build the plan: `CREATE`, `UPDATE` (hash matches), `EDITED` (hash differs, reported only), `FOREIGN`, `KEPT` (slot),
   `ORPHAN` (a headered file of a profile no longer requested), `SKIP` (identical). `--new` defaults the profile to `core` and
   prints the three things a person must do next: fill the slots, review the `.rforge.yaml` block, commit.
5. Without `--write`, print the plan and stop. With `--write`, apply it. Before replacing each file, setup compares the bytes it
   read at plan time with the file's current bytes and stops if they differ. Writes use a temp file and rename. This check is
   best effort: a concurrent edit between the comparison and the rename is a documented window (directory-descriptor anchoring
   is deferred). A write that fails midway stops, deletes nothing, writes no backup file, and reports exactly which files were
   written; a second `setup --write` converges, because written files are then `SKIP` and the rest are still `CREATE`. Then run
   `review` on the result and report its findings (expected: `slot-unfilled` warnings only).
6. `--adopt FILE` adds a generated header to one foreign file whose content equals a template render, otherwise refuses.
7. Idempotent: a second `setup --write` reports all `SKIP` or `KEPT`.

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
3. `setup --write --profile core` on a bare package fixture creates exactly the `core` files, ignore lines and block, and an
   immediate `review --fail-on error` exits 0; its only findings are the `slot-unfilled` warnings of the unfilled slot stubs.
4. A second `setup --write`, committed or not, makes no change.
5. A hand-edited generated file (including its `description:`, `template=` or `version=`) is reported `EDITED` and left
   byte-identical; `review` reports `template-drift`. Editing the table interior does not change the region hash; editing
   region text or the region's `template=`/`version=` does. A header of the wrong kind or template id, a missing or duplicate
   header, or a byte-order mark is `header-invalid` (error); a missing expected path is `artifact-missing` (error).
6. A foreign file is never modified by `setup`; `--adopt` on a non-matching file refuses. A filled slot stays `KEPT`.
7. `setup` refuses on a differing dirty or ignored target, on a symlink, a hard-linked target or a path escaping the package,
   on a flag that disagrees with the block, on malformed pointer markers, and on a render that would contain a home path.
8. Every gating check in 3.6 fails a test when its defect is planted (the finding set is asserted in full, against the clean
   baseline), and passes on the clean render. Deleting one header from a headered harness raises `header-invalid` and leaves
   `contract` an error. Editing `version=` and rehashing a file does not weaken its contract check.
9. `.claude` and `.agents` generated copies of a rendered package differ only inside marked blocks, the `description:` value
   and the header line; slot copies are exempt from `runtime-drift`.
10. `push_authority` defaults to `ask`; `standing` renders the medfit rule; a mismatch is a `push-authority` error.
11. No file written by `setup`, and no report, contains an absolute home path (scanned on all fixtures).
12. `--fail-on warn` or `error` exits 2 on an `INCOMPLETE` or `NOT AUDITED` report; `--fail-on none` exits 0.
13. The `harness:` reader accepts every fixture PyYAML accepts in the supported subset and rejects tabs, anchors,
    duplicate keys and values containing `{{`, `<!--`, `-->` or a newline.
14. `--eco` marks the summary `INCOMPLETE` (exit 2 for `warn`/`error`) for an unreadable `DESCRIPTION` or directory, a skipped
    symlink, or an exhausted depth or directory cap with unvisited directories, and reports `NOT AUDITED` for an empty discovery.
15. After a simulated partial write, a second `setup --write` completes the plan; no `.bak` file is ever written.
16. `review --expect <profile>` is an error on a legacy, empty or different-profile harness and on a harness with a missing
    expected path, and defaults to `--fail-on error`.
17. `test-all.sh`, the pytest suite (including A2) and the docs build pass in the PR's tree with counts quoted.

## 5. Test strategy

Fixtures under `tests/fixtures/harness/`: `bare` (a package with `DESCRIPTION` only), `medfit-snapshot` (a sanitized
copy of the medfit harness files: no absolute paths, no secrets, package text otherwise unchanged), and rendered
`core` and `stats` trees produced by `setup` during the test. A planted defect is a one-line mutation of a clean tree,
applied by the test, that must raise exactly the named finding on top of the clean baseline (the clean render's only findings
are the `slot-unfilled` warnings of the unfilled slot stubs; the snapshot's baseline is recorded in its test). Mutation rows run
on a single-runtime (`claude`) fixture unless a row says otherwise, so a shared-text edit does not also trip `runtime-drift`. The plan lists each
check with its mutation. End to end: render into a temporary git repository, run the rendered staleness commands through
a real `git` sequence (commit, change a tracked `R/` file, confirm the stale report is identified), and run `--write`
against a repository whose harness path is dirty. Because the snapshot is sanitized, a recorded spike runs `review`
on an unsanitized read-only copy of medfit's harness files (kept outside the repository) to show what a real legacy
review reports before the legacy severities are frozen.

## 6. Decisions and open questions

Decided: hash plus a 2-way diff, no merge; a second strict reader; `.agents/skills` is the Codex discovery path and `AGENTS.md`
is read whole, regions are inert text (the 32 KiB cap is the default and configurable); the oracle stub risk is handled by the
Phase 0 stop plus the oracle-qa refusal; one release, v2.28.0 with 49 commands; ownership derived from a shipped path manifest
with `review --expect` (profile equality and artifact presence); the current contract manifest is the only one in v1; `--eco`
uses rforge's own bounded discovery that reports exhausted limits.

Still open:

1. Is the compare-and-swap before each rename enough where formatters or editors run concurrently, or should writes be anchored
   to validated directory descriptors in v1?
2. Does `review --expect` close the "remove every ownership signal" gap well enough for CI use, or should the expectation also
   be recordable in `.rforge.yaml` (which a hand edit can also remove)?
3. Claude Code and Codex host enforcement of name formats and of `AGENTS.md` regions was not independently verified.

## 7. Deferred to a follow-up

Each was designed in revisions 2 and 3 and cut from v1 after a Codex review found new holes in the added machinery. None is
needed for the first release, and each can be added without changing the v1 file formats.

- **Change history:** `setup` appending change-table rows (with a `--reason` flag and a plan digest), the `record-drift` check
  (first-parent commit matching, plan-pointer check) and the bootstrap-commit reconciliation it needed. Problems found: a
  marker cannot identify a setup commit; a partial write changes the plan and its digest; an early row can record unfinished
  work. Until then the table interior is hand-maintained.
- **Historical contract manifests:** verifying an older template version against its own sentence manifest. Until then the
  current manifest applies to every headered file, an unsupported version is `INCOMPLETE`, and the remedy is `setup`.
- **Directory-descriptor anchoring** of writes against concurrent edits.
