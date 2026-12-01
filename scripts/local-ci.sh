#!/usr/bin/env bash
# Local mirror of the slow GitHub CI jobs (.github/workflows/ci.yml).
#
# Runs, in the tree it lives in (run it from the worktree the PR ships from):
#   docs   mkdocs build --strict                      (CI: "Docs Build Check")
#   suite  pytest tests/a2 tests/harness tests/test_*.py, once per venv
#   gates  tests/test-all.sh, cli/automated-tests.sh, cli/e2e-tests.sh
#                                                     (CI: "Tests (Python x.y)")
#
# Usage: scripts/local-ci.sh [--quick] [--no-docs] [--serial] [--venvs "PATH ..."]
#   --quick    pytest on the primary venv only (default: every venv below)
#   --serial   run each pytest without xdist workers
#   --no-docs  skip the strict docs build
#   --venvs    space-separated venv dirs; the first is primary and also runs
#              the gate scripts (default: ~/.venvs/rforge-dev ~/.venvs/rforge-py315)
#
# Exit 0 only when every step passed. Logs: $LOCAL_CI_LOGS (default: a temp dir).
# Evidence: .local-ci/evidence.json (gitignored): HEAD, dirty flag, Python
# versions, and per step rc, seconds and pytest pass/fail/skip counts.
# This does not replace GitHub CI: it covers Python versions you have a venv for
# and cannot reproduce the hosted macOS/ubuntu A2 platform evidence.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 2

quick=0 docs=1 serial=0
venvs=("$HOME/.venvs/rforge-dev" "$HOME/.venvs/rforge-py315")
while [ $# -gt 0 ]; do
  case "$1" in
    --quick) quick=1 ;;
    --no-docs) docs=0 ;;
    --serial) serial=1 ;;
    --venvs) shift; read -r -a venvs <<<"${1:-}" ;;
    -h|--help) sed -n '2,22p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done
[ "$quick" = 1 ] && venvs=("${venvs[0]}")

# PYTEST_ADDOPTS=-q (common in interactive shells) doubles the -q the A2 collect
# step passes, so --collect-only prints per-file counts instead of node IDs and
# the manifest tests fail. CI never sets it.
unset PYTEST_ADDOPTS
export PYTHONPATH="$ROOT"

logs="${LOCAL_CI_LOGS:-$(mktemp -d "${TMPDIR:-/tmp}/rforge-local-ci.XXXXXX")}"
mkdir -p "$logs"
echo "tree: $ROOT ($(git branch --show-current), $(git rev-parse --short HEAD))"
echo "logs: $logs"

for v in "${venvs[@]}"; do
  [ -x "$v/bin/python" ] || { echo "missing venv python: $v/bin/python" >&2; exit 2; }
done
primary="${venvs[0]}"
rc_file() { echo "$logs/$1.rc"; }

run_step() {  # name venv cmd...
  local name="$1" venv="$2"; shift 2
  local start=$SECONDS
  ( PATH="$venv/bin:$PATH" "$@" ) >"$logs/$name.log" 2>&1
  echo $? >"$(rc_file "$name")"
  echo "$name $((SECONDS - start))s" >>"$logs/timings"
  echo "$((SECONDS - start))" >"$logs/$name.secs"
}

ncpu="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"
# Capped at 8: at 18 workers the serial-timing groups' wall-clock deadlines in
# tests/a2/test_guardian.py miss under CPU contention (passes at 7 and 9).
nworkers=$(( ncpu / ${#venvs[@]} )); [ "$nworkers" -gt 8 ] && nworkers=8; [ "$nworkers" -lt 2 ] && nworkers=2

pids=()
i=0
for v in "${venvs[@]}"; do
  ver="$("$v/bin/python" -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
  xdist=()
  if [ "$serial" = 1 ]; then
    :
  elif "$v/bin/python" -c 'import xdist' 2>/dev/null; then
    xdist=(-n "$nworkers" --dist loadgroup)
  else
    echo "warn: pytest-xdist missing in $v; running serially" >&2
  fi
  run_step "pytest-py$ver" "$v" python -m pytest tests/a2 tests/harness tests/test_*.py -q "${xdist[@]}" &
  pids+=($!); i=$((i + 1))
done
[ "$docs" = 1 ] && { run_step docs "$primary" mkdocs build --strict & pids+=($!); }
wait "${pids[@]}"

# Gate scripts share state with the suite (generated files), so run them after.
run_step test-all "$primary" bash tests/test-all.sh
run_step dogfood "$primary" bash tests/cli/automated-tests.sh
run_step e2e "$primary" bash tests/cli/e2e-tests.sh

fail=0
echo
for f in "$logs"/*.rc; do
  n="$(basename "$f" .rc)"
  if [ "$(cat "$f")" = 0 ]; then echo "PASS  $n"; else echo "FAIL  $n  ($logs/$n.log)"; fail=1; fi
done
echo; sort "$logs/timings" | tr '\n' ' '; echo

# Evidence file: quotable in a PR body. A write failure warns; the exit code
# still reflects the test results.
dirty=false; [ -n "$(git status --porcelain)" ] && dirty=true
pyvers=""
for v in "${venvs[@]}"; do pyvers="$pyvers $("$v/bin/python" -c 'import sys;print("%d.%d.%d"%sys.version_info[:3])')"; done
if mkdir -p "$ROOT/.local-ci" && python3 - "$logs" "$ROOT/.local-ci/evidence.json" \
    "$(git rev-parse HEAD)" "$dirty" "$serial" $pyvers <<'PY'
import datetime, json, pathlib, re, sys
logs, out, head, dirty, serial, *pyvers = sys.argv[1:]
steps = {}
for rc in sorted(pathlib.Path(logs).glob("*.rc")):
    name = rc.stem
    step = {"rc": int(rc.read_text().strip() or 1)}
    secs = rc.with_suffix(".secs")
    if secs.exists():
        step["seconds"] = int(secs.read_text().strip())
    if name.startswith("pytest-"):
        lines = (pathlib.Path(logs) / f"{name}.log").read_text(errors="replace").splitlines()
        summary = next((l for l in reversed(lines) if re.search(r"\d+ (passed|failed|error)", l)), "")
        for key in ("passed", "failed", "skipped", "errors"):
            m = re.search(rf"(\d+) {key.rstrip('s') if key == 'errors' else key}", summary)
            step[key] = int(m.group(1)) if m else 0
    steps[name] = step
doc = {
    "head": head,
    "dirty": dirty == "true",
    "serial": serial == "1",
    "python": pyvers,
    "finished": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
    "ok": all(s["rc"] == 0 for s in steps.values()),
    "steps": steps,
}
pathlib.Path(out).write_text(json.dumps(doc, indent=2) + "\n")
PY
then
  echo "evidence: $ROOT/.local-ci/evidence.json"
else
  echo "warn: could not write .local-ci/evidence.json" >&2
fi
exit $fail
