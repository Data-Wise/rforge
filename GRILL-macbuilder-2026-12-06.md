# GRILL: `/rforge:r:macbuilder` (#161)

**Date:** 2026-12-06. **Target:** `SPEC-macbuilder-2026-12-06.md` (revised in place after this grill). Captured at the repo root
(this repo keeps specs there). Inputs: the grill below, a read-only adversarial review by the project's `adversarial-reviewer` agent, and
the user-run Codex adversarial review (one high finding, D6).

## Decisions

| # | Branch | Decision | Applies to |
|---|---|---|---|
| D1 | Weakest point: the public-upload notice printed after the upload | A confirmation step in the command file runs **before** submit: package, version, maintainer and the public-exposure fact, and the user's explicit yes. No `--yes` bypass. | Spec rule 5 and 6, Boundaries, command file |
| D2 | Riskiest assumption: classification rests on a log shape nobody has seen | **Split V1.** V1 = submit, URL, confirmation gate, notice. `--classify` and the `_macresult` module move to a follow-up that starts only when real logs are captured as fixtures. | Spec scope, criteria 3 to 5 deferred |
| D3 | Workflow discipline: the live check uploads a synthetic package and puts the user's email in a public service | The live exercise is a **stubbed-R run**: real `Rscript`, real `rcmd` parsing, `check_mac_release` overridden (returns a URL; returns noisy build output first; returns `NULL`). The real network leg is reported **not yet verified** until the user's next real submission. | Testing strategy |
| D4 | Blast radius: `R CMD build` ships every file not in `.Rbuildignore` | The confirmation shows the **tarball contents** (one build, listing, then confirm, then the submit call builds again). | Rule 5, command file |
| D5 | Reversibility and scope: state file | V1 prints and returns the URL only. The state file is #73 (shared by `r:rhub`, `r:winbuilder`, `r:macbuilder`). | Assumption 3, Out of scope |
| D6 | Codex review (high): the confirmation approves a preview tarball, but `check_mac_*` rebuilds from the mutable directory, so the upload can differ from what was approved | Bind approval to a **manifest digest** of the previewed tarball (member paths plus content digests; the built `DESCRIPTION`'s `Packaged:` line excluded, because two builds differ only there, verified). Submit requires `--approved-digest` and, through an `httr2` mock hook, recomputes the digest of the tarball actually about to be POSTed and refuses on any difference, failing closed. Verified locally: the hook sees the real tarball and aborts before any bytes are sent. | Spec rule 7, criterion 10, testing, boundaries |

## Pre-answered from the code and the review (verified, accepted unless overridden)

| Finding | Evidence | Resolution |
|---|---|---|
| "stdout JSON-only" is false | `pkgbuild::build(quiet = FALSE)` prints the whole `R CMD build` log on stdout (9 lines in a local run, 2026-12-06); `cli_inform` goes to stderr. `rcmd._parse_json` (lib/rcmd.py:59-76) takes the last parseable line. | Rule: the JSON object is the **final stdout line**; test with build-style noise before it. |
| `httr2` is unguarded | `_guard` checks one package plus `jsonlite`; `httr2` is not in `INSTALL_HINT` (lib/rcmd.py:43-47); `check_mac` calls `check_installed("httr2")` after the build. | Snippet guards `devtools`, `httr2` and `jsonlite`; add `httr2` to `INSTALL_HINT`; criterion 7 stays true. |
| `dispatched` can read success without a URL | `_status_for` returns `dispatched` on exit 0 for `("winbuilder", "rhub")`, and `normalize` defaults `submitted` to True. | `macbuilder` is **not** added to that tuple. Own branch: `dispatched` only on exit 0, a parsed dict, `submitted is True`, and a string URL on `https://mac.r-project.org/`; every other case is `error`. Tests: non-JSON stdout, `url: []` (`as.character(NULL)`), `submitted: false`, wrong host. |
| `rcmd` has no `--format` | Only JSON is printed; text views are rendered by the command prompt. | Drop `--format` from the interface. |
| Touchpoints missing | `--kind` choices (lib/rcmd.py:1182), `run()`/`r_snippet()`/`main()` take no flavor, `tests/_check_agent_engines.py`, orchestrator list (agents/orchestrator.md), counts in README, CLAUDE.md, AGENTS.md, `.STATUS`, `package.json`, `plugin.json`. | Added to the spec's structure section. |
| `manual = TRUE` needs LaTeX; `_invoke_r` has no timeout | `check_mac` default `manual = TRUE`; `_invoke_r(snippet)` is unbounded. | Pass a bounded timeout (900 s); `timed_out` is an `error`; note LaTeX in the command text. |
| `--classify URL` fetches a user-supplied URL | `urllib.request.urlopen` reads `file://` (checked locally); `_cranio.http_get` has no scheme check (its URLs are fixed constants plus a validated name, so it is not exploitable there). | Deferred with D2. Constraints recorded for the follow-up: https only, host `mac.r-project.org`, size cap, strip control characters from quoted log lines. |
| Classification ambiguity | A real "package required but not available" ERROR at `checking package dependencies` looks like the empty-library fault. | Deferred with D2. The follow-up must define how an empty library differs from one missing dependency, and whether WARNING or NOTE counts as `package_ok`. |

## Open Questions

None for V1. For the follow-up (classify): where the two medfit 0.22.2 result URLs and one clean run are, to capture fixtures.

## Handoff

Spec revised in place; implementation has not started. Next: review the revised spec, then plan and tasks.
