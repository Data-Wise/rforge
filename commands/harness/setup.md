---
name: rforge:harness:setup
description: Plan (dry run, default) or write the agent-harness files of an R package; never overwrites an edited file
argument-hint: "[path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--write] [--format text|json]"
arguments:
  - name: path
    description: Package root (defaults to the current directory).
    required: false
    type: string
  - name: profile
    description: "core or stats. Used only when the package has no `harness:` block; an existing block wins."
    required: false
    type: string
  - name: runtimes
    description: "Comma-separated runtimes: claude, codex. Used only when the package has no `harness:` block."
    required: false
    type: string
  - name: new
    description: A package with no harness yet. Profile defaults to core; prints the three things a person must do next. Refused when any harness exists, legacy included.
    required: false
    type: boolean
    default: false
  - name: adopt
    description: Add an rforge header to one foreign file whose content equals a template render; otherwise refuse.
    required: false
    type: string
  - name: write
    description: Apply the plan. Without it, setup prints the plan and stops.
    required: false
    type: boolean
    default: false
  - name: format
    description: text (default) or json
    required: false
    type: string
    default: text
---

# Harness Setup

Create or update the agent harness of an R package: the `.claude/` and `.agents/` skills and agents, the pointer
region in `CLAUDE.md` and `AGENTS.md`, the `harness:` block in `.rforge.yaml`, and the ignore entries. The default is
a dry run that prints a plan. Nothing is written without `--write`.

This command writes files. It is recommend-only for the orchestrator: never run it for the user without an explicit
request, and never add `--write` unprompted.

## Usage

```
/rforge:harness:setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] [--adopt FILE] [--write] [--format text|json]
```

## Process

```bash
python3 -m lib.harness setup [path] [--profile core|stats] [--runtimes claude,codex] [--new] --format json
python3 -m lib.harness setup [path] ... --write --format json
```

1. Run the dry run first and show the plan. Quote each refusal and each `EDITED` diff.
2. Only after the user agrees, run the same command with `--write`.
3. Report the written files and the `review` findings that follow (expected: `slot-unfilled` warnings only).

## Plan actions

| Action | Meaning |
|---|---|
| `CREATE` | the file does not exist; setup writes it |
| `UPDATE` | a generated file whose stored hash matches its content (no hand edit); setup rewrites it to the current template |
| `EDITED` | a generated file whose hash differs (someone edited it); reported with a diff, never overwritten |
| `FOREIGN` | a file in a harness path with no rforge header; left alone (`--adopt` can claim one) |
| `KEPT` | a slot file (yours to fill); never rewritten |
| `ORPHAN` | a headered file of a profile no longer requested; reported, never deleted |
| `SKIP` | already identical to what setup would write |

## Refusals

A refusal means nothing is written (exit 1). Fix the cause and run again.

- **not-a-package**: the path is not a directory, or `DESCRIPTION` is missing or not UTF-8.
- **slug**: the `Package:` field cannot make a skill-name slug.
- **containment, symlink, hard-link**: a target resolves outside the package, a path component or pointer file is a symlink, or a target has more than one hard link.
- **home-path**: rendering, or any byte setup itself adds to a file, would contain an absolute home path. A home path already in a hand-written file outside setup's region is kept, and plan diffs and messages show it as `<home>`.
- **pointer-markers**: `CLAUDE.md` or `AGENTS.md` has malformed region markers.
- **flag-disagrees**: `--profile` or `--runtimes` differs from the `harness:` block. Precedence: an existing block wins. Changing profile or runtimes is a hand edit of the block, then run setup again.
- **dirty-target**: a file setup would rewrite (UPDATE, an appended region, an adopted header) has uncommitted changes or is git-ignored, and differs from the bytes setup would write. Files setup leaves alone (`EDITED`, `FOREIGN`, `KEPT`) never cause this refusal. A dirty file identical to the render is `SKIP`, so a second run after an uncommitted first run is idempotent. Outside a git repository the check is skipped and the plan says so.
- **untrusted-git-config**: before running `git status`, setup reads the repository's local (and worktree) config with `git config` only, and refuses (writing nothing) on any key not on an allowlist: core file-mode and line-ending keys, `core.fsmonitor=false`, `user.name`/`user.email`, `init.defaultBranch`, `branch.*.remote|merge|rebase`, `remote.*.url|fetch|pushurl`, `submodule.*.active|url`, and `gc.*`, `pull.*`, `push.*`, `color.*`, `advice.*`. Everything else (any `filter.*`, `diff.*`, `merge.*`, `include.*`, `extensions.*`, `remote.*.promisor`, `core.*Command`, `core.hooksPath`, `credential.*`, `url.*.insteadOf`) can make git run a command and is refused. The message names the first keys, never the values. Remove the key, inspect the repository config, or run setup from a trusted checkout; Git LFS repos use `filter.lfs` and are refused in v1. `git status` runs with `--ignore-submodules=all`, and every destination (created or rewritten) that is, or sits inside, a submodule gitlink is refused with the gitlink path (a submodule's own config is never read). System, global and command-line config are trusted. The dirty check is never skipped instead.
- **new-on-harness**: `--new` on a package that already has any harness, legacy included.
- **adopt**: the `--adopt` file is not foreign, or does not equal a render (the refusal shows a diff summary); a file with CRLF line endings is refused, because setup writes LF only.
- **config-append**: the `harness:` block cannot be appended to `.rforge.yaml` safely: the file is not a plain block-style mapping (flow mapping or sequence, scalar, `---`/`...` markers, tab indentation, byte-order mark, anchors) or the result would not parse. The message prints the block to add by hand.
- **git-unavailable**: a `.git` entry exists but git could not report on the repository (it failed, timed out, or the checkout is bare). The dirty check was not performed, so nothing is written (a dry run still prints the plan and exits 1). A directory with no `.git` above it still skips the check and says so.
- **tracked-deletion**: a file setup would create is tracked by git but missing from the working tree (deleted locally). Restore it or stage the deletion first.
- **non-regular-file**: a harness target is a FIFO, socket or device; setup never opens it.

Not run on a partial or incomplete result: `review` runs after a full write only.

## What it never does

- Commit, push, or write outside the package.
- Overwrite an edited file (`EDITED` stays reported).
- Write backup files or delete anything (`ORPHAN` and `FOREIGN` stay).
- Rewrite the `harness:` block of an existing `.rforge.yaml`. It appends a block only when none exists, and refuses (`config-append`) when it cannot append safely. Setup records no change history in v1 and has no `--reason`.
- Follow a symlink.

## `--new` runbook

```bash
python3 -m lib.harness setup . --new            # plan
python3 -m lib.harness setup . --new --write    # write
```

Then, by hand: (1) fill the slot files (`TODO(rforge-harness)`), (2) review the `harness:` block in `.rforge.yaml`, (3) commit.

## `--adopt FILE`

Adds a generated header to one foreign file whose content equals a template render, so setup manages it from then on. A file that differs from the render is refused with a diff summary.

## Partial writes and retry

Files are written one at a time through a temp file and a rename. Before each file, setup checks that its bytes still equal what the plan saw. A mismatch or an OS error stops the run: nothing further is written, nothing is deleted, no backup is made, and the status is `partial` (some written) or `incomplete` (none). The message lists written and not-written paths. Retry rule: fix the cause and run `--write` again; written files are then `SKIP` and the rest are still `CREATE`.

Documented window: the check and the rename are not atomic, so an edit between them can be lost. Directory-descriptor anchoring is deferred.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | plan produced, or applied with no `review` error |
| 1 | refusals, or the post-write `review` has an error finding |
| 2 | usage error, `partial`, `incomplete`, or an incomplete post-write review |

## Examples

```bash
# Dry run on the current package
python3 -m lib.harness setup . --format json

# A new package, stats profile, both runtimes
python3 -m lib.harness setup . --profile stats --runtimes claude,codex --write

# Claim one hand-copied file
python3 -m lib.harness setup . --adopt .claude/agents/mypkg-gates.md --write
```

## Guarantees

- Dry run by default; no network, no R, no commit.
- Plan and write share one render: the writer applies the planned bytes, it does not recompute them.
- Git is called with `core.fsmonitor=false` and no repo hooks, so a repository cannot run commands through setup.

## Related

- `/rforge:harness:review` - read-only audit of the harness
- `/rforge:docs:check` - documentation content audit
