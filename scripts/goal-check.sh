#!/usr/bin/env bash
# Checks one local-first CI goal from SPEC-local-first-ci-2026-12-01.md.
# Read-only: never runs the suite, never pushes, never edits.
#
# Usage: scripts/goal-check.sh <L1|L2|L3|L4|H1|H2|all|--self-test>
#   all          L1-L4 (local goals)
#   H1 [branch]  hosted PR test jobs <= 300 s (default: current branch)
#   H2           latest push run on dev: success, two shard test jobs, <= 180 s
# Prints "PASS <id>" or "FAIL <id>: <reason>"; exits 0 only on PASS.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 2
unset PYTEST_ADDOPTS

EXPECT_PASSED=3020 EXPECT_SKIPPED=5 LOCAL_BUDGET=240
PY="${GOAL_PYTHON:-$HOME/.venvs/rforge-dev/bin/python}"
[ -x "$PY" ] || PY=python3

pass() { echo "PASS $1"; return 0; }
fail() { echo "FAIL $1: $2"; return 1; }

# L4 core, separate so --self-test can feed planted files.
check_evidence() {  # file head
  "$PY" - "$1" "$2" "$EXPECT_PASSED" "$EXPECT_SKIPPED" "$LOCAL_BUDGET" <<'PY'
import json, sys
path, head, passed, skipped, budget = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:])
try:
    d = json.load(open(path))
except Exception as e:
    sys.exit(f"cannot read {path}: {e}")
errs = []
if not d.get("ok"): errs.append("ok is false")
if d.get("dirty"): errs.append("tree was dirty")
if d.get("serial"): errs.append("run was --serial")
if d.get("head") != head: errs.append(f"head {str(d.get('head'))[:7]} != HEAD {head[:7]}")
steps = d.get("steps", {})
py = {k: v for k, v in steps.items() if k.startswith("pytest-")}
if not py: errs.append("no pytest steps")
for k, v in py.items():
    got = (v.get("passed"), v.get("skipped"), v.get("failed"), v.get("errors"))
    if got != (passed, skipped, 0, 0):
        errs.append(f"{k} passed/skipped/failed/errors={got}, want ({passed}, {skipped}, 0, 0)")
parallel = max([v.get("seconds", 0) for v in py.values()] + [steps.get("docs", {}).get("seconds", 0)])
gates = sum(steps.get(k, {}).get("seconds", 0) for k in ("test-all", "dogfood", "e2e"))
if parallel + gates > budget: errs.append(f"wall {parallel + gates}s > {budget}s")
if errs: sys.exit("; ".join(errs))
PY
}

goal_L1() {
  bash -n "$0" || { fail L1 "syntax error"; return; }
  "$0" --self-test >/dev/null || { fail L1 "self-test failed"; return; }
  pass L1
}

goal_L2() {
  local out
  out="$("$PY" - 2>&1 <<'PY'
import yaml
expr = yaml.safe_load(open(".github/workflows/ci.yml"))["jobs"]["test"]["strategy"]["matrix"]["python-version"]
cases = {
    ("push", "", "refs/heads/dev"): ["3.11"],
    ("pull_request", "dev", ""): ["3.11", "3.15"],
    ("pull_request", "main", ""): ["3.11", "3.12", "3.13", "3.15"],
    ("push", "", "refs/heads/main"): ["3.11", "3.12", "3.13", "3.15"],
    ("workflow_dispatch", "", "refs/heads/dev"): ["3.11", "3.12", "3.13", "3.15"],
}
import json, re
body = re.fullmatch(r"\$\{\{\s*fromJSON\((.*)\)\s*\}\}", expr.strip(), re.S)
if not body:
    raise SystemExit(f"unexpected matrix expression: {expr}")
src = body.group(1)
for (event, base, ref), want in cases.items():
    py = (src.replace("github.event_name", repr(event)).replace("github.base_ref", repr(base))
             .replace("github.ref", repr(ref)).replace("&&", " and ").replace("||", " or "))
    # The expression comes from this repository ci.yml, not user input; eval runs
    # with no builtins and only sees string literals, and/or, and comparisons.
    got = json.loads(eval(py, {"__builtins__": {}}))
    if got != want:
        raise SystemExit(f"{event} base={base or '-'} ref={ref or '-'}: {got}, want {want}")
PY
)" || { fail L2 "${out:-matrix check failed}"; return; }
  pass L2
}

goal_L3() {
  local e=()
  "$PY" scripts/version_sync.py --check >/dev/null 2>&1 || e+=("version_sync --check fails")
  grep -q 'pytest-xdist' CLAUDE.md || e+=("CLAUDE.md lacks pytest-xdist")
  grep -q 'pytest-xdist' docs/contributing.md || e+=("docs/contributing.md lacks pytest-xdist")
  grep -q 'xdist' tests/test-all.sh || e+=("test-all.sh dev-dep warning lacks xdist")
  cmp -s <(sed -n '/^## Test gates/,/^## /p' CLAUDE.md) <(sed -n '/^## Test gates/,/^## /p' AGENTS.md) \
    || e+=("AGENTS.md Test gates differs from CLAUDE.md")
  local unrel; unrel="$(sed -n '/^## \[Unreleased\]/,/^## \[[0-9]/p' CHANGELOG.md)"
  for w in xdist evidence.json 'push.*dev'; do
    grep -qE "$w" <<<"$unrel" || e+=("CHANGELOG [Unreleased] lacks '$w'")
  done
  grep -qiE 'step 2.*(done|already)' PROPOSAL-local-ci-2026-12-01.md || e+=("PROPOSAL lacks step-2-done note")
  [ ${#e[@]} -eq 0 ] && pass L3 || fail L3 "$(IFS=';'; echo "${e[*]}")"
}

goal_L4() {
  local f=.local-ci/evidence.json out
  [ -z "$(git status --porcelain)" ] || { fail L4 "working tree is dirty"; return; }
  out="$(check_evidence "$f" "$(git rev-parse HEAD)" 2>&1)" || { fail L4 "$out"; return; }
  pass L4
}

jobs_check() {  # id run_id budget want_tests
  "$PY" - "$@" <<'PY'
import json, subprocess, sys
from datetime import datetime
gid, run, budget, want = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
d = json.loads(subprocess.check_output(["gh", "run", "view", run, "--json", "conclusion,jobs,createdAt,updatedAt"]))
ts = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
if d["conclusion"] != "success": sys.exit(f"run {run} conclusion={d['conclusion']}")
tests = [j for j in d["jobs"] if j["name"].startswith("Tests (")]
if want != "any" and len(tests) != int(want): sys.exit(f"{len(tests)} test jobs, want {want}")
if gid == "H1":
    slow = [f"{j['name']} {(ts(j['completedAt'])-ts(j['startedAt'])).seconds}s" for j in tests
            if (ts(j["completedAt"]) - ts(j["startedAt"])).seconds > budget]
    if slow: sys.exit("over budget: " + ", ".join(slow))
else:
    wall = (ts(d["updatedAt"]) - ts(d["createdAt"])).seconds
    if wall > budget: sys.exit(f"run wall {wall}s > {budget}s")
PY
}

goal_H() {  # id event branch budget want_tests
  local run out
  run="$(gh run list --workflow ci.yml --event "$2" --branch "$3" -L1 --json databaseId,status \
        -q '.[0] | select(.status=="completed") | .databaseId' 2>/dev/null)"
  [ -n "$run" ] || { fail "$1" "no completed $2 run on $3"; return; }
  out="$(jobs_check "$1" "$run" "$4" "$5" 2>&1)" || { fail "$1" "$out"; return; }
  pass "$1"
}

self_test() {
  local d head ok=0; d="$(mktemp -d)"; head=0123456789abcdef
  good='{"ok":true,"dirty":false,"serial":false,"head":"'$head'","steps":{"pytest-py3.12":{"rc":0,"seconds":60,"passed":3020,"failed":0,"skipped":5,"errors":0},"test-all":{"rc":0,"seconds":30}}}'
  echo "$good" >"$d/good.json"
  check_evidence "$d/good.json" "$head" >/dev/null 2>&1 || { echo "self-test: good evidence rejected"; ok=1; }
  for bad in '"ok":true/"ok":false' '"passed":3020/"passed":3019' '"failed":0/"failed":1' \
             '"dirty":false/"dirty":true' '"seconds":60/"seconds":300'; do
    sed "s/$bad/" "$d/good.json" >"$d/bad.json"
    check_evidence "$d/bad.json" "$head" >/dev/null 2>&1 && { echo "self-test: planted defect accepted: $bad"; ok=1; }
  done
  check_evidence "$d/good.json" fedcba >/dev/null 2>&1 && { echo "self-test: stale head accepted"; ok=1; }
  rm -rf "$d"; return $ok
}

case "${1:-}" in
  L1) goal_L1 ;; L2) goal_L2 ;; L3) goal_L3 ;; L4) goal_L4 ;;
  H1) goal_H H1 pull_request "${2:-$(git branch --show-current)}" 300 any ;;
  H2) goal_H H2 push dev 180 2 ;;
  all) rc=0; for g in L1 L2 L3 L4; do "goal_$g" || rc=1; done; exit $rc ;;
  --self-test) self_test ;;
  *) sed -n '2,9p' "$0"; exit 2 ;;
esac
