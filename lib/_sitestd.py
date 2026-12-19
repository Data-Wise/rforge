"""`docs:check --standard`: offline checks of a mediationverse pkgdown site (#262). Internal module.

One stage, `audit(root)`, returns the same shape as the other opt-in stages
(`state`, `counts`, `reasons`, `engine_missing`, `findings`). A stage that could not
look at everything is `incomplete`, never clean. Every finding carries the bundle
version (`yazd-standard vN`). Needs PyYAML for `_pkgdown.yml`; stdlib otherwise.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import discovery

ASSETS = Path(__file__).resolve().parent / "sitestd_assets"
CONFIG_CANDIDATES = ("_pkgdown.yml", "_pkgdown.yaml", "pkgdown/_pkgdown.yml", "pkgdown/_pkgdown.yaml",
                     "inst/_pkgdown.yml", "inst/_pkgdown.yaml")
PROFILES = ("mediationverse",)
_TEMPLATE_KEYS = {"bootstrap", "bslib", "includes", "math-rendering", "opengraph", "params", "light-switch"}
_BANNED_TEMPLATE = {"bootswatch": "a Bootswatch theme (litera sets paragraphs in Georgia over base_font)",
                    "theme": "a syntax theme override the standard does not set",
                    "package": "a template package other than pkgdown"}
_BANNED_BSLIB = {"preset": "a bslib preset", "bootswatch": "a Bootswatch theme (litera sets paragraphs in Georgia over base_font)"}
STYLESHEET = "pkgdown/extra.scss"


def _bundle():
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    return manifest["bundle"], manifest["files"]["extra.scss"]


def _finding(bundle, check, severity, file, message, line=1):
    return {"check": check, "severity": severity, "file": file, "line": line, "function": "", "arg": None,
            "message": message, "bundle": bundle}


def _stage(bundle):
    return {"state": "complete", "counts": {"checked": 0}, "reasons": [], "engine_missing": [], "findings": [],
            "bundle": bundle}


def _incomplete(stage, reason, missing=None):
    stage["state"] = "incomplete"
    stage["reasons"].append(reason)
    if missing and missing not in stage["engine_missing"]:
        stage["engine_missing"].append(missing)
    return stage


def check_stylesheet(root, bundle, entry):
    """Rule 1: the core block must match the bundle, markers once and in order, nothing else outside the zones."""
    findings = []
    path = Path(root) / STYLESHEET
    bad = lambda msg: findings.append(_finding(bundle, "standard-stylesheet", "error", STYLESHEET, msg))
    try:
        text = path.read_bytes().decode("utf-8").replace("\r\n", "\n")
    except FileNotFoundError:
        bad("missing: copy the bundled reference stylesheet to pkgdown/extra.scss")
        return findings
    except (OSError, UnicodeDecodeError) as exc:
        bad(f"unreadable: {type(exc).__name__}")
        return findings
    markers = [f"/* >>> {bundle.rsplit(' ', 1)[0]} {bundle.rsplit(' ', 1)[1]} (do not edit) */",
               f"/* <<< {bundle.rsplit(' ', 1)[0]} {bundle.rsplit(' ', 1)[1]} */",
               "/* >>> package-local */", "/* <<< package-local */"]
    positions = []
    for marker in markers:
        n = text.count(marker)
        if n != 1:
            bad(f"marker {marker!r} appears {n} times (expected once)")
        positions.append(text.find(marker))
    if findings:
        return findings
    if positions != sorted(positions):
        bad("markers are out of order (core block first, then the package-local block)")
        return findings
    core = text[positions[0]:positions[1] + len(markers[1])]
    if hashlib.sha256(core.encode("utf-8")).hexdigest() != entry["core_sha256"]:
        bad(f"the {bundle} core block was edited; restore it and put package rules between the package-local markers")
    outside = (text[:positions[0]], text[positions[1] + len(markers[1]):positions[2]],
               text[positions[3] + len(markers[3]):])
    if any(part.strip() for part in outside):
        bad("rules outside the two marked blocks; move them between the package-local markers")
    return findings


def _walk_template(bundle, rel, data):
    findings = []
    add = lambda sev, msg: findings.append(_finding(bundle, "standard-template", sev, rel, msg))
    template = data.get("template")
    if template is None:
        return findings
    if not isinstance(template, dict):
        add("error", "`template:` must be a mapping")
        return findings
    for key, value in template.items():
        if key in _BANNED_TEMPLATE:
            add("error", f"template.{key}: {_BANNED_TEMPLATE[key]} is not allowed by the standard")
        elif key == "light-switch":
            add("warn", "template.light-switch: the standard lists it as not expected, but medfit, the reference site, ships it; confirm with the owner")
        elif key not in _TEMPLATE_KEYS:
            add("warn", f"template.{key}: not in the set the standard knows ({', '.join(sorted(_TEMPLATE_KEYS))})")
        if key == "bslib" and isinstance(value, dict):
            for sub, why in _BANNED_BSLIB.items():
                if sub in value:
                    add("error", f"template.bslib.{sub}: {why} is not allowed by the standard")
    navbar = data.get("navbar")
    right = navbar.get("structure", {}).get("right") if isinstance(navbar, dict) and isinstance(navbar.get("structure"), dict) else None
    if isinstance(right, list) and "lightswitch" in right:
        add("warn", "navbar.structure.right lists `lightswitch`: the standard lists it as not expected, but medfit ships it; confirm with the owner")
    return findings


def check_template(root, bundle, stage):
    """Rule 2: allowed `template` keys in every pkgdown config that exists."""
    from ._docsite import yaml_data
    found = [rel for rel in CONFIG_CANDIDATES if (Path(root) / rel).is_file()]
    if not found:
        _incomplete(stage, "no pkgdown configuration found (looked for " + ", ".join(CONFIG_CANDIDATES) + ")")
        return []
    findings = []
    for rel in found:
        try:
            data = yaml_data((Path(root) / rel).read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, ValueError) as exc:
            _incomplete(stage, f"{rel}: {exc}", "PyYAML" if "unavailable" in str(exc) else None)
            continue
        findings.extend(_walk_template(bundle, rel, data))
    return findings


def check_buildignore(root, bundle):
    """`_pkgdown.yml` and `pkgdown/` must stay out of the source tarball."""
    path = Path(root) / ".Rbuildignore"
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    findings = []
    for label, pattern in (("_pkgdown.yml", r"_pkgdown"), ("pkgdown/", r"\^?pkgdown")):
        if not any(re.search(pattern, line) for line in lines if not line.lstrip().startswith("#")):
            findings.append(_finding(bundle, "standard-buildignore", "warn", ".Rbuildignore",
                                     f"no entry ignores {label}; add one so the site sources stay out of the tarball"))
    return findings


def audit(root, **_ignored):
    bundle, entry = _bundle()
    stage = _stage(bundle)
    root = Path(root)
    profile = discovery.read_site_profile(root)
    if profile["duplicates"]:
        _incomplete(stage, "duplicate keys in .rforge.yaml: " + ", ".join(profile["duplicates"]))
    if profile["malformed"]:
        _incomplete(stage, ".rforge.yaml site: block is not a block mapping of scalar keys")
    if profile["profile"] is None:
        _incomplete(stage, "no site.profile in .rforge.yaml; nothing was audited")
        return stage
    if profile["profile"] not in PROFILES:
        _incomplete(stage, f"unsupported site.profile {profile['profile']!r} (supported: {', '.join(PROFILES)})")
        return stage
    try:
        import yaml  # noqa: F401
    except ImportError:
        _incomplete(stage, "PyYAML is required for --standard and is not installed", "PyYAML")
        return stage
    findings = check_stylesheet(root, bundle, entry) + check_template(root, bundle, stage) + check_buildignore(root, bundle)
    stage["findings"] = findings
    stage["counts"] = {"checked": 3, "findings": len(findings)}
    return stage
