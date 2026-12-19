# Spec: Yazd site standard (what the standard is) — V1

Status: draft for owner review (2026-12-19), revised after the agy adversarial review (see "Review triage"). No code. Companion to `SPEC-docs-check-standard-2026-12-18.md` (#262), which is the checker; this spec defines the thing the checker checks.

## Evidence (read-only, 2026-12-19; labels say how each fact was obtained)

| # | Fact | Source | Label |
|---|---|---|---|
| E1 | Yazd Series: eight hexagon marks (medfit, RMediation, probmed, mediationverse, medrobust, medsim, missingmed, mediation-planning), three treatments (Original, External Nastaliq, Inside). Status line: "No adoption approved". | `mediation-planning` worktree `~/.worktree/yazd-branding/mediation-planning`, branch `codex/yazd-branding`, commit `613e776` (2026-12-13) | read; commit is local only (no remote branch, no PR found) |
| E2 | The Design Guide lists the core palette: indigo #1D1946, blue #103979, teal #008F89, turquoise #29D6C1, gold #F6BF49, clay #C16136, ochre #DF952C, ivory #FFF5E3, sand #F1BD78, dark blue-green #13394B. | `branding/Design-Guide.md` (same worktree) | read |
| E3 | medfit ships the website: windcatcher logo (Inside variant), light and dark themes, example-first homepage with a Persian star pattern, jade code blocks in light mode and midnight indigo in dark mode, system-or-saved theme choice. | medfit PR #639 (`17279bff`, 2026-12-13), `pkgdown/brand/README.md`, `NEWS.md` 0.23.0 | read |
| E4 | `pkgdown/extra.scss` tokens differ from the Design Guide: `$yz-teal` #0b5d5e (guide #008F89), `$yz-ochre` #c8902e (guide #DF952C), `$yz-ivory` #f6efdc (guide #FFF5E3). Fonts: Inter and Fira Code. | medfit `pkgdown/extra.scss` | read |
| E5 | Live stylesheets (GitHub API, 2026-12-19): `rmediation@dev`, `medrobust@dev` and `medsim@dev` are byte-identical (sha256 0d166c0f12f2, 215 lines). `medfit@main` differs from them by 6 lines (209 lines). `mediationverse@dev` differs by 14 lines (219 lines, hub). `probmed@main` has diverged by 348 differing lines (339 lines; its own homepage pilot). | `gh api repos/Data-Wise/*/contents/pkgdown/extra.scss`, `shasum`, `diff` | measured; supersedes the earlier local-clone line counts, which were stale |
| E6 | probmed's homepage pilot ran 127 site expectations (planted defects included), a 4-width phone and zoom check, Lighthouse accessibility 100 on both builds, and 152 internal links crawled. | probmed `tasks/todo-homepage-pilot.md` | read; not re-run |
| E7 | Issue #262 says the standard was applied by hand on 2026-12-18 to five package sites and the hub, and records the decision that rforge bundles the reference stylesheet, the eight marks and the favicon recipe, while mediation-planning keeps the written standard (menu and page rules). | `gh issue view 262` | read |
| E8 | mediation-planning has no written site standard on its main checkout (`standards/` has adhd, code, documentation, project, workflow only). | `ls`, `grep` on the checkout (stale: on `docs/missingmed-0.6.0`) | read; the checkout is stale |
| E9 | Yazd stylesheet present: medfit (main, dev), probmed (main, dev), rmediation, medrobust, medsim, mediationverse (dev only; their `main` lacks it or has an older file). `missingmed` has no `pkgdown/extra.scss` on main or dev. `mediation-planning` has no pkgdown theme. This agrees with #262 (applied 2026-12-18) and corrects my earlier local-clone scan. | `gh api repos/Data-Wise/*/git/trees/{main,dev}` | measured; unreleased on `main` for four repos |
| E10 | rforge's own site is MkDocs Material, not pkgdown. It has no Yazd and is not a mediationverse package. | `mkdocs.yml` | read |

## Assumptions

1. The standard governs pkgdown sites of mediationverse packages and the hub; rforge's MkDocs site is out of scope unless the owner says otherwise (Q1).
2. "Yazd" means the visual identity (marks, palette, fonts, theme behavior), and "the standard" adds structural rules (menu, badges, page set) already partly enforced by `/rforge:badges` and planned in #262.
3. The shipped medfit site (E3) is the reference implementation; the Design Guide (E1, E2) is the design intent. Where they disagree (E4) the owner decides which wins (Q2).
4. This spec stays in rforge. The written standard's permanent home is mediation-planning (E7) but writing there needs a separate permission (Q7).

## Objective

Write down, once, what a Yazd-standard mediationverse site is, in testable terms, so (a) the three or more divergent theme copies converge, (b) `docs:check --standard` (#262) has an unambiguous reference, and (c) a new package site can adopt it without copying from a sibling. Success looks like: an owner can read one document and one bundled reference stylesheet and tell, for any package, what is required, what is optional and what is package-local.

User: the maintainer (Davood) and rforge as the checker. Not end readers.

## Tech stack

pkgdown (Bootstrap 5, bslib), SCSS, SVG/PNG/webmanifest assets, Inter and Fira Code. The checker side is rforge Python 3.10+ stdlib plus PyYAML (decided in #262).

## Commands

```
# reproduce the medfit/probmed site checks (from the package repo, scratch build dir)
Rscript -e 'pkgdown::build_site(preview=FALSE, override=list(destination=Sys.getenv("SITE_OUT"), development=list(mode="devel")))'
node scripts/check-homepage.cjs http://127.0.0.1:PORT/dev/ "$QA/screens" base.json cand.json   # probmed
# rforge side (after #262 PR 1)
python3 -m lib.docaudit PATH --standard
PYTHONPATH="$PWD" python3 -m pytest tests/test_sitestd.py -q
```

## Project structure

```
rforge/SPEC-yazd-site-standard-2026-12-19.md     this spec (root, per repo convention)
rforge/lib/sitestd_assets/                       bundled reference (stylesheet, marks, favicon recipe, manifest)   [#262 PR 1]
pkg/pkgdown/extra.scss                           reference block + package-local block
pkg/pkgdown/brand/  pkg/pkgdown/favicon/         marks and icons
mediation-planning/standards/site/               written standard (owner decision E7; separate permission)
```

## Standard sections this spec must settle (content, one subsection each in V1 of the standard)

1. **Marks and lockups.** Which treatment ships (Inside, per E3), the exact `viewBox` (#262 says `-30 0 460 460`), transparency, logo size on desktop and phone, favicon set and sizes, webmanifest names, relative paths for the dev subdirectory.
2. **Tokens.** One named set of light and dark tokens with contrast ratios, and a rule for why a token may differ from the Design Guide (E4).
3. **Typography.** Inter and Fira Code, fallbacks, and the `bootswatch` ban (#262: litera sets paragraphs in Georgia).
4. **Theme behavior.** Follows system preference, saves a manual choice, works without JavaScript, keyboard focus and hover states.
5. **Homepage pattern.** Example-first layout, badge rows, action links, minimum 24 px link height, results panel (probmed/medfit).
6. **Code blocks.** Jade in light, midnight in dark, readable inline code in both.
7. **Navigation.** Menu limits (at most 8 left items, 7 links per group), no emoji, no maintainer links, each article in exactly one menu (#262 list).
8. **Accessibility and layout gates.** The probmed pilot's checks (E6) restated as acceptance tests with thresholds.
9. **Local zone.** A marked area in `extra.scss` for package-local rules and the byte-for-byte rule outside it (#262 check 1).
10. **Change process.** Who may change the reference, how a change is versioned, how packages are told (bundle version in every finding).

## Code style

One reference stylesheet with explicit markers; package-local rules only between them:

```scss
/* >>> yazd-standard v1 (do not edit) */
$yz-indigo: #1D1946;
:root { --yz-page: #fffcf6; --yz-ink: #{$yz-indigo}; }
[data-bs-theme="dark"] { --yz-page: #121528; --yz-ink: #f6efdc; }
/* <<< yazd-standard v1 */
/* >>> package-local */
/* <<< package-local */
```

Naming: `--yz-*` custom properties and `$yz-*` SCSS variables, as medfit uses today.

## Testing strategy

- The standard's rules are checked by #262's planted-defect tests (one per rule, plus a conforming fixture). This spec adds no code.
- Each rule in the standard carries an id, a severity and the evidence that justifies it (E-number or run), so a rule cannot exist without a reason.
- Convergence is measured, not asserted: after adoption, `diff` of the outside-marker bytes across packages must be empty.
- The rendered-site gates (E6) stay package-side, run locally, and are reported as evidence, not enforced by rforge (no browser in rforge CI).

## Boundaries

- Always: label every claim read vs measured vs unverified; keep the Design Guide's Persian text and the Latin identifiers exactly as written; US English in prose.
- Ask first: writing to mediation-planning, medfit, probmed or any package repo; changing a token value; adding a dependency to rforge; putting a font file in the bundle (license).
- Never: push the unpushed `codex/yazd-branding` commit (and never record its sha as provenance: `613e776` is unreachable until it is pushed, Q11); edit a package's `extra.scss` from rforge before the sync surface exists; copy font files or artwork into rforge without a provenance check (#262 agy note); claim the Design Guide is approved (E1 says "No adoption approved").

## Decisions from the grill (2026-12-19; ledger: `GRILL-yazd-site-standard-2026-12-19.md`)

- D1 Shipped medfit tokens are authoritative over the Design Guide palette (settles Q2).
- D2 Current state is verified through the GitHub API, not local clones (E5, E9).
- D3 Reference stylesheet = medfit's 209 lines plus the badge-paragraph rule and reduced motion; `.tldr` and `.time-line` stay hub-local.
- D4 Badge applicability is evidence-derived, one written trigger per badge (13 badges), no new config key.
- D5 `--sync` may insert derivable badges (license, GitHub release, commits since release, CRAN version, downloads, CRAN checks) behind preview and `--write`; lifecycle, paper and repo status stay human-only. This changes the current "sync never adds" rule and needs #270 resolved the same way.
- D6 README rows are the authoritative badge set; the `_pkgdown.yml` sidebar and hub dashboard are derived.
- D7 Offline triggers read repo-local files and the manifest; CRAN and r-universe insertion needs `--live` or a manifest "published" entry.
- D8 A missing applicable badge is a warning in V1, an error only after sync lands and the lagging READMEs are converged.
- D9 Rollout is a convergence table plus a previewed patch per repo, applied as one PR per repo by the owner or the repo's own session; probmed last.
- D10 GitHub release and Commits since release apply when a local `vX.Y.Z` tag exists and its version appears in DESCRIPTION or NEWS; `--live` confirms the release object.
- D11 Paper applies when `inst/CITATION` holds a journal or preprint DOI; package DOIs are excluded; sync never inserts it.
- D12 Lifecycle is required for every package and never inserted by sync.
- D18 (Q9) Repo status is dashboard-only; the README standard has 12 badges (6 install and cite, 6 health). Sync keeps moving a README `repostatus.org` badge to the dashboard, as `lib/badges.py:416-420` does today.
- D19 (Q10) License applies whenever DESCRIPTION has a `License`; the badge is static and built from that field. No `LICENSE` file is required.
- D20 (Q11) rforge bundles the stylesheet, marks and favicon recipe, never font files (Inter and Fira Code are referenced by name with fallbacks). The marks are bundled only after the artwork is on a pushed ref with a stated license; provenance records that ref.
- D21 (Q12) After D3, rforge's bundled stylesheet is the single source of truth; medfit's file is the starting snapshot. A change is one rforge PR with a bundle version bump, and packages adopt it through previewed patches.
- D22 (Q13) The `_pkgdown.yml` sidebar is report-only: the `sidebar` finding prints the lines to paste and sync never writes that file. This supersedes the sidebar clause of D6.
- D24 (Q3) The Yazd Series is approved for adoption in one part: the Inside treatment with the shipped tokens (D1). Original and External Nastaliq stay proposals. The Design Guide's "No adoption approved" line needs a dated amendment by the owner. D20 and D23 are unblocked for the marks and tokens.
- D25 (Q1) rforge's own MkDocs site stays on Material with its ADHD design system; the standard governs pkgdown sites only.
- D26 (Q4, Q7) The written standard's permanent home is `mediation-planning/standards/site/`. This session writes nothing there; the draft stays in rforge until the owner pushes `codex/yazd-branding` and places the text, or grants a per-instance permission.
- D27 (Q6) rforge fails a token pair below WCAG 2.2 AA contrast (4.5:1 body, 3:1 large text and UI), computed statically from the token table with no browser. Rendered-site gates (Lighthouse, widths, links) stay package-side, run locally and reported as evidence.
- D28 (Q8) The standard has its own bundle version (`yazd-standard vN`), bumped only on a reference change and shown in every finding. rforge records which bundle version each release ships.
- D29 (Paper DOI) Row 4 counts a DOI only if it is not a package DOI (denylist `10.5281/zenodo.*`, `10.32614/CRAN.package.*`, `10.6084/m9.figshare.*`) and its entry has a `journal`, `eprint` or `arxiv` field.
- D23 (Q14) Rollout patches target each repo's `dev`, never `main`. Previews may be generated at any time; applying waits for the owner's approval of adoption (Q3).
- D13 (revised) The 13-badge README standard covers R packages other than the hub. The hub (`mediationverse`) has a DESCRIPTION but `lib/badges.py:760` treats it as the dashboard host, so it is exempt from README badge rows and keeps its dashboard tables. Its pkgdown stylesheet is still in scope. `mediation-planning` is exempt. The lagging READMEs to converge are medfit, probmed and missingmed.
- D14 R-CMD-check applies when a workflow step runs `check-r-package`, `rcmdcheck` or `R CMD check` on a production-branch push; the workflow name is a fallback only.
- D15 Website applies only when `_pkgdown.yml` sets `url:`.
- D16 Codecov keeps the existing `_coverage_upload` test (inherited, not asked).
- D17 For a generated README, sync patches `README.qmd` or `README.Rmd` inside the badge markers and reports `render-required`; it never runs quarto or R.

## Badge trigger table (draft from the grill, D4 to D23; row 8 is dashboard-only, so the README standard has 12 badges)

Applies to R packages other than the hub (D13). The hub keeps its dashboard; `mediation-planning` is exempt. Severity: a missing applicable badge is a warning (D8). "Sync may insert" is D5.

| # | Row | Badge | Applicable when (offline evidence) | Sync may insert |
|---|---|---|---|---|
| 1 | Install and cite | CRAN version | manifest says published, or `--live` | yes, with `--live` or a manifest "published" entry |
| 2 | Install and cite | r-universe version | manifest says registered, or `--live` | yes, same condition |
| 3 | Install and cite | GitHub release | a local `vX.Y.Z` tag whose version is in DESCRIPTION or NEWS (D10) | yes |
| 4 | Install and cite | Paper | a non-package DOI with a `journal`, `eprint` or `arxiv` field in `inst/CITATION` (D11, D29) | no |
| 5 | Install and cite | License | DESCRIPTION has a `License`; static badge, no `LICENSE` file needed (D19) | yes |
| 6 | Install and cite | Downloads | row 1 holds | yes |
| 7 | Health | Lifecycle | every package (D12) | no |
| 8 | Health | Repo status | not a README badge (D18): dashboard only | no |
| 9 | Health | CRAN checks | row 1 holds | yes |
| 10 | Health | R-CMD-check | a workflow step that runs `check-r-package`, `rcmdcheck` or `R CMD check`, pushed on the production branch; name is a fallback only (D14) | yes (pinned to the production branch) |
| 11 | Health | Codecov | a `codecov/codecov-action` step on a production-branch push (`_coverage_upload`, D16) | yes |
| 12 | Health | Website | `_pkgdown.yml` sets `url:`; a DESCRIPTION `URL` alone never counts (D15) | yes |
| 13 | Health | Commits since release | row 3 holds | yes |

Unsettled: row order and wording inside each row, the DOI test (settled by D29).

### Implementation constraints from the review (verified or inferred; each becomes a test with a planted defect)

| # | Constraint | Evidence |
|---|---|---|
| C1 | `docs:check --standard` cannot call `badges.audit(path, local=True)` and expect rows 1, 2, 6 and 9: `local=True` skips the manifest, so `cran` is always `None`. Pick one: pass the manifest path explicitly, or mark those rows `not evaluable offline`. | `lib/badges.py:58-68` (verified) |
| C2 | The manifest value tested today is `cran == "on-cran"`, not "published"; use one vocabulary in spec and code. | `lib/badges.py:442,948` (reported) |
| C3 | `--sync` writes before `--live` verifies and re-checks the report for equality, so live results cannot gate insertion. D7 needs the order changed or live evidence dropped from sync. | `lib/badges.py:979-1019` (reported) |
| C4 | `_service()` skips unknown badges, so rows 3, 4, 5, 6, 9, 12 and 13 would be duplicated on insert unless recognized first. | `lib/badges.py:272-295,421-432` (reported) |
| C5 | `_branch()` returns `main` when the push list names both `main` and `master`; sync would pin R-CMD-check and Codecov to a branch that may not exist. Read the default branch, or refuse and report. | `lib/badges.py:145-147,512-513` (verified) |
| C6 | Workflow parsing is line-based: it misses `on: push` without `branches:`, flow lists, globs, `branches-ignore`, 4-space steps and reusable workflows. D14 and D16 must say what happens then: `unknown`, not `absent`. | `lib/badges.py:71-142` (reported) |
| C7 | The labeled two-row layout can raise `ambiguous badge block`; no `layout` rule exists yet. Define the finding before D8 promises it. | `lib/badges.py:227-245,303` (reported) |
| C8 | Local tags are not GitHub releases, shallow clones have no tags, and `.9000` versions misfire D10; forks inherit upstream tags and URLs; private repos get public Shields badges that cannot load. Sync must skip forks and private repos or report them. | inferred |
| C9 | `lib/badges.py` and `harness.py` are stdlib-only; D14 and D15 need YAML reading. Decide: require PyYAML there, or parse with the existing line parser and report `unknown` on doubt. | `lib/harness.py:98` (reported) |
| C10 | Generated-README detection reads only the first 1024 bytes of README.md. | `lib/badges.py:29-33` (verified) |

## Success criteria

1. One standard document exists with all ten sections, each rule having an id, severity and evidence.
2. Every token in the reference stylesheet has a light and dark value, and every text/background pair has a computed contrast ratio recorded (target 4.5:1 body text, 3:1 large text and UI; confirm with owner, Q6).
3. The conflict between the Design Guide palette and the shipped tokens (E4) is resolved in writing: either the guide is updated or the tokens are, with the reason.
4. A single canonical `extra.scss` is named (medfit's file is the base, D3; E7 only says rforge bundles a reference, not who refreshes it, Q12), and the other copies are classified as converge, keep-as-local, or retire, with line counts.
5. E9 is replaced by a verified table: for each of the eight identities, whether the site carries Yazd, read through the GitHub API on `main` and `dev` (D2).
6. #262's open item "logo width" has a value or an explicit "not enforced".
7. A trigger table lists all 13 rows (12 README badges, D18) with the offline evidence for each, which badges sync may insert (D5), and the order and wording of both rows.
8. A convergence table lists, for each of the eight repos, its stylesheet delta from the core, its badge-row state and its marks, with one previewed patch per repo (D9).
9. The spec states which of the eight marks are in scope for V1 sites (six packages, the hub site, the planning hub?) and what happens to a package with no mark yet.

## Out of scope (deferred)

- Adopting Yazd on rforge's own MkDocs site: separate design (Q1).
- The External Nastaliq and Original treatments as site marks: only Inside is in use (E3).
- Content page quality and menu wording: stays human-reviewed (#262).
- New-page requirements (troubleshooting, workflow, cookbook, reference card): content work, not theme.
- Persian typography changes: guide says all treatments remain proposals.
- The sync/write surface: #262 PR 3.

## Open questions (for the grill)

- Q1. (Resolved by D25.)
- Q2. When the Design Guide and the shipped tokens disagree (E4), which is authoritative?
- Q3. (Resolved by D24.)
- Q4. (Resolved by D26.)
- Q5. (Resolved by E9: verified through the GitHub API. Four sites carry Yazd on `dev` only; `missingmed` has none.)
- Q6. (Resolved by D27.)
- Q7. (Resolved by D26.)
- Q8. (Resolved by D28.)
- Q9. (Resolved by D18.)
- Q10. (Resolved by D19.)
- Q11. (Resolved by D20.)
- Q12. (Resolved by D21.)
- Q13. (Resolved by D22.)
- Q14. (Resolved by D23.)

## Review triage (agy `gemini-4-neon-xhigh`, 2026-12-19, verdict FINDINGS)

Applied here: #1 (D13 revised), #4 (Q9), #15 (decisions D10 to D17 added, unsettled list updated), #11 and #14 (SC 4, SC 5, Q12, Q14), constraints C1 to C10 (#2, #5 to #9, #13), provenance (#10, Q11). Q9 to Q14 were answered afterward (D18 to D23). Not applied: #16 (split the badge decisions into their own spec) awaits the owner.
