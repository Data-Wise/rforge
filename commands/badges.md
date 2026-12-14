---
name: rforge:badges
description: Audit one R package's README badges offline and preview or apply a reviewed edit
argument-hint: "[path] [--sync [--write]]"
arguments:
  - name: path
    description: Package root (defaults to the current directory)
    required: false
    type: string
  - name: sync
    description: Preview badge edits
    required: false
    type: boolean
    default: false
  - name: write
    description: Apply the confirmed preview with --sync
    required: false
    type: boolean
    default: false
---

# /rforge:badges

## Usage

```bash
/rforge:badges [path] [--sync [--write]]
```

Resolve the package root before changing directories. From the plugin root run
`python3 -m lib.badges --path "<absolute package root>"` with the requested
flags. Reject standalone `--write`. Report the source, findings and any diff.
An offline audit cannot establish publication, build success or coverage.

For `--sync --write`, use an interactive terminal. Show the actual pending
diff and wait for explicit approval before entering `yes`. Never pipe an
automatic answer. If interactive input is unavailable, show the preview
and give the user the exact command. Exit 2 means blocked or incomplete.
Report any `render-required` instructions without executing README code.
Never commit, push, render or edit another repository from this command.
