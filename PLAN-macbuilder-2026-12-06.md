# PLAN: `/rforge:r:macbuilder` V1 (#161)

Spec: `SPEC-macbuilder-2026-12-06.md` (approved 2026-12-06). Ledger: `GRILL-macbuilder-2026-12-06.md` (D1 to D6).

## Components and order

1. **R side, `lib/r/macbuilder.R`** (new): `mac_manifest(tarball)` (member paths plus digests; built `DESCRIPTION` hashed without its `Packaged:` line), `mac_preview(pkg_path)` (build once, return listing, manifest, digest), `mac_submit(pkg_path, flavor, approved_digest)` (wraps `devtools::check_mac_*` in an `httr2` mock that verifies the tarball about to be POSTed). Everything that touches R and httr2 lives here, so Python stays thin and the snippet stays short.
2. **Python wiring, `lib/rsnippets.py` and `lib/rcmd.py`**: kinds `macbuilder-preview` and `macbuilder`, `--mac-flavor`, `--approved-digest` (required for submit), the strict `dispatched` rule in its own `_status_for` branch, `httr2` in `INSTALL_HINT`, a guard that requires `devtools`, `httr2` and `jsonlite`, a bounded timeout, `--kind` choices.
3. **Integration test with real R**: real `Rscript`, real `devtools::check_mac_release`, HTTP mocked, covering the four scenarios in the spec's live exercise and criterion 10.
4. **Command file and guards**: `commands/r/macbuilder.md` with the preview, confirm, submit flow and no `--yes`; orchestrator recommend-only entry; `tests/_check_agent_engines.py`.
5. **Docs and the count bump** 46 to 47, including the `tests/a2/test_docs.py` literal and the manifest rehash.
6. **Gates and evidence**: `scripts/local-ci.sh`, the transcripts for the PR body.

Order: 1, then 2, then 3 (needs both); 4 after 2; 5 after 4; 6 last. 1 and 2 touch disjoint files but 2 calls 1's functions, so they are sequential.

## Risks and how the plan handles them

| Risk | Handling |
|---|---|
| The `httr2` mock hook is only verified on httr2 1.3.0; an older httr2 may ignore `httr2_mock` and upload unchecked | `mac_submit` runs a self-check first: one harmless mocked `req_perform` that proves the mock is consulted. If it is not, refuse before building (fail closed). T1 tests the refusal by simulating an httr2 whose mock is ignored. |
| Spurious manifest mismatches (vignette outputs with timestamps) | Fail safe by design; the error names the differing members. Accepted in the spec. |
| `check_mac` needs LaTeX for the manual (`manual = TRUE` default) | The command text says so; tests that run real R pass `manual = FALSE` only inside the test harness. |
| The tests need R, `devtools`, `httr2` | Skip with a clear reason when absent (R-optional, as `tests/test-all.sh` already treats R); CI has R. Confirm in T3 that the CI image has them, else the integration test never runs there. |
| Count bump staleness | T5 edits the `assert commands == N` literal before `--rehash-only` (lesson from #173). |
| Orchestrator could auto-run an upload | T4 adds the recommend-only entry and a guard assertion. |

## Verification checkpoints

After T1: the R functions pass their tests on the scratch package. After T3: all four live-exercise scenarios behave as the spec says, with the planted defects going red. After T5: `test-all.sh`, the full pytest command, `version_sync.py --check`, `_check_commands_doc.py`, strict docs build.

## Parallelism

None worth splitting: T1 to T3 form a chain, and T4 and T5 are small. A single session builds it.
