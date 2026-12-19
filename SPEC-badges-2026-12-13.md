# Package badges and the mediationverse dashboard

Approved design · 2026-12-13, amended 2026-12-18 · Phases 1 to 3 implemented. The seven-package live audit classified all observed signals. The dashboard and guidance merged into mediationverse dev in PR #56 (a4f0b58). All four post-merge checks passed. The rforge command remains unreleased.

**Amended 2026-12-18:** the maintainer adopted one identical badge set for the
README, the site sidebar and the hub (see "Standard badge set" below). That
set supersedes the earlier "repo status and R-hub on the hub only" rule.
Phase 3 brings `lib/badges.py`, its tests and `docs/guides/badges.md` into
line with it. The hub keeps one extra column, the dev-branch check (decided
2026-12-18).

Help maintainers see which claims a README can support and preview safe
corrections. Accuracy comes first: a badge in the standard set appears only
where its evidence applies (for example, CRAN badges only for CRAN packages).

## One command

| Invocation | Effect |
| --- | --- |
| `/rforge:badges` | Audit the current package offline. |
| `/rforge:badges --eco` | Audit manifest members and the dashboard. |
| `/rforge:badges --live` | Also verify external evidence for the selected scope. |
| `/rforge:badges --sync` | Show a proposed README diff. |
| `/rforge:badges --eco --sync` | Preview the dashboard rows and workflow links. |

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
  meaningful alternative text and matching destinations. Show repo status in
  every place the standard set appears. Drop R-hub badges everywhere: manual
  runs go stale and showed "failing" or "no status" in the 2026-12-18 audit.
- With `--live`, report the source and observation time. Compare applicable
  runs with branch HEAD. Report passing, failing, pending, stale when relevant
  changes are uncovered, or unknown when evidence is insufficient. Show manual
  runs with dates. Report disagreements without updating the manifest.
- In one marked region of mediationverse/STATUS.md, show each package's
  standard set in the same two rows as its README, plus a hub-only
  dev-branch check column. Distinguish absent
  branches from unavailable results. Refresh recognized Site build links
  under Quick Links and drop R-hub history links. Preserve handwritten
  prose and keep transient observations out of generated diffs.

## Standard badge set (decided 2026-12-18)

One identical set, in the same order, in the README badge block, the pkgdown
sidebar `package` component and the hub dashboard. Two labeled rows. In the
README the rows are one paragraph joined by `<br>`, so a release-mode pkgdown
site hides the whole block and the sidebar carries the badges instead.

**Install and cite** (Yazd colors: `color=0b5d5e&labelColor=49465f`)

| Badge | Applies to | Source |
| --- | --- | --- |
| CRAN version | CRAN packages | `img.shields.io/cran/v/<Pkg>?label=CRAN` |
| r-universe version | registered packages | Shields dynamic JSON, `data-wise.r-universe.dev/api/packages/<Pkg>`, `$.Version` |
| GitHub release | all | `img.shields.io/github/v/release/<owner>/<repo>?label=GitHub` |
| Paper | packages with their own paper | static badge linking to the DOI |
| License | all | static short form from DESCRIPTION (`GPL (>= 3)` → GPL-3, `MIT + file LICENSE` → MIT); links to LICENSE, else DESCRIPTION |
| Downloads | CRAN packages | Shields dynamic JSON, `cranlogs.r-pkg.org/downloads/total/last-month/<Pkg>`, `$[0].downloads`, label `downloads/month`; links to `www.r-pkg.org/pkg/<Pkg>` |

**Health** (each service's own status colors)

| Badge | Applies to | Source |
| --- | --- | --- |
| Lifecycle | all | author-declared; never promoted |
| Repo status | all | repostatus.org |
| CRAN checks | CRAN packages | `badges.cranchecks.info/worst/<Pkg>.svg` |
| R-CMD-check | all | Shields workflow status, production branch |
| Codecov | packages where Codecov reports | `codecov.io/gh/<owner>/<repo>/branch/<production branch>/graph/badge.svg`; omit until coverage runs in CI |
| Website | packages with a pkgdown workflow | Shields workflow status, production branch |
| Commits since release | all | `img.shields.io/github/commits-since/<owner>/<repo>/latest/dev` |

Not in the set: R-hub (stale manual runs), the r-universe `:registry` badge
(universe-wide, stays green when one package fails), Shields `cran/r` and
`cran/dm` (both return 404), the GitHub license badge (fails on four repos),
OpenSSF Scorecard (repos not scored). Decision record:
`Engineering/50_packages/medfit/DECISIONS-mediationverse-badges-2026-12-18.md`
in the maintainer's vault.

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

**Phase 3 — Standard set (done, 2026-12-18).** `lib/badges.py` reads the two
labeled rows and a trailing `<br>`, recognizes the Shields r-universe,
cranlogs, release, commits-since, license and paper badges and CRAN checks,
keeps repo status in the README, flags R-hub badges (`rhub`) and drops them on
sync, checks row placement and order (`standard`), missing applicable badges
(`missing`) and parity with the `_pkgdown.yml` sidebar (`sidebar`), and notes
a README without the rows (`layout`). The dashboard is one table: Package,
Install and cite, Health, and a hub-only dev column. Earlier layouts still
migrate. The standard was first applied by hand to RMediation (#209),
medrobust (#63) and medsim (#75), all merged.

Defer package creation, registration proposals, new workflows, OpenSSF and
other command integrations. No background monitor, migration command,
render flag, persistent plan store or cross-repository transaction.
