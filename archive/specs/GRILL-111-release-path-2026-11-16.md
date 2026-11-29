# GRILL: #111 site audit — path from local state to release

Date: 2026-11-16. Target: feature work on the `--site` audit for `development.mode: auto` and Quarto articles.
Method: `/craft:grill`, one question per branch, codebase-first. Status: wrapped up 2026-11-16 (5 branches resolved, 1 open item resolved by code read, 3 open).

## Decisions

1. **A2 SHA (riskiest assumption) — two stages.** A2 observations, `a2-release` and the executed review run at the
   feature PR head to merge into `dev` (the #115/#116 precedent, `.STATUS` "not release evidence"); a fresh A2 and
   review run again at the release candidate after the version bump. Why: the verifier binds evidence to
   `$GITHUB_SHA`, and a squash-merge mints a new SHA. Rejected: release-candidate-only (dev carries unaccepted
   engine code and a changed 728-node ledger); feature-head-only (cannot pass the gate).
2. **Review stop rule — one clean round.** Stop when a round at the exact frozen SHA has no blocker/high findings and
   every medium is fixed or rejected with written evidence; that run is the attested record. Any late fix forces
   another round at the new SHA. The verifier requires `unresolved_findings == 0`, so no "ship with open findings".
3. **Live-site drift — verify then run fast.** Re-run the local live smoke just before the freeze and dispatch
   `a2-observations` right after the push. A drifted site means a re-pin (a code change), so a new candidate and a
   new review round. Rejected: run-time re-resolution (floating-HEAD problem, review finding 8); dropping medfit and
   probmed (weakens devel-mode and Quarto coverage).
4. **Version — minor v2.23.0, alone.** Previously-incomplete devel and Quarto sites are now audited and can fail
   `--fail-on`; the CHANGELOG must carry a behavior-change note. Rejected: patch v2.22.3 (understates a new
   capability); bundling with other dev work (A2 candidate covers unrelated changes).
5. **Branch name — rename to `feature/111-site-audit` before the first push.** Local rename, done once, so the PR
   head, A2 runs and review record carry the documented `feature/*` name.

## Open questions

- RESOLVED by reading code: the review record is a JSON document supplied as the required `review-record`
  `workflow_dispatch` input to `a2-observations` (capped near 64 KB, `COVERAGE-docs-check-a2-2026-10-12.md` lines
  178, 192, 214). It is attested, not proven, so Codex output is not used as-is: after the final clean round,
  write the record (`job_id`, `reviewed_commit` = frozen SHA, `mode: executed`, `executed_tests > 0`,
  `coverage_reviewed: true`, one entry per finding with a disposition and enough written evidence,
  `unresolved_findings: 0`) and pass it at dispatch. Prior art:
  `REVIEW-docs-check-a2-ownership-repairs-validation-2026-10-12.md`. Consequence for decision 2: write the record
  after the clean round and before dispatch, and do not commit it to the branch (a commit would change the SHA it
  binds to).
- Path 4 (directory-level Quarto and `_metadata.yml` config) is refused conservatively; pkgdown's real behavior is
  unverified. Decide whether to render a fixture before release or ship the refusal.
- `target-folder` rule blocks only when a workflow mentions pkgdown; judgment call, unreviewed.
- A2-gate items 1-4 (limit-site 503 loophole, S08 `coverage_gaps`, "v2.23.0" wording, pin-test name) are in
  flight in `impl-111-site-audit`; their result is not yet verified.

## Review-record material (for the attested record; do NOT commit to the branch)

Round 4 (Codex, base dev, 5bef3b3): MEDIUM "S08 ready masks a deliberate frozen-spec divergence" — disposition
**rejected with evidence** (user decision 2026-11-16). Evidence paragraph:

> The frozen A2 SPEC says every non-default pkgdown `development.mode` makes the site stage incomplete. Issue #111
> deliberately changes that. `--site` now resolves `development.mode` (`auto`, `default`, `release`, `devel`,
> `unreleased`) from the pinned DESCRIPTION version with pkgdown 2.2.1's rule, serves only `devel` sites from the
> `dev/` prefix, and requires `--site` to equal the source `url` plus that prefix. This is governed by
> `SPEC-site-audit-quarto-devmode-2026-10-31.md` rev 2 (Codex-approved, dev commit `871d6af`), and the S08
> `coverage_gaps` entry in `tests/a2/required.json` records the supersession. The A2 S08 group covers only the
> release-mode and destination cases; the devel, auto, route-prefix and strict-base cases are tested in
> `tests/test_docsite.py`. The verifier cannot and should not gate on this: the A2 manifest records which tests must
> pass and which contract each group covers, and the divergence is a deliberate, documented change of contract. It
> is not a missing or failing test, and the frozen SPEC is intentionally not edited.

Round 4 HIGH (live-smoke identity binding): fixed in 1845e25 (25 negative tests). Branch HEAD after round 4: a771c6e.
