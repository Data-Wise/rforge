## Agent Harness

**Goal:** run plan-task work (a task from `planning/PLAN-*.md`, or a native-engine fix) through one repeatable
pipeline: implement test-first in a feature worktree, verify against an independent oracle with planted defects, pass
the risk tier and lint, sync the docs, open the PR to `dev`.

**Entry point (advisory):** for plan-task work, a native-engine fix, or a re-run of one, invoke the
`medfit-orchestrator` skill first. Questions, explanations, status checks, one-line edits and release work do not go
through it. The directive stays advisory because the harness is for plan-task work: a hard gate would fire on
questions and one-line edits, which the orchestrator's Phase 0 answers directly (decided 2026-12-06).

Agents are in `.claude/agents/` (`medfit-implementer`, `medfit-oracle-qa`, `medfit-gates`, `medfit-docs`); skills in
`.claude/skills/` (`medfit-orchestrator`, `medfit-oracle-check`, `medfit-risk-tier`). Task state lives in the plan
file; GitHub Issues are only linked from PRs. Agents' reports go to `_agents_workspace/` (git- and Rbuild-ignored).
Each report ends with `Source: <git sha>` before its `Verdict:` line; the orchestrator refuses a stale one.
The Claude Code orchestrator pushes the feature branch it created and opens the PR to `dev` after every required report
passes and a leak scan of the diff and PR body is clean (the 2026-11-22 standing authorization). It then runs an
adversarial review of the PR, fixes the findings and squash-merges the PR it opened to `dev` once every hosted check is
green and verified, the PR is mergeable and the reports still match the tip (the 2026-12-09 standing authorization; this
overrides the global "always ask before merging" rule for these PRs only). It still asks before merging a PR to `main`, a
release PR, a PR it did not open or any merge that needs `--admin`, and before any push for a branch it did not create.
Codex asks before every push, because its runtime routes each push through the app approval prompt; the merge rule is
the same in both copies.

**Source of truth for the Codex copy (decided 2026-12-06).** `.agents/skills/` is the Codex copy of the skills. Its
orchestrator must match `.claude/skills/medfit-orchestrator/SKILL.md` on the phases, the verdict and `Source:` contract
(including "Source revision" and the Phase 5 check) and the gate rules. It differs by design only in the "Launching a
stage (Codex)" block (between the `codex-only` comment markers), the worktree location in Phase 1, `Launch` for
`Spawn` in Phase 2, and the push rule in Phase 5 (the authority paragraph and step 2: Codex asks before every push)
with the test scenarios that state it; the merge rule (step 3) is identical in both. To check: delete the marked block and the `description:` line from both files and run `diff -u`; only those
differences may remain. No script enforces this yet.

| Date | Change | Target | Reason |
|---|---|---|---|
| 2026-10-24 | Initial harness: 4 agents, 3 skills, tools registry (#318, `1729c004`) | `.claude/agents/`, `.claude/skills/` | Make the 0.14.0 plan-task pipeline (implement, oracle QA, gates, docs) repeatable |
| 2026-10-25 | Close fail-open paths, add the Codex copy (#335, `9c896ee0`) | `.claude/skills/`, `.agents/skills/` | Every stage required (fail closed), a scoped commit per stage and a clean-tree check before push, and a Codex copy with role files embedded in its stage prompts |
| 2026-10-25 | One full suite per task, QA flags in one batch (#337, `08cb2d48`) | `.claude/skills/medfit-orchestrator/`, `.claude/agents/medfit-gates.md`, `.agents/skills/medfit-orchestrator/` | `pre-docs` and `final` gates modes, so a task with a docs stage no longer ran the full suite twice |
| 2026-10-25 | D4 gates note (#340, `9599608d`) | `.claude/agents/medfit-gates.md` | Format of an `n/a` checklist item, and `risk_check()` run on the exact PR body before finishing |
| 2026-11-09 | Final PASS requires the package checks (#391, `dee8f0da`) | `.claude/agents/medfit-gates.md` | A `final` PASS needs `scripts/check-local.sh` and `R CMD check --as-cran` on the built tarball, each judged against the dev baseline |
| 2026-11-23 | Local verification (#519, `66f51919`) | `.claude/agents/medfit-gates.md`, `.claude/skills/medfit-risk-tier/`, `.agents/skills/medfit-risk-tier/` | Full suite through `scripts/check-local.sh --full-tests` with receipt rules, instead of an inline `Rscript` command |
| 2026-12-06 | Bind stage reports to a source revision (#620, `9f1a17b2`) | `.claude/agents/`, `.claude/skills/medfit-orchestrator/` | A partial rerun could leave a stale PASS that Phase 5 consumed |
| 2026-12-06 | Entry-point routing: qualify two colliding skill triggers (#618, `0d853e94`) | `description:` of `medfit-orchestrator` and `medfit-oracle-check` | Entry prompts read against the three skill descriptions showed two phrases that could reach two skills |
| 2026-12-06 | Re-confirm the tools registry and referenced paths (#619, `63ef5da9`) | `.claude/skills/medfit-orchestrator/references/tools.md`, `.agents/skills/medfit-orchestrator/references/tools.md` | The registry was dated 2026-10-24 and its paths had not been re-resolved |
| 2026-12-06 | Standing push authorization for the Claude Code orchestrator, `.agents/` brought into step, this table and the source-of-truth policy (#621, `65d5be05`) | `.claude/skills/medfit-orchestrator/`, `.agents/skills/medfit-orchestrator/`, `CLAUDE.md` | Phase 5 asked before every push against the 2026-11-22 preference; the Codex copy had drifted; five harness commits had no row |
| 2026-12-09 | Standing merge authorization: adversarial review, then squash-merge of the orchestrator's own PR to `dev` on green checks (both copies, same text) | `.claude/skills/medfit-orchestrator/`, `.agents/skills/medfit-orchestrator/`, `CLAUDE.md` | The maintainer authorized the orchestrator to open and merge its PRs; Phase 5 step 3 asked before every merge |

---

