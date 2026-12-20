"""Tests for lib/discovery.py."""

from __future__ import annotations

from pathlib import Path

import pytest

from lib.discovery import (
    Description,
    Manifest,
    ManifestEntry,
    detect_ecosystem,
    find_r_packages,
    format_text,
    parse_description,
    parse_manifest,
    read_description,
)


# ───────────────────────── DESCRIPTION parser ─────────────────────────


def test_parse_description_basic():
    content = """Package: mypkg
Version: 1.2.3
Title: My Package
License: MIT
"""
    desc = parse_description(content)
    assert desc is not None
    assert desc.package == "mypkg"
    assert desc.version == "1.2.3"
    assert desc.title == "My Package"
    assert desc.license == "MIT"


def test_parse_description_handles_continuation_lines():
    content = """Package: mypkg
Version: 0.1.0
Description: This is a long description
    that spans multiple lines
    with indented continuations.
"""
    desc = parse_description(content)
    assert desc is not None
    assert desc.description is not None
    assert "spans multiple lines" in desc.description
    assert "indented continuations" in desc.description


def test_parse_description_strips_version_constraints_and_filters_R():
    content = """Package: mypkg
Version: 1.0
Imports: dplyr (>= 1.0.0), ggplot2, R (>= 4.0)
Depends: methods
Suggests: testthat (>= 3.0.0),
    knitr,
    rmarkdown
"""
    desc = parse_description(content)
    assert desc is not None
    assert desc.imports == ["dplyr", "ggplot2"]  # R filtered out
    assert desc.depends == ["methods"]
    assert desc.suggests == ["testthat", "knitr", "rmarkdown"]


def test_parse_description_missing_package_returns_none():
    desc = parse_description("Version: 1.0\nTitle: orphan\n")
    assert desc is None


def test_read_description_returns_none_for_missing_file(tmp_path):
    assert read_description(tmp_path / "nonexistent" / "DESCRIPTION") is None


# ───────────────────────── Manifest parser ─────────────────────────


def test_parse_manifest_basic():
    content = """ecosystem: mediationverse
updated: 2026-06-10
packages:
  - name: medfit
    path: ../active/medfit
    role: Foundation engine
    repo: Data-Wise/medfit
    cran: submitted
    status_file: ../active/medfit/.STATUS
"""
    manifest = parse_manifest(content)
    assert manifest is not None
    assert manifest.ecosystem == "mediationverse"
    assert manifest.updated == "2026-06-10"
    assert len(manifest.packages) == 1
    entry = manifest.packages[0]
    assert entry.name == "medfit"
    assert entry.path == "../active/medfit"
    assert entry.role == "Foundation engine"
    assert entry.repo == "Data-Wise/medfit"
    assert entry.cran == "submitted"
    assert entry.status_file == "../active/medfit/.STATUS"


def test_parse_manifest_multiple_packages_and_inline_comments():
    content = """ecosystem: mediationverse
kind: ecosystem            # rforge classification, ignored here
packages:
  - name: medfit
    cran: submitted          # none | submitted | on-cran
  - name: probmed
    role: P_med effect size
"""
    m = parse_manifest(content)
    assert [e.name for e in m.packages] == ["medfit", "probmed"]
    medfit, probmed = m.packages
    assert medfit.cran == "submitted"  # inline comment stripped
    assert medfit.role is None  # optional field absent → None
    assert probmed.role == "P_med effect size"
    assert probmed.cran is None


def test_parse_manifest_empty_content_is_empty_manifest():
    m = parse_manifest("")
    assert m.ecosystem is None
    assert m.packages == []


# ───────────────────────── find_r_packages ─────────────────────────


def test_find_r_packages_in_flat_ecosystem(tmp_path, make_pkg):
    make_pkg("pkgA")
    make_pkg("pkgB")
    make_pkg("pkgC")

    packages = find_r_packages(tmp_path)
    names = sorted(p.name for p in packages)
    assert names == ["pkgA", "pkgB", "pkgC"]


def test_find_r_packages_does_not_descend_into_packages(tmp_path, make_pkg):
    outer = make_pkg("outer")
    # Create a sub-DESCRIPTION inside outer/ — should NOT be picked up.
    (outer / "inner").mkdir()
    (outer / "inner" / "DESCRIPTION").write_text("Package: inner\nVersion: 0.1\n")

    packages = find_r_packages(tmp_path)
    assert [p.name for p in packages] == ["outer"]


def test_find_r_packages_ignores_hidden_directories(tmp_path, make_pkg):
    make_pkg("real")
    hidden_pkg = tmp_path / ".hidden"
    hidden_pkg.mkdir()
    (hidden_pkg / "DESCRIPTION").write_text("Package: hidden\nVersion: 0.1\n")

    packages = find_r_packages(tmp_path)
    assert [p.name for p in packages] == ["real"]


def test_category_inference_from_path(tmp_path, make_pkg):
    archived_dir = tmp_path / "archived"
    archived_dir.mkdir()
    make_pkg("old", parent=archived_dir)

    stable_dir = tmp_path / "cran"
    stable_dir.mkdir()
    make_pkg("steady", parent=stable_dir)

    make_pkg("fresh")  # active by default

    packages = {p.name: p for p in find_r_packages(tmp_path)}
    assert packages["old"].category == "archived"
    assert packages["steady"].category == "stable"
    assert packages["fresh"].category == "active"


# ───────────────────────── detect_ecosystem ─────────────────────────


def test_detect_ecosystem_empty_dir_is_single(tmp_path):
    eco = detect_ecosystem(tmp_path)
    assert eco.kind == "single"
    assert eco.mode == "minimal"
    assert eco.packages == []
    assert eco.config_found is False


def test_detect_ecosystem_single_package(tmp_path, make_pkg):
    make_pkg("solo")
    eco = detect_ecosystem(tmp_path)
    assert eco.kind == "single"
    assert eco.mode == "minimal"
    assert [p.name for p in eco.packages] == ["solo"]


def test_detect_ecosystem_three_packages_is_ecosystem(tmp_path, make_pkg):
    make_pkg("a")
    make_pkg("b")
    make_pkg("c")
    eco = detect_ecosystem(tmp_path)
    assert eco.kind == "ecosystem"
    assert eco.mode == "standard"  # 2-4 packages
    assert len(eco.packages) == 3


def test_detect_ecosystem_five_packages_is_full(tmp_path, make_pkg):
    for letter in "abcde":
        make_pkg(letter)
    eco = detect_ecosystem(tmp_path)
    assert eco.kind == "ecosystem"
    assert eco.mode == "full"  # ≥5 packages


def test_detect_ecosystem_hybrid_requires_config(tmp_path, make_pkg):
    make_pkg("a")
    make_pkg("b")
    (tmp_path / "docs").mkdir()  # non-package sibling — does NOT auto-hybrid

    eco_no_config = detect_ecosystem(tmp_path)
    assert eco_no_config.kind == "ecosystem"  # strict: no config → not hybrid

    (tmp_path / ".rforge.yaml").write_text("kind: hybrid\n")
    eco_with_config = detect_ecosystem(tmp_path)
    assert eco_with_config.kind == "hybrid"
    assert eco_with_config.config_found is True


def test_detect_ecosystem_config_other_kinds_are_ignored(tmp_path, make_pkg):
    """Only 'kind: hybrid' triggers hybrid; other values fall through."""
    make_pkg("a")
    make_pkg("b")
    (tmp_path / ".rforge.yaml").write_text("kind: ecosystem\n")
    eco = detect_ecosystem(tmp_path)
    assert eco.kind == "ecosystem"
    assert eco.config_found is True


def test_detect_ecosystem_enriches_packages_from_manifest(tmp_path, make_pkg):
    make_pkg("medfit")
    make_pkg("probmed")
    (tmp_path / "hub").mkdir()
    (tmp_path / "hub" / "ECOSYSTEM-MANIFEST.yaml").write_text(
        "ecosystem: testverse\n"
        "packages:\n"
        "  - name: medfit\n"
        "    role: Foundation\n"
        "    cran: submitted\n"
        "  - name: probmed\n"
        "    role: P_med\n",
        encoding="utf-8",
    )
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: hub/ECOSYSTEM-MANIFEST.yaml\n", encoding="utf-8"
    )

    eco = detect_ecosystem(tmp_path)
    by_name = {p.name: p for p in eco.packages}
    assert by_name["medfit"].manifest is not None
    assert by_name["medfit"].manifest.role == "Foundation"
    assert by_name["medfit"].manifest.cran == "submitted"
    assert by_name["probmed"].manifest.role == "P_med"
    assert eco.manifest_path is not None
    assert eco.manifest_path.endswith("ECOSYSTEM-MANIFEST.yaml")
    # full match → no drift
    assert eco.drift.manifest_only == []
    assert eco.drift.disk_only == []


def test_detect_ecosystem_manifest_order_preserves_declared_order(tmp_path, make_pkg):
    """Issue #20: `manifest_order` is the manifest's declared package order
    (not disk/alphabetical), exposed for curated `/rforge:status` rendering."""
    make_pkg("medfit")
    make_pkg("probmed")
    (tmp_path / "hub").mkdir()
    # Declared reverse-alphabetical so it can't accidentally match disk order.
    (tmp_path / "hub" / "ECOSYSTEM-MANIFEST.yaml").write_text(
        "ecosystem: testverse\n"
        "packages:\n"
        "  - name: probmed\n"
        "    role: P_med\n"
        "  - name: medfit\n"
        "    role: Foundation\n",
        encoding="utf-8",
    )
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: hub/ECOSYSTEM-MANIFEST.yaml\n", encoding="utf-8"
    )

    eco = detect_ecosystem(tmp_path)
    assert eco.manifest_order == ["probmed", "medfit"]
    # and it round-trips through to_dict() for consumers like /rforge:status
    assert eco.to_dict()["manifest_order"] == ["probmed", "medfit"]


def test_detect_ecosystem_without_manifest_has_empty_manifest_order(tmp_path, make_pkg):
    """Issue #20: zero-manifest case → empty manifest_order (never None)."""
    make_pkg("a")
    make_pkg("b")
    eco = detect_ecosystem(tmp_path)
    assert eco.manifest_order == []
    assert eco.to_dict()["manifest_order"] == []


def test_detect_ecosystem_without_manifest_has_no_enrichment(tmp_path, make_pkg):
    """Regression: zero-manifest behavior is unchanged."""
    make_pkg("a")
    make_pkg("b")
    eco = detect_ecosystem(tmp_path)
    assert eco.manifest_path is None
    assert all(p.manifest is None for p in eco.packages)
    assert eco.drift.manifest_only == []
    assert eco.drift.disk_only == []


def test_manifest_path_escape_is_ignored(tmp_path, make_pkg):
    """Issue #19: a `manifest:` resolving outside the ecosystem root is ignored
    (no path escape) — enrichment is skipped, never raises."""
    make_pkg("medfit")
    # a real manifest, but OUTSIDE the ecosystem root
    outside = tmp_path.parent / "outside-ECOSYSTEM.yaml"
    outside.write_text("ecosystem: x\npackages:\n  - name: medfit\n    role: Foundation\n",
                       encoding="utf-8")
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: ../outside-ECOSYSTEM.yaml\n", encoding="utf-8"
    )
    eco = detect_ecosystem(tmp_path)
    assert eco.manifest_path is None  # rejected — not read
    assert all(p.manifest is None for p in eco.packages)
    outside.unlink()


def test_detect_ecosystem_reports_manifest_drift(tmp_path, make_pkg):
    make_pkg("medfit")
    make_pkg("stray")  # on disk, absent from manifest
    (tmp_path / "ECOSYSTEM-MANIFEST.yaml").write_text(
        "packages:\n  - name: medfit\n  - name: ghost\n",  # ghost: in manifest, not on disk
        encoding="utf-8",
    )
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: ECOSYSTEM-MANIFEST.yaml\n", encoding="utf-8"
    )
    eco = detect_ecosystem(tmp_path)
    assert eco.drift.manifest_only == ["ghost"]
    assert eco.drift.disk_only == ["stray"]


def test_detect_ecosystem_manifest_match_is_case_insensitive(tmp_path, make_pkg):
    make_pkg("rmediation")  # dir/package lowercase
    make_pkg("x")
    make_pkg("y")
    (tmp_path / "ECOSYSTEM-MANIFEST.yaml").write_text(
        "packages:\n  - name: RMediation\n    role: CIs\n",  # manifest uses canonical case
        encoding="utf-8",
    )
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: ECOSYSTEM-MANIFEST.yaml\n", encoding="utf-8"
    )
    eco = detect_ecosystem(tmp_path)
    by_name = {p.name: p for p in eco.packages}
    assert by_name["rmediation"].manifest is not None
    assert by_name["rmediation"].manifest.role == "CIs"
    assert eco.drift.manifest_only == []  # matched case-insensitively, not drift


def test_detect_ecosystem_missing_manifest_file_degrades(tmp_path, make_pkg):
    """Configured manifest path that doesn't exist → no enrichment, no raise."""
    make_pkg("a")
    make_pkg("b")
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: nope/MISSING.yaml\n", encoding="utf-8"
    )
    eco = detect_ecosystem(tmp_path)
    assert eco.manifest_path is None
    assert all(p.manifest is None for p in eco.packages)


def test_ecosystem_to_dict_is_json_serializable(tmp_path, make_pkg):
    import json

    make_pkg("foo", imports=["bar"])
    make_pkg("bar")
    eco = detect_ecosystem(tmp_path)
    payload = json.dumps(eco.to_dict())
    parsed = json.loads(payload)
    assert parsed["kind"] == "ecosystem"
    assert {p["name"] for p in parsed["packages"]} == {"foo", "bar"}


# ───────────────────────── format_text (detect output) ─────────────────────────


def test_format_text_surfaces_manifest_role_and_drift(tmp_path, make_pkg):
    make_pkg("medfit")
    make_pkg("stray")  # on disk, not in manifest → disk_only drift
    (tmp_path / "ECOSYSTEM-MANIFEST.yaml").write_text(
        "packages:\n  - name: medfit\n    role: Foundation engine\n  - name: ghost\n",
        encoding="utf-8",
    )
    (tmp_path / ".rforge.yaml").write_text(
        "manifest: ECOSYSTEM-MANIFEST.yaml\n", encoding="utf-8"
    )
    out = format_text(detect_ecosystem(tmp_path))
    assert "Foundation engine" in out  # role surfaced inline
    assert "manifest:" in out.lower()  # manifest line in header
    assert "drift" in out.lower()  # drift section present
    assert "ghost" in out  # manifest_only entry listed


def test_format_text_no_manifest_is_unchanged(tmp_path, make_pkg):
    """Regression: without a manifest, no manifest/drift lines appear."""
    make_pkg("a")
    make_pkg("b")
    out = format_text(detect_ecosystem(tmp_path))
    assert "manifest:" not in out.lower()
    assert "drift" not in out.lower()


# ───────────────────────── Error paths ─────────────────────────


def test_detect_ecosystem_missing_path_raises(tmp_path):
    """Path that does not exist on disk → FileNotFoundError."""
    missing = tmp_path / "definitely-not-here"
    with pytest.raises(FileNotFoundError, match="does not exist"):
        detect_ecosystem(missing)


def test_detect_ecosystem_file_path_raises(tmp_path, make_pkg):
    """Path that exists but is a file (not a directory) → NotADirectoryError."""
    pkg = make_pkg("solo")
    desc_file = pkg / "DESCRIPTION"  # exists but is a file
    with pytest.raises(NotADirectoryError, match="not a directory"):
        detect_ecosystem(desc_file)


def test_discovery_cli_exits_1_on_missing_path(tmp_path):
    """CLI: missing path → exit 1, error on stderr.

    Invoked via `python3 -m lib.discovery` (lib/ is a Python package).
    """
    import subprocess
    from pathlib import Path as _P

    repo_root = _P(__file__).resolve().parent.parent
    result = subprocess.run(
        ["python3", "-m", "lib.discovery",
         "--path", str(tmp_path / "nope"), "--format", "json"],
        cwd=repo_root, capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert "does not exist" in result.stderr
    assert result.stdout == ""  # nothing on stdout


# ───────────────────── `.rforge.yaml` allowlist reader ─────────────────────
#
# `_read_site_allowlist` is a thin wrapper over `_read_allowlist(root, section)`
# so `site.allowlist` and `docs.allowlist` share one parser. The cases below are
# run against both sections; the `site` rows pin the pre-refactor behavior.


def _yaml(tmp_path: Path, text: str) -> Path:
    (tmp_path / ".rforge.yaml").write_text(text, encoding="utf-8", newline="")
    return tmp_path


@pytest.fixture(params=["site", "docs"])
def section(request):
    return request.param


def _read(root, section):
    from lib import discovery

    return discovery._read_allowlist(root, section)


def test_allowlist_absent_file(tmp_path, section):
    assert _read(tmp_path, section) == ([], False)


def test_allowlist_absent_key(tmp_path, section):
    _yaml(tmp_path, "manifest:\n  name: x\n")
    assert _read(tmp_path, section) == ([], False)


def test_allowlist_section_without_allowlist_key(tmp_path, section):
    _yaml(tmp_path, f"{section}:\n  other: 1\n")
    assert _read(tmp_path, section) == ([], False)


def test_allowlist_block_list(tmp_path, section):
    _yaml(tmp_path, f"{section}:\n  allowlist:\n    - a.md\n    - b/c.md::scannability\n")
    assert _read(tmp_path, section) == (["a.md", "b/c.md::scannability"], False)


def test_allowlist_inline_comments_stripped(tmp_path, section):
    _yaml(tmp_path, f"{section}:\n  allowlist:\n    - a.md # keep\n    # whole-line comment\n    - b.md\n")
    assert _read(tmp_path, section) == (["a.md", "b.md"], False)


def test_allowlist_scalar_is_malformed(tmp_path, section):
    _yaml(tmp_path, f"{section}:\n  allowlist: a.md\n")
    assert _read(tmp_path, section) == ([], True)


def test_allowlist_empty_block_is_malformed(tmp_path, section):
    _yaml(tmp_path, f"{section}:\n  allowlist:\n")
    assert _read(tmp_path, section) == ([], True)


def test_allowlist_crlf(tmp_path, section):
    _yaml(tmp_path, f"{section}:\r\n  allowlist:\r\n    - a.md\r\n    - b.md\r\n")
    assert _read(tmp_path, section) == (["a.md", "b.md"], False)


def test_allowlist_sections_do_not_bleed(tmp_path):
    _yaml(tmp_path, "site:\n  allowlist:\n    - s.md\ndocs:\n  allowlist:\n    - d.md\n")
    assert _read(tmp_path, "site") == (["s.md"], False)
    assert _read(tmp_path, "docs") == (["d.md"], False)


def test_allowlist_sibling_section_key_not_read(tmp_path):
    # `docs:` has no allowlist; a sibling `site.allowlist` must not leak into it.
    _yaml(tmp_path, "docs:\n  other: 1\nsite:\n  allowlist:\n    - s.md\n")
    assert _read(tmp_path, "docs") == ([], False)


def test_allowlist_stops_at_sibling_key(tmp_path, section):
    _yaml(tmp_path, f"{section}:\n  allowlist:\n    - a.md\n  other: 1\n    - not-an-entry\n")
    assert _read(tmp_path, section) == (["a.md"], False)


def test_site_wrapper_matches_helper(tmp_path):
    from lib import discovery

    _yaml(tmp_path, "site:\n  allowlist:\n    - a.md\n")
    assert discovery._read_site_allowlist(tmp_path) == discovery._read_allowlist(tmp_path, "site") == (["a.md"], False)
    assert discovery._read_site_allowlist(tmp_path / "missing") == ([], False)


# --- read_site_profile (#262, T3) -------------------------------------------

def _profile(tmp_path, text):
    from lib import discovery
    (tmp_path / ".rforge.yaml").write_text(text, encoding="utf-8")
    return discovery.read_site_profile(tmp_path)


def test_site_profile_reads_two_scalar_keys(tmp_path):
    got = _profile(tmp_path, "site:\n  profile: mediationverse\n  layout: B  # hub layout\n")
    assert got == {"profile": "mediationverse", "layout": "B", "duplicates": [], "malformed": False}


def test_site_profile_absent_is_all_none(tmp_path):
    from lib import discovery
    assert discovery.read_site_profile(tmp_path)["profile"] is None  # no file
    assert _profile(tmp_path, "manifest: m.yaml\n")["profile"] is None  # no site key


def test_site_profile_coexists_with_the_allowlist(tmp_path):
    from lib import discovery
    _profile(tmp_path, "site:\n  profile: mediationverse\n  allowlist:\n    - a.md\n")
    assert discovery._read_site_allowlist(tmp_path) == (["a.md"], False)
    assert discovery.read_site_profile(tmp_path)["profile"] == "mediationverse"


def test_site_profile_reports_duplicate_keys_and_sections(tmp_path):
    got = _profile(tmp_path, "site:\n  profile: a\n  profile: b\n")
    assert got["duplicates"] == ["site.profile"]
    got = _profile(tmp_path, "site:\n  profile: a\nsite:\n  layout: B\n")
    assert "site" in got["duplicates"]


def test_site_profile_flow_style_and_block_scalars_are_malformed(tmp_path):
    assert _profile(tmp_path, "site: {profile: mediationverse}\n")["malformed"] is True
    assert _profile(tmp_path, "site:\n  profile: |\n    mediationverse\n")["malformed"] is True
    assert _profile(tmp_path, "site:\n  profile:\n")["malformed"] is True  # empty value
