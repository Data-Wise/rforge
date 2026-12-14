{% raw %}
# Agent harness (`/rforge:harness:review` and `/rforge:harness:setup`)

!!! tip adhd-tldr "TL;DR (30 seconds)"
    - **What:** `review` audits the agent harness an R package carries (orchestrator skill, agents, pointer region, `harness:` block); `setup` creates or updates it.
    - **Why:** a harness that drifts, loses a required sentence or leaks a home path fails quietly; `review` finds it, `setup` renders it from one template.
    - **How:** `/rforge:harness:setup --new` for a new package (dry run first, then `--write`); `/rforge:harness:review` to audit; `--eco` for every package under a root.
    - **Next:** run the dry run and read the plan; fix the first `error` in a review, then re-run.

⏱️ **15 minutes** • 🔵 Intermediate • ✓ 10 sections
{ .adhd-meta }

When a README is present, review also reports [offline badge advice](badges.md).
These messages leave the harness verdict unchanged. Review never syncs badges.

## What the harness is

A harness is the set of files that tell a coding agent how to work in your package: an orchestrator skill that runs a
staged pipeline (triage, implement, gates, docs, integrate), agents for each stage, optional stats-only skills, and a short
pointer region in `CLAUDE.md` and `AGENTS.md` that sends the agent to the orchestrator. Claude Code reads `.claude/`;
Codex reads `.agents/skills/` and `AGENTS.md`. `review` checks both copies.

!!! note "Two commands"
    `review` is read-only. `setup` writes files, so it is a dry run unless you pass `--write`, and it is never auto-run by
    the orchestrator. On a package with no harness, `review` reports `status: none` and names `setup` as the next step.

## New-package runbook (`setup --new`)

```bash
python3 -m lib.harness setup . --new            # 1. read the plan; nothing is written
python3 -m lib.harness setup . --new --write    # 2. write it
python3 -m lib.harness review .                 # 3. expect only slot-unfilled warnings
```

Then three hand steps: fill the slot files (replace `TODO(rforge-harness)`), review the `harness:` block that setup appended
to `.rforge.yaml`, and commit. Setup never commits.

## Retrofit runbook (an existing package, such as a stats package)

1. `review . --format json`. A hand-written harness shows as `legacy`; nothing is changed yet.
2. `setup . --profile stats --runtimes claude,codex` (dry run). Hand-written files come back as `FOREIGN` and are left alone;
   `--new` is refused here because a harness exists.
3. Commit or stash any change to a file the plan would `UPDATE`; setup refuses to rewrite a dirty file.
4. `--write`, then `review . --expect stats --fail-on error`.
5. To claim one hand-copied file that already equals a render: `setup . --adopt <file> --write`.

To change the profile or runtimes later, edit the `profile:` or `runtimes:` line of the `harness:` block by hand and run setup
again. An existing block wins over `--profile` and `--runtimes`; a flag that disagrees is a refusal, not an override.

## Reading a plan

```text
harness setup: status=ok profile=core runtimes=claude,codex
CREATE   .claude/agents/demo-gates.md
UPDATE   CLAUDE.md          append the pointer region at the end of the file
KEPT     .claude/skills/demo-risk-tier/SKILL.md
EDITED   .claude/agents/demo-implementer.md   (diff follows)
```

| Action | Meaning |
|---|---|
| `CREATE` | new file |
| `UPDATE` | a generated file with a matching hash, or an appended region; rewritten |
| `EDITED` | hash differs: someone edited it. Shown with a diff, never overwritten |
| `FOREIGN` | no rforge header; left alone (`--adopt` can claim it) |
| `KEPT` | a slot file you own |
| `ORPHAN` | a headered file for a profile no longer requested; never deleted |
| `SKIP` | already identical |

A second `--write` after a clean first one reports only `SKIP` and `KEPT`.

## Setup refusals

Any refusal means nothing is written (exit 1).

| id | Cause and fix |
|---|---|
| `not-a-package`, `slug` | no readable `DESCRIPTION`, or the package name cannot make a slug |
| `containment`, `symlink`, `hard-link` | a target escapes the package, is behind a symlink, or has more than one hard link; fix the layout |
| `home-path` | the render, or bytes setup itself adds, would contain an absolute home path; fix the parameter that carries it. Existing hand-written text is kept and shown as `<home>` |
| `pointer-markers` | `CLAUDE.md` or `AGENTS.md` has malformed region markers; fix them by hand |
| `flag-disagrees` | `--profile` or `--runtimes` differs from the block; edit the block |
| `dirty-target` | a file setup would rewrite has uncommitted changes or is git-ignored; commit, stash or unignore it. Files setup leaves alone never trigger this |
| `untrusted-git-config` | the repository's local or worktree git config has a key outside the allowlist (any filter, diff, merge, include, extension, promisor, hooks-path, credential or `insteadOf` key can make git run a command); remove the key, inspect the config or run from a trusted checkout. Git LFS repos (`filter.lfs`) are refused in v1. The same id also covers a target inside a submodule (the message names the gitlink path). Setup never skips the dirty check instead |
| `git-status` | git status could not be read; the plan is `incomplete` |
| `git-unavailable` | a `.git` entry exists but git could not read the repository (failure, timeout, bare checkout); the dirty check was not performed, so nothing is written |
| `tracked-deletion` | a file setup would create is tracked but deleted locally; restore it or stage the deletion |
| `non-regular-file` | a harness target is a FIFO, socket or device; setup never opens it |
| `new-on-harness` | `--new` on a package that already has any harness (legacy included) |
| `adopt` | the file is not foreign or does not equal a render |
| `config-append` | `.rforge.yaml` is not a plain block-style mapping (flow style, markers, tabs, sequence), so the block cannot be appended safely; the message prints the block to add by hand |

## After a partial write

Files are written one at a time through a temp file and a rename, each after a bytes check against the plan. A mismatch or OS
error stops the run: no further file is written, nothing is deleted, no backup is made, and the status is `partial` or
`incomplete` with the written and not-written paths listed. Fix the cause and run `--write` again: written files are now `SKIP`,
the rest are still `CREATE`. The review does not run on a partial result. A concurrent edit between the check and the rename
is a documented window.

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

- Change history: setup does not append change-table rows, has no `--reason`, and there is no `record-drift` check; the table interior is hand-maintained.
- Historical contract manifests: the current manifest applies to every headered file; an unsupported template version is `INCOMPLETE` and the remedy is `setup`.
- Directory-descriptor anchoring of writes against concurrent edits.
- Drift between a harness and an upstream template beyond the shipped version is not tracked.

!!! success adhd-next "Next step"
    Run `/rforge:harness:setup` as a dry run, read the plan, then see the command reference for [review](../commands.md#rforgeharnessreview) and [setup](../commands.md#rforgeharnesssetup).
{% endraw %}
