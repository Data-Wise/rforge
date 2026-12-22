"""`docs:check --standard`: offline checks of a mediationverse pkgdown site (#262). Internal module.

One stage, `audit(root)`, returns the same shape as the other opt-in stages
(`state`, `counts`, `reasons`, `engine_missing`, `findings`). A stage that could not
look at everything is `incomplete`, never clean. Every finding carries the bundle
version (`yazd-standard vN`). Needs PyYAML for `_pkgdown.yml`; stdlib otherwise.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
from bisect import bisect_left
from pathlib import Path

from ._sitemarks import MAX_BYTES, _exists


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
REFERENCE = ASSETS / "extra.scss"
FONTS = {"base_font": "Inter", "heading_font": "Montserrat", "code_font": "Fira Code"}
_FONT_VARS = ("--bs-body-font-family", "--bs-font-monospace")
# comments, strings and unquoted url() bodies, in one left-to-right pass: a `//` or `/*` inside one is not a comment
# the closers are optional: an unterminated one ends at the newline, and requiring it makes the scan quadratic
_NOT_CSS = re.compile(r"""/\*[\s\S]*?(?:\*/|\Z)|"(?:\\[\s\S]|[^"\\\n])*"?|'(?:\\[\s\S]|[^'\\\n])*'?|(?i:url)\(\s*[^\s"')][^)\n]*\)?|//[^\n\r\f]*""")
# a name right after `(` is read or tested (`var(--x`, `@supports (--x: y)`), not declared
_DECLARED = re.compile(r"(\(\s*)?(?<![\w-])(--[\w-]+)(?=\s*:)")
_NAME = re.compile(r"(\(\s*)?(?<![\w-])(--[\w-]+)")
_SPACE = re.compile(r"\s*")

def _bundle():
    manifest = json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))
    return manifest["bundle"], manifest["files"]["extra.scss"]


def _finding(bundle, check, severity, file, message, line=1):
    return {"check": check, "severity": severity, "file": file, "line": line, "function": "", "arg": None,
            "message": message, "bundle": bundle}


def _stage(bundle):
    return {"state": "complete", "counts": {"checked": 0}, "reasons": [], "engine_missing": [], "findings": [],
            "bundle": bundle}


def _inside(root, path):
    """True unless `path` is a link that resolves outside `root` (a missing path counts as inside)."""
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except (ValueError, OSError, RuntimeError):  # RuntimeError: symlink loop on Python 3.11 and 3.12
        return False


class _Unreadable(OSError):
    """A file this stage will not read; the message is a fixed reason."""


def _read_bytes(path):
    """Bytes of a regular file of at most MAX_BYTES. A FIFO is never opened, because the read would not return."""
    info = os.stat(path)
    if stat.S_ISDIR(info.st_mode):
        raise IsADirectoryError()
    if not stat.S_ISREG(info.st_mode):
        raise _Unreadable("not a regular file")
    if info.st_size > MAX_BYTES:
        raise _Unreadable("over the size cap")
    return Path(path).read_bytes()


def _why(exc):
    return str(exc) if isinstance(exc, _Unreadable) else type(exc).__name__


class _Ambiguous(Exception):
    """A form the standard stage refuses to guess at; the message is a fixed reason, never file text."""


def _parsed_profile(path):
    """`{"profile", "layout"}` from a strict YAML parse of `.rforge.yaml` `site:`; values are a string or None.

    Returns "unavailable" when PyYAML is missing and `("ambiguous", reason)` for anything it cannot be sure of: an
    unreadable file, invalid YAML, several documents, an explicit tag, a `<<` merge key, a duplicate key, or a value
    of the wrong type (root and `site` must be mappings; `profile` and `layout` strings). Any other failure of the
    parse or the extraction is ambiguous too. A missing file or key gives None. Reasons never quote the file.
    """
    try:
        import yaml
    except ImportError:
        return "unavailable"

    class _DuplicateKeyError(yaml.YAMLError):
        pass

    class Strict(yaml.SafeLoader):
        pass

    def mapping(loader, node, deep=False):
        if not isinstance(node, yaml.MappingNode):
            raise _Ambiguous("not a mapping")
        seen = set()
        for key_node, _ in node.value:
            if key_node.tag == "tag:yaml.org,2002:merge":
                raise _Ambiguous("a `<<` merge key")  # merged keys would skip the duplicate check
            key = loader.construct_object(key_node, deep=True)
            ident = ("nan",) if isinstance(key, float) and key != key else key
            if ident in seen:  # an unhashable key raises TypeError, caught below as ambiguous
                raise _DuplicateKeyError()
            seen.add(ident)
        return yaml.SafeLoader.construct_mapping(loader, node, deep)

    Strict.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    try:
        text = _read_bytes(path).decode("utf-8").replace("\r\n", "\n")
    except FileNotFoundError:
        return {"profile": None, "layout": None}
    except (OSError, UnicodeDecodeError) as exc:
        return ("ambiguous", f"could not be read ({_why(exc)})")
    try:
        for event in yaml.parse(text, Loader=yaml.SafeLoader):
            if getattr(event, "tag", None) is not None:
                raise _Ambiguous("an explicit YAML tag")  # !!set, !!omap, !!binary, !python/... and the like
        root = yaml.load(text, Loader=Strict)
        if root is not None and not isinstance(root, dict):
            raise _Ambiguous("the top level is not a mapping")
        site = (root or {}).get("site")
        if site is not None and not isinstance(site, dict):
            raise _Ambiguous("site: is not a mapping")
        out = {}
        for key in ("profile", "layout"):
            value = (site or {}).get(key)
            if value is not None and not isinstance(value, str):
                raise _Ambiguous(f"site.{key} is not a string")
            out[key] = value.removesuffix("\n") if value and value.strip() else None  # a block scalar ends in a newline
        return out
    except _Ambiguous as exc:
        return ("ambiguous", str(exc))
    except _DuplicateKeyError:
        return ("ambiguous", "a duplicate key")
    except Exception:  # noqa: BLE001 - fail safe: whatever the parser or extraction raises is "cannot be sure"
        return ("ambiguous", "the YAML parser rejected the file or could not read it safely")


def _incomplete(stage, reason, missing=None):
    stage["state"] = "incomplete"
    stage["reasons"].append(reason)
    if missing and missing not in stage["engine_missing"]:
        stage["engine_missing"].append(missing)
    return stage


def _names(pattern, text):
    return {name for paren, name in pattern.findall(text) if not paren}


def _before_colon(text):
    """Names in the raw text with a colon after them, space and comments between allowed."""
    # where each kind of comment can end; `stops` keeps every walk's answer, so no stretch is walked twice
    ends = {"/*": [m.end() for m in re.finditer(r"\*/", text)],
            "//": [m.end() for m in re.finditer(r"[\n\r\f]", text)]}
    stops, names = {}, set()
    for match in _NAME.finditer(text):
        if match[1]:
            continue
        i, walked = match.end(), []
        while i not in stops:
            walked.append(i)
            j = _SPACE.match(text, i).end()
            opener = text[j:j + 2]
            after = ends.get(opener, ())
            k = bisect_left(after, j + (4 if opener == "/*" else 3))  # `/*/` does not close itself
            if k < len(after):
                i = after[k]
            else:
                stops[i] = j
        for at in walked:
            stops[at] = stops[i]
        if text.startswith(":", stops[i]):
            names.add(match[2])
    return names


def _has_duplicate_key(text):
    """True when any mapping repeats a key: `safe_load` keeps the last one, pkgdown refuses the file."""
    import yaml
    loader = yaml.SafeLoader(text)
    todo, seen = [loader.get_single_node()], set()
    while todo:
        node = todo.pop()
        if node is None or id(node) in seen:  # an alias can point back at its own parent
            continue
        seen.add(id(node))
        if isinstance(node, yaml.MappingNode):
            # `true` and `True` are one key; `<<` and `=` have no constructor, so those compare as written
            keys = [(key.tag, key.value if key.tag.endswith((":merge", ":value"))
                     else loader.construct_object(key)) for key, _ in node.value if isinstance(key, yaml.ScalarNode)]
            if len(keys) != len(set(keys)):
                return True
            todo.extend(child for pair in node.value for child in pair)
        elif isinstance(node, yaml.SequenceNode):
            todo.extend(node.value)
    return False


def _redeclared(local):
    """Core tokens and font variables that package-local CSS declares again (using them with `var()` is free)."""
    core = REFERENCE.read_text(encoding="utf-8")
    names = {n for n in _names(_DECLARED, core) if n.startswith("--yz-")} | set(_FONT_VARS)
    visible = names & _names(_DECLARED, _NOT_CSS.sub(" ", local))
    hidden = names & _before_colon(local) - visible
    return sorted(visible), sorted(hidden)


def check_stylesheet(root, bundle, entry, stage=None):
    """Rule 1: the core block must match the bundle, markers once and in order, nothing else outside the zones."""
    findings = []
    path = Path(root) / STYLESHEET
    bad = lambda msg: findings.append(_finding(bundle, "standard-stylesheet", "error", STYLESHEET, msg))
    if not _inside(root, path):
        bad("resolves outside the package; replace the link with the file")
        return findings
    try:
        text = _read_bytes(path).decode("utf-8").lstrip("\ufeff").replace("\r\n", "\n")
    except FileNotFoundError:
        bad(f"missing: copy the bundled reference stylesheet, {REFERENCE}, to {STYLESHEET}")
        return findings
    except (OSError, UnicodeDecodeError) as exc:
        if stage is not None and isinstance(exc, OSError):
            _incomplete(stage, f"{STYLESHEET}: {_why(exc)}")
        else:
            bad(f"unreadable: {_why(exc)}")
        return findings
    markers = [f"/* >>> {bundle} (do not edit) */",
               f"/* <<< {bundle} */",
               "/* >>> package-local */", "/* <<< package-local */"]
    wrong = [f"{marker!r} appears {text.count(marker)} times" for marker in markers if text.count(marker) != 1]
    if wrong:
        bad(f"each {bundle} marker must appear once ({'; '.join(wrong)}). Start from {REFERENCE} and move the "
            "package's own rules between its package-local markers, so they are not lost")
        return findings
    positions = [text.find(marker) for marker in markers]
    if positions != sorted(positions):
        bad("markers are out of order (core block first, then the package-local block)")
        return findings
    if any(positions[i] + len(markers[i]) > positions[i + 1] for i in range(3)):
        bad("markers overlap; each marker must sit on its own")
        return findings
    core = text[positions[0]:positions[1] + len(markers[1])]
    if hashlib.sha256(core.encode("utf-8")).hexdigest() != entry["core_sha256"]:
        bad(f"the {bundle} core block was edited; restore it from {REFERENCE} and put package rules between the package-local markers")
    outside = (text[:positions[0]], text[positions[1] + len(markers[1]):positions[2]],
               text[positions[3] + len(markers[3]):])
    if any(part.strip() for part in outside):
        bad("rules outside the two marked blocks; move them between the package-local markers")
    again, hidden = _redeclared(text[positions[2] + len(markers[2]):positions[3]])
    if again:
        bad(f"package-local CSS declares {', '.join(again)} again, which overrides the core; remove the declaration")
    if hidden:  # no more lexing: anything the strip swallows is for a person to read
        why = (f"package-local has {', '.join(hidden)} followed by a colon where this check cannot tell "
               "it from a declaration; review by hand")
        if stage is None:
            bad(why)
        else:
            _incomplete(stage, f"{STYLESHEET}: {why}")
    return findings


def _walk_template(bundle, rel, data):
    findings = []
    add = lambda sev, msg: findings.append(_finding(bundle, "standard-template", sev, rel, msg))
    if not isinstance(data, dict):
        add("error", "the pkgdown configuration must be a mapping")
        return findings
    template = data.get("template")
    if template is not None and not isinstance(template, dict):
        add("error", "`template:` must be a mapping")
        template = None
    for key, value in (template or {}).items():
        if key in _BANNED_TEMPLATE:
            add("error", f"template.{key}: {_BANNED_TEMPLATE[key]} is not allowed by the standard")
        elif key not in _TEMPLATE_KEYS:
            add("warn", f"template.{key}: not in the set the standard knows ({', '.join(sorted(_TEMPLATE_KEYS))})")
        if key == "bslib":
            if not isinstance(value, dict):
                add("error", "template.bslib must be a mapping")
            else:
                for sub, why in _BANNED_BSLIB.items():
                    if sub in value:
                        add("error", f"template.bslib.{sub}: {why} is not allowed by the standard")
        if key == "params":
            if not isinstance(value, dict):
                add("error", "template.params must be a mapping")
            elif "bootswatch" in value:
                add("error", "template.params.bootswatch: a Bootswatch theme is not allowed by the standard")
    return findings


def _switch_in_navbar(navbar, add):
    """pkgdown shows the switch unless the navbar config replaces the side that lists it or nulls the component."""
    navbar = navbar if isinstance(navbar, dict) else {}
    structure, components = navbar.get("structure"), navbar.get("components")
    if structure is not None and structure != [] and not isinstance(structure, dict):
        add("navbar.structure must be a mapping; pkgdown stops on this form")
    structure = structure if isinstance(structure, dict) else {}
    names = lambda side: side if isinstance(side, list) else [side]
    # the default right side has the switch; an explicit `right:` (even empty) replaces it,
    # and the older `navbar.left`/`navbar.right` item lists replace a whole side
    default = {"left": [], "right": ["lightswitch"]}
    shown = any(navbar.get(side) is None and "lightswitch" in names(structure.get(side, default[side]))
                for side in default)
    if isinstance(components, dict) and "lightswitch" in components:
        effect = "replaces pkgdown's switch" if components["lightswitch"] else "is empty, which removes the switch"
        add(f"navbar.components.lightswitch {effect}; delete that key")
    elif not shown and navbar.get("right") is not None:
        add("navbar.right replaces the right side and drops the switch; use `navbar.structure` and `navbar.components`")
    elif not shown:
        add("navbar.structure.right replaces pkgdown's default and drops the switch; add `lightswitch` to it")


def _required(bundle, rel, data):
    """What must be present, judged only in the config pkgdown reads (the first found): switch and fonts."""
    template = data.get("template") if isinstance(data, dict) else None
    if not isinstance(data, dict) or not (template is None or isinstance(template, dict)):
        return []  # _walk_template reports the malformed file
    template = template or {}
    findings = []
    add = lambda msg: findings.append(_finding(bundle, "standard-template", "warn", rel, msg))
    if template.get("light-switch") is not True:
        add("set `light-switch: true` under `template:`; the standard needs the light/dark switch")
    bslib = template.get("bslib")
    version, older = template.get("bootstrap"), bslib.get("version") if isinstance(bslib, dict) else None
    if version is not None and older is not None:
        add("set only one of `template.bootstrap` and `template.bslib.version`; pkgdown stops on both")
    elif (older if version is None else version) not in (5, "5"):  # 5.0 == 5
        add("set `bootstrap: 5` under `template:`; without it the switch and the `bslib` fonts do nothing")
    _switch_in_navbar(data.get("navbar"), add)
    if bslib is None or isinstance(bslib, dict):
        missing = []
        for role, font in FONTS.items():
            value = (bslib or {}).get(role)
            google = value.get("google") if isinstance(value, dict) else None
            if isinstance(google, dict):
                google = google.get("family")
            if google != font:
                missing.append(f"{role}: {{google: {font}}}")
        if missing:
            add(f"template.bslib does not load the standard's fonts; set {', '.join(missing)}")
    return findings


def check_template(root, bundle, stage):
    """Rule 2: allowed `template` keys in every pkgdown config that exists."""
    from ._docsite import yaml_data
    found, unreadable, primary = [], False, None
    for rel in CONFIG_CANDIDATES:
        path = Path(root) / rel
        try:
            if not _inside(root, path):  # nothing out there is looked at, not even whether it exists
                _incomplete(stage, f"{rel}: resolves outside the package; not read")
                unreadable = True
            elif path.is_file():
                found.append(rel)
            elif _exists(path):  # pkgdown would still pick it over a later config
                _incomplete(stage, f"{rel}: not a regular file; not read")
                unreadable = True
            else:
                continue
        except OSError as exc:
            _incomplete(stage, f"{rel}: {type(exc).__name__}")
            unreadable = True
        primary = primary or rel  # pkgdown reads the first that exists, readable here or not
    stage["_configs"] = list(found)
    if not found:
        if not unreadable:
            _incomplete(stage, "no pkgdown configuration found (looked for " + ", ".join(CONFIG_CANDIDATES) + ")")
        return []
    findings = []
    for rel in found:
        try:
            text = _read_bytes(Path(root) / rel).decode("utf-8")
            data = yaml_data(text)
            duplicated = _has_duplicate_key(text)
        except (OSError, UnicodeDecodeError) as exc:  # first: a decode error is a ValueError that quotes the file
            _incomplete(stage, f"{rel}: {_why(exc)}")
            continue
        except ValueError as exc:  # yaml_data raises fixed messages that never quote file content
            _incomplete(stage, f"{rel}: {exc}", "PyYAML" if "unavailable" in str(exc) else None)
            continue
        if duplicated:
            _incomplete(stage, f"{rel}: a duplicate key; pkgdown refuses the file")
            continue
        findings.extend(_walk_template(bundle, rel, data))
        if rel == primary:
            findings.extend(_required(bundle, rel, data))
    return findings


def check_buildignore(root, bundle, stage, configs=("_pkgdown.yml",)):
    """`_pkgdown.yml` and `pkgdown/` must stay out of the source tarball.

    `.Rbuildignore` lines are regexes matched against file paths, so each line is matched
    against the real path instead of searched for a substring.
    """
    path = Path(root) / ".Rbuildignore"
    findings = []
    try:
        if not _inside(root, path):
            _incomplete(stage, ".Rbuildignore: resolves outside the package; not read")
            return findings
        lines = _read_bytes(path).decode("utf-8").lstrip("\ufeff").splitlines()
    except FileNotFoundError:
        lines = []
    except (OSError, UnicodeDecodeError) as exc:
        _incomplete(stage, f".Rbuildignore: {_why(exc)}")
        return findings
    patterns = []
    for line in lines:
        if line.strip() and not line.lstrip().startswith("#"):
            try:
                patterns.append(re.compile(line, re.IGNORECASE))
            except re.error:
                continue  # R skips an invalid pattern with a warning; so does this check
    checks_ = [(rel, (rel,)) for rel in configs if not rel.startswith("pkgdown/")]
    checks_.append(("pkgdown/", None))
    for label, targets in checks_:
        if targets is None:  # the directory: a rule for "pkgdown", or one that matches unrelated file types under it
            covered = any(p.search("pkgdown") or all(p.search(t) for t in ("pkgdown/extra.scss", "pkgdown/zz-probe", "pkgdown/a.html"))
                          for p in patterns)
        else:
            covered = any(p.search(t) for p in patterns for t in targets)
        if not covered:
            findings.append(_finding(bundle, "standard-buildignore", "warn", ".Rbuildignore",
                                     f"no entry ignores {label}; add one so the site sources stay out of the tarball"))
    return findings


def audit(root, **_ignored):
    bundle, entry = _bundle()
    stage = _stage(bundle)
    root = Path(root)
    rforge = root / ".rforge.yaml"
    if not _inside(root, rforge):
        _incomplete(stage, ".rforge.yaml resolves outside the package; not read")
        return stage
    parsed = _parsed_profile(rforge)  # the YAML parser is the authority for profile and layout
    if parsed == "unavailable":
        return _incomplete(stage, "PyYAML is required for --standard and is not installed", "PyYAML")
    if isinstance(parsed, tuple):
        return _incomplete(stage, f".rforge.yaml could not be read unambiguously: {parsed[1]}; nothing was audited")
    profile = parsed["profile"]
    if profile is None:
        return _incomplete(stage, "no site.profile in .rforge.yaml; nothing was audited")
    if profile not in PROFILES:
        return _incomplete(stage, f"unsupported site.profile {profile!r} (supported: {', '.join(PROFILES)})")
    findings = check_stylesheet(root, bundle, entry, stage) + check_template(root, bundle, stage)
    configs = tuple(stage.pop("_configs", ())) or ("_pkgdown.yml",)
    findings += check_buildignore(root, bundle, stage, configs)
    from . import _sitemarks
    findings += _sitemarks.audit_marks(root, bundle, stage)
    stage["findings"] = findings
    stage["counts"] = {"checked": 6 if stage["state"] == "complete" else 0, "findings": len(findings)}
    return stage
