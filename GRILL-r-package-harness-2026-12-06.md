# GRILL: rforge agent harness for R packages (2026-12-06)

Target: a rforge feature that reviews and implements an agent harness for existing and new R packages, modeled on the
medfit harness (PRs #618-#621). Research: `RESEARCH-r-package-harness-2026-12-06.md`.

## Decision ledger

| # | Question | Decision | Why |
|---|---|---|---|
| D1 | Review and setup as separate commands? | Two commands: `/rforge:harness:review` (read-only) and `/rforge:harness:setup` (the only writer; dry-run default, `--write`, never commits) | Review findings are trustworthy because it cannot write; mirrors the agentic-harness split and `/rforge:finish` |
| D2 | What is generated and what is hand-written? | Generated core (4 role agents, orchestrator skeleton with the `Source:`/`Verdict:` contract, push-authority rule, tools registry, CLAUDE.md and AGENTS.md sections, Codex copy) carrying a template-version and hash header; hand-written package slots (oracle skill, risk tier, check commands, staleness paths) written as TODO stubs that review flags until filled and that setup never overwrites | Template drift becomes mechanical to detect; package-specific text is never faked |
| D3 | How does a NEW package get a harness? | `setup` takes a profile: `core` (default for new packages: orchestrator, implementer, gates, docs) and `stats` (adds the oracle-qa agent and oracle-check skill slot); `setup --new` is the last step of package creation | A small package cannot satisfy an oracle stage it has no content for; medfit, RMediation, probmed and medsim fall under `stats` |
| D4 | How is an existing package retrofitted? | Create-only plus hash-guarded update: setup creates missing files, updates a generated file only when its hash header matches the last template, reports any other file in its target paths as FOREIGN (untouched, adoptable with `--adopt <file>`), refuses to write where harness paths have uncommitted changes | Never loses a hand edit or an existing agent (mediationverse has hand-written ones) |
| D5 | How is drift detected and reported? | Deterministic checks in a new public `lib/harness.py` (JSON envelope, `--fail-on` (none, warn or error), `--eco`, text report ends INCOMPLETE when something could not be read): structural, template-hash drift, record drift, runtime-copy diff, contract lint, unfilled slots, stale pointers; judgment items (trigger overlap, effectiveness) are an advisory checklist outside the exit code | Every gating check can fail a test through a planted defect |
| D6 | How is the Codex copy kept in step? | One template is the single source with `shared`, `claude-only` and `codex-only` blocks; setup renders `.claude/skills` and `.agents/skills` in one pass (`--runtimes claude,codex` default); review checks the normalized diff | Removes medfit F9 by construction |
| D7 | Where do package parameters live? | A `harness:` block in the package's `.rforge.yaml` (profile, runtimes, commands, staleness globs, plan directory, push authority per runtime); push authority defaults to `ask` for every runtime and `standing` is an explicit per-package opt-in; prose slots stay as files | One reviewable source; a new package cannot inherit push authority it never granted |
| D8 | Rollout? | Ship in rforge first, with a sanitized snapshot of the medfit harness as the review fixture (medfit repo not edited; unmarked, so its template drift is info only until `--adopt`); the first real retrofit is a separate user-started session in probmed (clean, on `dev`, `stats`) | rforge ships and is tested without touching another repo; the pilot proves the retrofit path |

## Checkpoint

After D7 the user chose to wrap up (D8 was asked before the checkpoint).

## Open questions

Carried into the SPEC for adversarial review: hash header versus 3-way merge for hand-edited generated files; whether the `.rforge.yaml` YAML-subset reader handles the nested `harness:` block; whether `.agents/skills` discovery by Codex is unchanged; release version and command count (46 to 48).

Superseded 2026-12-10: the open questions above were decided or carried in SPEC revision 2; counts are now 47 to 48 to 49 (v2.28.0).
