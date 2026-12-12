# {{rforge:slug}} harness tools registry

Agents and skills name a **role**; this table says which tool fills it. Update a row when its tool changes.

| Role | Preferred tool | Alternative |
|---|---|---|
| Test runner | `{{rforge:command_test_cell}}` | `testthat::test_file()` for one file |
| Lint | `{{rforge:command_lint_cell}}` | none |
| Package check | `{{rforge:command_check_cell}}` | `devtools::check()` |
| Documentation build | `devtools::document()` | none |
| Spelling | `spelling::spell_check_package()` | none |
| GitHub (PRs, checks, logs) | `gh` CLI | GitHub web |
| R package workflow helpers | rforge plugin (`/rforge:*`) | devtools directly |
| Adversarial review | a fresh reviewer session or a second model | none |
<!-- stats-only:start -->
| Independent reference for computed results | declared in the `{{rforge:slug}}-oracle-check` skill | none |
<!-- stats-only:end -->
