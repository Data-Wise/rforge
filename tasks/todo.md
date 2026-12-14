# Phase 1 checklist

Follow the [plan](plan.md) in order. Start each behavior change with a failing
test. Run `python3 -m pytest -q tests/test_badges.py` after each engine change.

## 1. Identify the authoritative README

Small · no dependencies · `lib/badges.py`, `tests/test_badges.py`

- [x] Detect the source and all header badges. Reject ambiguous ownership.
- [x] Verify with medfit, probmed and missingmed fixture excerpts.
  Expect unmanaged badges, qualified lifecycle claims and `check.yml` respectively.

## 2. Audit offline

Small · needs 1 · same files

- [x] Report identity, workflow, branch, duplicate and lifecycle findings
  with location, evidence, severity and action in text and JSON.
- [x] Test positive and negative cases, CLI thresholds and zero network calls.

## 3. Preview synchronization

Small · needs 2 · same files

- [x] Produce a minimal diff. Preserve custom links and surrounding bytes.
- [x] Test malformed markers, ambiguous placement, missing evidence and
  unchanged input files after preview.

## Checkpoint A

- [x] Run focused tests and review all three isolated pilot diffs.
  Confirm that no source or generated file changed.

## 4. Apply a reviewed edit

Small · needs 3 · same files

- [x] Refuse main, dirty targets, unsafe paths, missing confirmation
  and changed inputs. Report `render-required` for stale output.
- [x] Exercise refusal paths in temporary Git repositories. Confirm a
  successful edit preserves unrelated bytes and the next preview is empty.

## 5. Document package use

Medium · needs 4 · `commands/badges.md`, `docs/commands.md`,
`docs/guides/badges.md`, `README.md`, `CHANGELOG.md`

- [x] Explain audit, preview, write and manual rendering with a worked example.
- [x] Check flag parity with `python3 tests/_check_commands_doc.py`.

## 6. Register the public module

Medium · needs 5 · `scripts/gen_lib_reference.py`, `docs/reference/badges.md`,
`docs/lib-modules.md`, `mkdocs.yml`, `tests/cli/automated-tests.sh`

- [x] Generate the reference, link both pages and include CLI smoke coverage.
- [x] Run reference sync checks and a strict MkDocs build.

## 7. Reconcile command counts

Medium · needs 6 · version sync outputs, mirrored agent instructions,
A2 count assertion and manifest

- [x] Update the command count, run version sync and refresh A2 hashes
  with `scripts/refresh_a2_manifest.py --rehash-only`.
- [x] Verify version sync, mirror parity and manifest checks.

## Checkpoint B

- [x] Repeat isolated pilots through the CLI. Check probmed after a separately
  authorized render. Record any unverified step.
- [x] Reconcile `.STATUS`, review the diff and run both repository gates.

```bash
bash tests/test-all.sh
PYTHONPATH="$PWD" python3 -m pytest tests/a2 tests/harness tests/test_*.py -q
```

Phase 1 verification on 2026-12-13 passed 41 badge tests, 47 shell checks
and 26 CLI smoke tests. The full suite passed 4,255 tests with 10 skips.
The strict docs build passed. All three isolated pilots had empty second
diffs. The isolated probmed Quarto render preserved both lifecycle claims.
Its check workflow has no push trigger, so production coverage remains unknown.
