"""Tests for the pure renderer, header/region hash and normalizer in lib/harness.py (T2).

Rows R1-R13 of PLAN-r-package-harness-2026-12-06.md, plus byte fixtures (BOM, CRLF,
missing final newline, duplicate header, header position without frontmatter, a
region with CRLF / trailing whitespace on the end line / a padded table).

Rows that name review or setup findings (`template-drift`, `runtime-block`,
`structural`, `header-invalid`, `EDITED`) are tested here at the pure-function level
only: whether the hash matches, whether the parser returns a structured error. The
finding wrapper itself belongs to the review task.

Each planted defect is paired with a clean-input assertion in the same test.
"""

from __future__ import annotations

import re

import pytest

from lib import harness

ZERO = "0" * 64

AGENT_BODY = """\
---
name: pkg-gates
description: Run the gates for pkg.
  Second description line.
---
# Gates

Shared sentence one.

Shared sentence two.
"""

TOOLS_BODY = """\
# Tools

Use the commands from `.rforge.yaml`.
"""

TEMPLATE = """\
---
name: {{rforge:slug}}-gates
description: >-
  Long description
  across lines.
---
# Gates

Shared text.

<!-- claude-only:start -->
Claude text.
<!-- claude-only:end -->

<!-- codex-only:start -->
Codex text.
<!-- codex-only:end -->

More shared text.
"""


def _generated(body: str = AGENT_BODY, template: str = "gates-agent", version: int = 1) -> str:
    return harness.with_header(body, "generated", template, version)


def _verifies(text: str) -> bool:
    header, error = harness.parse_header(text)
    assert error is None, error
    return header.body_sha256 == harness.file_sha256(text)


def _header_line(text: str) -> str:
    return next(ln for ln in text.split("\n") if ln.startswith("<!-- rforge-harness: "))


# ───────────────────────── headers: write and parse ─────────────────────────


def test_generated_header_sits_after_the_closing_frontmatter_rule():
    text = _generated()
    lines = text.split("\n")
    assert lines[:5] == AGENT_BODY.split("\n")[:5]
    assert re.fullmatch(
        r"<!-- rforge-harness: kind=generated template=gates-agent version=1 body-sha256=[0-9a-f]{64} -->",
        lines[5],
    )
    assert lines[6:] == AGENT_BODY.split("\n")[5:]
    header, error = harness.parse_header(text)
    assert error is None
    assert (header.kind, header.template, header.version, header.line) == ("generated", "gates-agent", 1, 5)
    assert _verifies(text)
    assert harness.file_sha256(text) != ZERO


def test_header_is_line_one_for_a_file_without_frontmatter():
    text = _generated(TOOLS_BODY, "tools-reference")
    assert text.split("\n")[0].startswith("<!-- rforge-harness: kind=generated ")
    header, error = harness.parse_header(text)
    assert error is None and header.line == 0
    assert _verifies(text)


def test_slot_header_has_no_hash():
    text = harness.with_header(AGENT_BODY, "slot", "risk-tier-skill", 1)
    line = _header_line(text)
    assert line == "<!-- rforge-harness: kind=slot template=risk-tier-skill version=1 -->"
    header, error = harness.parse_header(text)
    assert error is None and header.kind == "slot" and header.body_sha256 is None
    with pytest.raises(ValueError):
        harness.file_sha256(text)


def test_with_header_is_deterministic_lf_only_and_refuses_bad_input():
    assert _generated() == _generated()
    assert "\r" not in harness.with_header(AGENT_BODY.replace("\n", "\r\n"), "generated", "gates-agent", 1)
    assert harness.with_header(AGENT_BODY.replace("\n", "\r\n"), "generated", "gates-agent", 1) == _generated()
    with pytest.raises(ValueError):
        harness.with_header(_generated(), "generated", "gates-agent", 1)  # already has one
    with pytest.raises(ValueError):
        harness.with_header(harness.with_header(AGENT_BODY, "slot", "risk-tier-skill", 1), "slot", "risk-tier-skill", 1)
    with pytest.raises(ValueError):
        harness.with_header("---\nname: x\n", "generated", "gates-agent", 1)  # frontmatter never closes
    with pytest.raises(ValueError):
        harness.with_header(AGENT_BODY, "other", "gates-agent", 1)
    with pytest.raises(ValueError):
        harness.with_header(AGENT_BODY, "generated", "Bad Id", 1)
    with pytest.raises(ValueError):
        harness.with_header(AGENT_BODY, "generated", "gates-agent", -1)


# ───────────────────────── R1, R1b: hand edits are detected ─────────────────────────


@pytest.mark.parametrize(
    "old,new",
    [
        ("Shared sentence two.", "Shared sentence 2."),
        ("description: Run the gates for pkg.", "description: Run all gates for pkg."),
        ("  Second description line.", "  Second description line!"),
        ("name: pkg-gates", "name: pkg-gate"),
    ],
)
def test_r1_a_hand_edit_anywhere_changes_the_hash_comparison(old, new):
    clean = _generated()
    assert _verifies(clean)
    edited = clean.replace(old, new, 1)
    assert edited != clean
    assert not _verifies(edited)


@pytest.mark.parametrize("old,new", [("version=1", "version=2"), ("template=gates-agent", "template=other-agent")])
def test_r1b_header_version_and_template_are_inside_the_hash(old, new):
    clean = _generated()
    edited = clean.replace(old, new, 1)
    header, error = harness.parse_header(edited)
    assert error is None  # still well formed ...
    assert header.body_sha256 != harness.file_sha256(edited)  # ... but the hash no longer matches
    assert _verifies(clean)


def test_hash_zeroes_only_the_header_digits_at_the_header_position():
    stored_digits = re.search(r"body-sha256=([0-9a-f]{64})", _generated()).group(1)
    body_with_lookalike = AGENT_BODY + f"\nOld note: body-sha256={stored_digits} was here.\n"
    text = _generated(body_with_lookalike)
    assert _verifies(text)
    # the lookalike in the body is ordinary text: editing it changes the hash
    assert not _verifies(text.replace("was here", "was there"))
    # and a different header digit string does not matter to the computed value
    own_digits = re.search(r"body-sha256=([0-9a-f]{64})", _header_line(text)).group(1)
    assert own_digits != stored_digits
    other = text.replace(_header_line(text), _header_line(text).replace(own_digits, "f" * 64, 1), 1)
    assert other != text
    assert harness.file_sha256(other) == harness.file_sha256(text)


# ───────────────────────── R9: CRLF and final newline ─────────────────────────


def test_r9_crlf_conversion_alone_still_verifies_and_missing_final_newline_does_not():
    clean = _generated()
    assert _verifies(clean)
    crlf = clean.replace("\n", "\r\n")
    assert _verifies(crlf)
    header, error = harness.parse_header(crlf)
    assert error is None and header.line == 5
    assert not _verifies(clean[:-1])
    assert clean.endswith("\n") and not clean[:-1].endswith("\n")


def test_r9_file_without_final_newline_round_trips_when_generated_that_way():
    text = _generated(AGENT_BODY.rstrip("\n"))
    assert not text.endswith("\n")
    assert _verifies(text)
    assert not _verifies(text + "\n")


def test_r9_disk_round_trip_keeps_bytes(tmp_path):
    clean = _generated()
    path = tmp_path / "gates.md"
    path.write_bytes(clean.replace("\n", "\r\n").encode("utf-8"))
    assert _verifies(path.read_bytes().decode("utf-8"))


# ───────────────────────── R10 and H3: header position and malformed headers ─────────────────────────


def test_r10_tools_md_header_moved_is_an_error():
    clean = _generated(TOOLS_BODY, "tools-reference")
    assert harness.parse_header(clean)[1] is None
    lines = clean.split("\n")
    moved = "\n".join([lines[1], lines[0], *lines[2:]])  # header now on line 2
    header, error = harness.parse_header(moved)
    assert header is None and error["code"] == "misplaced"
    below = "\n".join([*lines[1:3], lines[0], *lines[3:]])
    assert harness.parse_header(below)[1]["code"] == "misplaced"


def test_h3_header_below_the_expected_line_in_a_frontmatter_file_is_misplaced():
    clean = _generated()
    lines = clean.split("\n")
    header_line = lines.pop(5)
    assert harness.parse_header("\n".join(lines))[1]["code"] == "missing"
    for position in (1, 4, 7, 9):  # inside the frontmatter, or after the body began
        moved = [*lines[:position], header_line, *lines[position:]]
        header, error = harness.parse_header("\n".join(moved))
        assert header is None and error["code"] == "misplaced", position
    blank_gap = [*lines[:5], "", header_line, *lines[5:]]
    assert harness.parse_header("\n".join(blank_gap))[1]["code"] == "misplaced"


def test_h3_duplicate_header_is_an_error():
    clean = _generated()
    lines = clean.split("\n")
    duplicated = "\n".join([*lines[:6], lines[5], *lines[6:]])
    header, error = harness.parse_header(duplicated)
    assert header is None and error["code"] == "duplicate"
    far = "\n".join([*lines, lines[5]])
    assert harness.parse_header(far)[1]["code"] == "duplicate"
    with pytest.raises(ValueError):
        harness.file_sha256(duplicated)


def test_h3_byte_order_mark_is_an_error_even_when_the_rest_is_valid():
    clean = _generated()
    assert harness.parse_header(clean)[1] is None
    header, error = harness.parse_header("\ufeff" + clean)
    assert header is None and error["code"] == "bom"
    assert harness.parse_header("\ufeff" + _generated(TOOLS_BODY, "tools-reference"))[1]["code"] == "bom"


def test_missing_header_is_reported_as_missing_not_malformed():
    header, error = harness.parse_header(AGENT_BODY)
    assert header is None and error["code"] == "missing"
    assert harness.parse_header("")[1]["code"] == "missing"
    assert harness.parse_header("---\nname: x\n")[1]["code"] == "frontmatter"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda h: h.replace("kind=generated", "kind=other"),
        lambda h: h.replace("kind=generated", "kind=slot"),  # slot with a hash field
        lambda h: re.sub(r" body-sha256=[0-9a-f]{64}", "", h),  # generated without a hash
        lambda h: h.replace("body-sha256=", "body-sha256=A"),
        lambda h: h[:-5] + " -->",  # 63 hex digits
        lambda h: h.replace(" version=1", " version=01"),
        lambda h: h.replace(" version=1", " version=-1"),
        lambda h: h.replace(" version=1", " version=1 version=2"),
        lambda h: h.replace(" template=gates-agent", ""),
        lambda h: h.replace("template=gates-agent", "template=Gates Agent"),
        lambda h: h.replace(" -->", " extra=1 -->"),
        lambda h: h + " ",
        lambda h: " " + h,
        lambda h: h.replace("<!-- rforge-harness:", "<!--rforge-harness:"),
    ],
)
def test_h3_malformed_header_fields_are_errors(mutate):
    clean = _generated()
    old = _header_line(clean)
    assert harness.parse_header(clean)[1] is None
    mutated = clean.replace(old, mutate(old), 1)
    assert mutated != clean
    header, error = harness.parse_header(mutated)
    assert header is None
    assert error["code"] in ("malformed", "misplaced", "missing"), error
    assert set(error) >= {"code", "message"}


def test_h3_malformed_header_with_the_prefix_is_not_reported_as_missing():
    clean = _generated()
    old = _header_line(clean)
    assert harness.parse_header(clean.replace(old, old.replace("kind=generated", "kind=other"), 1))[1]["code"] == "malformed"


def test_region_parser_does_not_mistake_a_file_header_for_a_marker():
    region, error = harness.parse_region(_generated())
    assert region is None and error["code"] == "missing"
    both = harness.with_header(_stamped(), "generated", "pointer-file", 1)
    assert harness.parse_region(both)[1] is None and _region_ok(both)


def test_header_pattern_does_not_match_region_markers():
    region = "<!-- rforge-harness:begin template=pointer version=1 region-sha256=" + ZERO + " -->\n"
    header, error = harness.parse_header("# T\n\n" + region)
    assert header is None and error["code"] == "missing"


# ───────────────────────── regions: parse and hash ─────────────────────────

REGION_BEGIN = "<!-- rforge-harness:begin template=pointer version=1 region-sha256=" + ZERO + " -->"

POINTER = f"""\
# Package notes

User text before the region.

{REGION_BEGIN}
## Agent harness

Generated sentence one.

<!-- rforge-harness:table:begin -->
Change history, maintained by hand. rforge never parses or writes this text.
<!-- rforge-harness:table:end -->

Generated sentence two.
<!-- rforge-harness:end -->

User text after the region.
"""


def _stamped(text: str = POINTER) -> str:
    return harness.stamp_region(text)


def _region_ok(text: str) -> bool:
    region, error = harness.parse_region(text)
    assert error is None, error
    return region.stored_sha256 == harness.region_sha256(text)


def test_stamp_region_writes_a_verifying_hash_and_is_idempotent():
    text = _stamped()
    assert text != POINTER
    assert re.search(r"region-sha256=[0-9a-f]{64} -->", text) and ZERO not in text
    assert _region_ok(text)
    assert _stamped(text) == text
    region, error = harness.parse_region(text)
    assert error is None
    assert (region.template, region.version) == ("pointer", 1)
    assert text[region.start : region.end].startswith("<!-- rforge-harness:begin ")
    assert text[region.start : region.end].endswith("<!-- rforge-harness:end -->")
    assert text[: region.start].endswith("User text before the region.\n\n")
    assert text[region.end :].startswith("\n\nUser text after the region.")
    assert region.table_interior == "Change history, maintained by hand. rforge never parses or writes this text.\n"


def test_region_hash_ignores_the_stored_digits_and_text_outside_the_region():
    text = _stamped()
    region, _ = harness.parse_region(text)
    other_digits = text.replace(region.stored_sha256, "e" * 64, 1)
    assert harness.region_sha256(other_digits) == harness.region_sha256(text)
    assert harness.region_sha256(text.replace("User text after", "Changed text after")) == harness.region_sha256(text)
    assert harness.region_sha256(text.replace("User text before", "Changed text before")) == harness.region_sha256(text)


@pytest.mark.parametrize(
    "interior",
    [
        "",
        "\n",
        "| Date | Change |\n|---|---|\n| 2026-12-10 | first pipe row |\n",
        "<table><tr><td>HTML | pipe</td></tr></table>\n",
        "   padded   \n\n\n   more padding\n",
        "interior ending in a line terminator\n",
        "a very long row " + "x" * 400 + "\n",
    ],
)
def test_r5_r12_table_interior_is_opaque_to_the_region_hash(interior):
    text = _stamped()
    region, _ = harness.parse_region(text)
    edited = text.replace(region.table_interior, interior, 1)
    assert harness.parse_region(edited)[1] is None
    assert harness.region_sha256(edited) == harness.region_sha256(text)
    assert _region_ok(edited)
    # setup rewriting a region preserves the interior byte for byte: stamping keeps it
    restamped = harness.stamp_region(edited)
    assert harness.parse_region(restamped)[0].table_interior == interior


@pytest.mark.parametrize(
    "old,new",
    [
        ("Generated sentence one.", "Generated sentence 1."),
        ("Generated sentence two.", "Generated sentence two"),
        ("## Agent harness", "## Agent  harness"),
        ("Generated sentence one.\n", "Generated sentence one.\n\n"),  # an extra blank line
    ],
)
def test_r6_edit_inside_the_region_changes_the_hash(old, new):
    text = _stamped()
    assert _region_ok(text)
    edited = text.replace(old, new, 1)
    assert edited != text
    assert not _region_ok(edited)


def test_r6_reflow_of_one_generated_sentence_changes_the_hash():
    text = _stamped()
    reflowed = text.replace("Generated sentence one.", "Generated\nsentence one.", 1)
    assert not _region_ok(reflowed)


@pytest.mark.parametrize("old,new", [("template=pointer", "template=other"), ("version=1", "version=2")])
def test_r11_region_marker_metadata_is_covered_by_the_hash(old, new):
    text = _stamped()
    edited = text.replace(old, new, 1)
    assert harness.parse_region(edited)[1] is None
    assert not _region_ok(edited)
    assert _region_ok(text)


def test_r13_crlf_and_trailing_whitespace_on_the_end_line_still_verify():
    text = _stamped()
    assert _region_ok(text.replace("\n", "\r\n"))
    assert _region_ok(text.replace("<!-- rforge-harness:end -->", "<!-- rforge-harness:end -->  \t"))
    assert _region_ok(text.replace("<!-- rforge-harness:end -->\n", "<!-- rforge-harness:end -->"))  # text follows directly
    both = text.replace("<!-- rforge-harness:end -->", "<!-- rforge-harness:end -->   ").replace("\n", "\r\n")
    assert _region_ok(both)
    region, _ = harness.parse_region(both)
    assert both[region.start : region.end].endswith("<!-- rforge-harness:end -->")
    assert "\r\n" in both[region.start : region.end]


def test_r13_trailing_whitespace_inside_the_region_is_an_edit():
    text = _stamped()
    assert _region_ok(text)
    assert not _region_ok(text.replace("Generated sentence one.", "Generated sentence one. ", 1))
    assert not _region_ok(text.replace(" -->\n## Agent", " -->  \n## Agent", 1))  # begin line is covered


def test_region_with_a_padded_empty_table_hashes_like_an_empty_one():
    text = _stamped()
    padded = text.replace(
        "<!-- rforge-harness:table:begin -->\n", "<!-- rforge-harness:table:begin -->\n\n\n   \n", 1
    )
    assert _region_ok(padded)
    empty = text.replace(
        "<!-- rforge-harness:table:begin -->\nChange history, maintained by hand. rforge never parses or writes this text.\n",
        "<!-- rforge-harness:table:begin -->\n",
        1,
    )
    assert harness.region_sha256(empty) == harness.region_sha256(text)


def test_region_may_end_the_file_without_a_trailing_newline():
    text = _stamped(POINTER.split("User text after")[0].rstrip("\n"))
    assert text.endswith("<!-- rforge-harness:end -->")
    assert _region_ok(text)


# ───────────────────────── R7: malformed marker arrangements ─────────────────────────

BEGIN = "<!-- rforge-harness:begin"
END = "<!-- rforge-harness:end -->"
TB = "<!-- rforge-harness:table:begin -->"
TE = "<!-- rforge-harness:table:end -->"


def _drop(text: str, line_start: str, *, nth: int = 0) -> str:
    lines = text.split("\n")
    idx = [i for i, ln in enumerate(lines) if ln.startswith(line_start)][nth]
    del lines[idx]
    return "\n".join(lines)


def _dup(text: str, line_start: str) -> str:
    lines = text.split("\n")
    idx = next(i for i, ln in enumerate(lines) if ln.startswith(line_start))
    lines.insert(idx + 1, lines[idx])
    return "\n".join(lines)


def test_r7_clean_region_parses_and_no_region_is_missing_not_structural():
    assert harness.parse_region(_stamped())[1] is None
    region, error = harness.parse_region("# Just a file\n\nNo markers here.\n")
    assert region is None and error["code"] == "missing"
    assert harness.parse_region("")[1]["code"] == "missing"


@pytest.mark.parametrize(
    "label,mutate",
    [
        ("delete begin", lambda t: _drop(t, BEGIN)),
        ("delete end", lambda t: _drop(t, END)),
        ("delete table begin", lambda t: _drop(t, TB)),
        ("delete table end", lambda t: _drop(t, TE)),
        ("duplicate begin", lambda t: _dup(t, BEGIN)),
        ("duplicate end", lambda t: _dup(t, END)),
        ("duplicate table begin", lambda t: _dup(t, TB)),
        ("duplicate table end", lambda t: _dup(t, TE)),
        ("nested begin", lambda t: t.replace("## Agent harness", REGION_BEGIN + "\n## Agent harness", 1)),
        ("end before begin", lambda t: t.replace(END, "").replace("User text before the region.", END + "\nUser text before the region.")),
        ("table swapped", lambda t: t.replace(TB, "@@").replace(TE, TB).replace("@@", TE)),
        ("table outside region", lambda t: t.replace(TB, "").replace(TE, "") + "\n" + TB + "\n" + TE + "\n"),
        ("indented marker", lambda t: t.replace(END, "  " + END)),
        ("extra field in begin", lambda t: t.replace(" -->\n## Agent", " extra=1 -->\n## Agent", 1)),
        ("bad hash digits", lambda t: re.sub(r"region-sha256=[0-9a-f]{64}", "region-sha256=xyz", t, count=1)),
        ("uppercase marker", lambda t: t.replace(END, END.upper())),
    ],
)
def test_r7_any_other_marker_arrangement_is_a_structural_error(label, mutate):
    clean = _stamped()
    assert harness.parse_region(clean)[1] is None
    broken = mutate(clean)
    assert broken != clean, label
    region, error = harness.parse_region(broken)
    assert region is None, label
    assert error["code"] != "missing", (label, error)
    assert error["message"]
    with pytest.raises(ValueError):
        harness.region_sha256(broken)


def test_r7_prose_mentioning_markers_in_backticks_is_not_a_marker():
    prose = "Use `<!-- rforge-harness:begin ... -->` and `<!-- rforge-harness:end -->` to mark it.\n"
    assert harness.parse_region(prose)[1]["code"] == "missing"
    text = _stamped(POINTER.replace("User text after the region.", prose.rstrip()))
    assert harness.parse_region(text)[1] is None


# ───────────────────────── runtime blocks: check, strip, render ─────────────────────────


def test_r2_check_runtime_blocks_clean_and_defective():
    claude = harness.render(TEMPLATE, {"slug": "pkg"}, "claude")
    codex = harness.render(TEMPLATE, {"slug": "pkg"}, "codex")
    assert harness.check_runtime_blocks(claude, "claude") == []
    assert harness.check_runtime_blocks(codex, "codex") == []
    assert harness.check_runtime_blocks(TEMPLATE) == []  # a template holds both

    # R2a: the Codex copy holds a claude-only block
    leaked = codex + "\n<!-- claude-only:start -->\nleak\n<!-- claude-only:end -->\n"
    problems = harness.check_runtime_blocks(leaked, "codex")
    assert [p["code"] for p in problems] == ["other-runtime"]
    # R2c: delete an :end marker
    unbalanced = claude.replace("<!-- claude-only:end -->\n", "", 1)
    assert [p["code"] for p in harness.check_runtime_blocks(unbalanced, "claude")] == ["unbalanced"]
    # stray end, nesting, inline marker, mismatched pair
    assert harness.check_runtime_blocks("x\n<!-- codex-only:end -->\n")[0]["code"] == "unbalanced"
    nested = "<!-- claude-only:start -->\n<!-- claude-only:start -->\n<!-- claude-only:end -->\n<!-- claude-only:end -->\n"
    assert any(p["code"] == "nested" for p in harness.check_runtime_blocks(nested))
    mismatched = "<!-- claude-only:start -->\nx\n<!-- codex-only:end -->\n"
    assert harness.check_runtime_blocks(mismatched)
    inline = "text <!-- claude-only:start --> inline\n"
    assert harness.check_runtime_blocks(inline)[0]["code"] == "malformed"


def test_strip_blocks_normalizes_a_pair_to_the_same_text():
    claude = _generated(harness.render(TEMPLATE, {"slug": "pkg"}, "claude"), "gates-agent")
    codex = _generated(harness.render(TEMPLATE, {"slug": "pkg"}, "codex"), "gates-agent")
    expected = (
        "---\nname: pkg-gates\ndescription:\n---\n# Gates\n\nShared text.\n\nMore shared text.\n"
    )
    assert harness.strip_blocks(claude) == expected
    assert harness.strip_blocks(codex) == expected


def test_r2b_a_shared_sentence_change_survives_normalization():
    claude = _generated(harness.render(TEMPLATE, {"slug": "pkg"}, "claude"))
    codex = _generated(harness.render(TEMPLATE, {"slug": "pkg"}, "codex"))
    assert harness.strip_blocks(claude) == harness.strip_blocks(codex)
    changed = _generated(harness.render(TEMPLATE, {"slug": "pkg"}, "claude").replace("Shared text.", "Shared text!"))
    assert harness.strip_blocks(changed) != harness.strip_blocks(codex)


def test_strip_blocks_drops_header_description_and_collapses_blank_runs():
    text = (
        "---\nname: a\ndescription: one line\n---\n"
        "<!-- rforge-harness: kind=slot template=x version=1 -->\n"
        "Body\n\n\n\n  \nMore\n"
    )
    assert harness.strip_blocks(text) == "---\nname: a\ndescription:\n---\nBody\n\nMore\n"
    quoted = '---\ndescription: "wraps\n  across lines"\nname: b\n---\nBody\n'
    assert harness.strip_blocks(quoted) == "---\ndescription:\nname: b\n---\nBody\n"
    # a `description:` line outside the frontmatter is body text and stays
    body = "---\nname: a\n---\ndescription: in the body\n"
    assert harness.strip_blocks(body) == body
    # CRLF is normalized
    assert harness.strip_blocks(text.replace("\n", "\r\n")) == harness.strip_blocks(text)
    with pytest.raises(ValueError):
        harness.strip_blocks("<!-- claude-only:start -->\nunterminated\n")


def test_render_keeps_retained_markers_and_removes_the_other_runtime():
    claude = harness.render(TEMPLATE, {"slug": "pkg"}, "claude")
    codex = harness.render(TEMPLATE, {"slug": "pkg"}, "codex")
    assert claude == (
        "---\nname: pkg-gates\ndescription: >-\n  Long description\n  across lines.\n---\n# Gates\n\n"
        "Shared text.\n\n<!-- claude-only:start -->\nClaude text.\n<!-- claude-only:end -->\n\nMore shared text.\n"
    )
    assert codex == (
        "---\nname: pkg-gates\ndescription: >-\n  Long description\n  across lines.\n---\n# Gates\n\n"
        "Shared text.\n\n<!-- codex-only:start -->\nCodex text.\n<!-- codex-only:end -->\n\nMore shared text.\n"
    )
    assert "codex-only" not in claude and "Codex text" not in claude
    assert "claude-only" not in codex and "Claude text" not in codex


def test_render_leaves_no_double_blank_line_where_a_block_was_removed():
    t = "A\n\n<!-- codex-only:start -->\nx\n<!-- codex-only:end -->\n\nB\n"
    assert harness.render(t, {}, "claude") == "A\n\nB\n"
    assert harness.render("A\n<!-- codex-only:start -->\nx\n<!-- codex-only:end -->\nB\n", {}, "claude") == "A\nB\n"
    assert harness.render("<!-- codex-only:start -->\nx\n<!-- codex-only:end -->\n\nB\n", {}, "claude") == "B\n"
    assert harness.render("A\n\n<!-- codex-only:start -->\nx\n<!-- codex-only:end -->\n", {}, "claude") == "A\n"
    assert harness.render("A\n\n<!-- codex-only:start -->\nx\n<!-- codex-only:end -->", {}, "claude") == "A\n"
    both = "A\n\n<!-- codex-only:start -->\nx\n<!-- codex-only:end -->\n\n<!-- claude-only:start -->\ny\n<!-- claude-only:end -->\n\nB\n"
    assert "\n\n\n" not in harness.render(both, {}, "claude")
    assert "\n\n\n" not in harness.render(both, {}, "codex")


def test_render_is_deterministic_and_lf_only():  # R4
    first = harness.render(TEMPLATE, {"slug": "pkg"}, "claude")
    assert first == harness.render(TEMPLATE, {"slug": "pkg"}, "claude")
    assert first == harness.render(TEMPLATE.replace("\n", "\r\n"), {"slug": "pkg"}, "claude")
    assert "\r" not in first
    assert not re.search(r"20\d\d-\d\d-\d\d|\d\d:\d\d:\d\d", first)


def test_r3_unknown_reserved_token_raises_but_plain_double_braces_do_not():
    assert harness.render("x {{rforge:slug}}\n", {"slug": "pkg"}, "claude") == "x pkg\n"
    with pytest.raises(ValueError, match="unknown"):
        harness.render("x {{rforge:unknown}}\n", {"slug": "pkg"}, "claude")
    with pytest.raises(ValueError):
        harness.render("x {{ rforge:slug }}\n", {"slug": "pkg"}, "claude")  # malformed reserved token
    with pytest.raises(ValueError):
        harness.render("x {{rforge:}}\n", {}, "claude")
    rlang = "Use `{{x}}` and `{{ .data$y }}` for curly-curly.\n"
    assert harness.render(rlang, {}, "claude") == rlang  # not a placeholder
    assert harness.find_placeholders(rlang) == []


def test_render_token_inside_a_removed_block_needs_no_parameter():
    t = "A\n<!-- codex-only:start -->\n{{rforge:only_codex}}\n<!-- codex-only:end -->\nB\n"
    assert harness.render(t, {}, "claude") == "A\nB\n"
    with pytest.raises(ValueError):
        harness.render(t, {}, "codex")


def test_render_substitutes_literally_and_rejects_unsafe_values():
    value = "Rscript -e 'f(\"\\\\d+\")' \\1"
    assert harness.render("run {{rforge:cmd}}\n", {"cmd": value}, "claude") == f"run {value}\n"
    # a substituted value is not scanned again
    assert harness.render("{{rforge:a}}\n", {"a": "x"}, "claude") == "x\n"
    with pytest.raises(ValueError):
        harness.render("{{rforge:a}}\n", {"a": "{{rforge:b}}"}, "claude")
    with pytest.raises(ValueError):
        harness.render("{{rforge:a}}\n", {"a": "two\nlines"}, "claude")
    with pytest.raises(ValueError):
        harness.render("{{rforge:a}}\n", {"a": 3}, "claude")  # type: ignore[dict-item]


def test_render_refuses_unknown_runtime_and_malformed_blocks():
    with pytest.raises(ValueError):
        harness.render("x\n", {}, "gemini")
    with pytest.raises(ValueError):
        harness.render("<!-- claude-only:start -->\nx\n", {}, "claude")
    with pytest.raises(ValueError):
        harness.render("<!-- claude-only:start -->\n<!-- claude-only:start -->\n<!-- claude-only:end -->\n<!-- claude-only:end -->\n", {}, "claude")
    with pytest.raises(ValueError):
        harness.render("text <!-- claude-only:start --> inline\n", {}, "claude")


def test_render_preserves_final_newline_state_of_the_template():
    assert harness.render("A\n", {}, "claude") == "A\n"
    assert harness.render("A", {}, "claude") == "A"
    assert harness.render("", {}, "claude") == ""


# ───────────────────────── R8: slug ─────────────────────────


@pytest.mark.parametrize(
    "package,expected",
    [
        ("RMediation", "rmediation"),
        ("data.table", "data-table"),
        ("medfit", "medfit"),
        ("a__b..c", "a-b-c"),
        ("--edge--", "edge"),
        ("Pkg 2", "pkg-2"),
        ("Zürich", "z-rich"),
        ("x" * 40, "x" * 40),
        ("a." * 20, "a-" * 19 + "a"),  # 39 characters after normalization
    ],
)
def test_r8_slug_normalizes(package, expected):
    assert harness.slug(package) == expected


@pytest.mark.parametrize("package", ["", "...", "---", "_", "x" * 41, "ab" * 21, "é"])
def test_r8_slug_refuses_empty_or_too_long(package):
    with pytest.raises(ValueError):
        harness.slug(package)


def test_r8_slug_length_is_measured_after_normalization():
    assert len(harness.slug("." * 5 + "x" * 40 + "." * 5)) == 40
    with pytest.raises(ValueError):
        harness.slug("x" * 20 + "." + "y" * 20)  # 41 after normalization


# ───────────────────────── find_placeholders ─────────────────────────


def test_find_placeholders_reserved_tokens_only():
    text = "a {{rforge:pkg}} b {{x}} c {{rforge:slug}} d {{ .data$y }} e {{rforge:pkg}}"
    assert harness.find_placeholders(text) == ["{{rforge:pkg}}", "{{rforge:slug}}", "{{rforge:pkg}}"]
    assert harness.find_placeholders("nothing here") == []
    assert harness.find_placeholders("{{x}} {{.data$y}} {{ y }} {{rlang}}") == []


def test_find_placeholders_catches_malformed_reserved_tokens():
    assert harness.find_placeholders("{{rforge:}} {{ rforge:x }} {{rforge: y}} {{rforge:a-b}}") == [
        "{{rforge:}}",
        "{{ rforge:x }}",
        "{{rforge: y}}",
        "{{rforge:a-b}}",
    ]


def test_rendered_output_has_no_placeholders_when_every_token_is_given():
    rendered = harness.render(TEMPLATE, {"slug": "pkg"}, "claude")
    assert harness.find_placeholders(rendered) == []
    assert harness.find_placeholders(TEMPLATE) == ["{{rforge:slug}}"]
