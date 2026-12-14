# Phase 1 plan for package badges

The [approved design](../SPEC-badges-2026-12-13.md) defines the full command.
This plan covers offline checks and guarded README edits for one package.
Follow the [ordered checklist](todo.md). Review the pilot diffs before enabling writes.

## Decisions

- Keep parsing, rules and sync in `lib/badges.py`. Reuse discovery for
  repository metadata. Read DESCRIPTION for exact package spelling.
- Preserve qualified lifecycle badges. Missing external evidence means
  unknown. Leave publication, registration and coverage badges unchanged
  when local evidence cannot justify a change.
- Build one proposed edit from a snapshot of the source and relevant inputs.
  Show the diff before writing. Confirm it in the same invocation, then
  recheck the branch, target and inputs. Abort on drift or absent confirmation.
  No persistent approval record or additional public flag.
- Never run README code. Indicate when derived Markdown needs regeneration.
  Keep live verification, ecosystem sync and harness review in Phase 2.

## Risks and review

The highest risks are editing generated Markdown, duplicating unmanaged badges
and losing scientific qualifications. Exercise those cases before implementing
writes. Use isolated copies for all three pilots. A real probmed render needs
separate authorization. Record it as pending until verified.
