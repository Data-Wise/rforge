"""
Agent-harness support for R packages (pure functions, stdlib only, no R).

Backs `/rforge:harness:review` and `/rforge:harness:setup`
(`plan_setup()` builds the dry-run plan and never writes; `apply_setup()` applies it
for `setup --write`). The contract is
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
from collections import deque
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

_HARNESS_KEY_RE = re.compile(r"^harness[ \t]*:(.*)$")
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
        if raw.strip() == "" or raw[0] in " \t#":
            if "\t" in raw:
                raise _Syntax(offset, "harness", "tabs are not supported")
        if raw.strip() == "":
            continue
        if raw[0] not in " \t#":
            break
        stripped = raw.lstrip(" ")
        if stripped.startswith("#"):
            continue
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


_FRONTMATTER_UNSAFE = frozenset(':#"\'[]{}&*!|>%@,')


def _frontmatter_unsafe(value: str) -> str | None:
    """Why `value` cannot sit in a plain YAML scalar of rendered frontmatter, or None when it can."""
    bad = sorted({ch for ch in value if ch in _FRONTMATTER_UNSAFE or ord(ch) < 32})
    if bad:
        shown = " ".join(repr(ch)[1:-1] for ch in bad)
        return f"must not contain {shown}: it is rendered into YAML frontmatter"
    return None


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

    def errors_for(field: str) -> bool:
        return any(e.startswith(f"harness.{field}:") for e in errors)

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
        if key == "plan_dir" and not errors_for(field):
            why = _frontmatter_unsafe(value)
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
        if not stat.S_ISREG(os.stat(real).st_mode):
            return None, [_finding(unreadable, ".rforge.yaml is not a regular file; not read")]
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
    in_table = False
    for index, content in enumerate(contents):
        stripped = content.strip()
        if in_table and not (_TABLE_END_RE.match(content) or _TABLE_BEGIN_RE.match(content)):
            continue  # the table interior is opaque: no marker, placeholder or path in it is inspected
        if not stripped.startswith(_REGION_MARK) or stripped.startswith(HEADER_PREFIX):
            continue
        candidates += 1
        if _BEGIN_RE.match(content):
            marks["begin"].append(index)
        elif _END_RE.match(content):
            marks["end"].append(index)
        elif _TABLE_BEGIN_RE.match(content):
            marks["tbegin"].append(index)
            in_table = not marks["tend"]
        elif _TABLE_END_RE.match(content):
            marks["tend"].append(index)
            in_table = False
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


def region_outside_table(region: Region) -> str:
    """The region text with the opaque table interior removed: what every content check inspects."""
    lines = region.text.split("\n")
    first = region.table_begin_line - region.begin_line
    last = region.table_end_line - region.begin_line
    del lines[first + 1 : last]
    return "\n".join(lines)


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
    why = _frontmatter_unsafe(values["plan_dir"])
    if why:
        raise ValueError(f"parameter 'plan_dir' {why}")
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
    """(index, line) for the Markdown a reader sees: outside frontmatter, code fences and HTML comments.

    Comments are removed wherever they open, at the start of a line or mid-line, and may span lines; a line that
    keeps text beside a removed comment keeps that text unstripped, so it never equals a canonical sentence by
    accident. This is the ONE parse every content predicate (contract sentences, push rule, declared checks) uses.
    """
    usable: list[tuple[int, str]] = []
    start = 0
    if lines and lines[0] == "---":
        close = _frontmatter_close(lines)
        start = (close + 1) if close else 0
    fence = ""
    in_comment = False
    for index in range(start, len(lines)):
        line = lines[index]
        if not in_comment and fence:
            if re.match(rf"^[ ]{{0,3}}{re.escape(fence[0])}{{{len(fence)},}}[ \t]*$", line):
                fence = ""
            continue
        if not in_comment:
            opener = _FENCE_RE.match(line)
            if opener:
                fence = opener.group(1)
                continue
        kept = ""
        had_comment = in_comment
        rest = line
        while rest:
            if in_comment:
                close_at = rest.find("-->")
                if close_at < 0:
                    rest = ""
                    break
                rest = rest[close_at + 3 :]
                in_comment = False
            else:
                open_at = rest.find("<!--")
                if open_at < 0:
                    kept += rest
                    rest = ""
                    break
                kept += rest[:open_at]
                rest = rest[open_at + 4 :]
                in_comment = True
                had_comment = True
        if had_comment and kept.strip() == "":
            continue
        usable.append((index, kept))
    return usable


def _markdown_lines(text: str) -> list[str]:
    return [line for _index, line in _usable_lines(_normalize(text).split("\n"))]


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
    sections: dict[str, list[list[str]]] = {}
    current: list[str] | None = None
    for _index, line in usable:
        heading = _HEADING_RE.match(line)
        if heading:
            current = []
            sections.setdefault(heading.group(1), []).append(current)
        elif current is not None:
            current.append(line)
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
            instances = sections[heading]
            if len(instances) > 1:
                problems.append(f"section {heading!r} occurs {len(instances)} times (expected 1)")
            for body in instances:  # every instance stands alone: one cannot satisfy another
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


# ───────────────────────── T5-T7: review (read-only) ─────────────────────────

import argparse
import difflib
import stat
import subprocess
import sys
import tempfile

SEVERITY_RANK = {"info": 0, "warn": 1, "error": 2}
AGENTS_LIMIT = 24 * 1024
KNOWN_ROLES = ("orchestrator", "implementer", "gates", "docs", "oracle-qa", "qa", "risk-tier", "oracle-check")
SLOT_ROLES = ("risk-tier", "oracle-check")
# Loose per-role keyword sets for a legacy harness (SPEC 3.6): case-insensitive presence anywhere in the file.
LEGACY_KEYWORDS = {
    "orchestrator": ("source:", "verdict:", "stale", "leak"),
    "implementer": ("source:", "verdict:"),
    "gates": ("source:", "verdict:"),
    "docs": ("source:", "verdict:"),
    "oracle-qa": ("source:", "verdict:"),
}
# Built from pieces so the literal home prefixes never appear in this file (CI greps lib/ for them).
_MAC_HOME = "/" + "Users" + "/"
_LINUX_HOME = "/" + "home" + "/"
_HOME_RE = re.compile(
    r"(?<![\w.])(?:" + re.escape(_MAC_HOME) + r"[^/\s]+|" + re.escape(_LINUX_HOME) + r"[A-Za-z][^/\s]*|~/)|[A-Z]:\\Users\\"
)
_REF_RE = re.compile(r"`([a-z0-9][a-z0-9-]*-(?:orchestrator|implementer|gates|docs|oracle-qa|risk-tier|oracle-check))`")
_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S")
_DESC_PKG_RE = re.compile(r"^Package:[ \t]*(\S+)", re.MULTILINE)
_MIGRATION = "delete the file and run `/rforge:harness:setup` to render it again"


def _rf(finding_id: str, severity: str, path: str, message: str) -> Finding:
    return {"id": finding_id, "severity": severity, "path": path, "message": message}


class _Reader:
    """Reads files inside one package root; never follows a path out of it; notes what it could not read."""

    def __init__(self, root: str) -> None:
        self.arg = root
        self.real = os.path.realpath(root)
        self.findings: list[Finding] = []
        self.incomplete = False
        self._cache: dict[str, tuple[str | None, str]] = {}
        self._flagged: set[str] = set()

    def _bad(self, rel: str, why: str) -> tuple[None, str]:
        self.incomplete = True
        self.findings.append(_rf("unreadable", "error", rel, f"could not be read: {why}"))
        return None, "bad"

    def real_of(self, rel: str) -> str:
        return os.path.realpath(os.path.join(self.arg, rel))

    def read(self, rel: str) -> tuple[str | None, str]:
        """(text, state) with state `ok`, `absent` or `bad`."""
        full = os.path.join(self.arg, rel)
        try:
            os.lstat(full)
        except (FileNotFoundError, NotADirectoryError):
            return None, "absent"
        except OSError as exc:
            return self._bad(rel, exc.strerror or "I/O error")
        real = os.path.realpath(full)
        if real in self._cache:
            return self._cache[real]
        try:
            if os.path.commonpath([real, self.real]) != self.real:
                result = self._bad(rel, "resolves outside the package; not followed")
            elif not stat.S_ISREG(os.stat(real).st_mode):
                result = self._bad(rel, "not a regular file (a FIFO, socket or device is never opened)")
            else:
                with open(real, "rb") as handle:
                    result = (handle.read().decode("utf-8"), "ok")
        except UnicodeDecodeError:
            result = self._bad(rel, "not valid UTF-8")
        except (OSError, ValueError) as exc:
            result = self._bad(rel, getattr(exc, "strerror", None) or "I/O error")
        self._cache[real] = result
        return result

    def _contained(self, rel: str) -> bool:
        """True when `rel` is absent or resolves inside the package; an external target is recorded, never followed."""
        full = os.path.join(self.arg, rel)
        try:
            os.lstat(full)
        except (FileNotFoundError, NotADirectoryError):
            return True
        except OSError as exc:
            self._bad(rel, exc.strerror or "I/O error")
            return False
        real = os.path.realpath(full)
        try:
            inside = os.path.commonpath([real, self.real]) == self.real
        except ValueError:
            inside = False
        if not inside:
            if rel not in self._flagged:
                self._flagged.add(rel)
                self._bad(rel, "resolves outside the package; not followed")
            return False
        return True

    def listdir(self, rel: str) -> list[str]:
        if not self._contained(rel):
            return []
        try:
            return sorted(os.listdir(os.path.join(self.arg, rel)))
        except (FileNotFoundError, NotADirectoryError):
            return []
        except OSError as exc:
            self._bad(rel, exc.strerror or "I/O error")
            return []

    def isdir(self, rel: str) -> bool:
        return self._contained(rel) and os.path.isdir(os.path.join(self.arg, rel))


def _harness_files(rd: _Reader) -> list[str]:
    """Agent and skill markdown files of both runtimes (the harness paths), sorted."""
    out: list[str] = []
    for name in rd.listdir(".claude/agents"):
        if name.endswith(".md"):
            out.append(f".claude/agents/{name}")
    for base in (".claude", ".agents"):
        for skill in rd.listdir(f"{base}/skills"):
            if not rd.isdir(f"{base}/skills/{skill}"):
                continue
            if "SKILL.md" in rd.listdir(f"{base}/skills/{skill}"):
                out.append(f"{base}/skills/{skill}/SKILL.md")
            for ref in rd.listdir(f"{base}/skills/{skill}/references"):
                if ref.endswith(".md"):
                    out.append(f"{base}/skills/{skill}/references/{ref}")
    return sorted(out)


def _runtime_of(path: str) -> str:
    return "claude" if path.startswith(".claude/") or path == "CLAUDE.md" else "codex"


def _role_of(path: str) -> str | None:
    """The known role a harness file's name ends in, or None (`qa` is reported as `oracle-qa`)."""
    parts = path.split("/")
    name = parts[-1][:-3] if parts[-2] == "agents" else (parts[2] if len(parts) > 2 else parts[-1])
    for role in KNOWN_ROLES:
        if name == role or name.endswith("-" + role):
            return "oracle-qa" if role == "qa" else role
    return None


def _frontmatter_fields(text: str) -> dict[str, str] | None:
    lines = _normalize(text.removeprefix("\ufeff")).split("\n")
    close = _frontmatter_close(lines)
    if close is None or close < 0:
        return None
    fields: dict[str, str] = {}
    last: str | None = None
    for line in lines[1:close]:
        m = re.match(r"^([A-Za-z][\w-]*):[ \t]*(.*)$", line)
        if m:
            last = m.group(1)
            fields[last] = m.group(2).strip()
        elif last and line[:1] in (" ", "\t"):
            fields[last] = (fields[last] + " " + line.strip()).strip()
    return fields


def _declared_check(text: str) -> bool:
    inside = False
    for line in _markdown_lines(text):
        heading = _HEADING_RE.match(line)
        if heading:
            inside = heading.group(0).startswith("## ") and heading.group(1).strip() == "Checks"
            continue
        if inside and _LIST_ITEM_RE.match(line) and SENTINEL not in line:
            return True
    return False


def _version_problem(version: int, manifest: dict[str, Any]) -> bool:
    return version > int(manifest["template_version"]) or version < int(manifest["min_supported_version"])


def _ignore_missing(rd: _Reader, record: dict[str, Any]) -> list[str]:
    text, state = rd.read(record["path"])
    if state == "bad":
        return []
    lines = {ln.strip() for ln in _normalize(text or "").split("\n")}
    missing = []
    for value in record["entries"]:
        accepted = {value, value.rstrip("/"), "/" + value} if record["path"] == ".gitignore" else {value}
        if not lines & accepted:
            missing.append(value)
    return missing


def _report(findings: list[Finding], *, mode: str | None, status: str | None, incomplete: bool, audited: bool,
            messages: list[str], expect: str | None, fail_on: str, profile: str | None = None,
            runtimes: tuple[str, ...] = ()) -> dict[str, Any]:
    top = max((SEVERITY_RANK[f["severity"]] for f in findings), default=-1)
    counts = {sev: sum(1 for f in findings if f["severity"] == sev) for sev in ("error", "warn", "info")}
    if not audited:
        state = "not_audited"
    elif incomplete:
        state = "incomplete"
    elif status == "none":
        state = "none"
    else:
        state = {2: "error", 1: "warn"}.get(top, "ok")
    return {
        "kind": "harness", "status": state, "mode": mode, "profile": profile, "runtimes": list(runtimes),
        "expect": expect, "fail_on": fail_on, "findings": findings, "summary": counts,
        "max_severity": {2: "error", 1: "warn", 0: "info"}.get(top),
        "audited": audited, "incomplete": incomplete, "messages": messages,
    }


def exit_code(report: dict[str, Any], threshold: str | None = None) -> int:
    """Exit code of a review report, copying `docaudit.exit_code` (SPEC 3.6).

    `none` is always 0; otherwise an incomplete or not-audited report is 2 before
    severity is compared, else 1 when the highest severity reaches the threshold.
    A `status: none` report has no findings (without `--expect`), so it is 0.
    `threshold` defaults to the report's own `fail_on`.
    """
    level = threshold if threshold is not None else report.get("fail_on", "none")
    if level == "none":
        return 0
    if report.get("audited") is False or report.get("incomplete"):
        return 2
    top = SEVERITY_RANK.get(report.get("max_severity") or "", -1)
    return int(top >= {"warn": 1, "error": 2}[level])


def review(path: str | os.PathLike[str], *, expect: str | None = None, fail_on: str | None = None) -> dict[str, Any]:
    """Read-only audit of one package's harness (SPEC 3.6). Returns the house envelope, never raises on input.

    `expect` (`core` or `stats`) asserts that a harness of that profile is present and
    defaults `fail_on` to `error`; otherwise `fail_on` defaults to `none`. Raises
    `ValueError` only for a bad `expect` or `fail_on` argument. Any unexpected internal
    failure becomes an `incomplete` report, never an exception.
    """
    if expect is not None and expect not in PROFILES:
        raise ValueError(f"unknown profile {expect!r} (expected one of {', '.join(PROFILES)})")
    if fail_on is not None and fail_on not in ("none", "warn", "error"):
        raise ValueError(f"unknown fail_on {fail_on!r}")
    level = fail_on or ("error" if expect else "none")
    try:
        report = _review(os.fspath(path), expect, level)
        # Advisory only. Keep badge findings out of harness severity and setup decisions.
        if report["audited"] and any(os.path.isfile(os.path.join(path, "README." + ext)) for ext in ("md", "qmd", "Rmd")):
            from . import badges
            try:
                report["badges"] = badges.audit(path, local=True)
            except Exception as exc:  # noqa: BLE001 - badge diagnostics never gate the harness
                report["messages"].append(f"Badge audit incomplete: {type(exc).__name__}")
            else:
                for item in report["badges"]["findings"]:
                    report["messages"].append(f"Badge advisory ({item['rule']}): {item['message']}")
        return report
    except Exception as exc:  # noqa: BLE001 - the contract is a report, never an exception
        return _report([], mode=None, status=None, incomplete=True, audited=True, expect=expect, fail_on=level,
                       messages=[f"internal error ({type(exc).__name__}); the audit did not finish"])


def _review(root: str, expect: str | None, level: str) -> dict[str, Any]:
    if not os.path.isdir(root):
        return _report([], mode=None, status=None, incomplete=False, audited=False, expect=expect, fail_on=level,
                       messages=["the path is not a readable directory; nothing was inspected"])
    rd = _Reader(root)
    F: list[Finding] = rd.findings
    messages: list[str] = []
    manifest = load_manifest()
    desc, desc_state = rd.read("DESCRIPTION")
    if desc_state == "absent":
        return _report([], mode=None, status=None, incomplete=False, audited=False, expect=expect, fail_on=level,
                       messages=["no DESCRIPTION file: not an R package, nothing was inspected"])
    package_slug: str | None = None
    if desc is not None:
        found = _DESC_PKG_RE.search(_normalize(desc))
        try:
            if found is None:
                raise ValueError("DESCRIPTION has no Package: field")
            package_slug = slug(found.group(1))
        except ValueError as exc:
            F.append(_rf("structural", "error", "DESCRIPTION", str(exc)))
    cfg, cfg_findings = read_harness_config(root)
    block_present = cfg is not None or any(f["id"] == "block-missing" for f in cfg_findings)
    for f in cfg_findings:
        if f["id"] == "config-unreadable":
            rd.incomplete = True
        F.append(f)

    files = _harness_files(rd)
    texts: dict[str, str] = {}
    for rel in files:
        text, _state = rd.read(rel)
        if text is not None:
            texts[rel] = text
    pointers: dict[str, str] = {}
    for rel in ("CLAUDE.md", "AGENTS.md"):
        text, _state = rd.read(rel)
        if text is not None:
            pointers[rel] = text
    alias = "AGENTS.md" in pointers and "CLAUDE.md" in pointers and rd.real_of("AGENTS.md") == rd.real_of("CLAUDE.md")

    header_seen = any(ln.strip().startswith(HEADER_PREFIX) for t in texts.values() for ln in t.split("\n"))
    region_signal = False
    for rel, text in pointers.items():
        region, err = parse_region(text)
        if region is not None or (err is not None and err["code"] != "missing"):
            region_signal = True
    recognized = [rel for rel in texts if _role_of(rel)]
    if block_present or header_seen or region_signal:
        mode = "headered"
    elif recognized:
        mode = "legacy"
    else:
        mode = "none"

    if mode == "none":
        if expect:
            F.append(_rf("block-missing", "error", CONFIG_FILE, f"--expect {expect}: no harness found"))
        messages.append("no harness found; the next step is `/rforge:harness:setup`")
        return _report(F, mode=None, status="none", incomplete=rd.incomplete, audited=True, messages=messages,
                       expect=expect, fail_on=level)

    # ---- resolve profile, runtimes and parameters
    inferred_runtimes = tuple(r for r in RUNTIMES if any(_runtime_of(p) == r for p in list(texts) + list(pointers)))
    inferred_profile = "stats" if any((_role_of(p) in ("oracle-qa", "oracle-check")) for p in texts) else "core"
    if cfg is None:
        cfg = HarnessConfig(profile=inferred_profile, runtimes=inferred_runtimes or RUNTIMES)
        if mode == "headered" and not block_present:
            F.append(_rf("block-missing", "error", CONFIG_FILE,
                         "the harness has headers or a pointer region but no `harness:` block in .rforge.yaml"))
    profile, runtimes = cfg.profile, cfg.runtimes
    legacy = mode == "legacy"
    expected: list[dict[str, Any]] = []
    if package_slug:
        expected = expected_paths(profile, runtimes, package_slug, workspace=cfg.workspace, plan_dir=cfg.plan_dir)
    by_path = {e["path"]: e for e in expected if e["kind"] in ("generated", "slot")}

    if legacy:
        F.append(_rf("block-missing", "info", CONFIG_FILE, "legacy-harness: no harness: block, headers or region markers"))
    if expect and (legacy or (block_present and cfg.profile != expect)):
        why = "a legacy harness" if legacy else f"profile {cfg.profile!r}"
        F.append(_rf("block-missing", "error", CONFIG_FILE, f"--expect {expect}: found {why}"))

    sev_h = "warn" if legacy else "error"  # severity of checks that are warn in legacy mode
    wrong_version = False

    # ---- structural, placeholder, home-path, runtime-block over every harness file
    if rd.isdir(".claude/commands") or rd.isdir(".agents/commands"):
        F.append(_rf("structural", "error", ".claude/commands", "a commands/ directory does not belong in the harness"))
    existing_names = {p.split("/")[-1][:-3] for p in texts if "/agents/" in p}
    existing_names |= {p.split("/")[2] for p in texts if p.endswith("/SKILL.md")}
    for rel, text in texts.items():
        fields = _frontmatter_fields(text)
        is_ref = "/references/" in rel
        if not is_ref:
            expected_name = rel.split("/")[-1][:-3] if "/agents/" in rel else rel.split("/")[2]
            if fields is None:
                F.append(_rf("structural", "error", rel, "missing or unclosed frontmatter"))
            else:
                for key in ("name", "description"):
                    if not fields.get(key):
                        F.append(_rf("structural", "error", rel, f"frontmatter has no {key}"))
                if fields.get("name") and fields["name"] != expected_name:
                    F.append(_rf("structural", "error", rel, f"name {fields['name']!r} does not match {expected_name!r}"))
            if _role_of(rel) == "orchestrator":
                for ref in dict.fromkeys(_REF_RE.findall(text)):
                    # only names under this package's slug are harness references (`pre-docs` is a stage name)
                    if package_slug and not ref.startswith(package_slug + "-"):
                        continue
                    if ref not in existing_names:
                        F.append(_rf("structural", "error", rel, f"references {ref!r}, which does not exist"))
        if find_placeholders(text):
            F.append(_rf("placeholder", "error", rel, f"unsubstituted placeholder {find_placeholders(text)[0]}"))
        if _HOME_RE.search(text):
            F.append(_rf("home-path", sev_h, rel, "an absolute home path"))
        for problem in check_runtime_blocks(text, _runtime_of(rel)):
            F.append(_rf("runtime-block", "error", rel, problem["message"]))
    regions: dict[str, Region] = {}
    malformed: set[str] = set()
    for rel, text in pointers.items():
        if alias and rel == "AGENTS.md":
            continue  # the same file as CLAUDE.md: read once
        region, err = parse_region(text)
        if err is not None:
            if err["code"] != "missing":
                malformed.add(rel)
                F.append(_rf("structural", "error", rel, f"pointer markers: {err['message']}"))
            continue
        assert region is not None
        regions[rel] = region
        outside = region_outside_table(region)
        if _HOME_RE.search(outside):
            F.append(_rf("home-path", sev_h, rel, "an absolute home path in the pointer region"))
        if find_placeholders(outside):
            F.append(_rf("placeholder", "error", rel, f"unsubstituted placeholder {find_placeholders(outside)[0]}"))
        for problem in check_runtime_blocks(outside, _runtime_of(rel)):
            F.append(_rf("runtime-block", "error", rel, problem["message"]))
    if "AGENTS.md" in pointers and len(pointers["AGENTS.md"].encode("utf-8")) > AGENTS_LIMIT:
        F.append(_rf("agents-size", "warn", "AGENTS.md", "larger than 24 KiB (Codex's default combined cap is 32 KiB)"))

    # ---- headered: ownership, artifacts, drift
    if not legacy:
        for entry in expected:
            if entry["kind"] in ("generated", "slot"):
                rel = entry["path"]
                if rel not in texts:
                    if rd.read(rel)[1] == "absent":
                        F.append(_rf("artifact-missing", "error", rel, "an expected harness file does not exist"))
                    continue
                header, err = parse_header(texts[rel])
                if err is not None:
                    F.append(_rf("header-invalid", "error", rel, f"{err['code']}: {err['message']}"))
                    continue
                assert header is not None
                if header.kind != entry["kind"]:
                    F.append(_rf("header-invalid", "error", rel, f"kind {header.kind!r}, expected {entry['kind']!r}"))
                elif header.template != entry["template"]:
                    F.append(_rf("header-invalid", "error", rel, f"template {header.template!r}, expected {entry['template']!r}"))
                else:
                    reasons = []
                    if header.kind == "generated" and header.body_sha256 != file_sha256(texts[rel]):
                        reasons.append("the file differs from its stored hash (hand edit)")
                    if header.kind == "generated" and header.version != int(manifest["template_version"]):
                        reasons.append(f"version {header.version} differs from the shipped version {manifest['template_version']}")
                    if reasons:
                        F.append(_rf("template-drift", "warn", rel, "; ".join(reasons)))
                    if _version_problem(header.version, manifest):
                        wrong_version = True
                        messages.append(f"{rel}: header version {header.version} is outside the supported range; {_MIGRATION}")
            elif entry["kind"] == "region":
                rel = entry["path"]
                if rel == "AGENTS.md" and alias:
                    continue
                if rel in malformed:
                    continue
                if rel not in regions:
                    if rel in pointers or rd.read(rel)[1] == "absent":
                        F.append(_rf("artifact-missing", "error", rel, "the pointer region does not exist"))
                    continue
                region = regions[rel]
                reasons = []
                if region.stored_sha256 != region_sha256(pointers[rel]):
                    reasons.append("the region differs from its stored hash (hand edit)")
                if region.version != int(manifest["template_version"]):
                    reasons.append(f"version {region.version} differs from the shipped version {manifest['template_version']}")
                if reasons:
                    F.append(_rf("template-drift", "warn", rel, "; ".join(reasons)))
                if _version_problem(region.version, manifest):
                    wrong_version = True
                    messages.append(f"{rel}: region version {region.version} is outside the supported range; {_MIGRATION}")
        for record in (e for e in expected if e["kind"] == "ignore"):
            missing = _ignore_missing(rd, record)
            if missing:
                F.append(_rf("ignore-entries", "warn", record["path"], "missing entries: " + ", ".join(missing)))
        expected_set = set(by_path)
        for rel, body in texts.items():
            if rel in expected_set:
                continue
            header, err = parse_header(body)
            if header is None and err is not None and err["code"] == "missing":
                F.append(_rf("foreign", "info", rel, "a file outside the harness manifest with no header; left alone"))
            elif header is not None:
                F.append(_rf("foreign", "info", rel, "a headered file outside the expected set (profile or runtime not requested)"))
    else:
        for rel in texts:
            if _role_of(rel) is None:
                F.append(_rf("foreign", "info", rel, "a file outside the harness roles with no header; left alone"))
        wanted = expected_paths("core", cfg.runtimes, package_slug or "pkg")
        for record in (e for e in wanted if e["kind"] == "ignore"):
            missing = _ignore_missing(rd, record)
            if missing:
                F.append(_rf("ignore-entries", "warn", record["path"], "missing entries: " + ", ".join(missing)))

    _review_pairs(texts, by_path, legacy, F)
    _review_contract(texts, regions, pointers, by_path, legacy, profile, package_slug, cfg, F)
    _review_slots(texts, by_path, legacy, F)
    if wrong_version:
        rd.incomplete = True
    return _report(F, mode=mode, status=None, incomplete=rd.incomplete, audited=True, messages=messages,
                   expect=expect, fail_on=level, profile=None if legacy else profile, runtimes=runtimes)


def _is_slot(rel: str, by_path: dict[str, dict[str, Any]], legacy: bool) -> bool:
    if rel in by_path:
        return by_path[rel]["kind"] == "slot"
    return _role_of(rel) in SLOT_ROLES


def _review_pairs(texts: dict[str, str], by_path: dict[str, dict[str, Any]], legacy: bool, F: list[Finding]) -> None:
    """`runtime-drift` (generated pairs) and `slot-drift` (slot pairs) between `.claude` and `.agents` skills."""
    for rel in sorted(texts):
        if not rel.startswith(".claude/skills/"):
            continue
        twin = ".agents/" + rel[len(".claude/"):]
        if twin not in texts:
            continue
        try:
            same = strip_blocks(texts[rel]) == strip_blocks(texts[twin])
        except ValueError:
            continue  # unbalanced blocks: `runtime-block` reports them
        if same:
            continue
        if _is_slot(rel, by_path, legacy):
            if not legacy:
                F.append(_rf("slot-drift", "warn", twin, f"differs from {rel} outside the allowed blocks"))
        else:
            F.append(_rf("runtime-drift", "warn" if legacy else "error", twin,
                         f"differs from {rel} outside the allowed blocks, the description and the header"))


def _review_contract(texts: dict[str, str], regions: dict[str, Region], pointers: dict[str, str],
                     by_path: dict[str, dict[str, Any]], legacy: bool, profile: str, package_slug: str | None,
                     cfg: HarnessConfig, F: list[Finding]) -> None:
    """`contract` (current manifest, or loose keywords for legacy) and `push-authority` (headered only)."""
    if legacy:
        for rel in sorted(texts):
            role = _role_of(rel)
            words = LEGACY_KEYWORDS.get(role or "")
            if not words or "/references/" in rel:
                continue
            low = texts[rel].lower()
            absent = [w for w in words if w not in low]
            if absent:
                F.append(_rf("contract", "warn", rel, "legacy keyword set: missing " + ", ".join(absent)))
        return
    if not package_slug:
        return
    for rel, entry in sorted(by_path.items()):
        if entry["kind"] != "generated" or rel not in texts:
            continue
        for problem in check_contract(texts[rel], entry["template"], profile, package_slug):
            F.append(_rf("contract", "error", rel, problem))
        if entry["template"] == "orchestrator":
            authority = cfg.push_authority[entry["runtime"]]
            rule = "Push rule: " + PUSH_RULES[authority].replace("{base_branch}", cfg.base_branch)
            hits = [ln for ln in _markdown_lines(texts[rel]) if ln == rule]
            if len(hits) != 1:
                F.append(_rf("push-authority", "error", rel,
                             f"the rendered push rule does not match harness.push_authority.{entry['runtime']}: {authority}"))
    seen: set[str] = set()
    for rel, region in sorted(regions.items()):
        real = rel
        if real in seen:
            continue
        seen.add(real)
        for problem in check_contract(region_outside_table(region), "pointer", profile, package_slug):
            F.append(_rf("contract", "error", rel, problem))


def _review_slots(texts: dict[str, str], by_path: dict[str, dict[str, Any]], legacy: bool, F: list[Finding]) -> None:
    """`slot-unfilled`: only slot paths are scanned (never the orchestrator)."""
    for rel in sorted(texts):
        if not _is_slot(rel, by_path, legacy) or "/references/" in rel:
            continue
        text = texts[rel]
        if SENTINEL in text:
            F.append(_rf("slot-unfilled", "warn", rel, f"still contains {SENTINEL}"))
        elif _role_of(rel) == "oracle-check" and not legacy and not _declared_check(text):
            F.append(_rf("slot-unfilled", "warn", rel, "declares no check under its `## Checks` heading"))


# ----- ecosystem mode (`review --eco`, SPEC 3.6) -----

ECO_MAX_DEPTH = 4
ECO_MAX_DIRS = 500


def discover_packages(root: str | os.PathLike[str]) -> tuple[list[str], list[str]]:
    """Bounded, containment-aware package discovery for `--eco`: `(package paths, diagnostics)`.

    Breadth-first from `root` (depth 0) to depth `ECO_MAX_DEPTH`, visiting at most
    `ECO_MAX_DIRS` directories. A directory holding a `DESCRIPTION` is a package and is not
    searched further. Directory symlinks are never followed and hidden directories are not
    eligible. Every unreadable directory, unreadable `DESCRIPTION`, skipped symlink and
    exhausted limit (a cap reached while eligible directories remain unvisited) is a
    diagnostic string; any diagnostic means the discovery is incomplete. An unreadable root
    returns no packages and one diagnostic. `lib.discovery` is not used: it drops unreadable
    items silently.
    """
    base = os.fspath(root)
    packages: list[str] = []
    notes: list[str] = []
    if not os.path.isdir(base):
        return [], [f"{base}: not a readable directory; nothing was discovered"]
    queue: deque[tuple[str, int]] = deque([(base, 0)])
    visited = 0
    while queue:
        if visited >= ECO_MAX_DIRS:
            notes.append(f"directory cap ({ECO_MAX_DIRS}) reached with {len(queue)} eligible "
                         f"directories unvisited; first: {os.path.relpath(queue[0][0], base)}")
            break
        here, depth = queue.popleft()
        visited += 1
        shown = os.path.relpath(here, base)
        try:
            entries = sorted(os.scandir(here), key=lambda e: e.name)
        except OSError as exc:
            notes.append(f"{shown}: directory not readable ({exc.strerror or 'I/O error'}); not searched")
            continue
        if any(e.name == "DESCRIPTION" for e in entries):
            desc_path = os.path.join(here, "DESCRIPTION")
            try:
                real_desc, real_here = os.path.realpath(desc_path), os.path.realpath(here)
                if os.path.commonpath([real_desc, real_here]) != real_here:
                    notes.append(f"{os.path.join(shown, 'DESCRIPTION')}: resolves outside the package; not followed")
                elif not stat.S_ISREG(os.stat(desc_path).st_mode):
                    notes.append(f"{os.path.join(shown, 'DESCRIPTION')}: DESCRIPTION is not a regular file; not read")
                else:
                    with open(desc_path, "rb") as handle:
                        handle.read(1)
            except OSError as exc:
                notes.append(f"{os.path.join(shown, 'DESCRIPTION')}: DESCRIPTION not readable "
                             f"({exc.strerror or 'I/O error'})")
            packages.append(here)
            continue
        children: list[str] = []
        for entry in entries:
            try:
                is_link, is_dir = entry.is_symlink(), entry.is_dir(follow_symlinks=False)
            except OSError:
                continue
            if is_link:
                if os.path.isdir(entry.path):
                    notes.append(f"{os.path.relpath(entry.path, base)}: directory symlink not followed")
                continue
            if is_dir and not entry.name.startswith("."):
                children.append(entry.path)
        if depth >= ECO_MAX_DEPTH:
            if children:
                notes.append(f"depth cap ({ECO_MAX_DEPTH}) reached at {shown} with {len(children)} "
                             "eligible subdirectories unsearched")
            continue
        queue.extend((child, depth + 1) for child in children)
    return packages, notes


def review_eco(root: str | os.PathLike[str], *, expect: str | None = None, fail_on: str | None = None) -> dict[str, Any]:
    """Review every package found under `root`; one envelope per package plus a summary (SPEC 3.6).

    The summary is `not_audited` when discovery found no package, `incomplete` when discovery
    recorded any diagnostic or any package review was incomplete, otherwise the worst package
    status. `exit_code` of the result is the worst of the packages and of the discovery.
    """
    if expect is not None and expect not in PROFILES:
        raise ValueError(f"unknown profile {expect!r} (expected one of {', '.join(PROFILES)})")
    if fail_on is not None and fail_on not in ("none", "warn", "error"):
        raise ValueError(f"unknown fail_on {fail_on!r}")
    level = fail_on or ("error" if expect else "none")
    base = os.fspath(root)
    paths, notes = discover_packages(base)
    rows: list[dict[str, Any]] = []
    for path in sorted(paths):
        rep = review(path, expect=expect, fail_on=level)
        rows.append({"package": os.path.relpath(path, base), "status": rep["status"], "mode": rep["mode"],
                     "errors": rep["summary"]["error"], "warns": rep["summary"]["warn"],
                     "infos": rep["summary"]["info"], "report": rep})
    audited = bool(rows)
    incomplete = audited and (bool(notes) or any(r["report"]["incomplete"] or not r["report"]["audited"] for r in rows))
    top = max((SEVERITY_RANK[r["report"]["max_severity"]] for r in rows if r["report"]["max_severity"]), default=-1)
    if not audited:
        state = "not_audited"
    elif incomplete:
        state = "incomplete"
    elif top < 0 and all(r["status"] == "none" for r in rows):
        state = "none"
    else:
        state = {2: "error", 1: "warn"}.get(top, "ok")
    messages = list(notes)
    if not audited and not notes:
        messages.append("no DESCRIPTION found under the root; nothing was inspected")
    return {
        "kind": "harness-eco", "status": state, "expect": expect, "fail_on": level, "root": base,
        "packages": rows, "diagnostics": notes, "summary": {
            "packages": len(rows), "errors": sum(r["errors"] for r in rows), "warns": sum(r["warns"] for r in rows),
            "infos": sum(r["infos"] for r in rows)},
        "max_severity": {2: "error", 1: "warn", 0: "info"}.get(top), "audited": audited, "incomplete": incomplete,
        "messages": messages,
    }


def format_eco_text(report: dict[str, Any]) -> str:
    """Summary table, diagnostics and per-package findings; ends `NOT AUDITED` or `INCOMPLETE` when applicable."""
    lines = [f"harness review --eco: status={report['status']}"]
    if report["packages"]:
        width = max(len("package"), *(len(r["package"]) for r in report["packages"]))
        lines.append(f"{'package':<{width}}  {'status':<11} {'errors':>6} {'warns':>5} {'infos':>5}")
        for r in report["packages"]:
            lines.append(f"{r['package']:<{width}}  {r['status']:<11} {r['errors']:>6} {r['warns']:>5} {r['infos']:>5}")
        for r in report["packages"]:
            for f in r["report"]["findings"]:
                lines.append(f"  {r['package']}: {f['severity']:<5} {f['id']:<16} {f['path']}  {f['message']}")
            for m in r["report"]["messages"]:
                lines.append(f"  {r['package']}: {m}")
    lines += report["messages"]
    if report["audited"] is False:
        lines.append("NOT AUDITED: nothing was looked at, so this is not a clean result")
    elif report["incomplete"]:
        lines.append("INCOMPLETE: discovery or a package review could not finish (see above); do not read this as clean")
    elif report["status"] == "none":
        lines.append("no harness found in any package")
    elif report["max_severity"] is None:
        lines.append("no findings")
    return "\n".join(lines)


# ───────────────────────── T12: setup plan builder (no writes) ─────────────────────────

SETUP_ACTIONS = ("CREATE", "UPDATE", "EDITED", "FOREIGN", "KEPT", "ORPHAN", "SKIP")
NEW_NEXT_ACTIONS = (
    "Next: 1. fill the slots (the `slot-unfilled` stubs of the risk-tier skill"
    " and, for `stats`, the oracle-check skill)",
    "Next: 2. review the `harness:` block of .rforge.yaml (profile, runtimes, commands, push_authority)",
    "Next: 3. commit the new harness files",
)


@dataclass(frozen=True)
class PlannedWrite:
    """One file the writer (phase B2) applies, computed once by `plan_setup`.

    `path` is relative to the package root, `data` the complete final bytes (UTF-8,
    LF in everything setup generates; untouched parts of an existing file are carried
    over byte for byte), `mode` the permission bits (the existing file's, else 0o644)
    and `original_sha256` the SHA-256 of the bytes read at plan time (None when the
    file was absent). The writer compares `original_sha256` with the file's bytes
    right before the rename and stops on a mismatch. The list rides in the plan
    envelope under the non-JSON key `_writes` (empty whenever there is a refusal).
    """

    path: str
    data: bytes
    mode: int
    original_sha256: str | None


def _row(action: str, path: str, kind: str, reason: str, diff: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {"action": action, "path": path, "kind": kind, "reason": reason}
    if diff is not None:
        row["diff"] = diff
    return row


def _redact_home(text: str) -> str:
    """Replace every home-path-like string with `<home>`: a report never repeats one (SPEC criterion 11)."""
    return _HOME_RE.sub(lambda m: "<home>/" if m.group(0) == "~/" else ("<home>\\" if m.group(0).endswith("\\") else "<home>"), text)


def _two_way_diff(rel: str, current: str, new: str) -> str:
    lines = difflib.unified_diff(
        _normalize(current).splitlines(keepends=True), _normalize(new).splitlines(keepends=True),
        fromfile=f"{rel} (current)", tofile=f"{rel} (new render)",
    )
    return _redact_home("".join(line if line.endswith("\n") else line + "\n" for line in lines))


def _added_text(old: str, new: str) -> str:
    """The lines of `new` that `old` does not carry (what setup adds or changes), for the final home-path scan."""
    a, b = old.splitlines(keepends=True), new.splitlines(keepends=True)
    out: list[str] = []
    for tag, _i1, _i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag in ("insert", "replace"):
            out += b[j1:j2]
    return "".join(out)


_TOP_KEY_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*[ \t]*:(?:[ \t\r]|$)")


def _block_append_problem(existing: str) -> str | None:
    """Why a top-level block mapping cannot simply be appended after `existing`, or None when it can.

    Conservative: every non-blank, non-comment line must be a plain `key:` entry at column 0 or an
    indented continuation of one (no tab indentation, no document markers, no flow or sequence at the top).
    """
    if existing.startswith("\ufeff"):
        return "the file starts with a byte-order mark"
    seen_key = False
    for number, line in enumerate(existing.split("\n"), 1):
        body = line.rstrip("\r")
        if body.strip() == "" or body.lstrip(" \t").startswith("#"):
            continue
        indent = body[: len(body) - len(body.lstrip(" \t"))]
        if "\t" in indent:
            return f"line {number} is indented with a tab"
        if indent:
            if not seen_key:
                return f"line {number} is indented before any top-level key"
            continue
        if _TOP_KEY_RE.match(body) is None:
            return f"line {number} is not a plain top-level `key:` entry (document marker, flow style, sequence, anchor or scalar)"
        seen_key = True
    return None


def _setup_envelope(status: str, *, plan: list[dict[str, Any]], refusals: list[Finding], messages: list[str],
                    profile: str | None, runtimes: tuple[str, ...], writes: list[PlannedWrite]) -> dict[str, Any]:
    return {
        "kind": "harness-setup", "status": status, "mode": "dry-run", "profile": profile,
        "runtimes": list(runtimes), "plan": plan, "refusals": refusals, "messages": messages,
        "summary": {action: sum(1 for r in plan if r["action"] == action) for action in SETUP_ACTIONS},
        "_writes": writes if not refusals else [],
    }


def _walk_target(root: str, rel: str, *, links: bool = True, pointer: bool = False) -> list[Finding]:
    """Containment of one target, by `lstat` from the package root down (no read, no write).

    Refuses a symlink anywhere on the path, a file with more than one hard link, a
    component that is not a directory, and a `realpath` outside the package.
    """
    out: list[Finding] = []
    hint = "; add the pointer region by hand to the real file" if pointer else ""
    parts = rel.split("/")
    current = root
    for index, part in enumerate(parts):
        current = os.path.join(current, part)
        last = index == len(parts) - 1
        try:
            st = os.lstat(current)
        except FileNotFoundError:
            return out
        except OSError as exc:
            return [*out, _rf("unreadable", "error", rel, f"could not be inspected: {exc.strerror or 'I/O error'}")]
        shown = "/".join(parts[: index + 1])
        if stat.S_ISLNK(st.st_mode):
            return [*out, _rf("symlink", "error", rel, f"`{shown}` is a symlink; setup does not read or write through symlinks{hint}")]
        if not last and not stat.S_ISDIR(st.st_mode):
            return [*out, _rf("structure", "error", rel, f"`{shown}` exists but is not a directory")]
        if last and stat.S_ISDIR(st.st_mode):
            return [*out, _rf("structure", "error", rel, f"`{shown}` is a directory where a file is expected")]
        if last and not stat.S_ISREG(st.st_mode) and not stat.S_ISDIR(st.st_mode):
            return [*out, _rf("non-regular-file", "error", rel, f"`{shown}` is not a regular file (a FIFO, socket or device); setup never opens it{hint}")]
        if last and links and stat.S_ISREG(st.st_mode) and st.st_nlink > 1:
            return [*out, _rf("hard-link", "error", rel, f"`{shown}` has {st.st_nlink} hard links; renaming over it would split them{hint}")]
    try:
        real, base = os.path.realpath(os.path.join(root, rel)), os.path.realpath(root)
        if os.path.commonpath([real, base]) != base:
            out.append(_rf("containment", "error", rel, "resolves outside the package"))
    except ValueError:
        out.append(_rf("containment", "error", rel, "resolves outside the package"))
    return out


def _block_text(cfg: HarnessConfig) -> str:
    def quote(value: str) -> str:
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'

    return "\n".join([
        "harness:",
        f"  profile: {cfg.profile}",
        f"  runtimes: [{', '.join(cfg.runtimes)}]",
        f"  base_branch: {cfg.base_branch}",
        f"  plan_dir: {cfg.plan_dir}",
        f"  workspace: {cfg.workspace}",
        "  commands:",
        f"    test: {quote(cfg.command_test)}",
        f"    check: {quote(cfg.command_check)}",
        f"    lint: {quote(cfg.command_lint)}",
        "  stale:",
        f"    code: [{', '.join(cfg.stale_code)}]",
        f"    ignore_roxygen_lines: {'true' if cfg.ignore_roxygen_lines else 'false'}",
        "  push_authority:",
        f"    claude: {cfg.push_claude}",
        f"    codex: {cfg.push_codex}",
    ]) + "\n"


def _append(existing: str, addition: str) -> str:
    """`addition` after `existing`: a newline if missing, one blank line between non-empty parts."""
    if existing == "":
        return addition
    head = existing if existing.endswith("\n") else existing + "\n"
    return head + "\n" + addition


_ATX_RE = re.compile(r"^ {0,3}#{1,6}[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")  # CommonMark: 0-3 leading spaces, optional closing run


def _has_legacy_heading(text: str) -> bool:
    """An ATX heading outside code fences and comments whose text contains `agent harness` (parsed, not grepped)."""
    for line in _markdown_lines(text):
        found = _ATX_RE.match(line)
        if found and "agent harness" in found.group(1).lower():
            return True
    return False


_GIT_ENV_DROP = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE")


def _git_env() -> dict[str, str]:
    env = {key: value for key, value in os.environ.items() if key not in _GIT_ENV_DROP}
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_ATTR_NOSYSTEM"] = "1"
    env["GIT_NO_LAZY_FETCH"] = "1"
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["LC_ALL"] = "C"
    return env


def _git_argv(root: str, *args: str) -> list[str]:
    """The hardened git command line: a repo's own config must not run commands (`core.fsmonitor`, hooks)."""
    return ["git", "-C", root, "--no-optional-locks", "-c", "core.fsmonitor=false", "-c", "core.hooksPath=",
            "-c", "diff.ignoreSubmodules=all", "-c", "status.submoduleSummary=false", *args]


def _git(root: str, *args: str, timeout: int = 30) -> "subprocess.CompletedProcess[str]":
    """Run git against an untrusted repository with repo-configured commands disabled."""
    return subprocess.run(_git_argv(root, *args), capture_output=True, text=True, timeout=timeout,
                          env=_git_env(), check=False)


_ALLOWED_CONFIG_KEYS = frozenset((
    "core.repositoryformatversion", "core.filemode", "core.bare", "core.logallrefupdates", "core.ignorecase",
    "core.precomposeunicode", "core.symlinks", "core.autocrlf", "core.eol", "core.safecrlf", "core.quotepath",
    "core.untrackedcache", "user.name", "user.email", "init.defaultbranch"))
_ALLOWED_CONFIG_RE = re.compile(
    r"^(?:branch\..+\.(?:remote|merge|rebase)|remote\..+\.(?:url|fetch|pushurl)|submodule\..+\.(?:active|url)"
    r"|(?:gc|pull|push|color|advice)\..+)$")
_TRUE_VALUES = ("true", "yes", "on", "1")


def _config_allowed(key: str, value: str) -> bool:
    low = key.lower()
    if low == "core.fsmonitor":
        return value == "false"
    if low == "extensions.worktreeconfig":
        return True  # handled by the caller: the worktree config is read and judged too
    return low in _ALLOWED_CONFIG_KEYS or _ALLOWED_CONFIG_RE.match(low) is not None


def _untrusted_config_keys(root: str) -> list[str] | None:
    """ALLOWLIST guard (fail closed). Offending repository-local and worktree config keys, `[]` when all are allowed,
    `["<no-git>"]` outside a repository, None when the config cannot be read.

    Runs only `git config`. System, global and command scopes are the user's own and trusted; every other key of the
    repository (local) or worktree scope that is not on the allowlist can make git run a command (filters, textconv,
    merge drivers, includes, promisor remotes, `insteadOf`, hooks paths, ...). Only key names are returned.
    """
    try:
        local = _git(root, "config", "--local", "--null", "--list")
    except (OSError, subprocess.SubprocessError):
        return None
    if local.returncode == 128 and "git repository" in local.stderr:
        return ["<no-git>"]
    if local.returncode not in (0, 1):
        return ["config (unreadable)"]
    worktree = False
    for entry in local.stdout.split("\0"):
        key, _sep, value = entry.partition("\n")
        if key.lower() == "extensions.worktreeconfig" and value.strip().lower() in _TRUE_VALUES:
            worktree = True
    try:
        full = _git(root, "config", "--list", "--null", "--show-scope")
    except (OSError, subprocess.SubprocessError):
        return None
    if full.returncode not in (0, 1):
        return ["config.worktree (unreadable)" if worktree else "config (unreadable)"]
    bad: list[str] = []
    tokens = full.stdout.split("\0")  # scope NUL key NL value NUL, repeated
    for scope, entry in zip(tokens[0::2], tokens[1::2]):
        key, _sep, value = entry.partition("\n")
        if scope in ("local", "worktree") and not _config_allowed(key, value):
            bad.append(key)
    return sorted(set(bad))


def _submodule_paths(root: str, rels: list[str]) -> list[str] | None:
    """Gitlink paths (mode 160000) that are, or contain, a harness target; None when `git ls-files` failed."""
    found: set[str] = set()
    seen: set[str] = set()
    for rel in rels:
        parts = rel.split("/")
        for depth in range(1, len(parts) + 1):
            sub = "/".join(parts[:depth])
            if sub in seen:
                continue
            seen.add(sub)
            run = _git(root, "ls-files", "-s", "--", sub)
            if run.returncode != 0:
                if "submodule" in run.stderr:  # a path inside a submodule
                    found.add(sub)
                    continue
                return None
            for line in run.stdout.splitlines():
                mode, _tab, name = line.partition("\t")
                if mode.startswith("160000") and (name == sub or sub.startswith(name + "/")):
                    found.add(name)
    return sorted(found)


def _has_git_entry(root: str) -> bool:
    """True when a `.git` entry (directory or file) exists at the package or any parent (os.path only, no git)."""
    here = os.path.realpath(root)
    while True:
        if os.path.lexists(os.path.join(here, ".git")):
            return True
        parent = os.path.dirname(here)
        if parent == here:
            return False
        here = parent


def _git_dirty(root: str, dests: list[str], rels: list[str]) -> tuple[str, set[str]]:
    """`(state, flagged)` for the destinations `dests` (every file setup would write) and `rels` (those that exist).

    state is `ok` (flagged = dirty or ignored-but-present among `rels`), `no-git` (confirmed: no `.git` entry anywhere
    above the package), `git-unavailable` (an entry exists but git could not report on it, or the checkout is bare),
    `untrusted` (flagged = offending config keys), `submodule` (flagged = gitlink paths), `tracked-deletion`
    (flagged = tracked destinations missing from the working tree) or `error`.
    """
    if not dests:
        return "ok", set()
    if not _has_git_entry(root):
        return "no-git", set()
    unsafe = _untrusted_config_keys(root)  # only `git config` runs before this guard passes
    if unsafe is None:
        return "error", set()
    if unsafe == ["<no-git>"]:
        return "git-unavailable", set()
    if unsafe:
        return "untrusted", set(unsafe)
    try:
        top = _git(root, "rev-parse", "--is-bare-repository", "--show-toplevel", "--show-prefix")
    except (OSError, subprocess.SubprocessError):
        return "git-unavailable", set()
    facts = top.stdout.split("\n")
    if top.returncode != 0 or len(facts) < 3 or facts[0].strip() != "false":
        return "git-unavailable", set()
    prefix = facts[2].strip()  # "" at the toplevel, else "pkgs/demo/"
    gitlinks = _submodule_paths(root, dests)
    if gitlinks is None:
        return "error", set()
    if gitlinks:
        return "submodule", set(gitlinks)
    creates = [rel for rel in dests if rel not in rels]
    if creates:
        try:
            tracked = _git(root, "ls-files", "-z", "--", *creates)
        except (OSError, subprocess.SubprocessError):
            return "error", set()
        if tracked.returncode != 0:
            return "error", set()
        missing = {name for name in tracked.stdout.split("\0") if name in creates and not os.path.lexists(os.path.join(root, name))}
        if missing:
            return "tracked-deletion", missing
    flagged: set[str] = set()
    if rels:
        try:
            run = _git(root, "-c", "core.quotepath=off", "status", "--porcelain", "-z",
                       "--ignored", "--untracked-files=all", "--ignore-submodules=all", "--", *rels, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return "error", set()
        if run.returncode != 0:
            return "error", set()
        entries = run.stdout.split("\0")
        index = 0
        while index < len(entries):
            entry = entries[index]
            index += 1
            if len(entry) < 4:
                continue
            code, name = entry[:2], entry[3:]
            if code[0] in "RC":
                index += 1  # the next field is the rename source
            # porcelain paths are relative to the repository root: make them package-relative
            if name.startswith(prefix):
                name = name[len(prefix):]
            elif name.endswith("/") and prefix.startswith(name):
                name = ""  # the whole package sits inside this (ignored or untracked) directory
            else:
                continue  # outside the package
            for rel in rels:
                if rel == name or (name.endswith("/") and rel.startswith(name)) or name == "":
                    flagged.add(rel)
    return "ok", flagged


def _git_is_toplevel(root: str) -> bool | None:
    try:
        top = _git(root, "rev-parse", "--show-toplevel")
    except (OSError, subprocess.SubprocessError):
        return None
    if top.returncode != 0:
        return None
    return os.path.realpath(top.stdout.strip()) == os.path.realpath(root)


def _write_rank(item: PlannedWrite) -> int:
    """Write order: `.rforge.yaml`, ignore files, everything else, then the pointer files (whose presence changes later plans)."""
    if item.path == CONFIG_FILE:
        return 0
    if item.path in (".gitignore", ".Rbuildignore"):
        return 1
    return 3 if item.path in ("CLAUDE.md", "AGENTS.md") else 2


def plan_setup(path: str | os.PathLike[str], *, profile: str | None = None, runtimes: Any = None,
               new: bool = False, adopt: str | None = None) -> dict[str, Any]:
    """Plan `setup` for one package without writing anything (SPEC 3.8 steps 1-4). Never raises.

    Returns `{kind: "harness-setup", status, mode, profile, runtimes, plan, refusals,
    messages, summary, _writes}`. `status` is `ok`, `refused` (exit 1), `incomplete` or
    `usage` (exit 2). Each `plan` row has `action` (`CREATE`, `UPDATE`, `EDITED`, `FOREIGN`,
    `KEPT`, `ORPHAN`, `SKIP`), `path`, `kind` (`generated`, `slot`, `region`, `ignore`,
    `config`, `other`), `reason`, and for `EDITED` a 2-way unified `diff` (current file
    against the new render). `refusals` are findings (`id`, `severity`, `path`,
    `message`); with any refusal `_writes` is empty. `_writes` lists `PlannedWrite`
    records the writer applies without recomputing; the JSON formatter drops it.

    Precedence (SPEC 3.4): an existing `harness:` block wins and a disagreeing
    `profile`/`runtimes` flag refuses; with no block the flags (default `core`, both
    runtimes) are used and the block is planned. `new` adds the three next actions to
    `messages`. `adopt` is a package-relative path of one foreign file to give a header.
    A dirty target (`git status --porcelain --ignored`) is refused only when setup
    would rewrite it with different bytes; files setup leaves alone (`EDITED`,
    `FOREIGN`, `KEPT`) never refuse for being dirty.
    """
    try:
        return _plan_setup(os.fspath(path), profile, runtimes, bool(new), adopt)
    except Exception as exc:  # noqa: BLE001 - the contract is an envelope, never an exception
        return _setup_envelope("incomplete", plan=[], refusals=[], profile=profile, runtimes=(), writes=[],
                               messages=[f"internal error ({type(exc).__name__}); no plan was produced"])


def _plan_setup(root: str, profile: str | None, runtimes_arg: Any, want_new: bool, adopt: str | None) -> dict[str, Any]:  # noqa: C901
    messages: list[str] = []

    def done(status: str, refusals: list[Finding], *, plan: list[dict[str, Any]] | None = None,
             cfg: HarnessConfig | None = None, writes: list[PlannedWrite] | None = None) -> dict[str, Any]:
        return _setup_envelope(status, plan=plan or [], refusals=refusals, messages=messages,
                               profile=cfg.profile if cfg else profile, runtimes=cfg.runtimes if cfg else (),
                               writes=writes or [])

    if profile is not None and profile not in PROFILES:
        return done("usage", [_rf("usage", "error", "", f"unknown profile {profile!r} (expected one of {', '.join(PROFILES)})")])
    wanted_runtimes: tuple[str, ...] = ()
    if runtimes_arg is not None:
        items = [r.strip() for r in runtimes_arg.split(",") if r.strip()] if isinstance(runtimes_arg, str) else list(runtimes_arg)
        try:
            wanted_runtimes = _check_selection(profile or "core", items)
        except ValueError as exc:
            return done("usage", [_rf("usage", "error", "", str(exc))])
    if not os.path.isdir(root):
        return done("refused", [_rf("not-a-package", "error", "", "the path is not a directory; nothing was planned")])

    # ---- step 2 (first part): containment of the two files read before anything else
    early = _walk_target(root, "DESCRIPTION", links=False) + _walk_target(root, CONFIG_FILE)
    if early:
        return done("refused", early)

    # ---- step 1: DESCRIPTION and .rforge.yaml
    try:
        with open(os.path.join(root, "DESCRIPTION"), "rb") as handle:
            desc = handle.read().decode("utf-8")
    except FileNotFoundError:
        return done("refused", [_rf("not-a-package", "error", "DESCRIPTION", "no DESCRIPTION file: not an R package; nothing was planned")])
    except (OSError, UnicodeDecodeError):
        return done("refused", [_rf("not-a-package", "error", "DESCRIPTION", "DESCRIPTION could not be read as UTF-8 text")])
    found = _DESC_PKG_RE.search(_normalize(desc))
    try:
        if found is None:
            raise ValueError("DESCRIPTION has no Package: field")
        package_slug = slug(found.group(1))
    except ValueError as exc:
        return done("refused", [_rf("slug", "error", "DESCRIPTION", str(exc))])

    cfg, cfg_findings = read_harness_config(root)
    if any(f["id"] == "config-unreadable" for f in cfg_findings):
        return done("incomplete", cfg_findings)
    if cfg_findings:
        messages.append("fix the `harness:` block of .rforge.yaml by hand, then run setup again")
        return done("refused", cfg_findings)
    block_exists = cfg is not None
    if cfg is not None:
        refusals: list[Finding] = []
        if profile is not None and profile != cfg.profile:
            refusals.append(_rf("flag-disagrees", "error", CONFIG_FILE,
                                f"--profile {profile} disagrees with the `harness:` block in .rforge.yaml (profile: {cfg.profile}); "
                                "edit the block by hand, then run setup again"))
        if wanted_runtimes and set(wanted_runtimes) != set(cfg.runtimes):
            refusals.append(_rf("flag-disagrees", "error", CONFIG_FILE,
                                f"--runtimes {','.join(wanted_runtimes)} disagrees with the `harness:` block in .rforge.yaml "
                                f"(runtimes: {', '.join(cfg.runtimes)}); edit the block by hand, then run setup again"))
        if refusals:
            return done("refused", refusals, cfg=cfg)
    else:
        cfg = HarnessConfig(profile=profile or "core", runtimes=wanted_runtimes or RUNTIMES)

    # ---- step 2: containment of every target, before any of them is read
    kwargs = {"workspace": cfg.workspace, "plan_dir": cfg.plan_dir}
    expected = expected_paths(cfg.profile, cfg.runtimes, package_slug, **kwargs)
    superset = expected_paths("stats", cfg.runtimes, package_slug, **kwargs)
    adopt_rel: str | None = None
    if adopt is not None:
        shown = adopt
        candidate = os.path.normpath(adopt)
        if os.path.isabs(candidate):
            for base in (root, os.path.realpath(root)):
                inside = os.path.relpath(candidate, base)
                if not inside.startswith(".."):
                    candidate = inside
                    break
        adopt_rel = candidate.replace(os.sep, "/")
        if os.path.isabs(candidate) or adopt_rel == ".." or adopt_rel.startswith("../"):
            return done("refused", [_rf("containment", "error", "", f"--adopt {shown!r} is outside the package")], cfg=cfg)
    pointers = {e["path"] for e in superset if e["kind"] == "region"}
    pre: list[Finding] = []
    for entry in superset:
        pre += _walk_target(root, entry["path"], pointer=entry["path"] in pointers)
    if adopt_rel is not None and adopt_rel not in {e["path"] for e in superset}:
        pre += _walk_target(root, adopt_rel)
    if pre:
        return done("refused", pre, cfg=cfg)

    # ---- step 3: render in memory
    try:
        rendered = render_harness(cfg.profile, cfg.runtimes, params_from_config(cfg, package_slug))
    except ValueError as exc:
        return done("refused", [_rf("render", "error", CONFIG_FILE, f"the harness could not be rendered: {exc}")], cfg=cfg)
    bad: list[Finding] = []
    for rel, text in rendered.items():
        if _HOME_RE.search(text):
            bad.append(_rf("home-path", "error", rel, "the render would contain an absolute home path (check the `harness:` block values)"))
        if find_placeholders(text):
            bad.append(_rf("placeholder", "error", rel, f"the render would contain an unsubstituted placeholder {find_placeholders(text)[0]}"))
    if bad:
        return done("refused", bad, cfg=cfg)

    manifest = load_manifest()
    rd = _Reader(root)
    plan: list[dict[str, Any]] = []
    refusals = []
    writes: list[PlannedWrite] = []
    incomplete = False
    rows_by_path: dict[str, dict[str, Any]] = {}
    current_text: dict[str, str | None] = {}

    def load(rel: str) -> str | None:
        nonlocal incomplete
        if rel in current_text:
            return current_text[rel]
        text, state = rd.read(rel)
        if state == "bad":
            incomplete = True
            refusals.append(_rf("unreadable", "error", rel, "could not be read as UTF-8 text inside the package"))
        current_text[rel] = text
        return text

    def add(row: dict[str, Any], new_text: str | None = None) -> None:
        plan.append(row)
        rows_by_path[row["path"]] = row
        if new_text is not None:
            original = current_text.get(row["path"])
            full = os.path.join(root, row["path"])
            mode = (os.stat(full).st_mode & 0o777) if original is not None else 0o644
            digest = hashlib.sha256(original.encode("utf-8")).hexdigest() if original is not None else None
            writes.append(PlannedWrite(row["path"], new_text.encode("utf-8"), mode, digest))

    # .rforge.yaml block
    if block_exists:
        add(_row("SKIP", CONFIG_FILE, "config", "the existing harness: block is kept; it is never rewritten"))
    else:
        existing = load(CONFIG_FILE)
        block = _block_text(cfg)
        if existing is None:
            add(_row("CREATE", CONFIG_FILE, "config", "create the harness: block with the defaults"), block)
        else:
            merged = _append(existing, block)
            again, problems = parse_harness_block(merged)
            why = _block_append_problem(existing)
            if why is not None or problems or again != cfg:
                refusals.append(_rf("config-append", "error", CONFIG_FILE,
                                    "the harness: block cannot be appended to .rforge.yaml safely"
                                    + (f" ({why})" if why else "") + "; add this block by hand:\n" + block.rstrip("\n")))
            else:
                add(_row("UPDATE", CONFIG_FILE, "config", "append the harness: block; every other key is untouched"), merged)

    by_path = {e["path"]: e for e in expected if e["kind"] in ("generated", "slot")}
    for entry in expected:
        kind, rel = entry["kind"], entry["path"]
        if kind == "ignore":
            continue
        new = rendered[rel]
        text = load(rel)
        if kind == "region":
            _plan_region(rel, entry, new, text, manifest, refusals, add)
            continue
        if text is None:
            add(_row("CREATE", rel, kind, "does not exist"), new)
            continue
        header, err = parse_header(text)
        if err is not None:
            if err["code"] == "missing":
                reason = "a file without a header at an expected path; left alone (`--adopt` can add a header if it equals the render)"
            else:
                reason = f"the header is invalid ({err['code']}: {err['message']}); left alone"
            add(_row("FOREIGN", rel, kind, reason))
        elif header.kind != kind or header.template != entry["template"]:
            add(_row("FOREIGN", rel, kind, f"the header (kind {header.kind}, template {header.template}) is not the expected one; left alone"))
        elif kind == "slot":
            add(_row("KEPT", rel, kind, "an existing slot is never overwritten"))
        elif _version_problem(header.version, manifest):
            add(_row("FOREIGN", rel, kind, f"header version {header.version} is outside the supported range; {_MIGRATION}"))
        elif text == new:
            add(_row("SKIP", rel, kind, "identical to the render"))
        elif header.body_sha256 == file_sha256(text):
            add(_row("UPDATE", rel, kind, "the stored hash matches (no hand edit); the template changed"), new)
        else:
            add(_row("EDITED", rel, kind, "hand edit: the stored hash does not match; left alone (delete the file to render it again)",
                     _two_way_diff(rel, text, new)))

    for entry in (e for e in expected if e["kind"] == "ignore"):
        rel = entry["path"]
        text = load(rel)
        lines = {ln.strip() for ln in _normalize(text or "").split("\n")}
        wanted_lines = list(entry["entries"])
        if "optional_entries" in entry and not os.path.lexists(os.path.join(root, "AGENTS.md")):
            wanted_lines += entry["optional_entries"]
        missing = []
        for value in wanted_lines:
            accepted = {value, value.rstrip("/"), "/" + value} if rel == ".gitignore" else {value}
            if not lines & accepted:
                missing.append(value)
        if text is None:
            add(_row("CREATE", rel, "ignore", f"does not exist; {len(missing)} line(s)"), "\n".join(missing) + "\n")
        elif missing:
            add(_row("UPDATE", rel, "ignore", f"add {len(missing)} missing line(s): {', '.join(missing)}"),
                _append_lines(text, missing))
        else:
            add(_row("SKIP", rel, "ignore", "all lines present"))

    # files in the harness paths that are not requested: ORPHAN (headered) or FOREIGN
    requested = {e["path"] for e in expected}
    in_superset = {e["path"] for e in superset}
    for rel in _harness_files(rd):
        if rel in requested:
            continue
        if os.path.islink(os.path.join(root, rel)):
            add(_row("FOREIGN", rel, "other", "a symlink outside the manifest; not read, left alone"))
            continue
        text = load(rel)
        if text is None:
            continue
        header, _err = parse_header(text)
        if header is not None:
            why = "a profile no longer requested by the harness: block" if rel in in_superset else "outside the requested profile and runtimes"
            add(_row("ORPHAN", rel, header.kind, f"a headered file of {why}; left alone"))
        else:
            add(_row("FOREIGN", rel, "other", "a file outside the manifest with no header; left alone"))

    # ---- step 6: --adopt (one file)
    if adopt_rel is not None:
        _plan_adopt(adopt_rel, by_path, rendered, rows_by_path, load, refusals, writes, root)

    # ---- the final payloads: setup's own added bytes may not carry a home path (SPEC criterion 11)
    for item in writes:
        if _HOME_RE.search(_added_text(current_text.get(item.path) or "", item.data.decode("utf-8", "replace"))):
            refusals.append(_rf("home-path", "error", item.path, "what setup would add contains an absolute home path"))
    # a package with a missing prerequisite writes ignore files first, so an interrupted run converges to the same bytes
    writes.sort(key=_write_rank)

    # ---- the dirtiness, gitlink and tracked-deletion checks on every destination
    dests = [w.path for w in writes]
    rewrite = [w.path for w in writes if w.original_sha256 is not None]
    state, flagged = _git_dirty(root, dests, rewrite)
    if state == "no-git":
        messages.append("not a git repository: the uncommitted-change check was skipped")
    elif state == "git-unavailable":
        refusals.append(_rf("git-unavailable", "error", "",
                            "a git repository is present but git could not report on it (it failed, timed out or the "
                            "checkout is bare); the uncommitted-change check was not performed, so nothing is written; "
                            "repair the repository or run setup from a normal checkout"))
    elif state == "tracked-deletion":
        for path in sorted(flagged):
            refusals.append(_rf("tracked-deletion", "error", path,
                                f"`{path}` is tracked by git but missing from the working tree (deleted locally); setup "
                                "will not silently recreate it; restore it with git or commit the deletion first"))
    elif state == "untrusted":
        keys = sorted(flagged)
        shown = ", ".join(f"`{k}`" for k in keys[:5]) + (f" and {len(keys) - 5} more" if len(keys) > 5 else "")
        refusals.append(_rf("untrusted-git-config", "error", "",
                            f"the repository config has keys setup does not trust ({shown}), and some can make git run "
                            "a command; inspect the repository config, remove the key, or run setup from a trusted "
                            "checkout (Git LFS repos use filter.lfs and are refused in v1)"))
    elif state == "submodule":
        for path in sorted(flagged):
            refusals.append(_rf("untrusted-git-config", "error", path,
                                f"`{path}` is a submodule (gitlink); setup does not write into a submodule, because its "
                                "own git config is never read; run setup inside the submodule from a trusted checkout"))
    elif state == "error":
        incomplete = True
        refusals.append(_rf("git-status", "error", "", "git status could not be read; the uncommitted-change check did not finish"))
    else:
        for rel in sorted(flagged):
            refusals.append(_rf("dirty-target", "error", rel,
                                "has uncommitted changes (or is git-ignored) and differs from the bytes setup would write; "
                                "commit or stash it first"))
        if _has_git_entry(root) and _git_is_toplevel(root) is False:
            messages.append("warning: the package is not the git toplevel; Claude Code and Codex discover harness files "
                            "from the working directory up to the repository root")
    if want_new:
        messages.extend(NEW_NEXT_ACTIONS)
    messages.append("dry run: nothing was written")
    status = "incomplete" if incomplete else ("refused" if refusals else "ok")
    return done(status, refusals, plan=plan, cfg=cfg, writes=writes)


def _append_lines(text: str, lines: list[str]) -> str:
    head = text if text == "" or text.endswith("\n") else text + "\n"
    return head + "\n".join(lines) + "\n"


def _plan_region(rel: str, entry: dict[str, Any], new: str, text: str | None, manifest: dict[str, Any],
                 refusals: list[Finding], add: Any) -> None:
    """Row for one pointer file (`CLAUDE.md`/`AGENTS.md`): SPEC 3.2 region rules."""
    new_region, _e = parse_region(new)
    assert new_region is not None
    new_slice = new[new_region.start : new_region.end]
    if text is None:
        add(_row("CREATE", rel, "region", "does not exist; the file holds the pointer region only"), new_slice + "\n")
        return
    region, err = parse_region(text)
    if err is not None and err["code"] != "missing":
        refusals.append(_rf("pointer-markers", "error", rel, f"malformed pointer markers ({err['message']}); fix them by hand"))
        return
    if region is None:
        if _has_legacy_heading(text):
            add(_row("FOREIGN", rel, "region", "(legacy pointer section) an `Agent harness` heading exists; left alone"))
        else:
            add(_row("UPDATE", rel, "region", "append the pointer region at the end of the file"), _append(text, new_slice + "\n"))
        return
    if region.template != entry["template"]:
        add(_row("FOREIGN", rel, "region", f"the region's template is {region.template!r}, not {entry['template']!r}; left alone"))
        return
    if _version_problem(region.version, manifest):
        add(_row("FOREIGN", rel, "region", f"region version {region.version} is outside the supported range; {_MIGRATION}"))
        return
    if region.stored_sha256 != region_sha256(text):
        add(_row("EDITED", rel, "region", "hand edit: the region hash does not match; left alone (delete the region to render it again)",
                 _two_way_diff(rel, region.text, new_slice)))
        return
    lines = new_slice.split("\n")
    first = new_region.table_begin_line - new_region.begin_line
    last = new_region.table_end_line - new_region.begin_line
    rebuilt = "\n".join(lines[: first + 1]) + "\n" + region.table_interior + "\n".join(lines[last:])
    candidate = text[: region.start] + rebuilt + text[region.end :]
    again, problem = parse_region(candidate)
    if problem is not None or again is None or again.stored_sha256 != region_sha256(candidate) \
            or again.table_interior != region.table_interior:
        refusals.append(_rf("internal", "error", rel, "the rewritten region did not verify; add it by hand"))
        return
    if candidate == text:
        add(_row("SKIP", rel, "region", "identical to the render (table interior kept)"))
    else:
        add(_row("UPDATE", rel, "region", "the stored hash matches; rewrite the region, table interior kept byte for byte"), candidate)


def _plan_adopt(rel: str, by_path: dict[str, dict[str, Any]], rendered: dict[str, str], rows_by_path: dict[str, dict[str, Any]],
                load: Any, refusals: list[Finding], writes: list[PlannedWrite], root: str) -> None:
    """`--adopt FILE`: header a foreign file only when its content equals the render (ignoring the header)."""
    def refuse(message: str) -> None:
        refusals.append(_rf("adopt", "error", rel, message))

    if rel not in by_path:
        refuse("--adopt applies to one generated or slot file of this profile and runtimes; this path is not one")
        return
    text = load(rel)
    if text is None:
        refuse("the file does not exist; nothing to adopt")
        return
    header, err = parse_header(text)
    if header is not None or err is None or err["code"] != "missing":
        refuse("the file already has a header or an invalid one; --adopt only adds a header to a header-less file")
        return
    new = rendered[rel]
    head, _e = parse_header(new)
    assert head is not None
    body = new.split("\n")
    del body[head.line]
    if _normalize(text) == "\n".join(body) and text != "\n".join(body):
        refuse("the file's line endings differ from the render (CRLF or CR); setup writes LF only, so it will not "
               "rewrite them; convert the file to LF, then adopt it")
        return
    if _normalize(text) != "\n".join(body):
        shown = _two_way_diff(rel, _normalize(text), "\n".join(body)).rstrip("\n").split("\n")  # already redacted
        changed = sum(1 for ln in shown if ln[:1] in "+-" and not ln.startswith(("+++", "---")))
        refuse(f"the content differs from the template render (ignoring the header) in {changed} line(s); not adopted\n"
               + "\n".join(shown[:24]) + ("\n..." if len(shown) > 24 else ""))
        return
    row = rows_by_path[rel]
    row.update(action="UPDATE", reason="adopt: add the generated header (the content equals the template render)")
    row.pop("diff", None)
    mode = os.stat(os.path.join(root, rel)).st_mode & 0o777
    writes.append(PlannedWrite(rel, new.encode("utf-8"), mode, hashlib.sha256(text.encode("utf-8")).hexdigest()))


def setup_exit_code(plan: dict[str, Any]) -> int:
    """0 plan produced, 1 refusals present, 2 usage or incomplete."""
    if plan.get("status") in ("usage", "incomplete", "partial"):
        return 2
    return 1 if plan.get("refusals") else 0


def format_setup_text(plan: dict[str, Any]) -> str:
    """Text rendering of a setup plan: one line per row, diffs under `EDITED`, refusals, messages."""
    head = f"harness setup: status={plan['status']}"
    if plan.get("profile"):
        head += f" profile={plan['profile']} runtimes={','.join(plan['runtimes'])}"
    lines = [head]
    for row in plan["plan"]:
        lines.append(f"{row['action']:<7} {row['kind']:<9} {row['path']}  {row['reason']}")
        if row.get("diff"):
            lines += ["    " + ln for ln in row["diff"].rstrip("\n").split("\n")]
    for refusal in plan["refusals"]:
        where = f" {refusal['path']}" if refusal["path"] else ""
        lines.append(f"REFUSED {refusal['id']}{where}  {refusal['message']}")
    lines += plan["messages"]
    if plan["plan"]:
        counts = ", ".join(f"{n} {a}" for a, n in plan["summary"].items() if n)
        lines.append(f"summary: {counts}")
    if plan["status"] == "refused":
        lines.append("REFUSED: nothing was written and nothing would be written until the refusals are resolved")
    elif plan["status"] == "incomplete":
        lines.append("INCOMPLETE: the plan could not be completed (see above); do not read it as clean")
    return "\n".join(lines)



# ───────────────────────── T13/T14: writer, `--write`, `--new`, `--adopt` ─────────────────────────

_DRY_RUN_MESSAGE = "dry run: nothing was written"


def _has_harness(path: str) -> bool:
    """True when `review` finds any harness (block, headers, region markers or legacy files) in the package."""
    return review(path).get("status") != "none"


def _checked_plan(path: str | os.PathLike[str], *, profile: str | None, runtimes: Any, new: bool,
                  adopt: str | None) -> dict[str, Any]:
    """`plan_setup` plus the `--new` rule: accepted only on a package without a harness (SPEC 3.8 step 4)."""
    plan = plan_setup(path, profile=profile, runtimes=runtimes, new=new, adopt=adopt)
    if new and plan["status"] == "ok" and _has_harness(os.fspath(path)):
        plan = dict(plan)
        plan.update(status="refused", _writes=[], messages=[m for m in plan["messages"] if not m.startswith("Next:")],
                    refusals=[_rf("new-on-harness", "error", "",
                                  "--new is for a package without a harness, and this one already has one; "
                                  "run setup without --new to update it")])
    return plan


def _verify_before_replace(root: str, item: PlannedWrite) -> str | None:
    """Why `item` must not be written now, or None: containment again, then the plan-time bytes against the current ones."""
    found = _walk_target(root, item.path, pointer=item.path in ("CLAUDE.md", "AGENTS.md"))
    if found:
        return found[0]["message"]
    full = os.path.join(root, item.path)
    if item.original_sha256 is None:
        return "appeared after the plan was made" if os.path.lexists(full) else None
    try:
        with open(full, "rb") as handle:
            current = hashlib.sha256(handle.read()).hexdigest()
    except OSError as exc:
        return f"could not be read again: {exc.strerror or 'I/O error'}"
    return None if current == item.original_sha256 else "changed after the plan was made"


def _replace_file(root: str, item: PlannedWrite) -> None:
    """Write `item.data` through a temp file in the same directory and `os.replace`; the temp file never survives a failure."""
    full = os.path.join(root, item.path)
    parent = os.path.dirname(full)
    os.makedirs(parent, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".rforge-setup-", suffix=".tmp", dir=parent)
    try:
        try:
            os.fchmod(fd, item.mode)
            with os.fdopen(fd, "wb") as handle:
                handle.write(item.data)
                handle.flush()
                os.fsync(handle.fileno())
        except BaseException:
            try:
                os.close(fd)
            except OSError:
                pass
            raise
        os.replace(temp, full)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def apply_setup(path: str | os.PathLike[str], *, profile: str | None = None, runtimes: Any = None,
                new: bool = False, adopt: str | None = None, _before_replace: Any = None) -> dict[str, Any]:
    """Plan and apply `setup` (SPEC 3.8 steps 5-7). Never raises.

    Returns the plan envelope with `mode: "write"`, `written` and `not_written` (paths) and
    `review` (the `review` report of the result, `None` unless every planned file was written).
    A plan that is not `ok`, or that has a refusal, writes nothing and keeps its status. Files are
    applied in plan order; right before each one the containment check is repeated and the file's
    current bytes are compared with the plan-time digest. A mismatch or an OS error stops the run:
    nothing further is replaced, nothing is deleted, no backup is made, and the status is
    `partial` (some files written) or `incomplete` (none). A rerun converges, because written files
    are then `SKIP`. `_before_replace(rel)` is a test seam called before the check of each file.
    """
    plan = _checked_plan(path, profile=profile, runtimes=runtimes, new=new, adopt=adopt)
    plan["mode"] = "write"
    plan["written"], plan["not_written"], plan["review"] = [], [], None
    plan["messages"] = [m for m in plan["messages"] if m != _DRY_RUN_MESSAGE]
    if plan["status"] != "ok" or plan["refusals"]:
        plan["messages"].append("nothing was written")
        return plan
    root = os.fspath(path)
    writes: list[PlannedWrite] = list(plan["_writes"])
    written: list[str] = []
    for index, item in enumerate(writes):
        why: str | None = None
        try:
            if _before_replace is not None:
                _before_replace(item.path)
            why = _verify_before_replace(root, item)
            if why is None:
                _replace_file(root, item)
                written.append(item.path)
        except OSError as exc:
            why = f"could not be written: {exc.strerror or 'I/O error'}"
        if why is not None:
            not_written = [w.path for w in writes[index:]]
            plan.update(status="partial" if written else "incomplete", written=written, not_written=not_written)
            plan["messages"] = [m for m in plan["messages"] if not m.startswith("Next:")]
            plan["messages"].append(f"STOPPED at {item.path}: {why}")
            plan["messages"].append("written: " + (", ".join(written) if written else "nothing"))
            plan["messages"].append("not written: " + ", ".join(not_written))
            plan["messages"].append("nothing was deleted and no backup was made; fix the cause and run setup --write again")
            return plan
    plan["written"] = written
    plan["messages"].append(f"wrote {len(written)} file(s)" if written else "nothing to write: every file is already current")
    plan["review"] = review(root)
    return plan


def write_exit_code(result: dict[str, Any]) -> int:
    """0 applied and the review has no error finding, 1 refusal or a review error, 2 partial, incomplete or usage."""
    code = setup_exit_code(result)
    if code:
        return code
    report = result.get("review")
    if report is not None and (report.get("incomplete") or report.get("audited") is False):
        return 2
    if report is not None and any(f["severity"] == "error" for f in report["findings"]):
        return 1
    return 0


def format_write_text(result: dict[str, Any]) -> str:
    """Text of an applied setup: the plan rows, what was written, and the review findings."""
    lines = format_setup_text(result).split("\n")
    if result["written"]:
        lines.append("written: " + ", ".join(result["written"]))
    report = result.get("review")
    if report is not None:
        lines.append("review after writing:")
        lines += ["  " + ln for ln in format_text(report).split("\n")]
    return "\n".join(lines)


# ----- formatters and CLI -----


def format_json(report: dict[str, Any]) -> str:
    """JSON text of a report or plan; keys starting with an underscore (`_writes`) are internal and dropped."""
    return json.dumps({k: v for k, v in report.items() if not k.startswith("_")}, indent=2)


def format_text(report: dict[str, Any]) -> str:
    """Text report; ends `NOT AUDITED` or `INCOMPLETE` when applicable, never `no findings` then."""
    lines = [f"harness review: status={report['status']}" + (f" mode={report['mode']}" if report["mode"] else "")]
    for f in report["findings"]:
        lines.append(f"{f['severity']:<5} {f['id']:<16} {f['path']}  {f['message']}")
    lines += report["messages"]
    if report["audited"] is False:
        lines.append("NOT AUDITED: nothing was looked at, so this is not a clean result")
    elif report["incomplete"]:
        lines.append("INCOMPLETE: part of the harness could not be audited (see above); "
                     + ("the findings listed are a lower bound" if report["findings"] else "do not read this as clean"))
    elif report["status"] == "none":
        lines.append("no harness found")
    elif not report["findings"]:
        lines.append("no findings")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m lib.harness", description="Review the agent harness of an R package.")
    sub = ap.add_subparsers(dest="command", required=True)
    rv = sub.add_parser("review", help="read-only audit of a package's harness")
    rv.add_argument("path", nargs="?", default=".")
    rv.add_argument("--format", choices=["text", "json"], default="text")
    rv.add_argument("--fail-on", choices=["none", "warn", "error"], default=None)
    rv.add_argument("--expect", choices=list(PROFILES), default=None)
    rv.add_argument("--eco", action="store_true", help="review every package found under the path")
    st = sub.add_parser("setup", help="plan (dry run) the harness files of a package")
    st.add_argument("path", nargs="?", default=".")
    st.add_argument("--profile", choices=list(PROFILES), default=None)
    st.add_argument("--runtimes", default=None, help="comma-separated: claude,codex")
    st.add_argument("--new", action="store_true", help="a new harness: profile core, print the next actions")
    st.add_argument("--adopt", metavar="FILE", default=None, help="add a header to one foreign file that equals a render")
    st.add_argument("--write", action="store_true", help="apply the plan (the default is a dry run)")
    st.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    if args.command == "setup":
        if args.write:
            result = apply_setup(args.path, profile=args.profile, runtimes=args.runtimes, new=args.new, adopt=args.adopt)
            print(format_json(result) if args.format == "json" else format_write_text(result))
            return write_exit_code(result)
        plan = _checked_plan(args.path, profile=args.profile, runtimes=args.runtimes, new=args.new, adopt=args.adopt)
        print(format_json(plan) if args.format == "json" else format_setup_text(plan))
        return setup_exit_code(plan)
    if args.eco:
        eco = review_eco(args.path, expect=args.expect, fail_on=args.fail_on)
        print(format_json(eco) if args.format == "json" else format_eco_text(eco))
        return exit_code(eco)
    report = review(args.path, expect=args.expect, fail_on=args.fail_on)
    print(format_json(report) if args.format == "json" else format_text(report))
    return exit_code(report)


if __name__ == "__main__":
    sys.exit(main())
