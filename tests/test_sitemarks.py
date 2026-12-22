"""`lib/_sitemarks.py`: marks, favicons, emoji and the badge call (#262, PR 1b)."""
import json
import struct
import zlib
from pathlib import Path

import pytest

from lib import _sitemarks, badges

B = "yazd-standard v1"
GOOD_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-30 0 460 460"><path d="M0 0"/></svg>'


def png(w, h):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00" * (w * 3 + 1) * h)) + chunk(b"IEND", b""))


def mark(tmp_path, text, name="m.svg"):
    d = tmp_path / "pkgdown" / "brand"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(text, encoding="utf-8")
    return f"pkgdown/brand/{name}"


def sev(findings):
    return [(f["check"], f["severity"]) for f in findings]


def test_conforming_mark_is_clean(tmp_path):
    assert _sitemarks.check_svg(tmp_path, mark(tmp_path, GOOD_SVG), B) == []


@pytest.mark.parametrize("text", [
    GOOD_SVG.replace("-30 0 460 460", "0 0 460 460"),
    GOOD_SVG.replace("-30 0 460 460", "0 0 0 0"),
    GOOD_SVG.replace(' viewBox="-30 0 460 460"', ""),
    GOOD_SVG.replace("-30 0 460 460", "-30 0 460 460 9"),
    GOOD_SVG.replace("-30 0 460 460", "a b c d"),
    "<svg",                                                    # truncated
    '<!DOCTYPE svg [<!ENTITY a "x">]>' + GOOD_SVG,             # DTD
    '<?xml version="1.0"?><!DOCTYPE lolz [<!ENTITY lol "lol"><!ENTITY lol2 "&lol;&lol;&lol;">]>' + GOOD_SVG,  # entity expansion
    "<html/>",
])
def test_bad_marks_are_errors(tmp_path, text):
    got = _sitemarks.check_svg(tmp_path, mark(tmp_path, text), B)
    assert sev(got) == [("standard-mark", "error")]


def test_prefixed_svg_namespace_is_accepted_wrong_or_missing_is_not_and_oversize_rejected(tmp_path):
    prefixed = ('<s:svg xmlns:s="http://www.w3.org/2000/svg" viewBox="-30 0 460 460"><s:path d="M0 0"/></s:svg>')
    assert _sitemarks.check_svg(tmp_path, mark(tmp_path, prefixed), B) == []
    wrong = mark(tmp_path, GOOD_SVG.replace("http://www.w3.org/2000/svg", "http://example.com"), "w.svg")
    none = mark(tmp_path, '<svg viewBox="-30 0 460 460"/>', "n.svg")
    assert sev(_sitemarks.check_svg(tmp_path, wrong, B)) == [("standard-mark", "error")]
    assert sev(_sitemarks.check_svg(tmp_path, none, B)) == [("standard-mark", "error")]
    big = mark(tmp_path, GOOD_SVG + " " * (_sitemarks.MAX_BYTES + 1), "big.svg")
    assert "size cap" in _sitemarks.check_svg(tmp_path, big, B)[0]["message"]


def test_symlinked_mark_outside_the_package_is_refused(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x.svg").write_text(GOOD_SVG)
    (tmp_path / "p" / "pkgdown" / "brand").mkdir(parents=True)
    (tmp_path / "p" / "pkgdown" / "brand" / "m.svg").symlink_to(tmp_path / "out" / "x.svg")
    assert "outside" in _sitemarks.check_svg(tmp_path / "p", "pkgdown/brand/m.svg", B)[0]["message"]


def fav(tmp_path):
    d = tmp_path / "pkgdown" / "favicon"
    d.mkdir(parents=True, exist_ok=True)
    return d


def test_conforming_favicons(tmp_path):
    d = fav(tmp_path)
    (d / "a.png").write_bytes(png(192, 192))
    (d / "site.webmanifest").write_text(json.dumps({"icons": [{"src": "a.png", "sizes": "192x192"}]}))
    assert _sitemarks.check_favicons(tmp_path, B) == []


def test_truncated_and_non_square_png_are_errors(tmp_path):
    d = fav(tmp_path)
    (d / "cut.png").write_bytes(png(16, 16)[:20])
    (d / "wide.png").write_bytes(png(20, 10))
    (d / "junk.png").write_bytes(b"not a png at all, just text padding it out......")
    assert sev(_sitemarks.check_favicons(tmp_path, B)) == [("standard-favicon", "error")] * 3


@pytest.mark.parametrize("manifest", [
    "{not json", "[]", '{"icons": "x"}',
    '{"icons": [{"sizes": "1x1"}]}',
    '{"icons": [{"src": "gone.png"}]}',
    '{"icons": [{"src": "../../../x.png"}]}',
    '{"icons": [{"src": "a.png", "sizes": "512x512"}]}',      # declared size lies
])
def test_bad_manifests_are_errors(tmp_path, manifest):
    d = fav(tmp_path)
    (d / "a.png").write_bytes(png(192, 192))
    (d / "site.webmanifest").write_text(manifest)
    assert any(f["severity"] == "error" for f in _sitemarks.check_favicons(tmp_path, B))


def test_subpath_icon_resolves_inside_the_package(tmp_path):
    d = fav(tmp_path)
    (d / "sub").mkdir()
    (d / "sub" / "a.png").write_bytes(png(96, 96))
    (d / "site.webmanifest").write_text(json.dumps({"icons": [{"src": "sub/a.png", "sizes": "96x96"}]}))
    assert _sitemarks.check_favicons(tmp_path, B) == []


@pytest.mark.parametrize("text, hit", [
    ("Great \U0001F680 package", True),
    ("Check \u2705 done", True),
    ("flag \U0001F1FA\U0001F1F8", True),
    ("family \U0001F468\u200D\U0001F469\u200D\U0001F467", True),
    ("star \u2B50\uFE0F", True),
    ("plain text, an arrow \u2192 and a dash \u2014", False),
    ("```r\nx <- '\U0001F680'\n```\n", False),           # fenced code
    ("inline `\U0001F680` code", False),
])
def test_emoji_rule(tmp_path, text, hit):
    (tmp_path / "README.md").write_text(text, encoding="utf-8")
    got, scanned = _sitemarks.check_emoji(tmp_path, B)
    assert bool(got) is hit and scanned == ["README.md"]
    assert all(f["severity"] == "warn" for f in got)


def test_badge_findings_reuse_badges_audit_and_mark_manifest_rules(tmp_path, monkeypatch):
    fake = {"findings": [{"rule": "cran", "severity": "warn", "message": "no CRAN badge"},
                         {"rule": "alt", "severity": "warn", "message": "alt text"}]}
    monkeypatch.setattr(badges, "audit", lambda p, local=False: fake)
    got, why = _sitemarks.check_badges(tmp_path, B)
    assert why is None
    by = {f["message"].split(":")[0]: f for f in got}
    assert by["cran"]["severity"] == "info" and "not evaluable offline" in by["cran"]["message"]
    assert by["alt"]["severity"] == "warn" and "offline" not in by["alt"]["message"]


def test_badge_audit_passes_local_true(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(badges, "audit", lambda p, local=False: seen.update(local=local) or {"findings": []})
    _sitemarks.check_badges(tmp_path, B)
    assert seen == {"local": True}


def test_badge_audit_failure_is_incomplete_not_clean(tmp_path):
    (tmp_path / "DESCRIPTION").write_text("Package: p\nVersion: 1\n")   # no README: audit raises
    got, why = _sitemarks.check_badges(tmp_path, B)
    assert got == [] and "did not run" in why and "Missing or ambiguous README source" in why


@pytest.mark.parametrize("exc", [PermissionError(13, "denied", "/private/x/README.md"),
                                 UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid start byte")])
def test_badge_audit_failure_reason_never_carries_paths_or_bytes(tmp_path, monkeypatch, exc):
    def boom(path, local=False):
        raise exc
    monkeypatch.setattr(badges, "audit", boom)
    assert _sitemarks.check_badges(tmp_path, B)[1] == f"badge audit did not run ({type(exc).__name__})"


def test_audit_marks_records_scope_and_gaps(tmp_path, monkeypatch):
    monkeypatch.setattr(_sitemarks, "check_badges", lambda r, b: ([], "badge audit did not run (ValueError)"))
    stage = {"state": "complete", "reasons": []}
    (tmp_path / "README.md").write_text("hi")
    _sitemarks.audit_marks(tmp_path, B, stage)
    assert stage["state"] == "incomplete" and stage["scanned"] == ["README.md"] and stage["not_enforced"]


def test_utf16_svg_with_a_dtd_is_rejected(tmp_path):
    d = tmp_path / "pkgdown" / "brand"
    d.mkdir(parents=True)
    (d / "u.svg").write_bytes(('<!DOCTYPE svg [<!ENTITY a "x">]>' + GOOD_SVG).encode("utf-16"))
    assert sev(_sitemarks.check_svg(tmp_path, "pkgdown/brand/u.svg", B)) == [("standard-mark", "error")]


def test_zero_size_png_and_bad_ihdr_length_are_errors(tmp_path):
    d = fav(tmp_path)
    (d / "zero.png").write_bytes(png(1, 1)[:16] + struct.pack(">II", 0, 0) + png(1, 1)[24:])
    (d / "len.png").write_bytes(png(8, 8)[:8] + struct.pack(">I", 99) + png(8, 8)[12:])
    assert len(_sitemarks.check_favicons(tmp_path, B)) == 2


def test_manifest_sizes_forms_and_src_forms(tmp_path):
    d = fav(tmp_path)
    (d / "a.png").write_bytes(png(192, 192))
    for icon in ({"src": "a.png", "sizes": None}, {"src": "a.png", "sizes": " 192X192 "}, {"src": "a.png", "sizes": "any"},
                 {"src": "/a.png?v=2"}, {"src": "a.png", "sizes": "48x48 192x192"}):
        (d / "site.webmanifest").write_text(json.dumps({"icons": [icon]}))
        assert _sitemarks.check_favicons(tmp_path, B) == [], icon


def test_manifest_icon_may_not_escape_the_favicon_directory_or_be_a_corrupt_subfile(tmp_path):
    d = fav(tmp_path)
    (tmp_path / "DESCRIPTION").write_text("x")
    (d / "sub").mkdir()
    (d / "sub" / "bad.png").write_bytes(b"junk" * 20)
    for src in ("../../DESCRIPTION", "sub/bad.png"):
        (d / "site.webmanifest").write_text(json.dumps({"icons": [{"src": src}]}))
        found = _sitemarks.check_favicons(tmp_path, B)
        assert sorted(f["file"] for f in found) == ["pkgdown/favicon/site.webmanifest", "pkgdown/favicon/sub/bad.png"], src
        assert {f["severity"] for f in found} == {"error"}, src


def test_unreadable_png_is_an_error_not_a_crash(tmp_path):
    d = fav(tmp_path)
    p = d / "a.png"
    p.write_bytes(png(8, 8))
    p.chmod(0)
    try:
        assert sev(_sitemarks.check_favicons(tmp_path, B)) == [("standard-favicon", "error")]
    finally:
        p.chmod(0o644)


def test_symlinked_or_uppercase_mark_dirs(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "p" / "pkgdown").mkdir(parents=True)
    (tmp_path / "p" / "pkgdown" / "brand").symlink_to(tmp_path / "out")
    stage = {"state": "complete", "reasons": []}
    got = _sitemarks.audit_marks(tmp_path / "p", B, stage)
    assert ("standard-mark", "error") in sev(got)
    d = tmp_path / "q" / "pkgdown" / "brand"
    d.mkdir(parents=True)
    (d / "M.SVG").write_text(GOOD_SVG.replace("-30 0 460 460", "0 0 1 1"))
    assert ("standard-mark", "error") in sev(_sitemarks.audit_marks(tmp_path / "q", B, {"state": "complete", "reasons": []}))


def test_unreadable_emoji_file_makes_the_stage_incomplete(tmp_path):
    (tmp_path / "README.md").write_bytes(b"\xff\xfe bad")
    skipped = []
    _sitemarks.check_emoji(tmp_path, B, skipped)
    assert skipped and "README.md" in skipped[0]


@pytest.mark.parametrize("text, hit", [
    ("A check \u2713 and a copyright \u00A9 are plain symbols", False),
    ("Persian zwj a\u200Db", False),
    ("new \U0001F195 badge", True),
    ("````md\n```\n\U0001F680\n```\n````\n", False),             # nested fence
    ("``code \U0001F680 with `tick` ``", False),                      # multi-backtick span
    ("    \U0001F680 indented code\n", False),
    ("  ```\n\U0001F680\n  ```\n", False),                          # indented fence
    ("prose \U0001F680 after\n```\ncode\n```\n", True),            # fence must not swallow the prose before it
])
def test_emoji_edge_cases(tmp_path, text, hit):
    (tmp_path / "README.md").write_text(text, encoding="utf-8")
    assert bool(_sitemarks.check_emoji(tmp_path, B)[0]) is hit, text


def test_bomless_utf16_dtd_is_rejected(tmp_path):
    d = tmp_path / "pkgdown" / "brand"
    d.mkdir(parents=True)
    (d / "u.svg").write_bytes(('<!DOCTYPE svg [<!ENTITY a "x">]>' + GOOD_SVG).encode("utf-16-le"))
    assert sev(_sitemarks.check_svg(tmp_path, "pkgdown/brand/u.svg", B)) == [("standard-mark", "error")]


def test_strip_code_is_linear_and_exact():
    import time
    t0 = time.time()
    _sitemarks._strip_code("```" + "``a" * 3000)
    assert time.time() - t0 < 1
    assert "\U0001F680" not in _sitemarks._strip_code("``code \U0001F680`` and ```x``` end")
    assert "\U0001F680" in _sitemarks._strip_code("```foo``` \U0001F680 prose")      # not a fence opener
    assert "\U0001F680" in _sitemarks._strip_code("` \U0001F680 ``bar``")             # unmatched single tick


def test_deep_manifest_and_non_square_icon_and_bad_sizes(tmp_path):
    d = fav(tmp_path)
    (d / "site.webmanifest").write_text("[" * 5000 + "]" * 5000)
    assert sev(_sitemarks.check_favicons(tmp_path, B)) == [("standard-favicon", "error")]
    (d / "sub").mkdir()
    (d / "sub" / "r.png").write_bytes(png(192, 100))
    (d / "site.webmanifest").write_text(json.dumps({"icons": [{"src": "sub/r.png", "sizes": "192x100"}]}))
    found = _sitemarks.check_favicons(tmp_path, B)  # the file (#301) and the manifest entry, one error each
    assert [f["file"] for f in found] == ["pkgdown/favicon/sub/r.png", "pkgdown/favicon/site.webmanifest"]
    assert {f["severity"] for f in found} == {"error"}
    (d / "sub" / "r.png").unlink()
    (d / "site.webmanifest").write_text("[]")
    (d / "a.png").write_bytes(png(8, 8))
    (d / "site.webmanifest").write_text(json.dumps({"icons": [{"src": "a.png", "sizes": 8}]}))
    assert sev(_sitemarks.check_favicons(tmp_path, B)) == [("standard-favicon", "error")]


def test_broken_symlink_emoji_file_is_incomplete(tmp_path):
    (tmp_path / "README.md").symlink_to(tmp_path / "missing")
    skipped = []
    _sitemarks.check_emoji(tmp_path, B, skipped)
    assert skipped


def test_strip_spans_many_runs_is_fast():
    import time
    t0 = time.time()
    _sitemarks._strip_code("`a` " * 200000)
    assert time.time() - t0 < 3


def test_unlistable_favicon_dir_makes_the_stage_incomplete(tmp_path):
    d = fav(tmp_path)
    d.chmod(0)
    try:
        stage = {"state": "complete", "reasons": []}
        _sitemarks.audit_marks(tmp_path, B, stage)
        assert stage["state"] == "incomplete"
    finally:
        d.chmod(0o755)


# --- #278: emoji rule markdown edge cases and favicon containment -------------------------------------------

E = "\U0001F680"


@pytest.mark.parametrize("text, hit", [
    (f"- item\n    - nested {E} prose\n", True),                       # 4-space nested list item is prose
    (f"- item\n\t- nested {E} prose\n", True),                         # tab-indented nested item
    (f"1. item\n\n    continued {E} paragraph in the item\n", True),   # list continuation after a blank line
    (f"para\n    lazy {E} continuation\n", True),                      # indented line right after a paragraph
    (f"- item\n\n    {E} still inside the list\n", True),
    (f"    {E} real indented code\n", False),                          # start of document
    (f"para\n\n    {E} code after a blank line\n", False),
    (f"para\n\n    one\n    {E} two\n", False),                       # multi-line indented code
    (f"- item\n    ```\n    {E}\n    ```\n", False),                  # indented fence inside a list item
    (f"- item\n\n    ```r\n    {E}\n    ```\n- next {E}\n", True),    # prose after the fence is still scanned
    (f"a \\`{E}\\` b\n", True),                                       # escaped backticks are not a span
    (f"a \\`b `{E}` c\n", False),                                     # escaped tick, then a real span
    (f"a `x\n{E} y` b\n", False),                                     # span crossing a line break
    (f"a ``x\n{E}\ny`` b\n", False),
    (f"a `x\n\n{E} y` b\n", True),                                    # a span cannot cross a blank line
    (f"a `unclosed\n{E} still prose\n", True),
    (f"```\n{E}\n```\n\n- list\n    - {E}\n", True),                  # fence then nested prose
    (f"- a ` tick\n- emoji {E} here\n- b ` tick\n", True),             # a stray tick must not pair across list items
    (f"- item\n# Heading\n\n    code {E}\n", False),                 # a heading ends the list: indented code again
    (f"- p\n    - a ` tick\n    - {E} emoji\n    - b ` tick\n", True),   # #294: nested items do not pair ticks
    (f"- p\n\t- a ` tick\n\t- {E} emoji\n\t- b ` tick\n", True),
    (f"```\ncode\n```\n\nprose {E}\n", True),                        # fence content only: nothing hidden after it
    (f"```\n{E}\n```\n\nprose\n", False),                            # emoji only inside the fence (no masking)
    (f"Prose\n    - wrapped\n\n    ```\n\nprose {E}\n", True),           # review: a 4-space "item" after a paragraph is not a list
])
def test_emoji_278_markdown_edges(tmp_path, text, hit):
    (tmp_path / "README.md").write_text(text, encoding="utf-8")
    assert bool(_sitemarks.check_emoji(tmp_path, B)[0]) is hit, text


def test_emoji_278_eight_space_code_in_a_list_is_read_as_prose():
    """Documented approximation: the list item's content offset is not tracked, so this is flagged."""
    assert E in _sitemarks._strip_code(f"- item\n\n        {E}\n")


def test_emoji_278_planted_defect_control(tmp_path):
    """The same emoji is flagged in nested list prose and ignored in real fenced and inline code."""
    (tmp_path / "README.md").write_text(f"- a\n    - nested {E}\n", encoding="utf-8")
    assert len(_sitemarks.check_emoji(tmp_path, B)[0]) == 1
    (tmp_path / "README.md").write_text(f"- a\n    - nested `{E}`\n\n```\n{E}\n```\n", encoding="utf-8")
    assert _sitemarks.check_emoji(tmp_path, B)[0] == []


def test_strip_code_278_stays_linear():
    import time
    for text in ("- a\n    - `x\n" * 100000, "\\`" * 200000, "\\" * 1000000, "\\" * 500000 + "`", "`a\n" * 200000, "`" * 2000 + "a``" * 50000):
        t0 = time.time()
        _sitemarks._strip_code(text)
        assert time.time() - t0 < 3, text[:12]


def test_favicon_symlink_outside_the_directory_gets_a_containment_message(tmp_path):
    d = fav(tmp_path)
    outside = tmp_path / "elsewhere.png"
    outside.write_bytes(png(16, 16))
    (d / "link.png").symlink_to(outside)
    got = _sitemarks.check_favicons(tmp_path, B)
    assert sev(got) == [("standard-favicon", "error")]
    assert "outside" in got[0]["message"] and "not a complete PNG" not in got[0]["message"]


def test_favicon_directory_symlink_loop_is_an_error_not_a_crash(tmp_path):
    (tmp_path / "pkgdown").mkdir()
    (tmp_path / "pkgdown" / "favicon").symlink_to("favicon")
    got = _sitemarks.check_favicons(tmp_path, B)
    assert sev(got) == [("standard-favicon", "error")]


def test_emoji_294_bom_before_a_fence_does_not_invert_fence_state(tmp_path):
    (tmp_path / "README.md").write_bytes(("\ufeff```\ncode\n```\n\nprose " + E + "\n").encode("utf-8"))
    assert _sitemarks.check_emoji(tmp_path, B)[0]
    (tmp_path / "README.md").write_bytes(("\ufeff```\n" + E + "\n```\n\nprose\n").encode("utf-8"))
    assert not _sitemarks.check_emoji(tmp_path, B)[0]


def test_badge_failure_reason_never_quotes_the_readme(tmp_path):
    (tmp_path / "DESCRIPTION").write_text("Package: pkg\nVersion: 0.1.0\n", encoding="utf-8")
    (tmp_path / "README.md").write_text(
        "# pkg\n\n[![x](https://secret-value\uff20example.com/b.svg)](https://example.com)\n", encoding="utf-8")
    findings, why = _sitemarks.check_badges(tmp_path, "yazd-standard v1")
    assert not findings and why == "badge audit did not run (ValueError)", why


def test_badge_reason_quotes_only_the_audits_own_value_error(tmp_path, monkeypatch):
    """Raise from a frame that claims to be badges.py, so only the exact-type check separates the two."""
    source = "def boom(path, local=False):\n    raise KIND\n"
    for kind, echoed in ((ValueError("own words"), True),
                         (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "secret bytes"), False)):
        scope = {"KIND": kind}
        exec(compile(source, badges.__file__, "exec"), scope)
        monkeypatch.setattr(badges, "audit", scope["boom"])
        why = _sitemarks.check_badges(tmp_path, B)[1]
        assert (("own words" in why) if echoed else why == "badge audit did not run (UnicodeDecodeError)"), why
