# Package badges and the mediationverse dashboard

Approved design · 2026-12-13 · Both phases implemented locally. The seven-package live audit classified all observed signals. The dashboard and guidance merged into mediationverse dev in PR #56 (a4f0b58). All four post-merge checks passed. The rforge command remains unreleased.

Help maintainers see which claims a README can support and preview safe
corrections. Accuracy takes priority over badge count or uniform styling.

## One command

| Invocation | Effect |
| --- | --- |
| `/rforge:badges` | Audit the current package offline. |
| `/rforge:badges --eco` | Audit manifest members and the dashboard. |
| `/rforge:badges --live` | Also verify external evidence for the selected scope. |
| `/rforge:badges --sync` | Show a proposed README diff. |
| `/rforge:badges --eco --sync` | Preview both dashboard tables and workflow links. |

Append `--write` to a reviewed sync to apply it. Reject `--write` alone.
Ecosystem sync edits only the dashboard. Run package sync in each selected
repository. Keep JSON and severity thresholds in the Python CLI.

## Evidence and display

Use one standard-library module, `lib/badges.py`, for discovery, comparison,
rendering and guarded writes. Reuse `lib/discovery.py` for manifest membership
and repository names, and `lib/runiverse.py` for live build evidence. Read exact
package spelling from DESCRIPTION, e.g. `RMediation` versus repo `rmediation`.
Use existing declarations and conventions. Add no new configuration schema.

- Preserve author-declared lifecycle claims and their links. Flag missing or
  contradictory declarations for human review. Never promote maturity.
- Include CRAN for published packages, R-universe for registered packages and
  Codecov for operational coverage. Treat manifest publication states as
  recorded hints. Unknown evidence cannot justify adding or removing a badge.
  Registration alone cannot establish binary availability.
- Discover the actual check workflow and production branch. Pin README build
  badges to that branch. Prefer Shields.io, accept native endpoints and check
  meaningful alternative text and matching destinations. Preserve optional
  website badges. Keep repo status and manual R-hub history on the hub.
- With `--live`, report the source and observation time. Compare applicable
  runs with branch HEAD. Report passing, failing, pending, stale when relevant
  changes are uncovered, or unknown when evidence is insufficient. Show manual
  runs with dates. Report disagreements without updating the manifest.
- Generate two tables in one marked region of mediationverse/STATUS.md.
  Package status covers lifecycle, CRAN version and checks, and R-universe.
  Development covers production and dev checks and coverage. Distinguish
  absent branches from unavailable results. Refresh recognized Site build
  and R-hub history links under Quick Links. Preserve handwritten prose
  and keep transient observations out of generated diffs.

Report file, line where applicable, severity, evidence and suggested action.
Incorrect identities, nonexistent targets and false claims are errors.
Duplicates, missing applicable badges, stale or unpinned signals are warnings.
Style is informational. Report incomplete verification explicitly.

## Safe synchronization

1. Identify the authoritative README using generation notices and package
   instructions. Stop on ambiguity. Scan the whole header for duplicates.
2. Preview changes inside `<!-- badges: start -->` and `<!-- badges: end -->`.
   Show any unambiguous relocation of recognized header badges in the diff.
   Preserve custom badges, scientific qualifications and unrelated bytes.
   Refuse malformed markers or ambiguous ownership. For a missing block,
   offer insertion only at an unambiguous location.
3. Before replacement, verify the reviewed diff still applies to unchanged
   inputs. Re-preview on drift. Reject direct writes on main, dirty targets,
   symlinks and paths escaping the repository. Skip identical output.
4. Never execute README code. If derived Markdown needs rebuilding, report
   `render-required` with the package's command. Verify parity on re-audit
   before declaring completion.

## Delivery and acceptance

**Phase 1 — Package audit and sync.** Ship command help, reference, guide,
tests and the offline engine. Use committed fixtures in CI and isolated copies
for the pilot.

| Pilot | Required result |
| --- | --- |
| medfit | Recognize badges outside the markers without duplication. |
| probmed | Preserve stable core and experimental estimands in README.qmd. |
| missingmed | Resolve check.yml without inventing R-CMD-check.yaml. |

Test positive and negative rules, zero default network calls, refusal on
unsafe edits, byte preservation and an empty second diff. For probmed,
verify the output after a separately authorized `quarto render README.qmd`.

**Phase 2 — Ecosystem and live checks.** Add dashboard sync, live evidence
and read-only diagnostics in `/rforge:harness:review`. Exercise outages,
mixed platform results, branch drift and dashboard parity. Verify all seven
packages with zero errors and justified warnings. Run both repository gates
and independent review before integration.

Defer package creation, registration proposals, new workflows, OpenSSF and
other command integrations. No background monitor, migration command,
render flag, persistent plan store or cross-repository transaction.
