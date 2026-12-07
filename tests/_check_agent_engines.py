"""Validate the orchestrator agent's delegation recipes against reality.

Pure stdlib. Three checks, all against agents/orchestrator.md:

1. Every `lib.rcmd --kind X` it names is a real choice (parsed from
   `python3 -m lib.rcmd --help`).
2. Every `--kind X` it names is SAFE to auto-run — read-only, no source writes,
   no network. This enforces the agent's safety boundary structurally: the
   recommend-only commands are named as `/rforge:*` slash commands (no `--kind`
   token), so any `--kind` in the file is, by construction, an auto-run recipe
   and must be in SAFE_AUTORUN. (Catches the v2.9.0-review blockers: `document`
   and `cran-prep` are mutating and must never appear as a `--kind` auto-run.)
3. Every `lib.<module>` it references exists as a file in lib/.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AGENT = ROOT / "agents" / "orchestrator.md"

# Read-only rcmd engines safe to auto-run: no source writes, no network.
# Excluded (mutating or network — recommend-only): document, build, install,
# site, style, cran-prep, winbuilder, rhub, revdep, goodpractice, urlcheck,
# macbuilder-preview, macbuilder, cran-tests, submission-holds.
# submission-holds reads CRAN's public pages (network): recommend-only, named as
# `/rforge:r:cran-prep --submission-holds`, never as a `--kind` auto-run recipe.
# cran-tests (#163) installs the package into a temp library and RUNS its test
# suite a second time (package code, temp-dir writes, minutes): recommend-only,
# named as `/rforge:r:cran-prep`, never as a `--kind` auto-run recipe.
# macbuilder (#161) UPLOADS the package to a public macOS builder and is
# irreversible; macbuilder-preview builds a tarball and is only a step toward
# that upload. Both are recommend-only (named as `/rforge:r:macbuilder`, never as
# a `--kind` auto-run recipe) and must never join SAFE_AUTORUN.
# s7runtime (v2.11.0) loads + executes package code (like load/test) but is
# read-only — no file writes, no network, no install — so it is safe-to-auto-run.
SAFE_AUTORUN = {"load", "test", "check", "coverage", "lint", "spell", "s7runtime"}
# Network/upload kinds that must stay out of SAFE_AUTORUN (asserted in main()).
UPLOAD_KINDS = {"macbuilder", "macbuilder-preview"}


def docs_audit_auto_run(argv, *, human_site_url=None, package_count=1):
    """Admission model for recipe fixtures; human provenance remains a manual review."""
    argv=[part for argument in argv for part in (argument.split("=",1) if argument.startswith("--") and "=" in argument else [argument])]
    allowed={"--path","--eco","--detailed","--format","--fail-on","--since","--site","--ref","--run-examples","--examples-budget-seconds"}
    if any(argument.startswith("--") and argument not in allowed for argument in argv):return False
    if argv.count("--site")>1:return False
    if "--run-examples" in argv or "--examples-budget-seconds" in argv:
        return False
    def value(flag):
        try:return argv[argv.index(flag)+1]
        except (ValueError,IndexError):return None
    site=value("--site")
    if "--ref" in argv and not site:return False
    if "--site" in argv:
        return bool(site and site==human_site_url and package_count==1)
    return True


def rcmd_kinds() -> set[str]:
    out = subprocess.run(
        [sys.executable, "-m", "lib.rcmd", "--help"],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout
    m = re.search(r"--kind \{([^}]+)\}", out)
    if not m:
        print("could not parse --kind choices from lib.rcmd --help")
        sys.exit(1)
    return {k.strip() for k in m.group(1).split(",")}


def _is_prohibition(line: str) -> bool:
    """A line that PROHIBITS an engine (recommend-only boundary) rather than
    instructing an auto-run. Such lines may legitimately name `--kind <x>` for a
    mutating/network engine; they must NOT be read as auto-run recipes."""
    low = line.lower()
    return any(w in low for w in ("never", "prohibit", "recommend-only",
                                  "recommend only"))


def agent_kinds(text: str) -> set[str]:
    kinds: set[str] = set()
    for line in text.splitlines():
        if _is_prohibition(line):
            continue
        kinds.update(re.findall(r"--kind[=\s]+([a-z-]+)", line))
    return kinds


def unsafe_kinds(text: str) -> set[str]:
    """`--kind` tokens in non-prohibition lines that are not safe to auto-run."""
    return agent_kinds(text) - SAFE_AUTORUN


def agent_modules(text: str) -> set[str]:
    return set(re.findall(r"\blib\.([a-z_]+)", text))


def agent_recipes(text: str) -> list[str]:
    """Backtick-quoted `python3 -m lib.* ...` invocations the agent says to run.

    Substitutes the dynamic `<pkg>` placeholder; skips any command still holding
    an angle-bracket placeholder (those are illustrative, e.g. `lib.<module>`).
    """
    cmds = []
    for line in text.splitlines():
        if _is_prohibition(line):
            continue  # prohibition lines may name a recommend-only invocation
        for raw in re.findall(r"`(python3 -m lib\.[^`]+)`", line):
            cmd = raw.replace("<pkg>", "RMediation")
            if "<" in cmd:
                continue
            cmds.append(cmd)
    return cmds


def main() -> int:
    text = AGENT.read_text(encoding="utf-8")
    valid = rcmd_kinds()
    used_kinds = agent_kinds(text)
    used_mods = agent_modules(text)
    failed = False

    phantom = used_kinds - valid
    if phantom:
        print(f"FAIL: agent names non-existent lib.rcmd kinds: {sorted(phantom)}")
        print(f"      valid kinds: {sorted(valid)}")
        failed = True

    # The upload kinds must exist as --kind choices; the orchestrator text may
    # only name them on recommend-only (prohibition) lines, which the generic
    # `unsafe` check below enforces.
    missing_kinds = UPLOAD_KINDS - valid
    if missing_kinds:
        print(f"FAIL: lib.rcmd --kind lacks upload kinds: {sorted(missing_kinds)}")
        failed = True

    unsafe = unsafe_kinds(text)
    if unsafe:
        print(f"FAIL: agent auto-runs mutating/network kinds (must be recommend-only): {sorted(unsafe)}")
        print(f"      safe-to-auto-run: {sorted(SAFE_AUTORUN)}")
        failed = True

    missing_mods = {m for m in used_mods if not (ROOT / "lib" / f"{m}.py").exists()}
    if missing_mods:
        print(f"FAIL: agent references non-existent lib modules: {sorted(missing_mods)}")
        failed = True

    # Recipe runnability: each invocation must PARSE (no argparse usage error,
    # exit 2). Catches wrong flag ordering / missing required args that token
    # checks miss — e.g. `lib.deps impact --format json` (--format must precede
    # the subcommand; impact needs --package).
    recipes = agent_recipes(text)
    for cmd in recipes:
        args = cmd.split()[1:]  # drop leading "python3"
        rc = subprocess.run([sys.executable, *args], cwd=ROOT,
                            capture_output=True, text=True).returncode
        if rc == 2:
            print(f"FAIL: recipe does not parse (argparse usage error): {cmd}")
            failed = True

    # Positive deploy assertions (Part 3-D): deploy is MUTATING + NETWORK and
    # must stay recommend-only. (a) deploy must be ABSENT from SAFE_AUTORUN;
    # (b) the orchestrator must explicitly name `/rforge:r:site --deploy` on a
    # recommend-only (prohibition) line — so dropping the instruction fails here.
    if "deploy" in SAFE_AUTORUN:
        print("FAIL: 'deploy' must not be in SAFE_AUTORUN (MUTATING + NETWORK)")
        failed = True
    deploy_recommend_only = any(
        _is_prohibition(line) and "--deploy" in line
        for line in text.splitlines()
    )
    if not deploy_recommend_only:
        print("FAIL: orchestrator.md must name `/rforge:r:site --deploy` as "
              "recommend-only (a prohibition line mentioning --deploy)")
        failed = True

    # Positive docs-audit assertion: the DOCS_AUDIT intent must auto-run exactly the read-only default invocation
    # (`lib.docaudit --format json`), and no non-prohibition line may add a flag that executes or fetches.
    audit_lines = [l for l in text.splitlines() if "lib.docaudit" in l and not _is_prohibition(l)]
    if not any("| DOCS_AUDIT |" in l and "`python3 -m lib.docaudit --format json`" in l for l in audit_lines):
        print("FAIL: orchestrator.md needs a DOCS_AUDIT row auto-running `python3 -m lib.docaudit --format json`")
        failed = True
    risky = [l for l in audit_lines if re.search(r"--(run-examples|site|ref)\b", l)]
    if risky:
        print(f"FAIL: orchestrator.md auto-runs lib.docaudit with an executing/network flag: {risky}")
        failed = True

    if "**Never auto-run** `--run-examples`" not in text:
        print("FAIL: orchestrator must prohibit every examples/combined auto-run")
        failed = True

    if failed:
        return 1
    print(f"ok: {len(used_kinds)} --kind tokens (all valid + safe), "
          f"{len(used_mods)} lib modules (all exist), "
          f"{len(recipes)} recipes parse")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
