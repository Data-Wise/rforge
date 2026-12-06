# PLAN: `/rforge:r:cran-status` (#160)

**Spec:** `SPEC-cran-status-2026-12-06.md` (approved as written, including its recommendations on Open Questions 1-4 and 6;
Question 5 is resolved by T1 below). **Date:** 2026-12-06.

## Order and dependencies

```
T1 fixtures ──┬─> T2 flavors parser ──┐
              └─> T3 package parser ──┼─> T4 version + row state ─> T5 classify ─> T6 slow flag
                                      │                                  │
                                      └──────────────────────────────────┴─> T7 diff + exit rules
T8 fetch layer (404, INCOMPLETE) ──────────────────────────────────────────┘        │
T9 baseline save/load ──────────────────────────────────────────────────────────────┤
                                                                                    v
                                                         T10 CLI + text/json report ─> T11 command file + docs ─> T12 gates + live E2E
```

T2 and T3 are independent once T1 lands. T8 and T9 are independent of the parsers. Everything else is sequential.
One TDD loop per task (failing test first, then code), each with the planted-defect control named in its task.

## Checkpoints

- **After T4:** parsers plus state logic reproduce criteria 2 and 3 offline; review the row model before building on it.
- **After T7:** the diff and exit rules (criteria 1, 2, 5) pass with planted-defect controls red when mutated.
- **After T11:** `test-all.sh`, the full pytest command and the three doc gates pass in this worktree.
- **Before the PR:** T12's live run, transcript quoted.

## Risks and mitigations

| Risk | Mitigation |
|---|---|
| CRAN page HTML shape changes | Parser fails closed (`INCOMPLETE`, exit 2); fixtures carry a capture date; the live E2E asserts structure |
| R versions are not dotted-integer (`1.2-3`, `0.21.3.9000`) | Split on `[.-]`, compare integer tuples; a fixture for each shape |
| Rows have missing columns (the fedora rows show one time, not three) | Timing fields are optional per row; the parser never assumes three numbers |
| No real install-failure page captured yet (Open Question 5) | T1 captures one before T5; until then the install class stays a hypothesis |
| Hammering CRAN while developing | Tests inject `fetch=`; the live run happens once, in T12 |
| Doc touchpoints missed (the command-count cascade) | T11 is a checklist taken from the spec; `version_sync.py --check` and the other gates catch drift |
| New file in a repo with the R-aware PreToolUse hook | The hook only blocks `man/*.Rd` edits; not relevant here |

## Not in this plan

#161, #73, #163, #164, #165, #166, following per-flavor logs, polling. The PR ships V1 only, as a minor-release
candidate; version bump and release stay a separate, later step.
