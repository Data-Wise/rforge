---
name: medfit-orchestrator
description: Entry point for medfit plan-task work - invoke before starting any task from a medfit PLAN (planning/PLAN-*.md), a native SEM engine fix, or a re-run of one. Triages the request, then runs the implement -> oracle QA -> gates -> docs pipeline with the medfit agents in a feature worktree and opens the PR. Triggers - "start T<n>", "next task", "implement the plan", "fix this engine bug", "re-run QA", "update the previous result", "redo the gates", "improve the PR", "supplement the tests".
---

# medfit orchestrator

Coordinates four agents (`.claude/agents/`): `medfit-implementer` (code and tests), `medfit-oracle-qa`
(independent-oracle verification), `medfit-gates` (risk tier, suite, lint, CI), `medfit-docs` (NEWS, roxygen,
articles). Execution mode: **subagents**, in sequence. The stages hand work forward through files and do not need to
talk mid-task, so a team would add coordination cost without benefit. Pattern: pipeline with a producer-reviewer loop
between implementer and QA.
<!-- codex-only:start -->

**Launching a stage (Codex).** Codex does not load `.claude/agents/*` or take an agent type. For every stage: read the
role file in full, paste its complete contract into the spawn prompt, then append the task name, the absolute worktree
path, the workspace path and the earlier reports. A stage is done only when its report file
(`_agents_workspace/<task>/<stage>.md`) exists, ends with a `Source:` line and a `Verdict:` line (see "Data passing"),
and its verdict is `PASS` or `FAIL`; a missing or empty report is a failed stage, never a PASS.
<!-- codex-only:end -->

## Phase 0: intake and triage
1. A question, a read-only explanation, a status check or a one-line edit: answer it directly and stop. Do not spin
   up agents for trivia.
2. Out of domain (another repo, release engineering, CRAN submission): say so and stop. Release work follows the
   user's release process, not this pipeline.
3. In domain: find the task. Read the active plan named under "Active plan" in `CLAUDE.md`. If that
   pointer is missing, stale, completed or names several plans, stop and ask; never pick by modification time.
   Take the task the user named, else the first unchecked task whose dependencies are done.
   Read the task's acceptance criteria, files and verification. The plan file is the source of task state.
4. Context check:
   - **initial run**: no worktree for the task → create one (step 1 below).
   - **follow-up / partial re-run** ("re-run QA", "fix the lint", a CI event): reuse the task's worktree and
     `_agents_workspace/<task>/`; run the named stage, any earlier stage its file changes invalidate, and every
     later stage. A rerun that changes files invalidates reports (see "Source revision" under Data passing): never
     reuse a stale report, overwrite it by rerunning its stage.
5. State the plan to the user in one line (task, stages to run) and proceed. Ask only when the task is genuinely
   ambiguous.

## Phase 1: prepare
- Branch and worktree only on an explicit task request. Codex runs `workspace-write`, so the worktree lives inside the
  repository (the Claude copy of this skill uses `~/.git-worktrees/medfit/`): `git check-ignore -q .worktrees`
  (it is excluded in `.git/info/exclude`; stop if not), then `git fetch -q origin && git worktree add
  "$PWD/.worktrees/<feature>" -b feature/<name> origin/dev`. Use that absolute path in every stage prompt. Never
  write code on `dev` or `main`.
- Create `<worktree>/_agents_workspace/<task>/` (git-ignored) for the agents' reports.

## Phase 2: implement → QA loop
1. Launch `medfit-implementer` with: the task block, the worktree path, the workspace path.
2. Launch `medfit-oracle-qa` with: the worktree, the acceptance criteria,
   `implementer.md`. It follows the `medfit-oracle-check` skill.
3. QA FAIL → send the failing cell back to the implementer; at most two loops, then stop and report to the user.
   Send the implementer every QA finding and flag in one message, not one at a time; a re-QA pass checks the changed
   behavior, numeric neutrality against `origin/dev`, and the planted defects, not the whole checklist again.
   The implementer's fix is a new commit, so it rewrites `implementer.md` with the new `Source:` and QA reruns; the
   old `qa.md` is stale and is not reused.

## Phase 3: gates
Spawn `medfit-gates` in `pre-docs` mode when a docs stage follows, else in `final` mode (the single pass), with the
worktree and the reports. It follows `medfit-risk-tier`. `pre-docs`: risk tier and checklist, lint, the focused tests
(test files the diff changes or that cover the changed `R/` files, plus `test-gate-coverage.R`, `test-adr-front-matter.R`
and the docs-consistency tests), and the `tests/sim` scripts whose covered paths the diff changes; no full suite. `final`:
everything in `pre-docs` plus the full suite, and the drafted PR body.

## Phase 4: docs, then final gates
If the task changes user-visible behavior, messages or defaults, spawn `medfit-docs` with the gates report (docs-only
tasks start here, with no earlier gates report). Then run `medfit-gates` in `final` mode on the final tree: the one full-suite run, plus lint and the
docs-consistency tests over the docs edits; a docs-caused failure goes back to `medfit-docs`. A final-gates fix
stales `docs.md` (see "Source revision"), so docs and final gates rerun in turn; after two such cycles stop and report
to the user. Skip this phase only when no docs changed.

## Phase 5: integrate
Enter only when every report required for the run type states PASS: implementation runs need implementer, QA, docs
(when applicable) and final gates; docs-only runs need `docs.md` and final `gates.md`. Any other state stops here and
goes to the user.
Refuse a PASS report whose `Source:` is stale, with the check under "Source revision" (Data passing): do not push;
name the earliest refused stage, run it and every later stage again (Phase 0 step 4), then re-enter Phase 5.
Codex asks before every push: its runtime routes each push through the app approval prompt, so the standing push
authorization of the Claude copy of this skill does not apply here.
A follow-up or CI-fix request never implies authorization to push or open a PR; ask each time.
Every stage that edits files (implementer, QA tests, gate fixes, docs) ends with a scoped commit on the feature branch.
Before pushing, `git status --short` must be empty and `git diff --name-only origin/dev...HEAD` must include every
file the reports cite; otherwise commit or investigate first.
1. Leak scan, before the push: scan `git diff origin/dev...HEAD` and the drafted PR body for secrets, tokens and API
   keys, absolute home paths, email addresses, and literal destructive git command text (the words for a hard reset or
   a forced push). Any hit stops the run: do not push, name the file and line to the user, and fix or hand off the hit
   before any re-entry to Phase 5.
2. Ask the user before pushing and before opening the PR; a task request alone does not authorize either, and the
   app approval prompt is required for each push. Ask only once the clean-tree check above passes, every required
   report states PASS with a `Source:` that passes the check and the leak scan is clean. On approval, push the branch
   and open the PR to `dev` with the gates' body: `gh pr create --base dev --body-file <file>`.
3. Watch CI through the app's PR status (`gh pr checks <n>`), run an adversarial review of the PR (an independent
   reviewer that gets the diff, not your verdict; fix its findings and rerun the stages they stale, per "Source
   revision"), then merge under the user's standing authorization of 2026-12-09: `gh pr merge <n> --squash` for the PR
   this orchestrator opened to `dev` (never `--admin`, never `--delete-branch` on `dev`), and only when all hold:
   every hosted check is green, verified directly with `gh pr checks` (pending, failing or never run: wait and
   re-check, do not merge); the PR is mergeable (not behind, no conflicts); every required report still passes the
   "Source revision" check against the tip; the leak scan of the final diff is clean; the review's findings are fixed.
   Anything else stops and goes to the user. Not covered: a PR to `main` or a release PR, a PR this orchestrator did
   not open, and any merge that needs `--admin`; ask each time. Announce the outcome after the merge (MERGED, or
   MERGE-BLOCKED, CI-RED, LEAK-BLOCKED with the reason); never merge silently.
4. Tick the task in the plan file only when the plan lives on the same branch or after the PR merges; otherwise note
   it in the report.
5. GitHub Issues: if the task or the PR names an issue, link it in the PR body (`Refs #<n>`); otherwise do not touch
   issues. The plan file stays the single owner of task state.
6. Report to the user: PR link, evidence counts, planted defects, the review's findings and fixes, the merge outcome,
   what is not done.

## Data passing
Files, not messages: `_agents_workspace/<task>/{implementer,qa,gates,docs}.md` in the worktree. Each agent reads the
earlier reports and writes its own. Nothing in `_agents_workspace/` is committed.
A report's verdict is its last line, exactly `Verdict: PASS` or `Verdict: FAIL`; a missing, duplicate or
differently worded verdict line is a failed stage, whatever else the report says.

### Source revision
Every report ends with `Source: <git sha>` on the line immediately before its `Verdict:` line: the worktree `HEAD`
the stage judged, taken after its scoped commit with `git status --short` empty. A report without that line, with a
sha that is not a commit, or not directly before the verdict line, is a failed stage.
A report goes stale when files change after its `Source:`. What counts as a change depends on the stage:

| Report | Stale when, since its `Source:` |
|---|---|
| `implementer.md` | never by a file change (QA judges later code); only when its `Source:` is not an ancestor-or-equal of the tip |
| `qa.md` | code changed (`R/` outside roxygen comment lines, `src/`, `data/`, `DESCRIPTION`, `NAMESPACE`) or `tests/` changed |
| `docs.md` | any tracked file changed |
| `gates.md` (`final`) | any tracked file changed, so `Source:` must be the branch tip |

A stage that changes files therefore invalidates every later report, and any earlier report whose row above lists
what it changed; an implementer commit made after QA's `Source:` is code, so it stales `qa.md`. Plain `#` comment and
whitespace edits in `R/` count as code; only roxygen (`#'`) lines are exempt. A rebase or amend rewrites history, so
no recorded `Source:` is an ancestor and every report is refused: rerun every stage on the rewritten branch.
Check each required report before Phase 5 (`<sha>` is its `Source:`):
- `git merge-base --is-ancestor <sha> HEAD` succeeds (ancestor-or-equal of the branch tip), for every report;
- no change since `<sha>` in the report's row: `git diff --quiet <sha> HEAD` for `docs.md` and `gates.md`;
  `git diff --quiet <sha> HEAD -- src data DESCRIPTION NAMESPACE tests` for `qa.md`, plus the `R/` check
  `git diff -U0 --no-color <sha> HEAD -- R/ | grep -E '^[+-]' | grep -vE '^(\+\+\+|---) (a/|b/|/dev/null)' |
  grep -vE "^[+-][[:space:]]*#'"`, which must print nothing.
The first failing report, in pipeline order, names the stage to rerun. The rerun overwrites its report with a new
`Source:`; a rerun is the narrow pass of Phase 2 step 3, not the whole checklist again.

## Error handling
- An agent fails or returns nothing: retry once with the error in the prompt; if it fails again, stop and report the
  stage and error to the user. Every stage is required; none is skipped, and Phase 5 is not reached without a PASS
  report from each.
- Conflicting results (QA says FAIL, implementer says PASS): keep both, with their sources; QA's evidence decides.
- A hook blocks a command: do not retry it; hand the command to the user.
- Never delete data, branches or worktrees without the user's request.

## Tools
Agents refer to tools by role; the registry is `references/tools.md`.

## Test scenarios
- "Start T4b" → triage in-domain → worktree → implement → QA → gates → docs → final gates → leak scan → ask → push →
  PR → watch CI → adversarial review → merge when every check is green (a `main` PR or a release: ask).
- "Lint failed on #317" → follow-up → gates only, in the existing worktree; when the fix changed code or `tests/`, QA
  reruns, then docs when applicable and final gates → leak scan → ask → push.
- "What does `.sem_vcov()` do?" → answered directly, no agents.
- "Release 0.14.0" → out of this pipeline → stop and say so.
- A gates fix after QA PASS ends in a QA rerun, not a push: the fix changes `R/` or `tests/`, `qa.md`'s `Source:` is
  now older than a code change, Phase 5 refuses it and names QA; QA reruns (then docs when applicable, then final
  gates) before Phase 5 is entered again.
- A leak-scan hit (a token, an absolute home path, an email, literal destructive git text) stops Phase 5 before the
  ask and the push, whatever the reports say.
- "Improve the PR" on a branch the orchestrator did not create → ask before pushing, as for every push in Codex.
