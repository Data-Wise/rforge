"""R package badges, optional live checks and reviewed README or dashboard edits. Never executes README code."""

import argparse
import difflib
import html
import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlencode, urlsplit

from . import _cranio, cranstatus, discovery, harness, runiverse

_START = "<!-- badges: start -->"
_END = "<!-- badges: end -->"
_BADGE = re.compile(r"\[!\[([^\]]*)\]\(([^\s\[\]]+?)\)\]\(([^\s\[\]]+?)\)")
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


def _identity(root, desc, local):
    for base in () if local else (root, root.parent, root.parent.parent):
        rel = discovery._read_config_manifest_path(base)
        if rel and (base / rel).resolve().is_relative_to(base):
            manifest = discovery.read_manifest(base / rel)
            if manifest:
                for entry in manifest.packages:
                    if entry.name.lower() == desc.package.lower() and entry.repo:
                        return entry.repo, entry.cran
    match = re.search(r"https://github\.com/([\w.-]+/[\w.-]+)", desc.url or "", re.IGNORECASE)
    return (match[1].removesuffix(".git") if match else None), None


def _branches(text, event):
    """Read literal branch lists in the standard GitHub Actions block layout."""
    match = re.search(
        rf"(?m)^  {event}:\n    branches: *(?:\[([^\]\n]+)\]|((?:\n      - [^\n]+)+))",
        text,
    )
    if not match:
        return []
    names = match[1].split(",") if match[1] else match[2].split("\n      - ")[1:]
    names = [x.strip(" '\"") for x in names]
    return names if all(re.fullmatch(r"[\w./-]+", n) for n in names) else []


def _triggers(path):
    text = path.read_text(encoding="utf-8")
    block = re.search(r"(?m)^on: *\n((?:[ \t].*\n|#.*\n|\n)*)", text + "\n")
    if not block:
        return ""
    lines = (line.split("#", 1)[0].rstrip() for line in block[1].splitlines())
    return "\n".join(line for line in lines if line)


def _push(path):
    return _branches(_triggers(path), "push")


def _check_policy(events, push):
    """Return dispatch policy and optional PR target list. Unknown filters stay unknown."""
    keys = {line.strip() for line in events.splitlines() if not line.startswith("    ")}
    if push:
        keys.discard("push:")
    if keys == {"workflow_dispatch:"}:
        return "manual-only", None
    if keys == {"workflow_dispatch:", "pull_request:"}:
        if re.search(r"(?m)^  pull_request:\n    ", events):
            targets = _branches(events, "pull_request")
            return ("pr-manual", targets) if targets else (None, None)
        return "pr-manual", None
    return None, None


def _branch_policy(report, branch):
    if report["pr_targets"] and branch not in report["pr_targets"]:
        return "manual-only"
    return report["check_policy"] or ("no-push" if report["push"] else "unknown")


def _coverage_upload(files, production):
    action = r"""(?m)^ +(?:- +)?uses: +['"]?codecov/codecov-action@[\w.-]+['"]? *(?:#.*)?$"""

    def allows_push(block, indent):
        condition = re.search(rf"(?m)^{indent}if: *(.*)$", block)
        if not condition:
            return True
        expr = condition[1].split("#")[0].strip().strip("$ {}")
        if "needs." in expr:
            return "github." not in expr and "inputs." not in expr
        return expr in ("always()", "success()", "!cancelled()", "true") or bool(
            re.fullmatch(r"""github\.event_name *== *['"]push['"]""", expr)
        )

    for path in files.values():
        if production not in _push(path):
            continue
        text = path.read_text(encoding="utf-8")
        for job in re.split(r"(?m)^  [\w-]+:", text)[1:]:
            if not allows_push(job, "    "):
                continue
            for step in re.split(r"(?m)(?=^      - )", job)[1:]:
                if re.search(action, step) and allows_push(step, r"      (?:- |  )"):
                    return True
    return False


def _branch(path):
    names = _push(path)
    return next((b for b in ("main", "master") if b in names), None)


_ACTION = re.compile(
    r"https://(?:github\.com/([\w.-]+/[\w.-]+)/actions/workflows/|"
    r"img\.shields\.io/github/actions/workflow/status/([\w.-]+/[\w.-]+)/)"
    r"([^/?#]+)"
)
_RHUB = re.compile(r"https://badges\.rhub\.io/")
_REPO_STATUS = re.compile(r"https://(?:www\.)?repostatus\.org/")
# The badge standard of 2026-12-18: two labeled rows, in this order (SPEC-badges, "Standard badge set").
_ROWS = {"**Install and cite:**": "Install and cite", "**Health:**": "Health"}
_STANDARD = {
    "Install and cite": ["CRAN version", "r-universe version", "GitHub release", "Paper", "License", "Downloads"],
    "Health": [
        "Lifecycle",
        "Repo status",
        "CRAN checks",
        "R-CMD-check",
        "Codecov",
        "Website",
        "Commits since release",
    ],
}
_KIND = {"CRAN": "CRAN version", "R-universe": "r-universe version", "coverage": "Codecov"}
_SIDEBAR = re.compile(r'<p class="package-badges">(.*?)</p>', re.S)
_SIDEBAR_BADGE = re.compile(r'<a\b[^>]*>\s*<img\b[^>]*?(?<![\w-])src="([^"]*)"')


_FENCE_OPEN = re.compile(r"(?:(?:[-*+]|\d{1,9}[.)])[ \t]+)?(?:(`{3,})[^`]*|(~{3,}).*)")


def _markdown_lines(lines):
    """Yield original text, content with up to three spaces removed, and fence membership."""
    fence = ""
    list_indent = ""
    for raw in lines:
        line = raw.rstrip("\r\n")
        content = re.sub(r"^ {1,3}", "", line).rstrip(" \t")
        if fence:
            closer = line.removeprefix(list_indent).rstrip(" \t")
            closer = re.sub(r"^ {1,3}", "", closer)
            if len(closer) >= len(fence) and not closer.strip(fence[0]):
                fence = ""
            yield line, content, True
        elif opening := _FENCE_OPEN.fullmatch(content):
            fence = opening[1] or opening[2]
            list_indent = "" if content.startswith(fence) else " " * line.index(fence)
            yield line, content, True
        else:
            yield line, content, False


def _readme_lines(lines):
    """Skip recognizable YAML metadata without changing source line indices."""
    start = 0
    if lines and lines[0].removeprefix("\ufeff").rstrip() == "---":
        for i, line in enumerate(lines[1:], 1):
            if line.rstrip() in ("---", "..."):
                start = i + 1
                break
        fields = (s for s in lines[1 : start - 1] if s.strip() and not s.lstrip().startswith("#"))
        if not start or not re.match(r"[\w.-]+[ \t]*:(?:[ \t]|$)", next(fields, "")):
            raise ValueError("ambiguous README front matter")
    return enumerate(_markdown_lines(lines[start:]), start)


def _balanced_url(url):
    """A closing parenthesis before its opener can hide text after a badge."""
    if "\\" in url:
        return False
    depth = 0
    for char in url:
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def _layout(text):
    lines = text.splitlines(True)
    starts, ends, rows, labels = [], [], {}, set()
    header = True
    for i, (line, stripped, fenced) in _readme_lines(lines):
        if fenced or stripped.startswith((" ", "\t")):
            continue
        # A dash underline directly below text makes a Setext level-two heading.
        previous = lines[i - 1].strip() if i else ""
        setext = previous and not previous.startswith("# ") and re.fullmatch(r"-+", stripped)
        if setext or re.match(r"^#{2,6}\s", stripped):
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
        elif len(starts) > len(ends) and stripped in _ROWS:
            labels.add(i)
        elif match := _BADGE.fullmatch(
            stripped[:-4] if len(starts) > len(ends) and stripped.endswith(")<br>") else stripped
        ):
            if not (_balanced_url(match[2]) and _balanced_url(match[3])):
                raise ValueError("ambiguous inline badges")
            rows[i] = match.groups()
        elif _BADGE.search(line):
            raise ValueError("ambiguous inline badges")
    if starts or ends:
        if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
            raise ValueError("Malformed badge markers")
        if any(lines[i].strip() and i not in rows and i not in labels for i in range(starts[0] + 1, ends[0])):
            raise ValueError("ambiguous badge block")
    return lines, rows, starts[0] if starts else None, ends[0] if ends else None


def _render(lines, start, end, edits, new):
    nl = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
    output = lines.copy()
    if start is None:
        titles = [i for i, (raw, _, fenced) in _readme_lines(lines) if not fenced and raw.startswith("# ")]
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


def _service(image, link, package, repo, license=None):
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
            bool(repo)
            and url.hostname == repo.split("/")[0].lower() + ".r-universe.dev"
            and url.path in (f"/badges/{package}", f"/{package}/badges/version")
            and link.rstrip("/") == f"https://{url.netloc}/{package}"
        )
    if url.hostname == "img.shields.io" and url.path == "/badge/dynamic/json":
        target = urlsplit(dict(parse_qsl(url.query)).get("url", ""))
        if (target.hostname or "").endswith(".r-universe.dev"):
            return "R-universe", (
                bool(repo)
                and target.hostname == repo.split("/")[0].lower() + ".r-universe.dev"
                and target.path == f"/api/packages/{package}"
                and link.rstrip("/") == f"https://{target.netloc}/{package}"
            )
        if target.hostname == "cranlogs.r-pkg.org":
            return "Downloads", target.path.rstrip("/").endswith(f"/{package}") and package in link
    if url.hostname == "cranlogs.r-pkg.org" and url.path.startswith("/badges/"):
        return "Downloads", url.path.rstrip("/").endswith(f"/{package}") and package in link
    if url.hostname == "img.shields.io":
        home = f"https://github.com/{repo}".lower() if repo else ""
        for prefix, kind, links in (
            ("/github/v/release/", "GitHub release", ("/releases/latest", "/releases", "/releases/tag/")),
            ("/github/commits-since/", "Commits since release", ("/compare/", "/commits/")),
        ):
            if url.path.startswith(prefix):
                rest = url.path[len(prefix) :].lower()
                target = link.lower().rstrip("/")
                return kind, not repo or (
                    (rest == repo.lower() or rest.startswith(repo.lower() + "/"))
                    and any(target == home + p or target.startswith(home + p) and p.endswith("/") for p in links)
                )
        if url.path.startswith("/badge/license-"):
            value = url.path[len("/badge/license-") :].rsplit("-", 1)[0].replace("--", "-")
            # "file LICENSE" names no family to compare.
            family = re.match(r"(?!file\b)[A-Za-z]+", license or "")
            return "License", not family or value.upper().startswith(family[0].upper())
        if url.path.startswith("/badge/paper-"):
            return "Paper", urlsplit(link).hostname in ("doi.org", "dx.doi.org")
    if url.hostname == "badges.cranchecks.info":
        return "CRAN checks", url.path.split("/")[-1].removesuffix(".svg") == package and package in link
    if url.hostname == "codecov.io" and url.path.startswith("/gh/"):
        return "coverage", not repo or (
            urlsplit(link).hostname in ("codecov.io", "app.codecov.io")
            and all(
                (urlsplit(u).path.lower() + "/").startswith(f"/gh/{repo.lower()}/") for u in (image, link)
            )
        )
    return None, True


def _read_layout(text, sync=False):
    # Treat space-separated rows as multiple badges only during read-only audit.
    numbers = []
    expanded = []
    for number, line in enumerate(text.splitlines(True), 1):
        parts = re.split(r"(?<=\))[ \t]+(?=\[!\[)", line) if not sync else [line]
        expanded.extend(parts)
        numbers.extend([number] * len(parts))
    lines, rows, start, end = _layout("\n".join(l.rstrip("\r\n") for l in expanded) if not sync else text)
    return lines, rows, start, end, numbers


def audit(path=".", *, sync=False, local=False):
    """Audit one package offline. With sync, include a proposed README and unified diff."""
    root = Path(path).resolve()
    source = _source(root)
    text = source.read_bytes().decode("utf-8")
    lines, rows, start, end, numbers = _read_layout(text, sync)
    lifecycle = []
    description = root / "DESCRIPTION"
    if description.is_symlink() or not description.is_file():
        raise ValueError("Unsafe DESCRIPTION")

    files, workflow = _workflows(root)
    events = _triggers(files[workflow]) if workflow else ""
    push = _branches(events, "push")
    policy, pr_targets = _check_policy(events, push)
    desc = discovery.read_description(description)
    if not desc:
        raise ValueError("Missing package identity in DESCRIPTION")
    repo, cran = _identity(root, desc, local)
    findings = []
    seen = set()
    edits = {}
    new = ""
    stages = set()
    repo_status = ""
    kinds = {}

    def flag(rule, message, i=None, severity="warn"):
        findings.append(
            {
                "rule": rule,
                "severity": severity,
                "line": numbers[i] if i is not None else None,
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
            if (
                image.startswith("https://img.shields.io/")
                and link.startswith("https://")
                and not re.search(r"[|<>]", line)
            ):
                lifecycle.append(line.strip().removesuffix("<br>"))
                kinds[i] = "Lifecycle"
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
            if name == workflow:
                kinds[i] = "R-CMD-check"
            elif name in ("pkgdown.yaml", "pkgdown.yml"):
                kinds[i] = "Website"
            if repo and (
                owner.lower() != repo.lower()
                or (
                    link.split("?")[0].lower()
                    != f"https://github.com/{repo}/actions/workflows/{name}".lower()
                    and not (
                        name in ("pkgdown.yaml", "pkgdown.yml")
                        and link.lower().rstrip("/") == "https://" + repo.lower().replace("/", ".github.io/")
                    )
                )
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
                flag("rhub", "Remove the R-hub badge; the badge standard drops it", i)
                line = ""
            elif branch := _branch(files[name]):
                url = urlsplit(image)
                params = parse_qsl(url.query, keep_blank_values=True)
                if [v for k, v in params if k == "branch"] != [branch]:
                    flag("branch", f"Pin {name} to {branch}", i)
                    query = urlencode([(k, v) for k, v in params if k != "branch"] + [("branch", branch)])
                    line = line.replace(image, url._replace(query=query).geturl(), 1)
            elif name != workflow or not policy:
                flag("unknown", f"Verify {name} branch manually", i, "info")
        elif _RHUB.match(image):
            flag("rhub", "Remove the R-hub badge; the badge standard drops it", i)
            line = ""
        elif _REPO_STATUS.match(image):
            repo_status = line.strip().removesuffix("<br>")
            key = "repo-status"
            kinds[i] = "Repo status"
        elif "lifecycle-" not in image:
            key, valid = _service(image, link, desc.package, repo, desc.license)
            if not key:
                continue  # Preserve custom badges.
            kinds[i] = _KIND.get(key, key)
            if not valid:
                flag("identity", f"Check {key} image and link for {desc.package}", i, "error")
        if key in seen:
            flag("duplicate", f"Review duplicate {key}", i)
        seen.add(key)
        if start is None or i < start or i > end:
            flag("outside", "Collect adjacent badges inside the managed block", i)
        edits[i] = line

    row_of, current, order = {}, None, []
    for j in range(start + 1, end) if start is not None else ():
        if lines[j].strip() in _ROWS:
            current = _ROWS[lines[j].strip()]
            order.append(current)
        elif j in rows:
            row_of[j] = current
    labelled = current is not None
    if labelled and (order != list(_STANDARD) or None in row_of.values()):
        raise ValueError("ambiguous badge rows: use one Install and cite row, then one Health row")
    kept = [i for i in sorted(rows) if edits.get(i) != ""]
    nl = "\r\n" if "\r\n" in text else "\n"
    for i in sorted(rows):
        # Keep the row break when the badge that carries it is dropped.
        if edits.get(i) == "" and lines[i].rstrip("\r\n").endswith("<br>"):
            before = [j for j in kept if j < i and row_of.get(j) == row_of.get(i)]
            if before:
                body = edits.get(before[-1], lines[before[-1]]).rstrip("\r\n")
                if not body.endswith("<br>"):
                    edits[before[-1]] = body + "<br>" + nl
    if labelled:
        install = [i for i in kept if row_of.get(i) == "Install and cite"]
        if install and not edits.get(install[-1], lines[install[-1]]).rstrip("\r\n").endswith("<br>"):
            flag("standard", "End the Install and cite row with <br> so both rows stay in one paragraph", install[-1])
        expected = {kind: row for row, names in _STANDARD.items() for kind in names}
        for i in kept:
            if i in kinds and row_of.get(i) != expected[kinds[i]]:
                flag("standard", f"Move {kinds[i]} to the {expected[kinds[i]]} row", i)
        for row, names in _STANDARD.items():
            order = [i for i in kept if row_of.get(i) == row and kinds.get(i) in names]
            for a, b in zip(order, order[1:]):
                if names.index(kinds[a]) > names.index(kinds[b]):
                    flag("standard", f"Place {kinds[b]} before {kinds[a]} in the {row} row", b)
        applicable = ["Repo status"]
        if repo:
            applicable += ["GitHub release", "Commits since release"]
        if desc.license:
            applicable.append("License")
        if any(n in files for n in ("pkgdown.yaml", "pkgdown.yml")):
            applicable.append("Website")
        if cran == "on-cran":
            applicable += ["CRAN checks", "Downloads"]
        present = {kinds[i] for i in kept if i in kinds}
        for kind in applicable:
            if kind not in present:
                flag("missing", f"Add the {kind} badge to the {expected[kind]} row")
    elif rows:
        flag("layout", "Arrange the badges in the two labeled rows of the badge standard", severity="info")
    pkgdown = root / "_pkgdown.yml"
    if pkgdown.is_file() and not pkgdown.is_symlink():
        side = []
        try:
            yml = pkgdown.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError("Unreadable _pkgdown.yml") from exc
        yml = "\n".join(l for l in yml.splitlines() if not l.lstrip().startswith("#"))
        for block in _SIDEBAR.findall(yml):
            label = re.search(r"<strong>(.*?)</strong>", block)
            side += [(label and label[1], html.unescape(src)) for src in _SIDEBAR_BADGE.findall(block)]
        readme = [(row_of.get(i), rows[i][1]) for i in kept]
        # Skip YAML comments; read the image of any linked <img>, whatever the attribute order.
        if not side:
            if labelled:
                flag("sidebar", "Add the README badge rows to the _pkgdown.yml sidebar package component")
        elif (side if labelled else [s for _, s in side]) != (readme if labelled else [s for _, s in readme]):
            flag("sidebar", "Match the badges in the _pkgdown.yml sidebar to the README rows")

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
    if policy and not push:
        flag("workflow", f"{workflow} uses {policy} triggers without push checks", severity="info")
    elif workflow and "workflow/" + workflow not in seen:
        branch = _branch(files[workflow])
        if branch and repo and re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
            flag("missing", f"Add {workflow} for {branch}")
            target = f"https://github.com/{repo}/actions/workflows/{workflow}"
            nl = "\r\n" if "\r\n" in text else "\n"
            # A labeled layout has no safe insertion point; report only.
            new = "" if labelled else (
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
        if not md.exists() or list(_read_layout(md.read_text(encoding="utf-8"))[1].values()) != list(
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
        "lifecycle": lifecycle,
        "repo_status": repo_status,
        "rows": {
            row: [edits.get(i, lines[i]).strip().removesuffix("<br>") for i in kept if row_of.get(i) == row]
            for row in _STANDARD
        }
        if labelled
        else None,
        "services": sorted(seen & {"coverage", "CRAN", "R-universe"}),
        "push": push,
        "pr_targets": pr_targets,
        "check_policy": policy,
        "cran": cran,
        "website": next((n for n in ("pkgdown.yaml", "pkgdown.yml") if n in files), None),
        "rhub": next((n for n in ("rhub.yaml", "rhub.yml") if n in files), None),
        "workflow": workflow,
        "findings": findings,
    }
    result["coverage_upload"] = _coverage_upload(files, _production(result))
    if sync:
        if any(f["severity"] == "error" or f["rule"] == "duplicate" for f in findings):
            raise ValueError("Resolve errors and duplicates before sync")
        if labelled and any(edits[i] and not start < i < end for i in edits):
            raise ValueError("Move badges outside the labeled block into a row by hand")
        proposed = _render(lines, start, end, edits, new)
        result.update(
            proposed=proposed,
            diff="".join(difflib.unified_diff(lines, proposed.splitlines(True), source.name, source.name)),
        )
    return result


_TABLE_START = "<!-- rforge:badges start -->"
_TABLE_END = "<!-- rforge:badges end -->"
_LEGACY = "| Package | Lifecycle | Repo Status | Build | Website | R-hub | Coverage | CRAN |"
_REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][\w.-]*")


def _production(report):
    return "master" if "master" in report["push"] and "main" not in report["push"] else "main"


def _dashboard_cells(report, previous):
    pkg, repo, check = report["package"], report["repo"], report["workflow"]
    owner = repo.split("/")[0].lower()
    services = report["services"]
    base = f"https://github.com/{repo}"
    package = name = f"[{pkg}]({base})"
    status = report["repo_status"] or next(
        (
            m[0]
            for m in _BADGE.finditer(previous.get(pkg, ""))
            if m[2].startswith("https://www.repostatus.org/")
        ),
        "",
    )
    if status:
        package += " " + status
    cells = [package, " ".join(report["lifecycle"]) or "Unknown"]
    cran = "—"
    if "CRAN" in services:
        cran = (
            f"[![CRAN](https://www.r-pkg.org/badges/version/{pkg})](https://CRAN.R-project.org/package={pkg}) "
            f"[![Checks](https://badges.cranchecks.info/worst/{pkg}.svg)]({_cranio.package_url(pkg)})"
        )
    cells.append(cran)
    universe = f"https://{owner}.r-universe.dev"
    cells.append(
        f"[![R-universe]({universe}/badges/{pkg})]({universe}/{pkg})" if "R-universe" in services else "—"
    )
    for branch in (_production(report), "dev"):
        if branch in report["push"]:
            image = f"https://img.shields.io/github/actions/workflow/status/{repo}/{check}?branch={branch}&event=push"
            cells.append(f"[![{branch}]({image})]({base}/actions/workflows/{check}?query=branch%3A{branch})")
        else:
            labels = {"manual-only": "Manual only", "pr-manual": "PR/manual", "no-push": "No push"}
            cells.append(labels.get(_branch_policy(report, branch), "Unknown"))
    cells.append(
        f"[![Coverage](https://codecov.io/gh/{repo}/branch/{_production(report)}/graph/badge.svg)](https://app.codecov.io/gh/{repo})"
        if "coverage" in services and report["coverage_upload"]
        else "—"
    )
    return cells[:4], [name, *cells[4:]]


def _dashboard_row(report, previous):
    """The README's two standard rows (or the same set built from evidence) and a hub-only dev cell."""
    pkg, base = report["package"], f"https://github.com/{report['repo']}"
    status, dev = _dashboard_cells(report, previous)
    rows = report.get("rows")
    main = [m[0] for m in _BADGE.finditer(dev[1])] or [f"{_production(report)}: {dev[1]}"]
    if rows:
        # A production label (no push badge) exists only on the hub; keep it.
        rows = {**rows, "Health": rows["Health"] + ([] if _BADGE.match(main[0]) else main)}
    else:
        found = [m[0] for cell in status[2:4] for m in _BADGE.finditer(cell)]
        checks = [b for b in found if "badges.cranchecks.info" in b]
        rows = {
            "Install and cite": [b for b in found if b not in checks],
            "Health": [m[0] for cell in (status[0], status[1]) for m in _BADGE.finditer(cell)]
            + checks
            + main
            + [m[0] for m in _BADGE.finditer(dev[3])],
        }
    if any("|" in badge for row in rows.values() for badge in row):
        raise ValueError(f"A {pkg} badge contains '|'; percent-encode it as %7C before dashboard sync")
    return [f"[{pkg}]({base})", *(" ".join(rows[row]) or "—" for row in _STANDARD), dev[2]]


# The two standard rows, plus the dev-branch check, which only the hub shows (decided 2026-12-18).
_TABLE_HEADER = "| Package | Install and cite | Health | dev |"
_STATUS_HEADER = "| Package | Lifecycle | CRAN | R-universe |"
_DEV_HEADER = "| Package | {} | dev | Coverage |"
_SEPARATOR = "| --- | --- | --- | --- |"


def _dashboard_lines(lines):
    """Normalize headings for lookup only. Reject editable targets in code examples."""
    for line, content, fenced in _markdown_lines(lines):
        heading = content in ("## Quick Links", "### GitHub Actions")
        if fenced and (heading or content.startswith(("<!-- rforge:badges", "| Package | Lifecycle |"))):
            raise ValueError("Review dashboard content inside a code fence")
        yield content if heading else line


def _legacy_badge_cell(cell):
    if cell in {"-", "—"}:
        return True
    # Accept one simple badge only. Never absorb nested links into either URL.
    return re.fullmatch(r"\[!\[[^\[\]]*\]\([^\s()\[\]]+\)\]\([^\s()\[\]]+\)", cell) is not None


def _table_rows(table):
    if (
        len(table) < 2
        or table[1].count("|") != table[0].count("|")
        or not re.fullmatch(r"\|(?: *:?-{3,}:? *\|)+", table[1])
    ):
        raise ValueError("Unrecognized dashboard table")
    rows = {}
    for row in table[2:]:
        name = re.match(r"^\| \[([\w.]+)\]", row)
        if (
            not name
            or name[1] in rows
            or not row.rstrip().endswith("|")
            or row.count("|") != table[0].count("|")
        ):
            raise ValueError("Review unfamiliar dashboard rows before migration")
        if table[0] == _LEGACY:
            package, *cells = (cell.strip() for cell in row.split("|")[1:-1])
            if not re.fullmatch(r"\[[\w.]+\]\([^\s()]+\)", package) or any(
                not _legacy_badge_cell(cell) for cell in cells
            ):
                raise ValueError("Review handwritten content in the legacy dashboard")
        rows[name[1]] = row
    return rows


def _previous_rows(block):
    if block[:3] == ["## Package status", "", _TABLE_HEADER]:
        return _table_rows(block[2:])
    if block and block[0] in (
        "| Package | Lifecycle |",
        "| Package | Lifecycle | CRAN | R-universe | main | dev | Coverage |",
        "| Package | Lifecycle | CRAN | R-universe | production | dev | Coverage |",
        _TABLE_HEADER,
    ):
        return _table_rows(block)
    if block[:3] != ["## Package status", "", _STATUS_HEADER] or block.count("## Development") != 1:
        raise ValueError("Unrecognized dashboard layout")
    split = block.index("## Development")
    dev_table = block[split + 2 :]
    if block[split - 1] or block[split + 1 : split + 2] != [""] or not dev_table:
        raise ValueError("Malformed development table")
    if dev_table[0] not in (_DEV_HEADER.format("main"), _DEV_HEADER.format("production")):
        raise ValueError("Unrecognized development header")
    status = _table_rows(block[2 : split - 1])
    dev = _table_rows(dev_table)
    if status.keys() != dev.keys():
        raise ValueError("Dashboard package lists disagree")
    return {pkg: row + " " + dev[pkg] for pkg, row in status.items()}


def _quick_links(lines, clean, reports, nl):
    """Refresh recognized GitHub Actions bullets in their existing order."""
    bullets = {}
    for report in reports:
        base = f"https://github.com/{report['repo']}/actions"
        title = f"- [{report['package']} workflows]({base.lower()})"
        links = [title]
        # The badge standard drops R-hub; an existing R-hub link is replaced.
        for key, label in (("website", "Site build"),):
            if report[key]:
                links.append(f"[{label}]({base}/workflows/{report[key]})")
        bullets[title] = " · ".join(links)

    if "## Quick Links" not in clean and "### GitHub Actions" not in clean:
        return nl.join(["", "", "## Quick Links", "", "### GitHub Actions", "", *bullets.values()])
    if clean.count("### GitHub Actions") != 1 or clean.count("## Quick Links") != 1:
        raise ValueError("Expected one GitHub Actions section under Quick Links")
    start = clean.index("## Quick Links") + 1
    end = clean.index("### GitHub Actions")
    if end < start or any(line.startswith("## ") for line in clean[start:end]):
        raise ValueError("GitHub Actions must be under Quick Links")
    for i in range(end + 1, len(lines)):
        line = clean[i]
        if not line:
            continue
        if not line.startswith("- [") or " workflows](" not in line:
            break
        title, *extras = line.split(" · ")
        base = title.partition("](")[2].removesuffix(")")
        if title not in bullets or any(
            not re.fullmatch(
                rf"\[(?:Site build|R-hub history)\]\({re.escape(base)}/workflows/(?:pkgdown|rhub)\.ya?ml\)",
                link,
                re.IGNORECASE,
            )
            for link in extras
        ):
            raise ValueError("Review unfamiliar workflow links under Quick Links")
        lines[i] = bullets.pop(title) + lines[i][len(line) :]
    if bullets:
        raise ValueError("Missing package workflow links under Quick Links")
    return ""


def _dashboard(text, reports):
    lines = text.splitlines(True)
    clean = list(_dashboard_lines(lines))
    marked = _TABLE_START in clean or _TABLE_END in clean
    if marked:
        if clean.count(_TABLE_START) != 1 or clean.count(_TABLE_END) != 1:
            raise ValueError("Malformed dashboard markers")
        first, last = clean.index(_TABLE_START), clean.index(_TABLE_END)
        if last <= first:
            raise ValueError("Malformed dashboard markers")
        previous = _previous_rows(clean[first + 1 : last])
    else:
        if clean.count(_LEGACY) != 1:
            raise ValueError("Expected one Package Status Overview table")
        first = last = clean.index(_LEGACY)
        # Include ambiguous continuations so row validation rejects partial migrations.
        while last + 1 < len(clean) and "|" in clean[last + 1]:
            last += 1
        previous = _table_rows(clean[first : last + 1])
    if not previous.keys() <= {r["package"] for r in reports}:
        raise ValueError("Refusing to drop packages missing from manifest")
    # The hub can declare coverage independently of the package README.
    for report in reports:
        pkg = report["package"]
        for _, image, link in _BADGE.findall(previous.get(pkg, "")):
            if image.startswith("https://codecov.io/gh/"):
                if _service(image, link, pkg, report["repo"]) != ("coverage", True):
                    raise ValueError(f"Check dashboard coverage identity for {pkg}")
                if "coverage" not in report["services"]:
                    report["services"].append("coverage")
    nl = "\r\n" if lines[first].endswith("\r\n") else "\n"
    # Only managed rows can supply a status missing from the README.
    status_rows = previous if marked else {}
    table = [
        _TABLE_START,
        "## Package status",
        "",
        _TABLE_HEADER,
        "| --- | --- | --- | --- |",
        *("| " + " | ".join(_dashboard_row(r, status_rows)) + " |" for r in reports),
        _TABLE_END,
    ]
    if first >= 2 and clean[first - 2 : first] == ["## Package Status Overview", ""]:
        first -= 2
    extra = _quick_links(lines, clean, reports, nl)
    return (
        "".join(lines[:first])
        + nl.join(table)
        + extra
        + lines[last][len(clean[last]) :]
        + "".join(lines[last + 1 :])
    )


def ecosystem(path=".", *, sync=False):
    """Audit a manifest and preview changes confined to the mediationverse dashboard."""
    base = Path(path).resolve()
    rel = discovery._read_config_manifest_path(base)
    if not rel or not (base / rel).resolve().is_relative_to(base):
        raise ValueError("Run --eco at the ecosystem root with a local manifest")
    manifest = (base / rel).resolve()
    registry = discovery.read_manifest(manifest)
    if not registry or not registry.packages:
        raise ValueError("No manifest members")
    reports = []
    findings = []
    hub = None
    for entry in registry.packages:
        root = (manifest.parent / (entry.path or "")).resolve()
        if not entry.path or not root.is_relative_to(base) or not _REPO.fullmatch(entry.repo or ""):
            raise ValueError(f"Invalid manifest entry for {entry.name}")
        report = audit(root)
        package = report["package"]
        if (
            not _cranio.valid_package_name(package)
            or package.lower() != (entry.name or "").lower()
            or report["repo"] != entry.repo
            or any(r["package"].lower() == package.lower() for r in reports)
        ):
            raise ValueError(f"Conflicting manifest identity for {entry.name}")
        if package == "mediationverse":
            hub = root
        reports.append(report)
        findings.extend(dict(f, path=f"{package}/{report['path']}") for f in report["findings"])
    if not hub or (hub / "STATUS.md").is_symlink() or not (hub / "STATUS.md").is_file():
        raise ValueError("Missing or unsafe mediationverse/STATUS.md")
    text = (hub / "STATUS.md").read_bytes().decode("utf-8")
    proposed = _dashboard(text, reports)
    result = {"root": str(hub), "path": "STATUS.md", "packages": reports, "findings": findings}
    if proposed != text:
        findings.append(
            {
                "severity": "warn",
                "rule": "dashboard",
                "line": None,
                "message": "Preview dashboard drift with --eco --sync",
            }
        )
    if sync:
        if any(f["severity"] == "error" for f in findings):
            raise ValueError("Resolve package errors before dashboard sync")
        result.update(
            proposed=proposed,
            diff="".join(
                difflib.unified_diff(
                    text.splitlines(True), proposed.splitlines(True), "STATUS.md", "STATUS.md"
                )
            ),
        )
    return result


def _json(url):
    response = _cranio.http_get(url, timeout=8)
    if response["status"] == 200:
        try:
            return json.loads(response["body"])
        except ValueError:
            pass
    return None


def _first(url, key, count_key):
    """Return the first record and whether the service confirmed an empty history."""
    data = _json(url)
    rows = data.get(key) if isinstance(data, dict) else None
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return rows[0], False
    count = data.get(count_key) if isinstance(data, dict) else None
    return {}, rows == [] and type(count) is int and count == 0


def _run_state(run, head, branch):
    if not head or not run.get("head_sha") or run.get("event") != "push" or run.get("head_branch") != branch:
        return "unknown"
    if run["head_sha"] != head:
        return "stale"
    return _outcome(run)


def _outcome(run):
    if run.get("status") in ("queued", "waiting", "pending", "requested", "in_progress"):
        return "pending"
    if run.get("status") != "completed":
        return "unknown"
    return {
        "success": "passing",
        "failure": "failing",
        "timed_out": "failing",
        "startup_failure": "failing",
    }.get(run.get("conclusion"), "unknown")


def _universe(owner, pkg):
    result = {"source": runiverse.api_url(owner, pkg), "state": "unknown"}
    reason, data = runiverse.fetch_status(owner, pkg)
    if reason == "not_found":
        result["state"] = "unregistered"
    elif isinstance(data, dict) and data.get("Package") == pkg:
        builds = data.get("_binaries")
        if isinstance(builds, list) and all(isinstance(b, dict) for b in builds):
            summary = runiverse.summarize(data)
            rows = summary["platforms"]
            result["platforms"] = rows
            if rows and all(r["ok"] or r["status"] in ("failed", "failure", "error") for r in rows):
                result["state"] = (
                    "built" if summary["green"] else "mixed" if any(r["ok"] for r in rows) else "failed"
                )
    return result


def _observe(report):
    pkg, repo = report["package"], report["repo"]
    if not _cranio.valid_package_name(pkg) or not _REPO.fullmatch(repo or ""):
        raise ValueError("Live checks require a valid package and GitHub repository")
    live = {"observed_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    cran = cranstatus.fetch_status(pkg)
    state = cran["headline"]
    live["CRAN"] = {
        "source": _cranio.package_url(pkg),
        "state": "unknown" if state == "INCOMPLETE" else state.lower(),
        "version": cran.get("current_version"),
    }
    live["R-universe"] = _universe(repo.split("/")[0], pkg)
    api = f"https://api.github.com/repos/{repo}"
    url = api + "/branches?per_page=100"
    branches = _json(url)
    valid = isinstance(branches, list) and all(
        isinstance(b, dict)
        and isinstance(b.get("name"), str)
        and isinstance(b.get("commit"), dict)
        and isinstance(b["commit"].get("sha"), str)
        and b["commit"]["sha"]
        for b in branches
    )
    heads = {b["name"]: b["commit"].get("sha") for b in branches} if valid else {}
    actions = api + "/actions/workflows/"
    for branch in (_production(report), "dev"):
        head = heads.get(branch)
        record = {"source": url, "head": head, "state": "unknown"}
        if branch not in heads and valid and 0 < len(branches) < 100:
            record["state"] = "absent"
        elif head and branch in report["push"]:
            source = (
                actions + quote(report["workflow"], safe="") + f"/runs?branch={branch}&event=push&per_page=1"
            )
            run, empty = _first(source, "workflow_runs", "total_count")
            record.update(
                source=source,
                state="no-runs" if empty else _run_state(run, head, branch),
                sha=run.get("head_sha"),
                date=run.get("created_at"),
            )
        elif head and report["workflow"]:
            record["state"] = _branch_policy(report, branch)
            record["source"] = ".github/workflows/" + report["workflow"]
        live[branch] = record
    if report["rhub"]:
        source = actions + report["rhub"] + "/runs?event=workflow_dispatch&per_page=1"
        run, empty = _first(source, "workflow_runs", "total_count")
        state = "no-runs" if empty else "unknown"
        if run.get("event") == "workflow_dispatch" and run.get("created_at"):
            state = "cancelled" if run.get("conclusion") == "cancelled" else _outcome(run)
        live["R-hub"] = {"source": source, "state": state, "date": run.get("created_at")}
    if "coverage" in report["services"]:
        production = _production(report)
        base = "https://api.codecov.io/api/v2/github/" + repo.replace("/", "/repos/") + "/"
        source = base + "commits/?branch=" + production
        commit, empty = _first(source, "results", "count")
        totals = commit.get("totals")
        pct = totals.get("coverage") if isinstance(totals, dict) else None
        state = "unknown"
        if empty:
            metadata = _json(base)
            if isinstance(metadata, dict) and metadata.get("active") is False:
                state = "inactive"
                source = base
        elif (
            heads.get(production)
            and commit.get("branch") == production
            and commit.get("commitid")
            and pct is not None
        ):
            state = "current" if commit["commitid"] == heads[production] else "stale"
        live["coverage"] = {"source": source, "state": state, "percent": pct, "sha": commit.get("commitid")}
    return live


def _verify(report):
    report["incomplete"] = False
    for row in report.get("packages", [report]):
        live = row["live"] = _observe(row)

        def warn(rule, message, row=row):
            item = {
                "rule": rule,
                "message": message,
                "severity": "warn",
                "line": None,
                "path": row["package"] + "/" + row["path"],
            }
            row["findings"].append(item)
            if row is not report:
                report["findings"].append(item)

        status = live["CRAN"]["state"]
        if status == "not-on-cran" and "CRAN" in row["services"]:
            warn("publication", "Check the CRAN badge. The package was not found on CRAN.")
        elif status != "unknown" and row["cran"] and (status != "not-on-cran") != (row["cran"] == "on-cran"):
            warn("publication", "Check CRAN evidence against the manifest before changing publication status")
        for key, data in live.items():
            if key == "observed_at":
                continue
            if data["state"] == "unknown":
                report["incomplete"] = True
            elif data["state"] in (
                "stale",
                "inactive",
                "failing",
                "mixed",
                "failed",
                "warnings",
                "cancelled",
            ):
                warn("live", f"{key} is {data['state']}. Review {data['source']}")
            elif key == "R-universe" and data["state"] == "unregistered" and key in row["services"]:
                warn("registration", "Verify the R-universe badge against the registry")


def _guard(root, name):
    state, dirty = harness._git_dirty(str(root), [name], [name])
    if state != "ok" or dirty or not harness._git_is_toplevel(str(root)):
        raise ValueError(f"Requires a clean tracked file at repository root ({state})")
    branch = harness._git(str(root), "symbolic-ref", "-q", "HEAD").stdout.strip()
    if not branch.startswith("refs/heads/") or branch in {"refs/heads/main", "refs/heads/master"}:
        raise ValueError("Use a feature branch")
    return branch.removeprefix("refs/heads/")


def _apply(base, report, inspect):
    root = Path(report.get("root", base))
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
        if _guard(root, name) != branch or inspect(base, sync=True) != report:
            raise ValueError("Inputs changed. Preview again.")
        tmp.chmod(target.stat().st_mode & 0o777)
        tmp.replace(target)
    return dict(inspect(base), written=True)


def main(argv=None):
    """Run a badge audit or reviewed sync. Exit 1 at the selected threshold, 2 if blocked."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="read public registry and workflow evidence")
    parser.add_argument("--eco", action="store_true", help="audit manifest members and sync only STATUS.md")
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
        inspect = ecosystem if args.eco else audit
        report = inspect(root, sync=args.sync)
        if args.write and report["diff"]:
            report = _apply(root, report, inspect)
        report.pop("proposed", None)
        if args.live:
            _verify(report)
    except (OSError, ValueError, EOFError, subprocess.SubprocessError) as exc:
        print(json.dumps({"error": str(exc)}) if args.format == "json" else str(exc))
        return 2
    if args.format == "json":
        print(json.dumps(report))
    else:
        print(
            f"{len(report['packages'])} packages"
            if args.eco
            else f"{report['path']} — {report['badges']} badges"
        )
        if args.live:
            for member in report.get("packages", [report]):
                print(member["package"], member["live"]["observed_at"])
                for name, item in member["live"].items():
                    if name != "observed_at":
                        print(name, item["state"], item.get("date") or "", item["source"])
            if report["incomplete"]:
                print("INCOMPLETE live evidence")
        for f in report["findings"]:
            print(
                f"{f.get('path', report['path'])} {f['line'] or '-'} {f['severity']} {f['rule']} {f['message']}"
            )
        if report.get("written"):
            print("Updated", report["path"])
        print(report.get("diff", ""), end="")
    if report.get("incomplete"):
        return 2
    return int(
        any(f["severity"] in (args.fail_on, "error") for f in report["findings"]) and args.fail_on != "none"
    )


if __name__ == "__main__":
    raise SystemExit(main())
