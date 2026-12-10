"""
Agent-harness support for R packages (pure functions, stdlib only, no R).

Backs `/rforge:harness:review` and `/rforge:harness:setup`. The contract is
`SPEC-r-package-harness-2026-12-06.md` (revision 4); this module holds the pure
building blocks that both commands share:

- **Config reader** (SPEC 3.4) -- `parse_harness_block()` / `read_harness_config()`
  read the `harness:` block of `.rforge.yaml` with a strict YAML subset and
  return a frozen `HarnessConfig`. Every unsupported construct is reported as a
  `block-missing` finding naming the field; nothing is silently skipped.

- **Templates** (SPEC 3.1, 3.5, 3.6) -- `load_manifest()` reads the shipped
  `harness_templates/manifest.json` (expected paths, the contract sentence manifest,
  template versions); `expected_paths()` resolves it for a profile, runtimes and slug;
  `render_harness()` renders every generated, slot and region file in memory;
  `render_profile_blocks()` handles the `stats-only` conditional blocks;
  `check_contract()` checks one file against the current sentence manifest.

- **Renderer and hashes** (SPEC 3.1-3.3) -- `render()` substitutes `{{rforge:NAME}}`
  tokens and keeps one runtime's `claude-only`/`codex-only` blocks; `with_header()`,
  `parse_header()` and `file_sha256()` implement the generated/slot file header and
  its body hash; `parse_region()`, `region_sha256()` and `stamp_region()` do the same
  for the pointer region in `CLAUDE.md`/`AGENTS.md`; `strip_blocks()` is the
  `runtime-drift` normalizer; `slug()` and `find_placeholders()` round it out.

Every function that reads input returns findings (dicts with `id`, `severity`,
`path`, `message`) instead of raising. Findings never contain absolute paths.

Usage (Python API):
    from lib import harness
    cfg, findings = harness.read_harness_config("path/to/pkg")
    if cfg is None and findings:
        print(findings[0]["message"])
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# ───────────────────────── constants ─────────────────────────

CONFIG_FILE = ".rforge.yaml"

PROFILES = ("core", "stats")
RUNTIMES = ("claude", "codex")
PUSH_AUTHORITIES = ("ask", "standing")

DEFAULT_COMMAND_TEST = "Rscript -e 'devtools::test()'"
DEFAULT_COMMAND_CHECK = "R CMD check --as-cran <tarball>"
DEFAULT_COMMAND_LINT = "Rscript -e 'lintr::lint_package()'"
DEFAULT_STALE_CODE = ("R/", "src/", "data/", "tests/", "DESCRIPTION", "NAMESPACE")

Finding = dict[str, str]

# ───────────────────────── config type ─────────────────────────


@dataclass(frozen=True)
class HarnessConfig:
    """Typed `harness:` block of `.rforge.yaml` (SPEC 3.4). Defaults follow the SPEC.

    Sequences are tuples so the frozen dataclass is really immutable and hashable.
    `push_authority` is exposed as a read-only dict through the property of the
    same name; `to_dict()` returns the nested block shape.
    """

    profile: str = "core"
    runtimes: tuple[str, ...] = RUNTIMES
    base_branch: str = "dev"
    plan_dir: str = "planning"
    workspace: str = "_agents_workspace"
    command_test: str = DEFAULT_COMMAND_TEST
    command_check: str = DEFAULT_COMMAND_CHECK
    command_lint: str = DEFAULT_COMMAND_LINT
    stale_code: tuple[str, ...] = DEFAULT_STALE_CODE
    ignore_roxygen_lines: bool = True
    push_claude: str = "ask"
    push_codex: str = "ask"

    @property
    def push_authority(self) -> dict[str, str]:
        """Push authority per runtime, `{"claude": ..., "codex": ...}`."""
        return {"claude": self.push_claude, "codex": self.push_codex}

    def to_dict(self) -> dict[str, Any]:
        """The nested block shape (lists, not tuples), as PyYAML would parse it."""
        return {
            "profile": self.profile,
            "runtimes": list(self.runtimes),
            "base_branch": self.base_branch,
            "plan_dir": self.plan_dir,
            "workspace": self.workspace,
            "commands": {
                "test": self.command_test,
                "check": self.command_check,
                "lint": self.command_lint,
            },
            "stale": {
                "code": list(self.stale_code),
                "ignore_roxygen_lines": self.ignore_roxygen_lines,
            },
            "push_authority": self.push_authority,
        }


def _finding(finding_id: str, message: str, path: str = CONFIG_FILE) -> Finding:
    return {"id": finding_id, "severity": "error", "path": path, "message": message}


# ───────────────────────── T1: strict `harness:` reader ─────────────────────────


class _Syntax(Exception):
    """A construct outside the supported YAML subset (carries the 1-based line)."""

    def __init__(self, line: int, field: str, message: str) -> None:
        super().__init__(message)
        self.line = line
        self.field = field
        self.message = message


class _Empty:
    """Sentinel: the key had no inline value (children follow, or it is an error)."""


_EMPTY = _Empty()

_Scalar = str | bool
_Value = _Scalar | list | dict | _Empty

_HARNESS_KEY_RE = re.compile(r"^harness[ ]*:(.*)$")
_QUOTED_HARNESS_RE = re.compile(r"""^["']harness["'][ ]*:""")
_KEY_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:[ ]+(.*))?$")
_LIST_RE = re.compile(r"^-(?:[ ]+(.*))?$")
_NULLS = frozenset({"null", "Null", "NULL", "~"})
_BAD_START = {
    "&": "anchors are not supported",
    "*": "aliases are not supported",
    "!": "YAML tags are not supported",
    "|": "block scalars are not supported",
    ">": "block scalars are not supported",
    "'": "single-quoted scalars are not supported; use double quotes",
    "{": "flow mappings are not supported",
    "%": "unsupported YAML indicator '%'",
    "@": "unsupported YAML indicator '@'",
    "`": "unsupported YAML indicator '`'",
}
_ESCAPES = {
    "\\": "\\", '"': '"', "/": "/", "n": "\n", "r": "\r", "t": "\t", "0": "\0",
    "a": "\a", "b": "\b", "f": "\f", "v": "\v", "e": "\x1b",
}  # fmt: skip
_HEX_ESCAPES = {"x": 2, "u": 4, "U": 8}

_KNOWN_TOP = ("profile", "runtimes", "base_branch", "plan_dir", "workspace",
              "commands", "stale", "push_authority")  # fmt: skip
_KNOWN_COMMANDS = ("test", "check", "lint")
_KNOWN_STALE = ("code", "ignore_roxygen_lines")


def _is_hazard_char(ch: str) -> bool:
    """Control, format, surrogate, private-use and line/paragraph-separator characters."""
    category = unicodedata.category(ch)
    return category.startswith("C") or category in ("Zl", "Zp")


def _check_text(value: str, field: str, line: int) -> None:
    """Reject text that would be rendered into an agent prompt unsafely (SPEC 3.4)."""
    for token in ("{{", "<!--", "-->"):
        if token in value:
            raise _Syntax(line, field, f"value contains '{token}' (values are rendered into agent prompts)")
    for ch in value:
        if _is_hazard_char(ch):
            raise _Syntax(
                line,
                field,
                f"value contains a control or format character U+{ord(ch):04X} "
                "(values are rendered into agent prompts)",
            )


def _decode_double_quoted(text: str, start: int, field: str, line: int) -> tuple[str, int]:
    """Decode the double-quoted scalar opening at `text[start]`; return (value, index after)."""
    out: list[str] = []
    i = start + 1
    while i < len(text):
        ch = text[i]
        if ch == '"':
            return "".join(out), i + 1
        if ch != "\\":
            out.append(ch)
            i += 1
            continue
        i += 1
        if i >= len(text):
            break
        esc = text[i]
        if esc in _ESCAPES:
            out.append(_ESCAPES[esc])
            i += 1
        elif esc in _HEX_ESCAPES:
            width = _HEX_ESCAPES[esc]
            digits = text[i + 1 : i + 1 + width]
            if len(digits) != width or not re.fullmatch(r"[0-9A-Fa-f]+", digits):
                raise _Syntax(line, field, f"bad \\{esc} escape in double-quoted scalar")
            code = int(digits, 16)
            if code > 0x10FFFF:
                raise _Syntax(line, field, f"bad \\{esc} escape in double-quoted scalar")
            out.append(chr(code))
            i += 1 + width
        else:
            raise _Syntax(line, field, f"unknown escape \\{esc} in double-quoted scalar")
    raise _Syntax(line, field, "unterminated double-quoted scalar (multi-line scalars are not supported)")


def _only_comment_after(rest: str, field: str, line: int, what: str) -> None:
    """After a quoted scalar or a flow list only whitespace or a ` #` comment may follow."""
    if rest.strip() == "":
        return
    if rest[0] in " " and rest.lstrip(" ").startswith("#"):
        return
    raise _Syntax(line, field, f"unexpected text after {what}")


def _bare_scalar(text: str, field: str, line: int, *, in_flow: bool = False) -> _Scalar | _Empty:
    """Validate and type one bare (unquoted) scalar. `text` has its comment already cut."""
    text = text.strip()
    if text == "":
        return _EMPTY
    first = text[0]
    if first in _BAD_START:
        raise _Syntax(line, field, _BAD_START[first])
    if first == "-" and (len(text) == 1 or text[1] == " "):
        raise _Syntax(line, field, "unexpected list item")
    if first == "?" and (len(text) == 1 or text[1] == " "):
        raise _Syntax(line, field, "complex mapping keys are not supported")
    if text.endswith(":") or ": " in text:
        raise _Syntax(line, field, "bare scalar contains a colon followed by a space; use double quotes")
    if in_flow and any(c in text for c in "[]{}"):
        raise _Syntax(line, field, "flow indicators inside a bare list item; use double quotes")
    if text in _NULLS:
        raise _Syntax(line, field, "null values are not supported")
    if text == "true":
        return True
    if text == "false":
        return False
    _check_text(text, field, line)
    return text


def _cut_comment(text: str) -> str:
    """Cut a bare scalar at a comment (`#` at the start or preceded by a space)."""
    if text.startswith("#"):
        return ""
    match = re.search(r" #", text)
    return text if match is None else text[: match.start()]


def _flow_list(text: str, field: str, line: int) -> list[_Scalar]:
    """Parse a one-line flow list of scalars, `[a, "b, c", d]`, with an optional comment after."""
    items: list[_Scalar] = []
    i = 1
    n = len(text)
    unterminated = _Syntax(line, field, "unterminated flow list (multi-line lists are not supported)")
    while True:
        while i < n and text[i] == " ":
            i += 1
        if i >= n:
            raise unterminated
        ch = text[i]
        if ch == "]":
            i += 1
            break
        if ch == "[":
            raise _Syntax(line, field, "nested flow lists are not supported")
        if ch == '"':
            value, i = _decode_double_quoted(text, i, field, line)
            _check_text(value, field, line)
            items.append(value)
        else:
            j = i
            while j < n and text[j] not in ",]":
                j += 1
            if j >= n:
                raise unterminated
            scalar = _bare_scalar(text[i:j], field, line, in_flow=True)
            if isinstance(scalar, _Empty):
                raise _Syntax(line, field, "empty flow list item")
            items.append(scalar)
            i = j
        while i < n and text[i] == " ":
            i += 1
        if i >= n:
            raise unterminated
        if text[i] == ",":
            i += 1
        elif text[i] == "]":
            i += 1
            break
        else:
            raise _Syntax(line, field, "expected ',' or ']' in flow list")
    _only_comment_after(text[i:], field, line, "flow list")
    return items


def _value(rest: str | None, field: str, line: int) -> _Value:
    """Parse the inline part after `key:` or `- `. `_EMPTY` means there was none."""
    if rest is None:
        return _EMPTY
    text = rest.lstrip(" ")
    if text == "" or text.startswith("#"):
        return _EMPTY
    if text.startswith('"'):
        value, end = _decode_double_quoted(text, 0, field, line)
        _only_comment_after(text[end:], field, line, "quoted scalar")
        _check_text(value, field, line)
        return value
    if text.startswith("["):
        return _flow_list(text, field, line)
    return _bare_scalar(_cut_comment(text), field, line)


@dataclass(frozen=True)
class _Line:
    number: int  # 1-based line in the file
    indent: int
    text: str  # without indentation


def _is_list_item(line: _Line) -> bool:
    return _LIST_RE.match(line.text) is not None


def _parse_list(lines: list[_Line], i: int, indent: int, path: str) -> tuple[list[_Scalar], int]:
    items: list[_Scalar] = []
    while i < len(lines) and lines[i].indent == indent and _is_list_item(lines[i]):
        line = lines[i]
        match = _LIST_RE.match(line.text)
        assert match is not None
        value = _value(match.group(1), path, line.number)
        if isinstance(value, _Empty):
            raise _Syntax(line.number, path, "empty or nested list items are not supported")
        if isinstance(value, (list, dict)):
            raise _Syntax(line.number, path, "nested lists are not supported")
        items.append(value)
        i += 1
        if i < len(lines) and lines[i].indent > indent:
            raise _Syntax(lines[i].number, path, "unexpected indentation (multi-line scalars are not supported)")
    return items, i


def _parse_map(lines: list[_Line], i: int, indent: int, path: str) -> tuple[dict[str, Any], int]:
    result: dict[str, Any] = {}
    while i < len(lines):
        line = lines[i]
        if line.indent < indent:
            break
        if line.indent > indent:
            raise _Syntax(line.number, path, "unexpected indentation (multi-line scalars are not supported)")
        if _is_list_item(line):
            raise _Syntax(line.number, path, "unexpected list item where a key was expected")
        match = _KEY_RE.match(line.text)
        if match is None:
            raise _Syntax(line.number, path, "unsupported key syntax (expected a plain `key: value` line)")
        key, rest = match.group(1), match.group(2)
        field = f"{path}.{key}"
        if key in result:
            raise _Syntax(line.number, field, "duplicate key")
        i += 1
        value = _value(rest, field, line.number)
        if isinstance(value, _Empty):
            nxt = lines[i] if i < len(lines) else None
            if nxt is not None and nxt.indent == indent + 2 and not _is_list_item(nxt):
                value, i = _parse_map(lines, i, indent + 2, field)
            elif nxt is not None and _is_list_item(nxt) and nxt.indent in (indent, indent + 2):
                value, i = _parse_list(lines, i, nxt.indent, field)
            else:
                raise _Syntax(line.number, field, "empty value (null values are not supported)")
        elif i < len(lines) and lines[i].indent > indent:
            raise _Syntax(lines[i].number, field, "unexpected indentation (multi-line scalars are not supported)")
        result[key] = value
    return result, i


def _locate_block(text: str) -> tuple[list[str], list[int], bool]:
    """Return (lines, indexes of top-level `harness` keys, text started with a BOM)."""
    bom = text.startswith("﻿")
    if bom:
        text = text[1:]
    lines = text.replace("\r\n", "\n").split("\n")
    hits = [
        k for k, ln in enumerate(lines) if _HARNESS_KEY_RE.match(ln) or _QUOTED_HARNESS_RE.match(ln)
    ]
    return lines, hits, bom


def _block_tree(lines: list[str], start: int) -> dict[str, Any]:
    """Parse the block opening at `lines[start]` into a nested dict (raises `_Syntax`)."""
    head = lines[start]
    number = start + 1
    if _QUOTED_HARNESS_RE.match(head):
        raise _Syntax(number, "harness", "quoted harness key is not supported; write `harness:` plainly")
    inline = _HARNESS_KEY_RE.match(head)
    assert inline is not None
    tail = inline.group(1).strip()
    if tail and not tail.startswith("#"):
        raise _Syntax(number, "harness", "inline value after `harness:` is not supported; use an indented block")
    if "\t" in head:
        raise _Syntax(number, "harness", "tabs are not supported")
    body: list[_Line] = []
    for offset, raw in enumerate(lines[start + 1 :], start=start + 2):
        if raw.strip() == "":
            continue
        if raw[0] not in " \t#":
            break
        stripped = raw.lstrip(" ")
        if stripped.startswith("#"):
            continue
        if "\t" in raw:
            raise _Syntax(offset, "harness", "tabs are not supported")
        for ch in raw:
            if _is_hazard_char(ch):
                raise _Syntax(offset, "harness", f"control or format character U+{ord(ch):04X} in the block")
        indent = len(raw) - len(stripped)
        if indent % 2:
            raise _Syntax(offset, "harness", "indentation must be a multiple of two spaces")
        body.append(_Line(offset, indent, stripped.rstrip()))
    if not body:
        raise _Syntax(number, "harness", "the block is empty")
    if body[0].indent != 2:
        raise _Syntax(body[0].number, "harness", "block keys must be indented by exactly two spaces")
    tree, end = _parse_map(body, 0, 2, "harness")
    if end < len(body):  # pragma: no cover - indentation is validated line by line above
        raise _Syntax(body[end].number, "harness", "unexpected indentation")
    return tree


# ----- validation: nested dict -> HarnessConfig -----


def _is_escaping_path(value: str) -> str | None:
    """Why `value` is not a package-relative path, or None when it is."""
    if value.startswith(("/", "\\", "~")) or re.match(r"^[A-Za-z]:", value):
        return "must be a path relative to the package, not an absolute or home path"
    parts = [p for p in re.split(r"[\\/]+", value) if p]
    if not parts or parts == ["."]:
        return "must name a directory or file inside the package"
    if ".." in parts:
        return "must not contain a `..` path component"
    return None


def _validate(tree: dict[str, Any]) -> tuple[HarnessConfig | None, list[str]]:
    errors: list[str] = []

    def err(field: str, message: str) -> None:
        errors.append(f"harness.{field}: {message}")

    def map_of(key: str, known: tuple[str, ...], parent: dict[str, Any], prefix: str) -> dict[str, Any]:
        value = parent.get(key)
        if value is None:
            return {}
        if not isinstance(value, dict):
            err(f"{prefix}{key}", "expected a mapping")
            return {}
        for sub in value:
            if sub not in known:
                err(f"{prefix}{key}.{sub}", f"unknown key (expected one of {', '.join(known)})")
        return value

    def text_of(parent: dict[str, Any], key: str, default: str, prefix: str = "", *, path: bool = False) -> str:
        field = f"{prefix}{key}"
        if key not in parent:
            return default
        value = parent[key]
        if not isinstance(value, str):
            err(field, "expected a string")
            return default
        if value.strip() == "":
            err(field, "must not be empty")
            return default
        if path:
            why = _is_escaping_path(value)
            if why:
                err(field, why)
        return value

    def choice_of(parent: dict[str, Any], key: str, default: str, allowed: tuple[str, ...], prefix: str = "") -> str:
        field = f"{prefix}{key}"
        if key not in parent:
            return default
        value = parent[key]
        if not isinstance(value, str) or value not in allowed:
            shown = value if isinstance(value, str) else type(value).__name__
            err(field, f"expected one of {', '.join(allowed)} (got {shown!r})")
            return default
        return value

    def list_of(parent: dict[str, Any], key: str, default: tuple[str, ...], prefix: str = "",
                *, allowed: tuple[str, ...] | None = None, path: bool = False) -> tuple[str, ...]:  # fmt: skip
        field = f"{prefix}{key}"
        if key not in parent:
            return default
        value = parent[key]
        if not isinstance(value, list):
            err(field, "expected a list")
            return default
        if not value:
            err(field, "must not be empty")
            return default
        out: list[str] = []
        for item in value:
            if not isinstance(item, str):
                err(field, "list items must be strings")
                return default
            if allowed is not None and item not in allowed:
                err(field, f"unknown value {item!r} (expected a subset of {', '.join(allowed)})")
            elif item.strip() == "":
                err(field, "list items must not be empty")
            elif path and (why := _is_escaping_path(item)):
                err(field, f"{item!r} {why}")
            if item in out:
                err(field, f"duplicate value {item!r}")
            out.append(item)
        return tuple(out)

    for key in tree:
        if key not in _KNOWN_TOP:
            err(key, f"unknown key (expected one of {', '.join(_KNOWN_TOP)})")

    profile = choice_of(tree, "profile", "core", PROFILES)
    runtimes = list_of(tree, "runtimes", RUNTIMES, allowed=RUNTIMES)
    base_branch = text_of(tree, "base_branch", "dev")
    plan_dir = text_of(tree, "plan_dir", "planning", path=True)
    workspace = text_of(tree, "workspace", "_agents_workspace", path=True)

    commands = map_of("commands", _KNOWN_COMMANDS, tree, "")
    command_test = text_of(commands, "test", DEFAULT_COMMAND_TEST, "commands.")
    command_check = text_of(commands, "check", DEFAULT_COMMAND_CHECK, "commands.")
    command_lint = text_of(commands, "lint", DEFAULT_COMMAND_LINT, "commands.")

    stale = map_of("stale", _KNOWN_STALE, tree, "")
    stale_code = list_of(stale, "code", DEFAULT_STALE_CODE, "stale.", path=True)
    ignore_roxygen = True
    if "ignore_roxygen_lines" in stale:
        flag = stale["ignore_roxygen_lines"]
        if isinstance(flag, bool):
            ignore_roxygen = flag
        else:
            err("stale.ignore_roxygen_lines", "expected true or false")

    push = map_of("push_authority", RUNTIMES, tree, "")
    push_claude = choice_of(push, "claude", "ask", PUSH_AUTHORITIES, "push_authority.")
    push_codex = choice_of(push, "codex", "ask", PUSH_AUTHORITIES, "push_authority.")

    if errors:
        return None, errors
    return (
        HarnessConfig(
            profile=profile,
            runtimes=runtimes,
            base_branch=base_branch,
            plan_dir=plan_dir,
            workspace=workspace,
            command_test=command_test,
            command_check=command_check,
            command_lint=command_lint,
            stale_code=stale_code,
            ignore_roxygen_lines=ignore_roxygen,
            push_claude=push_claude,
            push_codex=push_codex,
        ),
        [],
    )


def parse_harness_block(text: str) -> tuple[HarnessConfig | None, list[Finding]]:
    """Parse the `harness:` block of a `.rforge.yaml` text (SPEC 3.4, strict subset).

    Returns `(config, [])` for a valid block, `(None, [])` when the text has no
    top-level `harness:` key (absence is not an error), and `(None, findings)`
    otherwise. Each finding is `{"id": "block-missing", "severity": "error",
    "path": ".rforge.yaml", "message": ...}` and the message names the dotted
    field (for example `harness.push_authority.claude`) or the offending syntax.
    Other top-level keys are skipped as opaque text. Never raises.
    """
    try:
        lines, hits, bom = _locate_block(text)
        if not hits:
            return None, []
        if bom:
            raise _Syntax(1, "harness", "a byte-order mark is not supported; save the file without one")
        if len(hits) > 1:
            raise _Syntax(hits[1] + 1, "harness", "duplicate top-level `harness` key")
        tree = _block_tree(lines, hits[0])
    except _Syntax as exc:
        return None, [_finding("block-missing", f"{exc.field}: {exc.message} (line {exc.line})")]
    cfg, errors = _validate(tree)
    return cfg, [_finding("block-missing", message) for message in errors]


def read_harness_config(path: str | os.PathLike[str]) -> tuple[HarnessConfig | None, list[Finding]]:
    """Read `<path>/.rforge.yaml` and parse its `harness:` block.

    An absent file, or a file without a block, returns `(None, [])`. A file that
    cannot be read (permissions, not UTF-8, a directory, a symlink resolving
    outside the package) returns `(None, [finding])` with id `config-unreadable`
    so a caller can end its report `INCOMPLETE`. Never raises.
    """
    unreadable = "config-unreadable"
    try:
        root = os.path.realpath(os.fspath(path))
        target = os.path.join(os.fspath(path), CONFIG_FILE)
        try:
            os.lstat(target)
        except (FileNotFoundError, NotADirectoryError):
            return None, []
        real = os.path.realpath(target)
        if os.path.commonpath([real, root]) != root:
            return None, [_finding(unreadable, ".rforge.yaml resolves outside the package; not read")]
        with open(real, "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return None, [_finding(unreadable, ".rforge.yaml is not valid UTF-8")]
    except OSError as exc:
        return None, [_finding(unreadable, f".rforge.yaml could not be read: {exc.strerror or 'I/O error'}")]
    except ValueError as exc:  # commonpath on mixed drives and similar
        return None, [_finding(unreadable, f".rforge.yaml could not be read: {exc}")]
    return parse_harness_block(text)


# ───────────────────────── T2: renderer, headers, regions, runtime blocks ─────────────────────────

HEADER_PREFIX = "<!-- rforge-harness: "
HEADER_KINDS = ("generated", "slot")
ZERO_DIGEST = "0" * 64
MAX_SLUG = 40

_TEMPLATE_ID = r"[a-z0-9][a-z0-9._-]*"
_VERSION = r"(?:0|[1-9][0-9]*)"
_HEADER_RE = re.compile(
    rf"^<!-- rforge-harness: kind=(generated|slot) template=({_TEMPLATE_ID}) version=({_VERSION})"
    r"(?: body-sha256=([0-9a-f]{64}))? -->$"
)
_REGION_MARK = "<!-- rforge-harness:"
_BEGIN_RE = re.compile(
    rf"^<!-- rforge-harness:begin template=({_TEMPLATE_ID}) version=({_VERSION}) "
    r"region-sha256=([0-9a-f]{64}) -->[ \t]*$"
)
_END_TEXT = "<!-- rforge-harness:end -->"
_END_RE = re.compile(r"^<!-- rforge-harness:end -->[ \t]*$")
_TABLE_BEGIN_RE = re.compile(r"^<!-- rforge-harness:table:begin -->[ \t]*$")
_TABLE_END_RE = re.compile(r"^<!-- rforge-harness:table:end -->[ \t]*$")
_BLOCK_RE = re.compile(r"^<!-- (claude|codex)-only:(start|end) -->[ \t]*$")
_BLOCK_WORD_RE = re.compile(r"(?:claude|codex)-only:(?:start|end)")
_TOKEN_RE = re.compile(r"\{\{rforge:([A-Za-z][A-Za-z0-9_]*)\}\}")
_PLACEHOLDER_RE = re.compile(r"\{\{\s*rforge\s*:[^{}]*\}\}")

ParseError = dict[str, str]


def _error(code: str, message: str) -> ParseError:
    return {"code": code, "message": message}


def _normalize(text: str) -> str:
    """CRLF to LF. A lone CR is left alone (and is then ordinary text)."""
    return text.replace("\r\n", "\n")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _frontmatter_close(lines: list[str]) -> int | None:
    """Index of the closing `---` of a leading frontmatter, -1 when the file has none.

    `None` means a frontmatter that never closes.
    """
    if not lines or lines[0] != "---":
        return -1
    for index in range(1, len(lines)):
        if lines[index] == "---":
            return index
    return None


# ----- slug and placeholders -----


def slug(package: str) -> str:
    """The `<slug>` of SPEC 3.1: lowercase, runs outside `[a-z0-9]` become one `-`, trimmed.

    `RMediation` gives `rmediation`, `data.table` gives `data-table`. Raises
    `ValueError` for an empty result or one longer than 40 characters.
    """
    result = re.sub(r"[^a-z0-9]+", "-", package.lower()).strip("-")
    if not result:
        raise ValueError(f"package name {package!r} has no letters or digits to build a slug from")
    if len(result) > MAX_SLUG:
        raise ValueError(f"slug {result!r} is longer than {MAX_SLUG} characters")
    return result


def find_placeholders(text: str) -> list[str]:
    """Reserved `{{rforge:NAME}}` tokens in `text`, in order, repeats included.

    Anything shaped like a reserved token counts, so a malformed `{{rforge:}}` or
    `{{ rforge:x }}` cannot slip past. Other double braces (rlang's `{{x}}`) are
    not placeholders.
    """
    return _PLACEHOLDER_RE.findall(text)


# ----- runtime blocks -----


def _scan_blocks(lines: list[str]) -> tuple[list[tuple[str, int, int]], list[ParseError]]:
    """Outermost blocks as (runtime, start index, end index), plus structural problems."""
    spans: list[tuple[str, int, int]] = []
    problems: list[ParseError] = []
    stack: list[tuple[str, int]] = []
    for index, line in enumerate(lines):
        match = _BLOCK_RE.match(line)
        if match is None:
            if _BLOCK_WORD_RE.search(line):
                problems.append(
                    _error("malformed", f"line {index + 1}: a runtime block marker must stand alone on its line")
                )
            continue
        runtime, edge = match.group(1), match.group(2)
        if edge == "start":
            if stack:
                problems.append(_error("nested", f"line {index + 1}: runtime blocks must not be nested"))
            stack.append((runtime, index))
            continue
        if not stack:
            problems.append(_error("unbalanced", f"line {index + 1}: {runtime}-only:end without a start"))
            continue
        open_runtime, start = stack.pop()
        if open_runtime != runtime:
            problems.append(
                _error("unbalanced", f"line {index + 1}: {runtime}-only:end closes a {open_runtime}-only block")
            )
        elif not stack:
            spans.append((runtime, start, index))
    for open_runtime, start in stack:
        problems.append(_error("unbalanced", f"line {start + 1}: {open_runtime}-only:start is never closed"))
    return spans, problems


def check_runtime_blocks(text: str, runtime: str | None = None) -> list[ParseError]:
    """Problems with the `claude-only`/`codex-only` markers of `text` (SPEC 3.3 `runtime-block`).

    Reports unbalanced, nested and inline markers (codes `unbalanced`, `nested`,
    `malformed`). When `runtime` is given, a block of the other runtime is also a
    problem (code `other-runtime`). An empty list means clean. A template holds
    both runtimes' blocks, so call it without `runtime`.
    """
    if runtime is not None and runtime not in RUNTIMES:
        raise ValueError(f"unknown runtime {runtime!r}")
    lines = _normalize(text).split("\n")
    spans, problems = _scan_blocks(lines)
    if runtime is not None:
        for block_runtime, start, _end in spans:
            if block_runtime != runtime:
                problems.append(
                    _error("other-runtime", f"line {start + 1}: a {block_runtime}-only block in a {runtime} copy")
                )
    return problems


# ----- render -----


def render(template_text: str, params: Mapping[str, str], runtime: str) -> str:
    """Render one template for one runtime (SPEC 3.1, 3.3). Deterministic, LF only.

    Removes the other runtime's marked blocks (the retained runtime's markers stay),
    then substitutes `{{rforge:NAME}}` tokens from `params`. Raises `ValueError` for
    an unknown runtime, malformed or unbalanced block markers, an unknown or
    malformed reserved token, or a parameter value that is not a single-line string
    free of reserved tokens. Tokens inside a removed block need no parameter. Blank
    lines left where a block was removed are collapsed so the output has no double
    blank line the template did not already have.
    """
    if runtime not in RUNTIMES:
        raise ValueError(f"unknown runtime {runtime!r} (expected one of {', '.join(RUNTIMES)})")
    for name, value in params.items():
        if not isinstance(value, str):
            raise ValueError(f"parameter {name!r} must be a string")  # noqa: TRY004
        if "\n" in value or "\r" in value:
            raise ValueError(f"parameter {name!r} must be a single line")
        if find_placeholders(value):
            raise ValueError(f"parameter {name!r} must not contain a reserved {{{{rforge:...}}}} token")
    text = _normalize(template_text)
    if text == "":
        return ""
    ends_with_newline = text.endswith("\n")
    lines = (text[:-1] if ends_with_newline else text).split("\n")
    spans, problems = _scan_blocks(lines)
    if problems:
        raise ValueError(f"template block markers: {problems[0]['message']}")
    other = "codex" if runtime == "claude" else "claude"
    removed = {start: end for block_runtime, start, end in spans if block_runtime == other}
    out: list[str] = []
    index = 0
    tail_removed = False
    while index < len(lines):
        if index in removed:
            index = removed[index] + 1
            if not out or out[-1].strip() == "":
                while index < len(lines) and lines[index].strip() == "":
                    index += 1
            tail_removed = index >= len(lines)
            continue
        out.append(lines[index])
        index += 1
    if tail_removed:
        while out and out[-1].strip() == "":
            out.pop()
        ends_with_newline = True
    if not out:
        return ""
    rendered = "\n".join(out) + ("\n" if ends_with_newline else "")
    for token in find_placeholders(rendered):
        if _TOKEN_RE.fullmatch(token) is None:
            raise ValueError(f"malformed placeholder {token!r} (expected {{{{rforge:NAME}}}})")

    def substitute(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in params:
            raise ValueError(f"unknown placeholder {{{{rforge:{name}}}}}")
        return params[name]

    return _TOKEN_RE.sub(substitute, rendered)


# ----- file header and body hash -----


@dataclass(frozen=True)
class Header:
    """A parsed generated/slot header (SPEC 3.2). `body_sha256` is None for a slot."""

    kind: str
    template: str
    version: int
    body_sha256: str | None
    line: int  # 0-based index of the header line


def parse_header(text: str) -> tuple[Header | None, ParseError | None]:
    """Parse the one header of a harness file (SPEC 3.2).

    Returns `(header, None)` or `(None, {"code", "message"})`. Codes: `bom`,
    `frontmatter` (a frontmatter that never closes), `missing` (no header line at
    all, so the caller decides between foreign and `header-invalid`), `duplicate`,
    `misplaced` (not the line after the closing `---`, or line 1 without
    frontmatter) and `malformed` (any other deviation from the strict grammar).
    CRLF is accepted. Never raises.
    """
    if text.startswith("\ufeff"):
        return None, _error("bom", "the file starts with a byte-order mark")
    lines = _normalize(text).split("\n")
    close = _frontmatter_close(lines)
    if close is None:
        return None, _error("frontmatter", "the frontmatter is not closed by a `---` line")
    expected = close + 1 if close >= 0 else 0
    found = [i for i, line in enumerate(lines) if line.strip().startswith(HEADER_PREFIX)]
    if not found:
        return None, _error("missing", "no rforge-harness header")
    if len(found) > 1:
        return None, _error("duplicate", f"{len(found)} rforge-harness headers (lines {', '.join(str(i + 1) for i in found)})")
    index = found[0]
    if index != expected:
        return None, _error("misplaced", f"the header is on line {index + 1}, expected line {expected + 1}")
    match = _HEADER_RE.match(lines[index])
    if match is None:
        return None, _error("malformed", f"line {index + 1}: the header does not match the strict grammar")
    kind, template, version, digest = match.groups()
    if (kind == "generated") != (digest is not None):
        return None, _error(
            "malformed",
            f"line {index + 1}: a generated header needs body-sha256 and a slot header must not have it",
        )
    return Header(kind, template, int(version), digest, index), None


def file_sha256(text: str) -> str:
    """Body hash of a generated file (SPEC 3.2): SHA-256 of the text with CRLF as LF.

    Only the 64 hex digits of the header's own `body-sha256` value (found at the
    header position, not by searching) are replaced by zeros; the final newline and
    every other byte count. Raises `ValueError` when the text has no valid generated
    header, or has a slot header (a slot carries no hash).
    """
    header, error = parse_header(text)
    if error is not None:
        raise ValueError(f"cannot hash: {error['message']}")
    assert header is not None
    if header.body_sha256 is None:
        raise ValueError("cannot hash: a slot file carries no body hash")
    lines = _normalize(text).split("\n")
    line = lines[header.line]
    at = line.rindex("body-sha256=") + len("body-sha256=")
    lines[header.line] = line[:at] + ZERO_DIGEST + line[at + 64 :]
    return _sha256("\n".join(lines))


def with_header(text: str, kind: str, template_id: str, version: int) -> str:
    """Insert a header into header-less `text` (LF output). Generated headers carry the hash.

    The header goes on the line after the closing frontmatter `---`, or on line 1
    when the file has no frontmatter. Raises `ValueError` for a bad kind, template
    id or version, a byte-order mark, an existing header, or unclosed frontmatter.
    """
    if kind not in HEADER_KINDS:
        raise ValueError(f"unknown header kind {kind!r}")
    if not re.fullmatch(_TEMPLATE_ID, template_id):
        raise ValueError(f"bad template id {template_id!r}")
    if not isinstance(version, int) or isinstance(version, bool) or version < 0:
        raise ValueError(f"bad version {version!r}")
    if text.startswith("\ufeff"):
        raise ValueError("the text starts with a byte-order mark")
    lines = _normalize(text).split("\n")
    if any(line.strip().startswith(HEADER_PREFIX) for line in lines):
        raise ValueError("the text already has an rforge-harness header")
    close = _frontmatter_close(lines)
    if close is None:
        raise ValueError("the frontmatter is not closed by a `---` line")
    position = close + 1 if close >= 0 else 0
    header = f"{HEADER_PREFIX}kind={kind} template={template_id} version={version}"
    header += f" body-sha256={ZERO_DIGEST} -->" if kind == "generated" else " -->"
    lines.insert(position, header)
    result = "\n".join(lines)
    if kind == "slot":
        return result
    digest = file_sha256(result)
    lines[position] = header.replace(ZERO_DIGEST, digest)
    return "\n".join(lines)


# ----- pointer region -----


@dataclass(frozen=True)
class Region:
    """A parsed pointer region (SPEC 3.2) with offsets into the original text.

    `start` is the first character of the begin line and `end` is just past the
    `-->` of the end marker (whitespace after it is outside the region). `text` is
    that slice as it appears in the file, line terminators included.
    `table_interior` is the opaque text strictly between the two table marker lines.
    """

    template: str
    version: int
    stored_sha256: str
    start: int
    end: int
    begin_line: int
    table_begin_line: int
    table_end_line: int
    end_line: int
    text: str
    table_interior: str


def parse_region(text: str) -> tuple[Region | None, ParseError | None]:
    """Find the single pointer region of a `CLAUDE.md`/`AGENTS.md` text (SPEC 3.2).

    Returns `(region, None)` or `(None, {"code", "message"})`. Code `missing` means
    no marker at all (the caller appends a region); `malformed`, `duplicate`,
    `nested`, `unbalanced` and `unordered` are structural errors. Marker lines are
    recognized only at column 0 in their exact form; prose that merely mentions a
    marker is not one. Never raises.
    """
    offsets: list[int] = []
    raws = text.split("\n")
    position = 0
    for raw in raws:
        offsets.append(position)
        position += len(raw) + 1
    contents = [raw.removesuffix("\r") for raw in raws]
    marks: dict[str, list[int]] = {"begin": [], "end": [], "tbegin": [], "tend": []}
    candidates = 0
    for index, content in enumerate(contents):
        stripped = content.strip()
        if not stripped.startswith(_REGION_MARK) or stripped.startswith(HEADER_PREFIX):
            continue
        candidates += 1
        if _BEGIN_RE.match(content):
            marks["begin"].append(index)
        elif _END_RE.match(content):
            marks["end"].append(index)
        elif _TABLE_BEGIN_RE.match(content):
            marks["tbegin"].append(index)
        elif _TABLE_END_RE.match(content):
            marks["tend"].append(index)
        else:
            return None, _error("malformed", f"line {index + 1}: a malformed rforge-harness marker")
    if candidates == 0:
        return None, _error("missing", "no rforge-harness region markers")
    names = {"begin": "begin", "end": "end", "tbegin": "table:begin", "tend": "table:end"}
    for key, found in marks.items():
        if len(found) > 1:
            if key == "begin" and marks["end"] and found[1] < marks["end"][0]:
                return None, _error("nested", f"line {found[1] + 1}: a region begins inside another region")
            return None, _error("duplicate", f"more than one {names[key]} marker (lines {', '.join(str(i + 1) for i in found)})")
    missing = [names[key] for key, found in marks.items() if not found]
    if missing:
        return None, _error("unbalanced", f"missing marker: {', '.join(missing)}")
    begin, tbegin, tend, end = marks["begin"][0], marks["tbegin"][0], marks["tend"][0], marks["end"][0]
    if not begin < tbegin < tend < end:
        return None, _error("unordered", "the markers are not in the order begin, table:begin, table:end, end")
    match = _BEGIN_RE.match(contents[begin])
    assert match is not None
    start = offsets[begin]
    stop = offsets[end] + len(_END_TEXT)
    interior = text[offsets[tbegin + 1] : offsets[tend]]
    region = Region(
        template=match.group(1),
        version=int(match.group(2)),
        stored_sha256=match.group(3),
        start=start,
        end=stop,
        begin_line=begin,
        table_begin_line=tbegin,
        table_end_line=tend,
        end_line=end,
        text=text[start:stop],
        table_interior=interior,
    )
    return region, None


def region_sha256(text: str) -> str:
    """Hash of the pointer region of `text` (SPEC 3.2).

    Covers the begin line through the end marker, CRLF as LF, with the begin
    marker's 64 hex digits zeroed and the lines strictly between the table markers
    removed (the table interior is opaque). Raises `ValueError` when the region is
    missing or malformed.
    """
    region, error = parse_region(text)
    if error is not None or region is None:
        raise ValueError(f"cannot hash the region: {error['message'] if error else 'no region'}")
    lines = _normalize(region.text).split("\n")
    match = _BEGIN_RE.match(lines[0])
    assert match is not None
    lines[0] = lines[0][: match.start(3)] + ZERO_DIGEST + lines[0][match.end(3) :]
    first = region.table_begin_line - region.begin_line
    last = region.table_end_line - region.begin_line
    del lines[first + 1 : last]
    return _sha256("\n".join(lines))


def stamp_region(text: str) -> str:
    """Return `text` with the region's `region-sha256` set to the computed hash.

    Everything else, the table interior included, is kept byte for byte. Raises
    `ValueError` when the region is missing or malformed.
    """
    region, error = parse_region(text)
    if error is not None or region is None:
        raise ValueError(f"cannot stamp the region: {error['message'] if error else 'no region'}")
    digest = region_sha256(text)
    first_line = text[region.start :].split("\n", 1)[0]
    content = first_line.removesuffix("\r")
    match = _BEGIN_RE.match(content)
    assert match is not None
    return text[: region.start + match.start(3)] + digest + text[region.start + match.end(3) :]


# ----- runtime-drift normalizer -----


def strip_blocks(text: str) -> str:
    """Normalize a generated file for the `runtime-drift` comparison (SPEC 3.3).

    Deletes every `claude-only`/`codex-only` block (markers included), the header
    line, and the value of the frontmatter `description:` key (it may span several
    lines; the key stays), turns CRLF into LF and collapses runs of blank lines to
    one, with no leading or trailing blank lines and one final newline. A
    `description:` line outside the frontmatter is body text and stays. Raises
    `ValueError` on unbalanced or nested blocks (the `runtime-block` check reports
    those first).
    """
    lines = _normalize(text).split("\n")
    spans, problems = _scan_blocks(lines)
    if problems:
        raise ValueError(f"block markers: {problems[0]['message']}")
    dropped = {i for _runtime, start, end in spans for i in range(start, end + 1)}
    kept = [line for i, line in enumerate(lines) if i not in dropped and not line.strip().startswith(HEADER_PREFIX)]
    close = _frontmatter_close(kept)
    if close is not None and close > 0:
        out: list[str] = []
        index = 0
        while index < len(kept):
            if 0 < index < close and kept[index].startswith("description:"):
                out.append("description:")
                index += 1
                while index < close and kept[index][:1] in (" ", "\t"):
                    index += 1
                continue
            out.append(kept[index])
            index += 1
        kept = out
    collapsed: list[str] = []
    for line in kept:
        if line.strip() == "":
            if collapsed and collapsed[-1] != "":
                collapsed.append("")
        else:
            collapsed.append(line)
    while collapsed and collapsed[-1] == "":
        collapsed.pop()
    return "\n".join(collapsed) + "\n" if collapsed else ""


# ───────────────────────── shipped templates (T3, T4) ─────────────────────────

SENTINEL = "TODO(rforge-harness)"
TEMPLATE_DIR = Path(__file__).resolve().parent / "harness_templates"
MANIFEST_FILE = "manifest.json"

# Rendered into the orchestrator per runtime; `review`'s `push-authority` check (T7)
# compares against these. `{base_branch}` is substituted at render time.
PUSH_RULES = {
    "ask": "Ask the user before every push and before opening a PR; this orchestrator never pushes on its own.",
    "standing": (
        "After every required report passes with a matching `Source:` line and the leak scan is clean, "
        "push the feature branch this orchestrator created and open the PR to `{base_branch}`; "
        "ask before pushing any other branch."
    ),
}

ROXYGEN_RULES = {
    True: "A change that only touches lines starting with `#'` (roxygen comments) does not make a report stale.",
    False: "Every change counts toward staleness, including lines starting with `#'` (roxygen comments).",
}

_STATS_MARK_RE = re.compile(r"^<!-- stats-only:(start|end) -->[ \t]*$")
_STATS_WORD_RE = re.compile(r"stats-only:")
_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_FENCE_RE = re.compile(r"^[ ]{0,3}(`{3,}|~{3,})")
_HEADING_RE = re.compile(r"^#{1,6}[ \t]+(.+?)[ \t]*$")
_REQUIRED_PARAMS = (
    "slug", "base_branch", "plan_dir", "workspace", "command_test", "command_check", "command_lint",
    "stale_code", "ignore_roxygen_lines", "push_claude", "push_codex",
)


def load_manifest() -> dict[str, Any]:
    """Read and return the shipped template manifest (a fresh dict on every call)."""
    return json.loads((TEMPLATE_DIR / MANIFEST_FILE).read_text(encoding="utf-8"))


def _check_selection(profile: str, runtimes: Any) -> tuple[str, ...]:
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r} (expected one of {', '.join(PROFILES)})")
    chosen = tuple(runtimes)
    if not chosen:
        raise ValueError("at least one runtime is required")
    for runtime in chosen:
        if runtime not in RUNTIMES:
            raise ValueError(f"unknown runtime {runtime!r} (expected one of {', '.join(RUNTIMES)})")
    return tuple(dict.fromkeys(chosen))


def _escape_regex_dots(value: str) -> str:
    return value.replace(".", "\\.")


def expected_paths(
    profile: str,
    runtimes: Any,
    package_slug: str,
    *,
    workspace: str = "_agents_workspace",
    plan_dir: str = "planning",
) -> list[dict[str, Any]]:
    """The expected-path manifest for a profile, runtimes and slug (SPEC 3.1, 3.2).

    One dict per file: `path`, `kind` (`generated`, `slot`, `region`), `template` id
    and `runtime`. Ignore-file records follow, one per file (`.gitignore`,
    `.Rbuildignore`): `kind` `ignore`, `template` None, `entries` (always expected)
    and `optional_entries` (expected only when the setup rules say so, today
    `^AGENTS\\.md$` when `AGENTS.md` is absent). Raises `ValueError` for an unknown
    profile or runtime.
    """
    chosen = _check_selection(profile, runtimes)
    manifest = load_manifest()
    paths: list[dict[str, Any]] = []
    for entry in manifest["files"]:
        if profile not in entry["profiles"]:
            continue
        for runtime in chosen:
            target = entry["targets"].get(runtime)
            if target:
                paths.append({
                    "path": target.replace("{{rforge:slug}}", package_slug),
                    "kind": entry["kind"],
                    "template": entry["id"],
                    "runtime": runtime,
                })
    for item in manifest["ignore"]:
        entries: list[str] = []
        optional: list[str] = []
        is_gitignore = item["path"] == ".gitignore"
        for rule in item["entries"]:
            if not set(rule["runtimes"]) & set(chosen):
                continue
            ws = workspace if is_gitignore else _escape_regex_dots(workspace)
            pd = plan_dir if is_gitignore else _escape_regex_dots(plan_dir)
            value = rule["value"].replace("{workspace}", ws).replace("{plan_dir}", pd)
            (optional if rule.get("optional") else entries).append(value)
        if entries or optional:
            paths.append({
                "path": item["path"],
                "kind": "ignore",
                "template": None,
                "runtime": None,
                "entries": entries,
                "optional_entries": optional,
            })
    return paths


# ----- profile (conditional) blocks -----


def render_profile_blocks(text: str, profile: str) -> str:
    """Resolve the `stats-only` conditional blocks of a template (SPEC 3.3, T4).

    A block is a pair of whole lines `<!-- stats-only:start -->` and
    `<!-- stats-only:end -->`. For `stats` the two marker lines are dropped and the
    content kept; for `core` the block is dropped with its markers. The markers never
    reach a rendered file (a retained comment line would split a Markdown table), which
    is why this is separate from the `claude-only`/`codex-only` blocks, whose markers
    stay. Blank lines left behind are collapsed as `render()` does. Raises
    `ValueError` for an unknown profile or a stray, nested or unbalanced marker.
    """
    if profile not in PROFILES:
        raise ValueError(f"unknown profile {profile!r} (expected one of {', '.join(PROFILES)})")
    normalized = _normalize(text)
    if normalized == "":
        return ""
    ends_with_newline = normalized.endswith("\n")
    lines = (normalized[:-1] if ends_with_newline else normalized).split("\n")
    out: list[str] = []
    inside = False
    skipping = False
    collapse = False
    last_removed = False
    for index, line in enumerate(lines):
        match = _STATS_MARK_RE.match(line)
        if match is None:
            if _STATS_WORD_RE.search(line) and line.strip().startswith("<!--"):
                raise ValueError(f"line {index + 1}: a malformed stats-only marker")
            if skipping:
                continue
            if collapse and line.strip() == "" and (not out or out[-1].strip() == ""):
                continue
            collapse = False
            last_removed = False
            out.append(line)
        elif match.group(1) == "start":
            if inside:
                raise ValueError(f"line {index + 1}: stats-only blocks do not nest")
            inside = True
            skipping = profile == "core"
            collapse = True
        else:
            if not inside:
                raise ValueError(f"line {index + 1}: stats-only:end without a start")
            inside = False
            collapse = True
            if skipping:
                last_removed = True
            skipping = False
    if inside:
        raise ValueError("a stats-only block is not closed")
    if last_removed:
        while out and out[-1].strip() == "":
            out.pop()
        ends_with_newline = True
    if not out:
        return ""
    return "\n".join(out) + ("\n" if ends_with_newline else "")


def _check_params(params: Mapping[str, Any]) -> dict[str, Any]:
    missing = [name for name in _REQUIRED_PARAMS if name not in params]
    if missing:
        raise ValueError(f"missing render parameter(s): {', '.join(missing)}")
    values = dict(params)
    if not isinstance(values["slug"], str) or not _SLUG_RE.match(values["slug"]) or len(values["slug"]) > MAX_SLUG:
        raise ValueError(f"bad slug {values['slug']!r}")
    stale = values["stale_code"]
    if isinstance(stale, str):
        stale = [stale]
    if not stale or not all(isinstance(item, str) and item for item in stale):
        raise ValueError("stale_code must be a non-empty list of non-empty strings")
    values["stale_code"] = tuple(stale)
    for name in ("base_branch", "plan_dir", "workspace", "command_test", "command_check", "command_lint"):
        if not isinstance(values[name], str) or not values[name]:
            raise ValueError(f"parameter {name!r} must be a non-empty string")
    for name in ("base_branch", "plan_dir", "workspace", "command_test", "command_check", "command_lint"):
        if "`" in values[name]:
            raise ValueError(f"parameter {name!r} must not contain a backtick (it is rendered inside inline code)")
    if any("`" in item for item in values["stale_code"]):
        raise ValueError("stale_code entries must not contain a backtick")
    if not isinstance(values["ignore_roxygen_lines"], bool):
        raise ValueError("ignore_roxygen_lines must be true or false")  # noqa: TRY004
    for name in ("push_claude", "push_codex"):
        if values[name] not in PUSH_AUTHORITIES:
            raise ValueError(f"parameter {name!r} must be one of {', '.join(PUSH_AUTHORITIES)}")
    return values


def _cell(value: str) -> str:
    return value.replace("|", "\\|")


def params_from_config(config: HarnessConfig, package_slug: str) -> dict[str, Any]:
    """The `render_harness` parameter dict for a parsed `HarnessConfig` and a slug."""
    return {
        "slug": package_slug,
        "base_branch": config.base_branch,
        "plan_dir": config.plan_dir,
        "workspace": config.workspace,
        "command_test": config.command_test,
        "command_check": config.command_check,
        "command_lint": config.command_lint,
        "stale_code": list(config.stale_code),
        "ignore_roxygen_lines": config.ignore_roxygen_lines,
        "push_claude": config.push_claude,
        "push_codex": config.push_codex,
    }


def _tokens(values: Mapping[str, Any], runtime: str, version: int) -> dict[str, str]:
    authority = values["push_claude"] if runtime == "claude" else values["push_codex"]
    return {
        "slug": values["slug"],
        "base_branch": values["base_branch"],
        "plan_dir": values["plan_dir"],
        "workspace": values["workspace"],
        "command_test": values["command_test"],
        "command_check": values["command_check"],
        "command_lint": values["command_lint"],
        "command_test_cell": _cell(values["command_test"]),
        "command_check_cell": _cell(values["command_check"]),
        "command_lint_cell": _cell(values["command_lint"]),
        "stale_code": ", ".join(f"`{_cell(item)}`" for item in values["stale_code"]),
        "roxygen_rule": ROXYGEN_RULES[values["ignore_roxygen_lines"]],
        "push_rule": PUSH_RULES[authority].replace("{base_branch}", values["base_branch"]),
        "template_version": str(version),
        "region_digest": ZERO_DIGEST,
    }


def render_harness(profile: str, runtimes: Any, params: Mapping[str, Any]) -> dict[str, str]:
    """Render every generated, slot and region file for a profile and runtimes (SPEC 3.1).

    Returns `{relative path: text}` in memory (nothing is written). Generated files
    carry a `body-sha256` header (`with_header`), slot files a `kind=slot` header, and
    the `CLAUDE.md`/`AGENTS.md` entries hold the stamped pointer region only (the caller
    appends it to the existing file). Ignore-file entries are not rendered here (see
    `expected_paths`). `params` needs `slug`, `base_branch`, `plan_dir`, `workspace`,
    `command_test`, `command_check`, `command_lint`, `stale_code`,
    `ignore_roxygen_lines`, `push_claude` and `push_codex`; `params_from_config()`
    builds it. Deterministic. Raises `ValueError` for a bad selection or parameter.
    """
    chosen = _check_selection(profile, runtimes)
    values = _check_params(params)
    manifest = load_manifest()
    version = int(manifest["template_version"])
    out: dict[str, str] = {}
    for entry in manifest["files"]:
        if profile not in entry["profiles"]:
            continue
        source = (TEMPLATE_DIR / entry["source"]).read_text(encoding="utf-8")
        resolved = render_profile_blocks(source, profile)
        for runtime in chosen:
            target = entry["targets"].get(runtime)
            if not target:
                continue
            text = render(resolved, _tokens(values, runtime, version), runtime)
            path = target.replace("{{rforge:slug}}", values["slug"])
            if entry["kind"] == "generated":
                text = with_header(text, "generated", entry["id"], version)
            elif entry["kind"] == "slot":
                text = with_header(text, "slot", entry["id"], version)
            elif entry["kind"] == "region":
                text = stamp_region(text)
            out[path] = text
    return out


# ----- contract sentence manifest (SPEC 3.6) -----


def _usable_lines(lines: list[str]) -> list[tuple[int, str]]:
    """(index, line) for lines outside frontmatter, code fences and HTML comments."""
    usable: list[tuple[int, str]] = []
    start = 0
    if lines and lines[0] == "---":
        close = _frontmatter_close(lines)
        start = (close + 1) if close else 0
    fence = ""
    in_comment = False
    for index in range(start, len(lines)):
        line = lines[index]
        if fence:
            if re.match(rf"^[ ]{{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$", line):
                fence = ""
            continue
        if in_comment:
            if "-->" in line:
                in_comment = False
            continue
        opener = _FENCE_RE.match(line)
        if opener:
            fence = opener.group(1)
            continue
        if line.lstrip().startswith("<!--"):
            in_comment = "-->" not in line
            continue
        usable.append((index, line))
    return usable


def check_contract(text: str, template_id: str, profile: str, package_slug: str) -> list[str]:
    """Check one rendered file against the current contract sentence manifest (SPEC 3.6).

    For each named section (the lines from a heading to the next heading of any level)
    every canonical sentence must occur as a whole standalone line, verbatim, exactly
    once, in the manifest's order, outside code fences and HTML comments. Sections
    marked for another profile are skipped. Returns problem strings (empty when the
    file conforms); a template with no manifest entry has no problems.
    """
    problems: list[str] = []
    lines = _normalize(text).split("\n")
    usable = _usable_lines(lines)
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for _index, line in usable:
        heading = _HEADING_RE.match(line)
        if heading:
            current = heading.group(1)
            sections.setdefault(current, [])
        elif current is not None:
            sections[current].append(line)
    for item in load_manifest()["contract"]:
        if item["template"] != template_id:
            continue
        for section in item["sections"]:
            if "profiles" in section and profile not in section["profiles"]:
                continue
            heading = section["heading"]
            if heading not in sections:
                problems.append(f"section {heading!r} is missing")
                continue
            body = sections[heading]
            position = -1
            for raw in section["sentences"]:
                sentence = raw.replace("{slug}", package_slug)
                hits = [i for i, line in enumerate(body) if line == sentence]
                if len(hits) != 1:
                    problems.append(f"section {heading!r}: the sentence {sentence!r} occurs {len(hits)} times (expected 1)")
                    continue
                if hits[0] < position:
                    problems.append(f"section {heading!r}: the sentence {sentence!r} is out of order")
                position = max(position, hits[0])
    return problems
