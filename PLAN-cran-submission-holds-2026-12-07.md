# PLAN: advisory CRAN submission-hold check and policy-change watch

Status: proposed, not approved. Nothing here is built. Facts below were read from CRAN on 2026-12-07.

## Goal

1. Warn before a resubmission that CRAN's policy tells maintainers not to make (spacing, pending upload, settle time).
2. Detect when CRAN changes those rules, so the check does not go stale silently.

Advisory only: never blocks `ready`, never submits, never writes to the package repo.

## What CRAN states (source: policies.html, Revision 6985, Last-Modified 2026-10-25)

| Rule | Wording | Kind |
|---|---|---|
| Spacing | Once established, "no more than every 1-2 months" seems appropriate | guidance |
| Pending hold | No further submission while the upload is pending ("a few days") and no reply yet | hard request |
| Settle time | After publication wait for the check page to be fully updated ("at least 48 hours") before corrections | hard request |
| Version | Every resubmission needs an increased version, even after rejection | hard request |
| Resubmit channel | Use the web form "Optional comment", not email | process |
| API change | Notify affected maintainers, give at least 2 weeks | manual |

No minimum gap applies between a rejection and its resubmission. The spacing rule applies to established packages.

## What CRAN exposes (verified read-only)

- `https://cran.r-project.org/incoming/<queue>/` lists tarballs by name in `pending`, `waiting`, `inspect`, `pretest`, `recheck`, `publish`, `newbies` (live listing showed `waiting/CALF_1.3.1.tar.gz`, `pretest/admiral_1.6.1.tar.gz`).
- `https://cran.r-project.org/web/packages/<pkg>/index.html` has `Published:` (date only); `src/contrib/Archive/<pkg>/` lists earlier versions with timestamps.
- `policies.html` answers with `Last-Modified` and `ETag`, and carries a `$Revision` string.
- The submission form (`xmpalantir.wu.ac.at/cransubmit/`) showed no closure banner today.

Not verified: that the queue listing is complete, what each queue name means in time-to-decision terms, how a winter break is announced, and the exact time of day `Published` refers to.

## Design

New internal module `lib/_cransubmit.py`, reached from the existing `r:cran-prep` as an opt-in Tier 4 stage `submission-holds`. No new command, so the command count stays 47.

- Network, read-only, standard-library `urllib`, injected `fetch` for tests (same pattern as `lib/cranstatus.py`). Opt-in `--submission-holds`; a network stage is recommend-only for the orchestrator and stays out of `SAFE_AUTORUN`.
- Inputs: package name and version from DESCRIPTION; CRAN state by fetch.
- Findings, each `warn` (never `error`), with evidence and the policy sentence:
  - `queued`: the package name is in an incoming queue. Message: do not resubmit while it is pending.
  - `settling`: published under 48 hours ago.
  - `too_soon`: published under 30 days ago; `within_guidance` (info) at 30 to 60 days.
  - `version_not_increased`: DESCRIPTION version is not greater than the CRAN version or any archived one.
  - `api_notice`: a fixed checklist line about the 2-week notice, shown only when `revdep` found dependents.
- Fail closed: a fetch error, an unparsable page or a missing package is `incomplete` with the reason, never `ok`. A package not yet on CRAN skips spacing and settle checks and says so.
- Time is injected (`now=`), never read inside the rules, so tests are deterministic.

Optional, depends on issue #73: a local submission record `~/.rforge/submissions/<pkg>.json` written by `r:submit` and `r:macbuilder` (submitted_at, version). It would let the check hold when CRAN's queue listing lags a fresh upload. Left out of V1 unless approved, because #73 is unscheduled.

## Policy-change watch

How to check for changes in CRAN's rules, in order of cost:

1. **Conditional fetch (cheap, exact).** Store `ETag`, `Last-Modified`, `$Revision` and a SHA-256 of the normalized text in `~/.rforge/cran-policy/snapshot.json`. `python3 -m lib._cransubmit --policy-diff` (or a `--check-policy` flag on the stage) reports `unchanged`, `changed` with the old and new revision, or `unreachable`. Normalization strips markup and whitespace so a layout-only edit does not fire.
2. **Rule anchors (catches meaning drift).** The module pins each rule to an anchor phrase (`1-2 months`, `no further submissions`, `48 hours`, `at least 2 weeks`). If an anchor vanishes after a hash change, report `rules may have changed: re-read policies.html`, and the stage prints `anchors verified` or `anchors missing: ...` on every run, so a stale rule never reads as current.
3. **Submission form notice.** Fetch the form page; any text outside the known template (a closure or holiday notice) is reported verbatim as `notice present`. First step: read what the form looks like during a past closure to learn the shape (unverified).
4. **Manual sources, listed in the docs and never scraped:** CRAN news, the R-package-devel mailing list, the CRAN team page.
5. **Scheduled watch (outward-facing, needs approval).** A weekly GitHub Actions job runs the policy diff and opens or updates an issue on change. Proposed, not included unless you approve it, because it creates repository automation.

## Work units (one PR each into `dev`, in this order)

| # | Unit | Files |
|---|---|---|
| 1 | Rule engine and fetch layer, hermetic tests, committed HTML fixtures (policy page, two queue listings, a package page, an Archive listing) | `lib/_cransubmit.py`, `tests/test_cransubmit.py`, `tests/fixtures/cran_submit/*` |
| 2 | `r:cran-prep` wiring: `--submission-holds` flag, stage row, guard that the kind is not auto-run, command docs | `lib/rcmd.py`, `commands/r/cran-prep.md`, `docs/commands.md`, `docs/guides/cran-submission.md`, `tests/_check_agent_engines.py`, `tests/test_rcmd_cran_submit.py` |
| 3 | Policy snapshot and diff, anchors, form-notice read | `lib/_cransubmit.py` (policy section), tests, fixtures |
| 4 | Release notes and version bump (minor, v2.27.0, no command-surface change) | CHANGELOG, version files per CLAUDE.md |

Units 2 and 3 depend on unit 1's public function names, so unit 1 merges first; 2 and 3 can then run in parallel.

## Verification (each must be able to fail)

- Hermetic: a fixture queue listing containing the package gives `queued`; one without gives none. Published 10 hours ago gives `settling`; 20 days gives `too_soon`; 45 days gives `within_guidance`; 90 days gives nothing. Equal or lower version gives `version_not_increased`.
- Fail closed: HTTP error, empty body and a layout the parser does not recognize each give `incomplete`, never `ok`.
- Planted defects, each confirmed red then reverted: compare versions as strings (`2.9` vs `2.10`); match the package name as a prefix (`med` hits `mediation_`); drop the anchor check; treat a fetch error as no findings.
- Policy watch: a fixture with the `1-2 months` sentence removed gives `anchors missing`; a whitespace-only change gives `unchanged`.
- One live read-only smoke test against CRAN, run by the coordinator with a package that is on CRAN (`mediation`) and one that is not (`medfit`, returned HTTP 200 in my probe, so confirm what that page reports before choosing); transcript quoted in the PR.
- Gates: `bash tests/test-all.sh`, the full pytest command from CLAUDE.md, `version_sync.py --check`, `_check_commands_doc.py`, strict docs build.

## Risks and limits

- The 1-2 month rule is guidance and CRAN waives it for fixes; a hard warning would overstate it. Wording must say "guidance".
- Queue listings are a snapshot; a fresh upload may not appear for minutes, and a package can be in a queue under a different tarball name only if the name differs, which CRAN does not allow.
- `Published` is a date, so the 48-hour test is accurate to a day. State that in the finding.
- Scraping HTML is brittle; every parse failure must surface as `incomplete`.
- Be polite to CRAN: one request per run per URL, a descriptive User-Agent without personal details, no polling loops.

## Decisions for you

1. Opt-in `--submission-holds` (recommended: it adds network to a stage group that is otherwise local) or on by default.
2. Include the weekly policy-watch workflow, or ship the manual `--check-policy` only.
3. Include the `#73` submission record now, or leave it out.
