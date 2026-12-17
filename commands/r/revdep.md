---
name: rforge:r:revdep
description: Reverse-dependency check against CRAN downstream packages (revdepcheck)
argument-hint: "[package]"
arguments:
  - name: package
    description: Package path (defaults to current directory)
    required: false
    type: string
---

# R Package Reverse-Dependency Check

Run `revdepcheck::revdep_check()` — a hard CRAN obligation for API-changing
updates. **External CRAN downstream deps**, distinct from rforge's internal
`/rforge:deps`/`/rforge:impact` (ecosystem edges).

`revdepcheck` is optional — if `engine_missing` includes it, report 🟡 + hint.
Note: this can be slow (it builds downstream packages).

## Process
```bash
python3 -m lib.rcmd --kind revdep --path "<path>"
```

## Output Format
```markdown
## Reverse Dependencies: {package} v{version}
### Status: {🟢 none broken / 🔴 broken downstream or incomplete check}
- Broken: {revdep.broken}
- New problems: not measured yet (`revdep.new_problems` is always empty, #242)
- Failed checks: {revdep.failures}
{If the engine fails or results are missing, report incomplete and request a rerun.}
{If broken/problems: list each; point at revdep/problems.md}
### Recommended Actions
{Contact affected maintainers ≥2 weeks ahead; note in submission. Only report clean for an ok result with no failures.}
```

## Related Commands
- `/rforge:r:cran-prep` — runs revdep as part of the submission gate
- `/rforge:deps` / `/rforge:impact` — **internal** ecosystem deps (not CRAN downstream)
