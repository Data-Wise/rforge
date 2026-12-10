# Research: agent harness for R packages (2026-12-06)

Read-only survey for the rforge harness feature. Sources: rforge `dev` (a4a75be), the R package repos under
`~/projects/r-packages/active` (their `origin/dev` or current branch), and the medfit harness on `origin/dev`
(PRs #618-#621). Home paths are written with `~`.

## What rforge has today (46 commands)

(Count as written on 2026-12-06; it is 47 commands as of v2.27.0.)

- No harness command. Closest neighbors: `/rforge:restore` and `/rforge:finish` (session boundary, `lib/rstatus.py`,
  dry-run default), `/rforge:init` (context file only, not a package creator), `lib/scaffold.py` (`r:use-test|package|
  vignette|data|citation`, dry-run default, `--write`), `lib/discovery.py` (ecosystem manifest through `.rforge.yaml`).
- rforge's own `.claude/` holds a generic review-fix harness (`adversarial-reviewer`, `fix-implementer`,
  `gate-verifier`, skill `review-fix-loop`, 2026-10-24). It is rforge development tooling and is not shipped to packages.
- `openai/rforge-openai` is the source-only Codex adapter (skills, no command port).
- A new command touches: command file frontmatter `arguments:`, `docs/commands.md` (every `--flag` literal), the command
  count cascade (`version_sync.py`), the public-module checklist, the A2 manifest rehash, and the `test-all.sh` count.

## The user's R packages

| Package | Harness state |
|---|---|
| medfit | Full: 4 agents, 3 skills, `references/tools.md`, tracked Codex copy `.agents/skills/`, "Agent Harness" section in `CLAUDE.md`, `AGENTS.md`, plan `planning/PLAN-harness-review-fixes-2026-12-06.md` |
| mediationverse | Older and hand-written: `.claude/agents/{r-package-reviewer,test-specialist}`, `.claude/commands/*`, specs; no skills, no orchestrator, no harness section, no `AGENTS.md` |
| rmediation | `AGENTS.md`, `CLAUDE.md`, `.codex/`, `.rforge.yaml`; `.claude/skills` is empty or untracked; no agents |
| probmed | `AGENTS.md` (2 KB), `.codex/`; no agents or skills |
| medrobust | `AGENTS.md` (0.4 KB); no agents or skills |
| medsim | `AGENTS.md`, `.codex/`, `.rforge.yaml`; on a feature branch with uncommitted changes; no agents or skills |
| missingmed | `AGENTS.md`, `.codex/`; on a feature branch with uncommitted changes; no agents or skills |

Common to all: `.STATUS` and a `.claude/guard-session-counts` hook. Only medfit has a harness.

## medfit: what generalizes and what is medfit-specific

Generalizes (template content):

- Four-role pipeline (implementer, oracle QA, gates, docs); reports are files in a git-ignored `_agents_workspace/<task>/`.
- Report contract: the last two lines are `Source: <sha>` then `Verdict: PASS|FAIL`; a staleness table says which file
  changes stale which report; Phase 5 refuses a stale PASS.
- Phase 0 triage (answer trivia directly), fail-closed stages, retry once, no merges.
- Push authority split by runtime (Claude Code standing authorization, Codex asks per push) and a leak scan before push
  (secrets, home paths, emails, literal destructive git text).
- Entry-point directive in `CLAUDE.md` (advisory, with its reason), change-history table, source-of-truth policy for the
  Codex copy with a normalized-diff check.
- `references/tools.md` role registry.

Medfit-specific (must be a per-package slot, never template text):

- The oracle skill (lavaan, OpenMx, `lm`, planted defects through `sem_mutate`), `medfit-risk-tier` (`tests/sim` risk
  files, seven-item checklist, `risk_check()`), `scripts/check-local.sh --full-tests`, the 120-column lint, the
  docs-consistency tests, the staleness paths (`R/`, `src/`, `data/`, `tests/`), the `Source:` check that ignores
  roxygen lines, and the `test-docs-release.R` constraints (160 characters, newest 40 `.STATUS` lines).

Lessons the medfit plan encoded, which the rforge feature should detect or prevent:

1. A partial rerun reused a stale PASS report (no source revision on reports).
2. One push rule was applied to two runtimes with different approval models.
3. The Codex copy drifted from the Claude copy.
4. The record (change table, active-plan pointer) drifted from git.
5. The docs-only verification tier was weaker than the harness's own final-gates contract.

## Constraints

- medfit's `CLAUDE.md` and `AGENTS.md` contain absolute home paths; committed rforge files must not.
- Other repos are read-only for the planning session. The feature itself must respect the same boundary: dry-run by
  default, `--write` only inside the path given, never commit or push.
