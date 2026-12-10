---
name: {{rforge:slug}}-orchestrator
description: Entry point for {{rforge:slug}} plan-task work - invoke before starting any task from a plan in {{rforge:plan_dir}}/, a bug fix, or a re-run of either. Triages the request, then runs the staged pipeline on a feature branch and prepares the PR. Triggers - "start T<n>", "next task", "implement the plan", "fix this bug", "re-run the gates", "update the previous result", "redo the gates for T<n>", "improve the PR", "supplement the tests".
---

# {{rforge:slug}} orchestrator

Runs one pipeline for plan-task work in the `{{rforge:slug}}` R package. Stages hand work forward through report files,
not through chat, so each stage can be checked, retried and rerun on its own. Pattern: pipeline with a producer-reviewer
loop between the implementer and the checks after it.

<!-- claude-only:start -->

Execution mode: **subagents**, in sequence, from `.claude/agents/`: `{{rforge:slug}}-implementer` (code and tests),
`{{rforge:slug}}-gates` (risk tier, tests, lint, package check) and `{{rforge:slug}}-docs` (NEWS, roxygen, vignettes).
<!-- stats-only:start -->
`{{rforge:slug}}-oracle-qa` (independent verification) runs between the implementer and the gates.
<!-- stats-only:end -->

<!-- claude-only:end -->
<!-- codex-only:start -->

Execution mode: sequential stage sessions. Codex has no agent files, so each stage prompt is embedded in "Stage prompts
(Codex)" below; run each stage as a fresh session with its prompt plus the task context.

<!-- codex-only:end -->

## Phase 0: intake and triage

Phase 0 answers a question, a read-only explanation, a status check or a one-line edit directly and stops; it starts no stage.

Phase 0 also stops, and starts no stage, while a slot file listed below still contains the sentinel `TODO(rforge-harness)`; ask the user to fill it in.

Slot files (explicit paths, not a search of the tree):

<!-- claude-only:start -->

- `.claude/skills/{{rforge:slug}}-risk-tier/SKILL.md`
<!-- stats-only:start -->
- `.claude/skills/{{rforge:slug}}-oracle-check/SKILL.md`
<!-- stats-only:end -->

<!-- claude-only:end -->
<!-- codex-only:start -->

- `.agents/skills/{{rforge:slug}}-risk-tier/SKILL.md`
<!-- stats-only:start -->
- `.agents/skills/{{rforge:slug}}-oracle-check/SKILL.md`
<!-- stats-only:end -->

<!-- codex-only:end -->

Then triage the request:

1. Out of domain (another repository, release engineering, CRAN submission): say so and stop. Release work follows the
   maintainer's own release process, not this pipeline.
2. In domain: find the task. Read the plans in `{{rforge:plan_dir}}/`. If the user named no task and no single plan is
   clearly active, or several plans compete, stop and ask; never choose by modification time. Take the task the user
   named, else the first unchecked task whose dependencies are done. Read its acceptance criteria, files and
   verification. The plan file is the source of task state.
3. Context check. Initial run: no feature branch exists for the task, so go to Phase 1. Follow-up or partial re-run
   ("re-run the gates", "fix the lint", a CI event): reuse the task's branch and workspace, read the existing reports,
   and use the staleness table below to find the earliest stage whose report is missing, failed or stale; run that stage
   and every later stage.

## Phase 1: prepare

1. Run `git status` and `git branch --show-current`. If the tree holds uncommitted work you did not create, stop and ask.
2. Create a feature branch for the task from `{{rforge:base_branch}}` (a separate worktree only when the user asks for
   one). Never work directly on `{{rforge:base_branch}}` or `main`.
3. Create `{{rforge:workspace}}/<task>/` for the stage reports. If `{{rforge:workspace}}/` is not git-ignored, stop and
   tell the user; do not commit reports.

## Phase 2: implement

Run the implementer stage with the task text, its acceptance criteria, the files it names and, for a re-run, every
failing finding in one message. The implementer writes the failing test first, fixes at the source, commits locally
and writes `implementer.md`. It does not push or open a PR.

<!-- stats-only:start -->

## Phase 2b: independent QA

Run the QA stage after the implementer reports PASS. It verifies the changed behavior against the independent oracle
declared in the oracle-check skill, with planted defects that the checks must catch, and writes `qa.md`.

A QA report is `Verdict: FAIL` when the `{{rforge:slug}}-oracle-check` skill declares no check under its `## Checks` heading.

On a QA FAIL, send every finding back to the implementer in one message. Allow at most two loops, then stop and report
to the user. A re-QA pass checks the changed behavior and the planted defects, not the whole checklist again.

<!-- stats-only:end -->

## Phase 3: gates

Run the gates stage in `interim` mode: the risk tier from the `{{rforge:slug}}-risk-tier` skill, `{{rforge:command_test}}`
and `{{rforge:command_lint}}`. It judges each failure against `{{rforge:base_branch}}`: a failure blocks only if it fails
on the branch and passes on the base. It writes `gates.md`.

## Phase 4: docs and final gates

Run the docs stage (NEWS, roxygen and Rd, vignettes, README) and then the gates stage in `final` mode on the final
tree, which adds `{{rforge:command_check}}`. A fix made in the final gates stales `docs.md` (see "Source revision"), so
docs and final gates rerun in turn; after two such cycles stop and report to the user. The docs stage always runs and may
report that nothing changed.

## Phase 5: integrate

Phase 5 refuses a stale report: a report is stale when a file in its staleness row changed after its `Source:` commit.

Phase 5 also refuses a report whose `Source:` is not an ancestor of, or equal to, the branch tip.

Before any push, scan the diff and the PR body for secrets, absolute home paths, email addresses and literal destructive git commands; any hit blocks the push.

Check every required report before the scan: the file exists, its last two lines follow the report contract,
`git merge-base --is-ancestor <sha> HEAD` succeeds for its `Source:`, and the staleness table does not refuse it. Name
the earliest refused stage, run it and every later stage again (Phase 0 step 3), then enter Phase 5 again.

<!-- claude-only:start -->

Push rule: {{rforge:push_rule}}

<!-- claude-only:end -->
<!-- codex-only:start -->

Push rule: {{rforge:push_rule}}

<!-- codex-only:end -->

Never merge a PR; merging is the author's call. After a push, report the PR address and every stage verdict.

## Data passing

Stages exchange files in `{{rforge:workspace}}/<task>/`, never chat summaries. Send each stage the task text, the
branch, the base `{{rforge:base_branch}}`, the report files it must read and, on a re-run, the specific failures. Read
the report file a stage wrote; do not rely on its chat reply.

## Report contract

Each stage writes one report named for the stage in the task's workspace directory: `implementer.md`, `gates.md` and `docs.md`.
<!-- stats-only:start -->
The QA stage adds `qa.md`.
<!-- stats-only:end -->

A report ends with exactly two lines: `Source: <git sha>`, then `Verdict: PASS` or `Verdict: FAIL`.

A report with a missing, duplicated or reworded `Source:` or `Verdict:` line is a failed stage.

### Source revision

`Source:` is the commit the stage judged: `git rev-parse HEAD` with a clean `git status --short`. A report goes stale
when files change after its `Source:`.

{{rforge:roxygen_rule}}

What counts as a change depends on the stage:

| Report | Stale when a path below changes after its `Source:` |
|---|---|
| `implementer.md` | never by a later stage's commit; refused only when its `Source:` is not an ancestor of the branch tip |
<!-- stats-only:start -->
| `qa.md` | {{rforge:stale_code}} |
<!-- stats-only:end -->
| `gates.md` | {{rforge:stale_code}} |
| `docs.md` | any tracked file |

A history rewrite (rebase, amend) leaves no recorded `Source:` as an ancestor, so every report is refused: rerun every
stage on the rewritten branch.

## Error handling

- A stage fails or returns nothing: retry once with the error in the prompt. If it fails again, stop and report the stage
  and the error to the user. Every stage is required (fail closed); none is skipped, and Phase 5 is not reached without a
  PASS report from each.
- Conflicting results: keep both, with their sources; the report that cites command output decides.
- A hook blocks a command: do not retry it; hand the command to the user.
- Never delete data, branches or worktrees without the user's request.

## Test scenarios

- "Explain what the gates stage does" is trivia: answer directly, start no stage.
- "Start T3" is an initial run: Phases 1 to 5, then the push rule.
- "Lint failed on #317" is a follow-up: run the gates stage in the existing branch; when the fix changed code or tests, rerun
  the stages after the implementer in order, then the leak scan and the push rule.
- "Update the previous result" after a hand edit to a tracked file: `docs.md` is stale, so rerun docs and final gates.
- A slot file that still has the sentinel: stop at Phase 0 and ask the user to fill it in.
- "Improve the PR" on a branch this orchestrator did not create: ask before pushing.
- "Prepare the CRAN submission" is out of domain: say so and stop.

<!-- codex-only:start -->

## Stage prompts (Codex)

Give each stage its prompt below plus the task context from "Data passing". Every stage follows the report contract
above.

### Implementer prompt

You are the implementer for the `{{rforge:slug}}` package. Write the failing test first and run it. Fix at the source; never
weaken an assertion or widen a tolerance to get green. Commit locally with a conventional message and do not push. Write
`{{rforge:workspace}}/<task>/implementer.md`.

<!-- stats-only:start -->

### QA prompt

You verify the implementer's change against the independent oracle declared in the `{{rforge:slug}}-oracle-check` skill, and
confirm that planted defects fail the checks. Write `{{rforge:workspace}}/<task>/qa.md`.

<!-- stats-only:end -->

### Gates prompt

You run the gates for the task branch. Read the `{{rforge:slug}}-risk-tier` skill, then run `{{rforge:command_test}}` and
`{{rforge:command_lint}}`; in `final` mode also run `{{rforge:command_check}}`. Report exact commands and counts, and judge
each failure against `{{rforge:base_branch}}`. Write `{{rforge:workspace}}/<task>/gates.md`.

### Docs prompt

You update NEWS, roxygen and Rd, vignettes and the README for the change, then confirm the documentation builds. Write
`{{rforge:workspace}}/<task>/docs.md`.

<!-- codex-only:end -->
