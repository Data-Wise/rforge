# Phase 1 checklist

Follow the [plan](plan.md) in order. Start each behavior change with a failing
test. Run `python3 -m pytest -q tests/test_badges.py` after each engine change.

## 1. Identify the authoritative README

Small · no dependencies · `lib/badges.py`, `tests/test_badges.py`

- [ ] Detect the source and all header badges. Reject ambiguous ownership.
- [ ] Verify with medfit, probmed and missingmed fixture excerpts.
  Expect unmanaged badges, qualified lifecycle claims and `check.yml` respectively.

## 2. Audit offline

Small · needs 1 · same files

- [ ] Report identity, workflow, branch, duplicate and lifecycle findings
  with location, evidence, severity and action in text and JSON.
- [ ] Test positive and negative cases, CLI thresholds and zero network calls.

## 3. Preview synchronization

Small · needs 2 · same files

- [ ] Produce a minimal diff. Preserve custom links and surrounding bytes.
- [ ] Test malformed markers, ambiguous placement, missing evidence and
  unchanged input files after preview.

## Checkpoint A

- [ ] Run focused tests and review all three isolated pilot diffs.
  Confirm that no source or generated file changed.

## 4. Apply a reviewed edit

Small · needs 3 · same files

- [ ] Refuse main, dirty targets, unsafe paths, missing confirmation
  and changed inputs. Report `render-required` for stale output.
- [ ] Exercise refusal paths in temporary Git repositories. Confirm a
  successful edit preserves unrelated bytes and the next preview is empty.

## 5. Document package use

Medium · needs 4 · `commands/badges.md`, `docs/commands.md`,
`docs/guides/badges.md`, `README.md`, `CHANGELOG.md`

- [ ] Explain audit, preview, write and manual rendering with a worked example.
- [ ] Check flag parity with `python3 tests/_check_commands_doc.py`.

## 6. Register the public module

Medium · needs 5 · `scripts/gen_lib_reference.py`, `docs/reference/badges.md`,
`docs/lib-modules.md`, `mkdocs.yml`, `tests/cli/automated-tests.sh`

- [ ] Generate the reference, link both pages and include CLI smoke coverage.
- [ ] Run reference sync checks and a strict MkDocs build.

## 7. Reconcile command counts

Medium · needs 6 · version sync outputs, mirrored agent instructions,
A2 count assertion and manifest

- [ ] Update the command count, run version sync and refresh A2 hashes
  with `scripts/refresh_a2_manifest.py --rehash-only`.
- [ ] Verify version sync, mirror parity and manifest checks.

## Checkpoint B

- [ ] Repeat isolated pilots through the CLI. Check probmed after a separately
  authorized render. Record any unverified step.
- [ ] Reconcile `.STATUS`, review the diff and run both repository gates.

```bash
bash tests/test-all.sh
PYTHONPATH="$PWD" python3 -m pytest tests/a2 tests/harness tests/test_*.py -q
```
