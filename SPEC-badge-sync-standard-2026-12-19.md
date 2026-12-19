# Spec: README badge standard and sync rules — V1

Status: draft for owner review (2026-12-19). No code. Split from `SPEC-yazd-site-standard-2026-12-19.md` (review finding #16). Builds on `SPEC-badges-2026-12-13.md`, `lib/badges.py` and `docs/guides/badges.md`; the checker side is `SPEC-docs-check-standard-2026-12-18.md` (#262). Decision ledger: `GRILL-yazd-site-standard-2026-12-19.md`; open issue #270 (sync inserts) is resolved by D5.

## Objective

Define, in testable terms, which README badges a mediationverse R package carries, when each is applicable from offline evidence, and what `/rforge:badges --sync` may insert. Success looks like: for any package, the audit can say which of 12 badges are expected, which are present, and which sync can add without a human.

## Assumptions

1. The README is authoritative (D6); the `_pkgdown.yml` sidebar and the hub dashboard are derived, and the sidebar is report-only (D22).
2. Offline evidence is DESCRIPTION, NEWS, `inst/CITATION`, local tags, workflow files, `_pkgdown.yml` and the manifest. Publication, registration and coverage are unverified offline.
3. The standard adds no new config key (D4).

## Decisions (from the grill; ledger has the reasoning)

- D4 Badge applicability is evidence-derived, one written trigger per badge (13 badges), no new config key.
- D5 `--sync` may insert derivable badges (license, GitHub release, commits since release, CRAN version, downloads, CRAN checks) behind preview and `--write`; lifecycle, paper and repo status stay human-only. This changes the current "sync never adds" rule and needs #270 resolved the same way.
- D6 README rows are the authoritative badge set; the `_pkgdown.yml` sidebar and hub dashboard are derived.
- D7 Offline triggers read repo-local files and the manifest; CRAN and r-universe insertion needs `--live` or a manifest "published" entry.
- D8 A missing applicable badge is a warning in V1, an error only after sync lands and the lagging READMEs are converged.
- D10 GitHub release and Commits since release apply when a local `vX.Y.Z` tag exists and its version appears in DESCRIPTION or NEWS; `--live` confirms the release object.
- D11 Paper applies when `inst/CITATION` holds a journal or preprint DOI; package DOIs are excluded; sync never inserts it.
- D12 Lifecycle is required for every package and never inserted by sync.
- D18 (Q9) Repo status is dashboard-only; the README standard has 12 badges (6 install and cite, 6 health). Sync keeps moving a README `repostatus.org` badge to the dashboard, as `lib/badges.py:416-420` does today.
- D19 (Q10) License applies whenever DESCRIPTION has a `License`; the badge is static and built from that field. No `LICENSE` file is required.
- D22 (Q13) The `_pkgdown.yml` sidebar is report-only: the `sidebar` finding prints the lines to paste and sync never writes that file. This supersedes the sidebar clause of D6.
- D29 (Paper DOI) Row 4 counts a DOI only if it is not a package DOI (denylist `10.5281/zenodo.*`, `10.32614/CRAN.package.*`, `10.6084/m9.figshare.*`) and its entry has a `journal`, `eprint` or `arxiv` field.
- D13 (revised) The 13-badge README standard covers R packages other than the hub. The hub (`mediationverse`) has a DESCRIPTION but `lib/badges.py:760` treats it as the dashboard host, so it is exempt from README badge rows and keeps its dashboard tables. Its pkgdown stylesheet is still in scope. `mediation-planning` is exempt. The lagging READMEs to converge are medfit, probmed and missingmed.
- D14 R-CMD-check applies when a workflow step runs `check-r-package`, `rcmdcheck` or `R CMD check` on a production-branch push; the workflow name is a fallback only.
- D15 Website applies only when `_pkgdown.yml` sets `url:`.
- D16 Codecov keeps the existing `_coverage_upload` test (inherited, not asked).
- D17 For a generated README, sync patches `README.qmd` or `README.Rmd` inside the badge markers and reports `render-required`; it never runs quarto or R.

## Badge trigger table (row 8 is dashboard-only, so the README standard has 12 badges)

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

## Commands

```
python3 -m lib.badges PATH            # audit (offline)
python3 -m lib.badges PATH --sync     # preview inserts
PYTHONPATH="$PWD" python3 -m pytest tests/test_badges.py -q
```

## Testing strategy

- One planted-defect test per trigger row (a repo that should and one that should not trigger), plus a conforming fixture.
- One test per constraint C1 to C10.
- A sync preview test that asserts zero writes without `--write`.

## Boundaries

- Always: label each trigger by its offline evidence; keep sync a preview unless `--write`.
- Ask first: changing a trigger, adding a dependency, changing the order in which sync writes and verifies (C3).
- Never: insert Lifecycle, Paper or any badge with unverifiable evidence; write `_pkgdown.yml` (D22); run quarto or R (D17); touch another repo from rforge (D9).

## Success criteria

1. The trigger table lists all rows with the offline evidence for each and which ones sync may insert (D5).
2. Constraints C1 to C10 each have a test or a recorded decision.
3. Order and wording of both rows are written down, copied from what `lib/badges.py` emits.
4. A convergence report lists, per package, the missing applicable badges (warning in V1, D8) without writing anything.

## Out of scope (deferred)

- Writing any package's README from rforge (D9).
- The `_pkgdown.yml` sidebar write path (D22).
- Rendered-site checks.

## Open questions

- Badge order and wording inside each row (plan: copy what `lib/badges.py` emits).
