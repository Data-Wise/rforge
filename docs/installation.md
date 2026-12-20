# 📦 Installation

!!! tip "TL;DR (30 seconds)"
    - **What:** Claude plugin installation; Codex has a separate local adapter.
    - **Why:** macOS users prefer brew; cross-platform users prefer the marketplace.
    - **How:** For Codex, use the guide below; for Claude, pick one method.
    - **Next:** [Quick Start](quickstart.md) to run your first command.

⏱️ **2 minutes** • 🟢 Beginner • ✓ 3 steps (pick ONE method, then verify)

## Codex personal plugin

For Codex, use the [Codex installation and checks guide](guides/codex-checks.md).
Register the local catalog from a reviewed checkout containing the desired
adapter, install `rforge-openai`, then restart and verify its skill names.
Source adapter 0.2.0 adds `$rforge-lint` to the two 0.1.1 skills; it is separate
from the Claude plugin version. Source changes do not update an installed copy.
The Claude methods below do not install the native Codex skills.

## Pick an install method

### Claude Code marketplace (cross-platform, recommended)

From inside Claude Code:

```text
/plugin marketplace add Data-Wise/rforge
/plugin install rforge
```

Works on macOS, Linux, and Windows. Updates with `/plugin update rforge`, or `claude plugin update rforge` in a terminal (restart Claude Code to apply).

### Homebrew (macOS, recommended for CLI users)

```zsh
brew install data-wise/tap/rforge
```

Installs the latest stable release. Update with `brew upgrade`.

To track the development branch instead:

```zsh
brew install --HEAD data-wise/tap/rforge
```

### Manual (any platform)

```zsh
git clone https://github.com/Data-Wise/rforge.git
ln -s "$(pwd)/rforge" ~/.claude/plugins/rforge
```

## Verify the install

After any method, confirm Claude Code sees the plugin:

```text
/help
```

Expected: {{ rforge.command_count }} commands prefixed `/rforge:` appear in the listing. If they
don't, restart Claude Code and try again.

A quicker confirmation from the shell:

```zsh
ls ~/.claude/plugins/rforge/commands/
```

Expected: top-level command files such as `analyze.md`, `status.md` and
`thorough.md`, plus the `r/` and `docs/` subfolders for the `r:*` and
`docs:*` commands. The authoritative list is in the [REFCARD](REFCARD.md).

## Requirements

- **Claude Code CLI** installed and configured
- **Python 3.10+** on `PATH` (for the `lib/` modules)
- **PyYAML** (optional): only `/rforge:docs:check --standard` needs it; without it that stage reports `incomplete`
- **R 4.0+** — required for all `r:*` commands and `/rforge:thorough`
  workflows. The rest of the plugin runs without R.

No MCP server or Node.js runtime is required at runtime as of v1.3.0.

## Upgrading

### From v1.x to v2.0.0 (BREAKING)

3 commands were renamed in v2.0.0. After upgrading, typing an old name
produces a verbatim error message pointing at the new name — no silent
failures. See the [v2.0.0 migration tutorial](migration/v2.0.0-rename.md)
for the mapping table and a POSIX `sed` recipe to mass-update local
scripts.

### From v0.x with rforge-mcp

If you still have the deprecated `rforge-mcp` MCP server, follow the
[migration tutorial](tutorials/migrate-from-mcp.md) (5 min) to clean up
the old install. The plugin no longer needs the MCP server as of v1.3.0.

## Uninstall

| Install method | Uninstall command |
|---|---|
| Marketplace | `/plugin remove rforge` |
| Homebrew | `brew uninstall data-wise/tap/rforge` |
| Manual | `rm ~/.claude/plugins/rforge` (removes symlink only — the clone stays) |

State files are preserved after uninstall. To remove them too:

```zsh
rm -rf ~/.rforge
```

## Troubleshooting install issues

See [Troubleshooting → Install / setup issues](troubleshooting.md#install-setup-issues)
for fixes to common install errors (plugin not loading, symlink permission
issues on macOS).

## What you get

- **{{ rforge.command_count }} slash commands** for R-package ecosystem analysis (see [REFCARD](REFCARD.md))
- **Pure-Python `lib/` modules** invokable as `python3 -m lib.<mod>` (see [Lib Modules](lib-modules.md))
- **R-aware `PreToolUse` hook** that protects roxygen-generated files
- **Validation skills** for pre-CRAN release checks (see [Hooks & Skills](hooks-and-skills.md))
- **Self-contained** — no MCP server, no Node runtime requirement

## Next steps

- [Quick Start](quickstart.md): run your first command.
- [Configuration](configuration.md): optional tuning (most users skip it).
- [Troubleshooting](troubleshooting.md): if `/help` shows no `/rforge:` commands.
