---
name: {{rforge:slug}}-risk-tier
description: Package-specific risk tiers for {{rforge:slug}} - which changes need extra verification before a PR and what that verification is. Use from the gates stage, and when deciding how much checking a {{rforge:slug}} change needs.
---

# {{rforge:slug}} risk tier

TODO(rforge-harness): replace this stub with the risk tiers of this package, then delete this line. While it is present the orchestrator stops at Phase 0 and the review reports the slot as unfilled.

## What to write here

Name the changes that are riskier than a typical edit in this package, and what each must pass before a PR opens. Examples
of the kind of rule that belongs here: edits to compiled code, changes to exported function signatures, changes that can
alter computed results, and changes to files that CRAN checks closely. Write rules a reviewer could apply to a diff
without asking you.

## Tiers

| Tier | A change is in this tier when | Required before a PR |
|---|---|---|
| Low | (fill in) | `{{rforge:command_test}}` and `{{rforge:command_lint}}` pass |
| High | (fill in) | (fill in) |
