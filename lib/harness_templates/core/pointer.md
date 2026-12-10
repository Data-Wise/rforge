<!-- rforge-harness:begin template=pointer version={{rforge:template_version}} region-sha256={{rforge:region_digest}} -->

## Agent harness

**Goal:** run plan-task work (a task from a plan in `{{rforge:plan_dir}}/`, or a bug fix) through one repeatable pipeline:
implement test-first on a feature branch, verify, pass the gates, sync the docs, then hand the branch back for the PR.

Entry point (advisory): for plan-task work, a bug fix or a re-run of one, invoke the `{{rforge:slug}}-orchestrator` skill first.

The directive stays advisory because the harness is for plan-task work: a hard gate would fire on questions and one-line
edits, which Phase 0 of the orchestrator answers directly.

Authority: the harness files named here, not this summary, are the source of truth; if they disagree, the files win.

<!-- claude-only:start -->

- Agents in `.claude/agents/`: `{{rforge:slug}}-implementer`, `{{rforge:slug}}-gates`, `{{rforge:slug}}-docs`
<!-- stats-only:start -->
- Independent verification agent: `{{rforge:slug}}-oracle-qa`
<!-- stats-only:end -->
- Skills in `.claude/skills/`: `{{rforge:slug}}-orchestrator`, `{{rforge:slug}}-risk-tier`
<!-- stats-only:start -->
- Oracle skill: `{{rforge:slug}}-oracle-check`
<!-- stats-only:end -->

<!-- claude-only:end -->
<!-- codex-only:start -->

- Skills in `.agents/skills/`: `{{rforge:slug}}-orchestrator` (stage prompts are embedded in it), `{{rforge:slug}}-risk-tier`
<!-- stats-only:start -->
- Oracle skill: `{{rforge:slug}}-oracle-check`
<!-- stats-only:end -->

<!-- codex-only:end -->

Task state lives in the plan file. Stage reports go to `{{rforge:workspace}}/` (git- and Rbuild-ignored). Each report
ends with its `Source:` line before its `Verdict:` line, and the orchestrator refuses a stale one.

### Change history

<!-- rforge-harness:table:begin -->
Change history, maintained by hand. rforge never parses or writes this text.
<!-- rforge-harness:table:end -->

Edit the change history between its markers only. Any other edit to this region makes `review` report it as edited; to
refresh the region, delete it and run `/rforge:harness:setup`.

<!-- rforge-harness:end -->
