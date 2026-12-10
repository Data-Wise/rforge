{% raw %}
# Agent harness review (`/rforge:harness:review`)

!!! tip adhd-tldr "TL;DR (30 seconds)"
    - **What:** audits the agent harness an R package carries: the orchestrator skill, the agents, the pointer region in `CLAUDE.md` and `AGENTS.md`, and the optional `harness:` block in `.rforge.yaml`.
    - **Why:** a harness that drifts, loses a required sentence or leaks a home path fails quietly; this finds it. Read-only, no R, no network.
    - **How:** `/rforge:harness:review` in a package, or `--eco` for every package under a root.
    - **Next:** fix the first `error`, then re-run.

⏱️ **10 minutes** • 🔵 Intermediate • ✓ 6 sections
{ .adhd-meta }

## What the harness is

A harness is the set of files that tell a coding agent how to work in your package: an orchestrator skill that runs a
staged pipeline (triage, implement, gates, docs, integrate), agents for each stage, optional stats-only skills, and a short
pointer region in `CLAUDE.md` and `AGENTS.md` that sends the agent to the orchestrator. Claude Code reads `.claude/`;
Codex reads `.agents/skills/` and `AGENTS.md`. `review` checks both copies.

!!! note "Expected behavior in this release"
    Only `review` ships. `setup`, the command that creates or updates a harness, is planned and is not in this release.
    On a package with no harness, `review` reports `status: none` and names `setup` as the next step.

## Reading a report

```text
harness review: status=warn mode=legacy
info  block-missing  .rforge.yaml  legacy-harness: no harness: block, headers or region markers
warn  home-path      .claude/agents/medfit-implementer.md  an absolute home path
warn  runtime-drift  .agents/skills/medfit-orchestrator/SKILL.md  differs from ...
```

1. **The first line is the status and mode.** `none`, `ok`, `warn`, `error`, `incomplete` or `not_audited`.
2. **Each finding is `severity id path message`.** Fix errors first.
3. **`INCOMPLETE` or `NOT AUDITED` at the end means the result is not clean**: a required file was unreadable, or nothing was inspected.
4. **The `contract` check is tamper-evidence, not meaning.** It proves the required sentences are still there, once, in order; it cannot tell that a sentence still says what it used to.

## Legacy and headered mode

| Mode | When | Effect |
|---|---|---|
| `headered` | any harness file has an rforge header, or there is a `harness:` block or pointer markers | every check at full severity |
| `legacy` | a hand-written harness with none of those (medfit today) | header, missing-artifact and hash checks are skipped; `home-path`, `runtime-drift` and `contract` run at `warn`; `block-missing` is `info` |
| none | no harness files | `status: none`, exit 0 unless `--expect` was given |

A headered file whose header you deleted does not turn the package legacy: it is `header-invalid`.

## Fixing each finding

| id | Typical fix |
|---|---|
| `structural` | add the missing `name` or `description`; make the name match the file; remove a reference to an agent or skill that does not exist; delete a `commands/` directory inside the harness |
| `header-invalid` | restore the header line or the file; an edited header is read as hand-written |
| `artifact-missing` | restore the file or pointer region the harness expects |
| `placeholder` | replace the `{{rforge:NAME}}` token with its value (other `{{x}}` text is not a placeholder) |
| `home-path` | replace an absolute home path with a repo-relative one |
| `template-drift` | a hand edit changed a generated file; revert it, or move the edit into a slot file |
| `foreign` | informational: a file in a harness path that rforge does not manage |
| `runtime-drift` | make the `.claude` and `.agents` copies match outside the per-runtime blocks |
| `slot-drift` | make the two slot copies match |
| `contract` | restore the canonical sentence in the section the message names, verbatim, as its own line, once |
| `push-authority` | make the push rule each runtime copy states agree with `harness.push_authority` in `.rforge.yaml` |
| `slot-unfilled` | replace `TODO(rforge-harness)` in a slot file; for `stats`, declare an oracle check |
| `ignore-entries` | add the named entries to `.gitignore` or `.Rbuildignore` |
| `block-missing` | fix the `harness:` block (unknown profile or runtime, a path that escapes the package, unsupported YAML); with `--expect`, the harness is missing or a different profile |
| `runtime-block` | a runtime copy holds the other runtime's block, or block markers are unbalanced |
| `agents-size` | trim `AGENTS.md` below 24 KiB (Codex's default combined cap is 32 KiB) |
| `config-unreadable`, `unreadable` | make the file readable UTF-8; the report stays `INCOMPLETE` until you do |

## Exit codes and CI

`--fail-on` sets the exit code only; the report is the same.

| Code | Meaning |
|---|---|
| 0 | `--fail-on none` (default), clean, or `status: none` without `--expect` |
| 1 | the highest severity reached the `--fail-on` threshold |
| 2 | `--fail-on warn` or `error` and the review is `INCOMPLETE` or `NOT AUDITED` |

```bash
python3 -m lib.harness review . --expect core --fail-on error
```

`--expect core|stats` turns a missing, legacy or different-profile harness into an error. `--eco` discovers packages under
a root (depth 4, 500 directories, hidden directories and directory symlinks skipped, packages not searched inside) and
prints one row per package; an unreadable directory or an exhausted limit marks the summary `INCOMPLETE`.

## Advisory checklist

The command body also asks the reviewing agent four questions it answers from the files and labels `advisory`: do the skill
descriptions trigger on the right prompts (including near misses another skill owns), is any slot text placeholder prose,
would a docs-only change get a weaker verification tier than the harness's own final-gates contract, and did a deleted
sentinel hide a filler slot. These never change the exit code.

## What is deferred

- `/rforge:harness:setup` (create, update and adopt a harness) is planned and is not in this release.
- Drift between a harness and an upstream template beyond the shipped version is not tracked.

!!! success adhd-next "Next step"
    Fix the first `error` in your report, re-run `/rforge:harness:review`, then see the [command reference](../commands.md#rforgeharnessreview).
{% endraw %}
