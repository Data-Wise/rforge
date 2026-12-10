"""
Agent-harness support for R packages (pure functions, stdlib only, no R).

Backs `/rforge:harness:review` and `/rforge:harness:setup`. The contract is
`SPEC-r-package-harness-2026-12-06.md` (revision 4); this module holds the pure
building blocks that both commands share:

- **Config reader** (SPEC 3.4) -- `parse_harness_block()` / `read_harness_config()`
  read the `harness:` block of `.rforge.yaml` with a strict YAML subset and
  return a frozen `HarnessConfig`. Every unsupported construct is reported as a
  `block-missing` finding naming the field; nothing is silently skipped.

Every function that reads input returns findings (dicts with `id`, `severity`,
`path`, `message`) instead of raising. Findings never contain absolute paths.

Usage (Python API):
    from lib import harness
    cfg, findings = harness.read_harness_config("path/to/pkg")
    if cfg is None and findings:
        print(findings[0]["message"])
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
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
