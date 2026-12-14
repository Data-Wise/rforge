---
name: rforge:harness:review
description: Read-only audit of an R package's agent harness (skills, agents, pointer region, contract sentences, runtime drift)
argument-hint: "[path] [--format text|json] [--fail-on none|warn|error] [--expect core|stats] [--eco]"
arguments:
  - name: path
    description: Package root (defaults to the current directory); with --eco, the root searched for packages.
    required: false
    type: string
  - name: format
    description: text (default) or json
    required: false
    type: string
    default: text
  - name: fail-on
    description: "Exit-code threshold: none (always 0), warn or error. Default: none. Does not change the report."
    required: false
    type: string
    default: none
  - name: expect
    description: "Require a harness of this profile (core or stats). A missing, legacy or different-profile harness becomes an error."
    required: false
    type: string
  - name: eco
    description: Review every package found under the path (bounded discovery) and print a summary table.
    required: false
    type: boolean
    default: false
---

# Harness Review

Audit the agent harness of an R package: the `.claude/` and `.agents/` skills and agents, the pointer
region in `CLAUDE.md` and `AGENTS.md`, and the optional `harness:` block in `.rforge.yaml`. Static and
read-only: it reads files inside the package, never writes, never runs R and never follows a symlink out
of the package.

`/rforge:harness:setup` creates or updates a harness. When a package has no harness, `review` reports
`status: none` and names `setup` as the next step.

Include offline badge advisories from the report. They do not change the harness verdict. Never initiate a sync or network check.

## Usage

```
/rforge:harness:review [path] [--format text|json] [--fail-on none|warn|error] [--expect core|stats] [--eco]
```

## Process

```bash
python3 -m lib.harness review [path] [--expect core|stats] [--fail-on none|warn|error] --format json
python3 -m lib.harness review <root> --eco --format json
```

Run it with `--format json`, then summarize. Never pass anything that writes: `review` has no write flag.

## What it checks

Each finding has an `id`, a `severity` (`error`, `warn`, `info`), a `path` and a `message`.

| id | What it checks |
|---|---|
| `structural` | frontmatter has `name` and `description`; names match file names; the orchestrator references only existing agents and skills; pointer markers are well formed |
| `header-invalid` | a harness file has a missing, duplicate, malformed or wrong header (headered mode only) |
| `artifact-missing` | a file or pointer region the harness should have does not exist (headered mode only) |
| `placeholder` | no unsubstituted `{{rforge:NAME}}` token |
| `home-path` | no absolute home path (a macOS or Linux home directory, or a leading `~/`) in a harness file |
| `template-drift` | the stored hash differs from the file (hand edit), or the template version differs from rforge's |
| `foreign` | a file in a harness path that rforge does not manage (info) |
| `runtime-drift` / `slot-drift` | the `.claude` and `.agents` copies differ outside the allowed per-runtime blocks |
| `contract` | each required sentence (`Source:`/`Verdict:` lines, stale-report check, leak scan, triage phase, entry-point directive) is present, verbatim, once, in order |
| `push-authority` | the push rule each runtime copy states disagrees with `harness.push_authority` |
| `slot-unfilled` | a slot file still holds `TODO(rforge-harness)` |
| `ignore-entries` | `.gitignore` or `.Rbuildignore` entries missing |
| `block-missing` | the `harness:` block is invalid; with `--expect`, a missing, legacy or different-profile harness |
| `runtime-block` | a runtime copy holds the other runtime's block, or block markers are unbalanced |
| `agents-size` | `AGENTS.md` is larger than 24 KiB (Codex's default combined cap is 32 KiB) |
| `config-unreadable`, `unreadable` | a required file could not be read; the report ends `INCOMPLETE` |

`contract` is tamper-evidence, not semantics: it proves the canonical sentences are still there, not that
they still mean what they said.

## Legacy and headered mode

Mode is one state per package.

- **headered**: any harness file carries an rforge header, or `.rforge.yaml` has a `harness:` block, or the
  pointer region markers exist. Every check runs at full severity.
- **legacy**: a hand-written harness with no rforge header, no block and no markers (for example medfit
  today). Header, missing-artifact, hash and drift checks are skipped; `home-path`, `runtime-drift` and
  `contract` run at `warn`, with a looser keyword contract; `block-missing` is `info`.
- **none**: no harness at all. `status: none`, exit 0 unless `--expect` was given.

A harness file whose header was deleted does not turn the package legacy: it is `header-invalid`.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | `--fail-on none` (default), a clean review, or `status: none` without `--expect` |
| 1 | the highest severity reached the `--fail-on` threshold |
| 2 | with `--fail-on warn` or `error`: the review is `INCOMPLETE` or `NOT AUDITED`, checked before severity |

The text report ends `INCOMPLETE` or `NOT AUDITED` instead of "no findings" when it could not finish.

## `--eco`

Discovers packages under `<root>` (depth 4, at most 500 directories; hidden directories are skipped; directory
symlinks are never followed; it does not descend into a package), reviews each, and prints a table of package,
status, errors, warns and infos. An unreadable directory, an unreadable `DESCRIPTION`, a skipped symlink or an
exhausted limit marks the summary `INCOMPLETE`; an empty discovery is `NOT AUDITED`. The exit code is the worst
of the packages and the discovery.

## Advisory checklist (not gating)

After the report, answer these from the files, quote the evidence, and label each answer `advisory`. They
never change the exit code.

1. For each skill `description`, write one should-trigger and one should-not-trigger prompt, including a near
   miss another skill owns. Does the description route correctly?
2. Is any slot text still placeholder prose that `slot-unfilled` does not catch?
3. Would a docs-only change receive a weaker verification tier than the harness's own final-gates contract?
4. Did a deleted sentinel hide a filler slot?

## Output Format

```markdown
## Harness review: {package} (mode: {legacy|headered|none}, profile: {core|stats|-})
errors {n} / warns {n} / infos {n}

### Errors
- [{id}] {path}: {message}

### Warnings
- [{id}] {path}: {message}

### Advisory checklist (not gating)
- {item}: {answer with evidence}

### Next step
{one action, e.g. fix the first error, or "no harness: setup will create one"}
```

## Examples

```bash
# Review the current package
python3 -m lib.harness review . --format json

# CI gate: fail on any error, and require the stats profile
python3 -m lib.harness review . --expect stats --fail-on error

# Every package under an ecosystem root
python3 -m lib.harness review ~/projects/r-packages/active --eco --fail-on none
```

## Guarantees

- Read-only: no writes, no network, no R, no commit.
- Findings never contain absolute paths.
- Never follows a symlink out of the package; an unreadable required file is `INCOMPLETE`, not a pass.

## Related

- `/rforge:docs:check` - documentation content audit
- `/rforge:restore` - recap a package's state at session start
