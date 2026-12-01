#!/usr/bin/env bash
# Local mirror of the slow GitHub CI jobs (.github/workflows/ci.yml).
#
# Runs, in the tree it lives in (run it from the worktree the PR ships from):
#   docs   mkdocs build --strict                      (CI: "Docs Build Check")
#   suite  pytest tests/a2 tests/harness tests/test_*.py, once per venv
#   gates  tests/test-all.sh, cli/automated-tests.sh, cli/e2e-tests.sh
#                                                     (CI: "Tests (Python x.y)")
#
# Usage: scripts/local-ci.sh [--quick] [--no-docs] [--venvs "PATH ..."]
#   --quick    pytest on the primary venv only (default: every venv below)
#   --no-docs  skip the strict docs build
#   --venvs    space-separated venv dirs; the first is primary and also runs
#              the gate scripts (default: ~/.venvs/rforge-dev ~/.venvs/rforge-py315)
#
# Exit 0 only when every step passed. Logs: $LOCAL_CI_LOGS (default: a temp dir).
# This does not replace GitHub CI: it covers Python versions you have a venv for
# and cannot reproduce the hosted macOS/ubuntu A2 platform evidence.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT" || exit 2

quick=0 docs=1
venvs=("$HOME/.venvs/rforge-dev" "$HOME/.venvs/rforge-py315")
while [ $# -gt 0 ]; do
  case "$1" in
    --quick) quick=1 ;;
    --no-docs) docs=0 ;;
    --venvs) shift; read -r -a venvs <<<"${1:-}" ;;
    -h|--help) sed -n '2,19p' "$0"; exit 0 ;;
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
}

ncpu="$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 2)"
nworkers=$(( ncpu / ${#venvs[@]} )); [ "$nworkers" -lt 2 ] && nworkers=2

pids=()
i=0
for v in "${venvs[@]}"; do
  ver="$("$v/bin/python" -c 'import sys;print("%d.%d"%sys.version_info[:2])')"
  xdist=()
  if "$v/bin/python" -c 'import xdist' 2>/dev/null; then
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
exit $fail
