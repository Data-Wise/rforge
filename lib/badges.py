"""Offline R package README badge checks and reviewed edits. Never executes README code."""

import argparse
import difflib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

from . import discovery, harness

_START = "<!-- badges: start -->"
_END = "<!-- badges: end -->"
_BADGE = re.compile(r"\[!\[([^\]]*)\]\((\S+?)\)\]\((\S+?)\)")
_GENERATED = re.compile(r"README\.md\s+(?:is )?generated from (README\.(?:qmd|Rmd))", re.IGNORECASE)


def _source(root):
    md = root / "README.md"
    files = [root / f"README.{ext}" for ext in ("md", "qmd", "Rmd")]
    if any(p.is_symlink() for p in files):
        raise ValueError("Refusing symlink README")
    candidates = [p for p in files if p.is_file()]
    if md in candidates:
        notice = {value.lower() for value in _GENERATED.findall(md.read_text(encoding="utf-8")[:1024])}
        if notice:
            candidates = [p for p in candidates if len(notice) == 1 and p.name.lower() in notice]
    if len(candidates) != 1:
        raise ValueError("Missing or ambiguous README source")
    return candidates[0]


def _workflows(root):
    folder = root / ".github/workflows"
    if not folder.resolve().is_relative_to(root):
        raise ValueError("Workflow directory outside package")
    files = {
        p.name: p
        for p in folder.glob("*")
        if p.suffix in {".yaml", ".yml"} and p.is_file() and not p.is_symlink()
    }
    checks = [
        name
        for name, p in files.items()
        if p.stem == "R-CMD-check"
        or re.search(
            r"""(?im)^name:\s*['"]?R-CMD-check['"]?\s*(?:#.*)?$""",
            p.read_text(encoding="utf-8"),
        )
    ]
    return files, checks[0] if len(checks) == 1 else None


def _identity(root, desc):
    for base in (root, root.parent, root.parent.parent):
        rel = discovery._read_config_manifest_path(base)
        if rel and (base / rel).resolve().is_relative_to(base):
            manifest = discovery.read_manifest(base / rel)
            if manifest:
                for entry in manifest.packages:
                    if entry.name.lower() == desc.package.lower() and entry.repo:
                        return entry.repo, entry.cran
    match = re.search(r"https://github\.com/([\w.-]+/[\w.-]+)", desc.url or "", re.IGNORECASE)
    return (match[1].removesuffix(".git") if match else None), None


def _branch(path):
    # Only infer a production branch from an explicit push filter.
    text = path.read_text(encoding="utf-8")
    match = re.search(
        r"(?m)^  push:[ \t]*\n    branches:[ \t]*(?:\[([^\]\n]+)\]|((?:\n      - [^\n]+)+))",
        text,
    )
    if match:
        names = match[1].split(",") if match[1] else match[2].split("\n      - ")
        names = [x.strip(" '\"") for x in names]
        return next((b for b in ("main", "master") if b in names), None)


_ACTION = re.compile(
    r"https://(?:github\.com/([\w.-]+/[\w.-]+)/actions/workflows/|"
    r"img\.shields\.io/github/actions/workflow/status/([\w.-]+/[\w.-]+)/)"
    r"([^/?#]+)"
)
_HUB = re.compile(r"https://(?:www\.)?repostatus\.org/|https://badges\.rhub\.io/")


def _layout(text):
    lines = text.splitlines(True)
    starts, ends, rows = [], [], {}
    header = True
    fence = None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if fence:
            if stripped == fence:
                fence = None
            continue
        if stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            continue
        if re.match(r"^#{2,6}\s", stripped):
            header = False
        if not header:
            if "<!-- badges:" in stripped:
                raise ValueError("Badge markers outside README header")
            continue
        if stripped.count("[![") > 1:
            raise ValueError("ambiguous inline badges")
        if stripped == _START:
            starts.append(i)
        elif stripped == _END:
            ends.append(i)
        elif "<!-- badges:" in stripped:
            raise ValueError("Malformed badge markers")
        elif match := _BADGE.fullmatch(stripped):
            rows[i] = match.groups()
        elif _BADGE.search(line):
            raise ValueError("ambiguous inline badges")
    if starts or ends:
        if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
            raise ValueError("Malformed badge markers")
        if any(lines[i].strip() and i not in rows for i in range(starts[0] + 1, ends[0])):
            raise ValueError("ambiguous badge block")
    return lines, rows, starts[0] if starts else None, ends[0] if ends else None


def _render(lines, start, end, edits, new):
    nl = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    output = lines.copy()
    if start is None:
        titles = [i for i, s in enumerate(lines) if s.startswith("# ")]
        if len(titles) != 1:
            raise ValueError("ambiguous marker insertion")
        start = titles[0]
        output[start] = lines[start].rstrip("\r\n") + nl + nl + _START + nl
        output.insert(start + 1, _END + nl)
        edits = {i + 1 if i > start else i: value for i, value in edits.items()}
        end = start + 1
    outside = [i for i in edits if not start < i < end]
    if outside:
        region = range(min(start, *outside), max(end, *outside) + 1)
        if any(output[i].strip() and i not in edits for i in region if not start <= i <= end):
            raise ValueError("ambiguous badge relocation across prose")
    for i, value in edits.items():
        output[i] = value if start < i < end else ""
    output[start] += "".join(edits[i].rstrip("\r\n") + nl for i in outside if edits[i]) + new
    return "".join(output)


def _service(image, link, package, repo):
    """Recognize identity-bearing services without inferring availability."""
    url = urlsplit(image)
    if image.startswith(("https://www.r-pkg.org/badges/version/", "https://img.shields.io/cran/v/")):
        return "CRAN", (
            url.path.split("/")[-1].removesuffix(".svg") == package
            and urlsplit(link).hostname == "cran.r-project.org"
            and urlsplit(link).path == f"/package={package}"
        )
    if (url.hostname or "").endswith(".r-universe.dev"):
        return "R-universe", (
            url.path in (f"/badges/{package}", f"/{package}/badges/version")
            and link.rstrip("/") == f"https://{url.netloc}/{package}"
        )
    if url.hostname == "codecov.io" and url.path.startswith("/gh/"):
        return "coverage", not repo or (
            urlsplit(link).hostname in ("codecov.io", "app.codecov.io")
            and all(
                (urlsplit(u).path.lower() + "/").startswith(f"/gh/{repo.lower()}/") for u in (image, link)
            )
        )
    return None, True


def audit(path=".", *, sync=False):
    """Audit one package offline. With sync, include a proposed README and unified diff."""
    root = Path(path).resolve()
    source = _source(root)
    text = source.read_bytes().decode("utf-8")
    lines, rows, start, end = _layout(text)
    files, workflow = _workflows(root)
    desc = discovery.read_description(root / "DESCRIPTION")
    if not desc:
        raise ValueError("Missing package identity in DESCRIPTION")
    repo, cran = _identity(root, desc)
    findings = []
    seen = set()
    edits = {}
    new = ""
    stages = set()

    def flag(rule, message, i=None, severity="warn"):
        findings.append(
            {
                "rule": rule,
                "severity": severity,
                "line": i + 1 if i is not None else None,
                "message": message,
            }
        )

    for i, (alt, image, link) in rows.items():
        line = lines[i]
        if not alt.strip() or alt.lower() == "badge":
            flag("alt", "Describe the badge in its alternative text", i)
        if "lifecycle-" in image or re.search(
            r"\b(stable|experimental|maturing|superseded|deprecated)\b",
            alt,
            re.IGNORECASE,
        ):
            stages.add(alt.lower())
            stage = re.search(r"lifecycle-([a-z]+)-", image)
            label = re.match(r"Lifecycle:\s*([a-z]+)", alt, re.IGNORECASE)
            if stage and label and stage[1] != label[1].lower():
                flag("lifecycle", "Reconcile the lifecycle image and label", i, "error")
            if "lifecycle-stable-green." in image:
                flag("style", "Prefer brightgreen for stable", i, "info")
        key = image
        action = _ACTION.match(image)
        if action:
            owner, name = action[1] or action[2], action[3]
            key = "workflow/" + name
            if repo and (
                owner.lower() != repo.lower()
                or link.split("?")[0].lower() != f"https://github.com/{repo}/actions/workflows/{name}".lower()
            ):
                flag(
                    "identity",
                    f"Check image and link against {repo}/{name}",
                    i,
                    "error",
                )
            if workflow and name != workflow and alt.lower() == "r-cmd-check":
                flag(
                    "workflow",
                    f"R-CMD-check points to {name}, expected {workflow}",
                    i,
                    "error",
                )
            if name not in files:
                flag(
                    "workflow",
                    f"Workflow {name} is missing, check the filename",
                    i,
                    "error",
                )
            elif name in ("rhub.yaml", "rhub.yml"):
                flag("hub", "Move manual R-hub history to the dashboard", i)
                line = ""
            elif branch := _branch(files[name]):
                url = urlsplit(image)
                params = parse_qsl(url.query, keep_blank_values=True)
                if [v for k, v in params if k == "branch"] != [branch]:
                    flag("branch", f"Pin {name} to {branch}", i)
                    query = urlencode([(k, v) for k, v in params if k != "branch"] + [("branch", branch)])
                    line = line.replace(image, url._replace(query=query).geturl(), 1)
            else:
                flag("unknown", f"Verify {name} branch manually", i, "info")
        elif _HUB.match(image):
            flag("hub", "Keep repository status and R-hub on the dashboard", i)
            line = ""
        elif "lifecycle-" not in image:
            key, valid = _service(image, link, desc.package, repo)
            if not key:
                continue  # Preserve custom badges.
            if not valid:
                flag("identity", f"Check {key} image and link for {desc.package}", i, "error")
        if key in seen:
            flag("duplicate", f"Review duplicate {key}", i)
        seen.add(key)
        if start is None or i < start or i > end:
            flag("outside", "Collect adjacent badges inside the managed block", i)
        edits[i] = line

    if not stages:
        flag("lifecycle", "Declare the lifecycle or qualified component stages")
    elif len(stages) > 1 and any(s.startswith("lifecycle") for s in stages):
        flag(
            "lifecycle",
            "Resolve conflicting package and component stages",
            severity="error",
        )
    if cran == "on-cran" and "CRAN" not in seen:
        flag("cran", "Manifest records publication. Verify before adding CRAN")
    if not workflow:
        flag("unknown", "No unique R-CMD-check workflow found", severity="info")
    if not repo:
        flag("unknown", "Verify repository identity manually")
    if workflow and "workflow/" + workflow not in seen:
        branch = _branch(files[workflow])
        if branch and repo and re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            flag("missing", f"Add {workflow} for {branch}")
            target = f"https://github.com/{repo}/actions/workflows/{workflow}"
            nl = "\r\n" if "\r\n" in text else "\n"
            new = (
                f"[![R-CMD-check](https://img.shields.io/github/actions/workflow/status/{repo}/{workflow}?branch={branch}&label=R-CMD-check)]({target})"
                + nl
            )
        else:
            flag(
                "unknown",
                f"Verify push coverage before adding {workflow}",
                severity="info",
            )
    if source.suffix != ".md":
        md = root / "README.md"
        if not md.exists() or list(_layout(md.read_text(encoding="utf-8"))[1].values()) != list(
            rows.values()
        ):
            command = (
                "quarto render README.qmd"
                if source.suffix == ".qmd"
                else "Rscript -e 'devtools::build_readme()'"
            )
            flag("render-required", f"Review and run {command} to regenerate README.md")
    result = {
        "package": desc.package,
        "repo": repo,
        "path": source.name,
        "badges": len(rows),
        "workflow": workflow,
        "findings": findings,
    }
    if sync:
        if any(f["severity"] == "error" or f["rule"] == "duplicate" for f in findings):
            raise ValueError("Resolve errors and duplicates before sync")
        proposed = _render(lines, start, end, edits, new)
        result.update(
            proposed=proposed,
            diff="".join(difflib.unified_diff(lines, proposed.splitlines(True), source.name, source.name)),
        )
    return result


def _guard(root, name):
    state, dirty = harness._git_dirty(str(root), [name], [name])
    if state != "ok" or dirty or not harness._git_is_toplevel(str(root)):
        raise ValueError(f"Requires a clean tracked README at repository root ({state})")
    branch = harness._git(str(root), "symbolic-ref", "-q", "--short", "HEAD").stdout.strip()
    if not branch or branch in {"main", "master"}:
        raise ValueError("Use a feature branch")
    return branch


def _apply(root, report):
    name = report["path"]
    branch = _guard(root, name)
    print(report["diff"], file=sys.stderr)
    print(f"Apply this diff to {name} on {branch}? Type yes to confirm.", file=sys.stderr)
    if input("").strip() != "yes":
        raise ValueError("Cancelled")
    target = root / name
    with tempfile.TemporaryDirectory(dir=root) as folder:
        tmp = Path(folder) / name
        tmp.write_bytes(report["proposed"].encode("utf-8"))
        if _guard(root, name) != branch or audit(root, sync=True) != report:
            raise ValueError("Inputs changed. Preview again.")
        tmp.chmod(target.stat().st_mode & 0o777)
        tmp.replace(target)
    return dict(audit(root), written=True)


def main(argv=None):
    """Run the offline audit or preview. Exit 1 at the selected threshold, 2 if blocked."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--path", default=".")
    parser.add_argument("--write", action="store_true", help="confirm and apply --sync interactively")
    parser.add_argument("--sync", action="store_true", help="preview a unified diff")
    parser.add_argument("--format", choices=["text", "json"], default="text")
    parser.add_argument("--fail-on", choices=["none", "warn", "error"], default="none")
    args = parser.parse_args(argv)
    try:
        if args.write and not args.sync:
            raise ValueError("--write requires --sync")
        root = Path(args.path).resolve()
        report = audit(root, sync=args.sync)
        if args.write and report["diff"]:
            report = _apply(root, report)
        report.pop("proposed", None)
    except (OSError, ValueError, EOFError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": str(exc)}) if args.format == "json" else str(exc))
        return 2
    if args.format == "json":
        print(json.dumps(report))
    else:
        print(f"{report['path']} — {report['badges']} badges (offline)")
        for f in report["findings"]:
            print(f"{f['line'] or '-'} {f['severity']} {f['rule']} {f['message']}")
        if report.get("written"):
            print("Updated", report["path"])
        print(report.get("diff", ""), end="")
    return int(
        any(f["severity"] in (args.fail_on, "error") for f in report["findings"]) and args.fail_on != "none"
    )


if __name__ == "__main__":
    raise SystemExit(main())
