"""`lib/_sitestd.py`: stylesheet and template rules, and the INCOMPLETE contract (#262, T4 to T6)."""
import builtins
import json
import os
import shutil
import struct
import subprocess
import sys
import time
import zlib
from pathlib import Path

import pytest

from lib import _sitestd

from lib import _sitemarks  # noqa: E402

ASSETS = Path(_sitestd.__file__).resolve().parent / "sitestd_assets"
CONFIG = ("template:\n  bootstrap: 5\n  light-switch: true\n  bslib:\n    primary: '#0054AD'\n"
          "    base_font: {google: Inter}\n    heading_font: {google: Montserrat}\n    code_font: {google: Fira Code}\n")
SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-30 0 460 460"><path d="M0 0"/></svg>'


def png(w=96, h=96):
    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"\x00" * (w * 3 + 1) * h)) + chunk(b"IEND", b""))


def artwork(root):
    """The mark, package logo and favicon set a conforming site has."""
    for d in ("pkgdown/brand", "pkgdown/favicon", "man/figures"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "pkgdown" / "brand" / "pkg.svg").write_text(SVG, encoding="utf-8")
    (root / "man" / "figures" / "logo.png").write_bytes(png())
    (root / "pkgdown" / "favicon" / "a.png").write_bytes(png())
    (root / "pkgdown" / "favicon" / "site.webmanifest").write_text('{"icons": [{"src": "a.png", "sizes": "96x96"}]}')


@pytest.fixture(autouse=True)
def _no_badge_audit(monkeypatch, request):
    """Fixtures here have no README; the badge call has its own tests (tests/test_sitemarks.py)."""
    monkeypatch.setattr(_sitemarks, "check_badges", lambda root, bundle: ([], None))


def site(tmp_path, config=CONFIG, scss=None, profile="site:\n  profile: mediationverse\n", buildignore=True):
    (tmp_path / "DESCRIPTION").write_text("Package: pkg\nVersion: 0.1.0\n", encoding="utf-8")
    (tmp_path / ".rforge.yaml").write_text(profile, encoding="utf-8")
    (tmp_path / "_pkgdown.yml").write_text(config, encoding="utf-8")
    (tmp_path / "pkgdown").mkdir(exist_ok=True)
    (tmp_path / "pkgdown" / "extra.scss").write_text(
        scss if scss is not None else (ASSETS / "extra.scss").read_text(encoding="utf-8"), encoding="utf-8", newline="")
    if buildignore:
        (tmp_path / ".Rbuildignore").write_text("^_pkgdown\\.yml$\n^pkgdown$\n", encoding="utf-8")
    artwork(tmp_path)
    return tmp_path


def checks(stage):
    return [(f["check"], f["severity"]) for f in stage["findings"]]


def test_conforming_site_is_complete_and_clean(tmp_path):
    stage = _sitestd.audit(site(tmp_path))
    assert stage["state"] == "complete" and stage["findings"] == [] and stage["bundle"] == "yazd-standard v1"


def test_every_finding_carries_the_bundle_version(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config="template:\n  bootswatch: litera\n"))
    assert stage["findings"] and all(f["bundle"] == "yazd-standard v1" for f in stage["findings"])


def test_package_local_rules_are_free(tmp_path):
    scss = (ASSETS / "extra.scss").read_text(encoding="utf-8").replace(
        "/* >>> package-local */\n", "/* >>> package-local */\n.mine { color: red; }\n")
    assert _sitestd.audit(site(tmp_path, scss=scss))["findings"] == []


def test_edited_core_is_an_error(tmp_path):
    scss = (ASSETS / "extra.scss").read_text(encoding="utf-8").replace("--yz-", "--zz-", 1)
    assert ("standard-stylesheet", "error") in checks(_sitestd.audit(site(tmp_path, scss=scss)))


def test_crlf_core_is_normalized(tmp_path):
    scss = (ASSETS / "extra.scss").read_text(encoding="utf-8").replace("\n", "\r\n")
    assert _sitestd.audit(site(tmp_path, scss=scss))["findings"] == []


@pytest.mark.parametrize("mutate", [
    lambda t: t.replace("/* >>> yazd-standard v1 (do not edit) */\n", "", 1),          # missing begin
    lambda t: t + t,                                                                   # duplicated markers
    lambda t: t.replace("/* <<< package-local */", "").replace("/* >>> package-local */", "/* <<< package-local */\n/* >>> package-local */"),  # reordered
    lambda t: ".stray { x: y; }\n" + t,                                                # rule outside the zones
])
def test_malformed_markers_are_errors(tmp_path, mutate):
    scss = mutate((ASSETS / "extra.scss").read_text(encoding="utf-8"))
    assert ("standard-stylesheet", "error") in checks(_sitestd.audit(site(tmp_path, scss=scss)))


def test_missing_stylesheet_is_an_error(tmp_path):
    root = site(tmp_path)
    (root / "pkgdown" / "extra.scss").unlink()
    assert ("standard-stylesheet", "error") in checks(_sitestd.audit(root))


@pytest.mark.parametrize("config, expect", [
    ("template:\n  bootswatch: litera\n", "template.bootswatch"),
    ("template:\n  theme: arrow-light\n", "template.theme"),
    ("template:\n  package: other\n", "template.package"),
    ("template:\n  bslib:\n    preset: shiny\n", "template.bslib.preset"),
    ("template:\n  bslib:\n    bootswatch: litera\n", "template.bslib.bootswatch"),
])
def test_banned_template_keys_are_errors(tmp_path, config, expect):
    stage = _sitestd.audit(site(tmp_path, config=config))
    assert any(f["severity"] == "error" and expect in f["message"] for f in stage["findings"])


def test_unknown_template_keys_warn(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config=CONFIG.replace("  bootstrap: 5\n", "  bootstrap: 5\n  mystery: 1\n")))
    assert checks(stage) == [("standard-template", "warn")] and "template.mystery" in stage["findings"][0]["message"]
    assert "light-switch" in stage["findings"][0]["message"]  # listed among the known keys


def test_every_config_candidate_is_checked(tmp_path):
    root = site(tmp_path)
    (root / "inst").mkdir()
    (root / "inst" / "_pkgdown.yml").write_text("template:\n  bootswatch: litera\n", encoding="utf-8")
    assert any(f["file"] == "inst/_pkgdown.yml" and f["severity"] == "error" for f in _sitestd.audit(root)["findings"])


def test_missing_buildignore_entries_warn(tmp_path):
    stage = _sitestd.audit(site(tmp_path, buildignore=False))
    assert [c for c, _ in checks(stage)].count("standard-buildignore") == 2


def test_no_profile_is_incomplete_not_clean(tmp_path):
    stage = _sitestd.audit(site(tmp_path, profile="manifest: m.yaml\n"))
    assert stage["state"] == "incomplete" and "nothing was audited" in stage["reasons"][0]


def test_unsupported_profile_duplicates_and_malformed_are_incomplete(tmp_path):
    assert _sitestd.audit(site(tmp_path, profile="site:\n  profile: other\n"))["state"] == "incomplete"
    assert _sitestd.audit(site(tmp_path, profile="site:\n  profile: mediationverse\n  profile: other\n"))["state"] == "incomplete"
    assert _sitestd.audit(site(tmp_path, profile="site:\n  profile: mediationverse\nsite:\n  profile: mediationverse\n"))["state"] == "incomplete"


def test_bad_yaml_is_incomplete(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config="template: [unclosed\n"))
    assert stage["state"] == "incomplete"


def test_no_pkgdown_config_is_incomplete(tmp_path):
    root = site(tmp_path)
    (root / "_pkgdown.yml").unlink()
    assert _sitestd.audit(root)["state"] == "incomplete"


def test_missing_pyyaml_is_incomplete_and_names_the_engine(tmp_path, monkeypatch):
    real = builtins.__import__

    def blocked(name, *a, **k):
        if name == "yaml":
            raise ImportError("blocked")
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", blocked)
    stage = _sitestd.audit(site(tmp_path))
    assert stage["state"] == "incomplete" and stage["engine_missing"] == ["PyYAML"]


def test_the_bundled_stylesheet_passes_its_own_rule(tmp_path):
    shutil.copy(ASSETS / "extra.scss", tmp_path / "x.scss")
    bundle, entry = _sitestd._bundle()
    (tmp_path / "pkgdown").mkdir(exist_ok=True)
    shutil.copy(ASSETS / "extra.scss", tmp_path / "pkgdown" / "extra.scss")
    assert _sitestd.check_stylesheet(tmp_path, bundle, entry) == []


# --- wiring through lib.docaudit (T6) ---
from lib import docaudit  # noqa: E402


def pkg(tmp_path, **kw):
    root = site(tmp_path, **kw)
    (root / "DESCRIPTION").write_text("Package: pkg\nVersion: 0.1.0\nTitle: T\n", encoding="utf-8")
    return root


def test_default_run_never_loads_the_standard_stage(tmp_path):
    rep = docaudit.audit(pkg(tmp_path, config="template:\n  bootswatch: litera\n"), package_only=True)
    assert "standard" not in rep.get("stages", {}) and not any(f["check"].startswith("standard-") for f in rep["findings"])


def test_standard_flag_adds_stage_and_findings(tmp_path):
    rep = docaudit.audit(pkg(tmp_path, config="template:\n  bootswatch: litera\n"), package_only=True, standard=True)
    assert rep["stages"]["standard"]["state"] == "complete"
    assert any(f["check"] == "standard-template" for f in rep["findings"])
    assert docaudit.exit_code(rep, "error") == 1


def test_standard_conforming_is_clean_and_exit_zero(tmp_path):
    rep = docaudit.audit(pkg(tmp_path), package_only=True, standard=True)
    assert not [f for f in rep["findings"] if f["check"].startswith("standard-")]
    assert docaudit.exit_code(rep, "warn") == 0


def test_standard_without_profile_marks_report_incomplete(tmp_path):
    rep = docaudit.audit(pkg(tmp_path, profile="manifest: m.yaml\n"), package_only=True, standard=True)
    assert rep["incomplete"] is True and rep["stages"]["standard"]["state"] == "incomplete"
    assert "standard" in docaudit.format_text(rep)


def test_standard_rejected_with_eco(tmp_path):
    with pytest.raises(SystemExit):
        docaudit.main(["--path", str(pkg(tmp_path)), "--eco", "--standard"])


# --- regressions from the adversarial review of PR 1a ---
from lib import discovery  # noqa: E402


@pytest.mark.parametrize("lines, missing", [
    (r"^_pkgdown\.yml$", 1),                       # pkgdown/ not ignored: "pkgdown" sits inside "_pkgdown"
    (r"^R/use_pkgdown\.R$", 2),
    (r"^pkgdown$", 1),                             # only the directory
    ("# ^_pkgdown\\.yml$\n# ^pkgdown$", 2),         # comments do not count
    (r"^_pkgdown\.yml$" + "\n" + r"^pkgdown$", 0),
    (r"^_pkgdown\.yml$" + "\n" + r"^pkgdown/", 0),
])
def test_buildignore_matches_real_paths(tmp_path, lines, missing):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").write_text(lines + "\n", encoding="utf-8")
    got = [f for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-buildignore"]
    assert len(got) == missing


def test_non_utf8_buildignore_is_incomplete_not_a_crash(tmp_path):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").write_bytes(b"\xff\xfe^pkgdown$\n")
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and stage["counts"]["checked"] == 0


def test_buildignore_directory_is_incomplete(tmp_path):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").mkdir()
    assert _sitestd.audit(root)["state"] == "incomplete"


def test_symlinks_leaving_the_package_are_not_read(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "extra.scss").write_text((ASSETS / "extra.scss").read_text(encoding="utf-8"), encoding="utf-8")
    (outside / "p.yml").write_text("template:\n  bootswatch: litera\n", encoding="utf-8")
    (tmp_path / "pkgroot").mkdir()
    root = site(tmp_path / "pkgroot")
    (root / "pkgdown" / "extra.scss").unlink()
    (root / "pkgdown" / "extra.scss").symlink_to(outside / "extra.scss")
    (root / "_pkgdown.yml").unlink()
    (root / "_pkgdown.yml").symlink_to(outside / "p.yml")
    stage = _sitestd.audit(root)
    assert ("standard-stylesheet", "error") in checks(stage)
    assert stage["state"] == "incomplete"
    assert all("litera" not in r for r in stage["reasons"])


def test_overlapping_markers_are_an_error(tmp_path):
    t = (ASSETS / "extra.scss").read_text(encoding="utf-8")
    scss = t.replace("*/\n/* >>> package-local */", "*/* >>> package-local */").replace("*/\n/* <<< package-local */", "*/* <<< package-local */")
    assert scss != t
    assert ("standard-stylesheet", "error") in checks(_sitestd.audit(site(tmp_path, scss=scss)))


def test_bom_in_stylesheet_is_tolerated(tmp_path):
    scss = "\ufeff" + (ASSETS / "extra.scss").read_text(encoding="utf-8")
    assert _sitestd.audit(site(tmp_path, scss=scss))["findings"] == []


@pytest.mark.parametrize("config, needle", [
    ("template:\n  bslib: litera\n", "template.bslib must be a mapping"),
    ("template:\n  params:\n    bootswatch: litera\n", "template.params.bootswatch"),  # bypass via params
])
def test_template_walk_has_no_blind_spots(tmp_path, config, needle):
    stage = _sitestd.audit(site(tmp_path, config=config))
    assert any(f["severity"] == "error" and needle in f["message"] for f in stage["findings"])


def test_empty_pkgdown_config_does_not_crash(tmp_path):
    assert _sitestd.audit(site(tmp_path, config=""))["state"] in ("complete", "incomplete")


def test_unreadable_candidate_does_not_crash(tmp_path, monkeypatch):
    root = site(tmp_path)
    real = Path.is_file

    def boom(self):
        if self.name == "_pkgdown.yml" and self.parent.name == "inst":
            raise PermissionError("denied")
        return real(self)

    monkeypatch.setattr(Path, "is_file", boom)
    assert _sitestd.audit(root)["state"] == "incomplete"


@pytest.mark.parametrize("text, expect", [
    ("site:\n  other:\n    profile: mediationverse\n", {"profile": None}),                      # nested, not a child
    ("site:\n  notes: |\n    profile: mediationverse\n", {"profile": None}),                    # block-scalar body
    ("site:\n  profile: mediationverse\n  other:\n    profile: x\n", {"profile": "mediationverse", "dup": False}),
    ("\ufeffsite:\n  profile: mediationverse\n", {"profile": "mediationverse"}),                # BOM tolerated
    ('site:\n  profile: ""\n', {"malformed": True}),
    ("site:\n  profile: \"mediationverse'\n", {"malformed": True}),                           # mismatched quotes
    ("site:\n  profile:mediationverse\n", {"malformed": True}),                                 # no space after colon
    ("site:\n  profile : mediationverse\n", {"malformed": True}),                               # space before colon
    ('"site":\n  profile: mediationverse\n', {"profile": None}),                               # audit() then defers to the YAML parser
    ("site:\n\tprofile: mediationverse\n", {"malformed": True}),                                # tab indent
    ("site:\n  \"profile\": mediationverse\n", {"malformed": True}),
    ("site:\n  profile: 'mediationverse'\n", {"profile": "mediationverse"}),
])
def test_read_site_profile_edge_cases(tmp_path, text, expect):
    (tmp_path / ".rforge.yaml").write_text(text, encoding="utf-8")
    got = discovery.read_site_profile(tmp_path)
    for key, value in expect.items():
        if key == "dup":
            assert (not got["duplicates"]) == (not value)
        else:
            assert got[key] == value, (text, got)


def test_standard_with_eco_is_rejected_by_audit_too(tmp_path):
    with pytest.raises(ValueError):
        docaudit.audit(pkg(tmp_path), eco=True, standard=True)


def test_standard_in_a_multi_package_root_is_a_usage_error_not_a_traceback(tmp_path):
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        (tmp_path / name / "DESCRIPTION").write_text(f"Package: {name}\nVersion: 1\n", encoding="utf-8")
    (tmp_path / ".rforge.yaml").write_text("manifest:\n  packages:\n    - name: a\n    - name: b\n", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        docaudit.main(["--path", str(tmp_path), "--standard"])
    assert exc.value.code == 2


def test_non_mapping_pkgdown_file_is_incomplete(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config="- a\n- b\n"))
    assert stage["state"] == "incomplete" and "mapping" in stage["reasons"][0]


# --- regressions from the second review round ---
def test_buildignore_rule_for_one_file_does_not_cover_the_directory(tmp_path):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").write_text("^_pkgdown\\.yml$\n^pkgdown/extra\\.scss$\n\\.scss$\n", encoding="utf-8")
    got = [f for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-buildignore"]
    assert len(got) == 1 and "pkgdown/" in got[0]["message"]


def test_buildignore_follows_the_config_file_actually_used(tmp_path):
    root = site(tmp_path, buildignore=False)
    (root / "_pkgdown.yaml").write_text("template:\n  bootstrap: 5\n", encoding="utf-8")
    (root / "_pkgdown.yml").unlink()
    (root / ".Rbuildignore").write_text("^_pkgdown\\.yml$\n^pkgdown$\n", encoding="utf-8")
    got = [f for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-buildignore"]
    assert len(got) == 1 and "_pkgdown.yaml" in got[0]["message"]


def test_rforge_yaml_link_leaving_the_package_is_not_read(tmp_path):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "r.yaml").write_text("site:\n  profile: mediationverse\n", encoding="utf-8")
    (tmp_path / "p").mkdir()
    root = site(tmp_path / "p")
    (root / ".rforge.yaml").unlink()
    (root / ".rforge.yaml").symlink_to(tmp_path / "out" / "r.yaml")
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and "outside" in stage["reasons"][0]


@pytest.mark.parametrize("profile", [
    "site:\n  profile: mediationverse\n    other\n",       # continuation line: YAML reads "mediationverse other"
    "site:\n    profile: mediationverse\n  layout: B\n",   # invalid dedent
    "site:\n  profile: mediationverse\n  - foo\n",        # sequence item beside the keys
    "site:\n  profile\": mediationverse\n",                # stray quote on the key
])
def test_ambiguous_rforge_yaml_is_incomplete(tmp_path, profile):
    stage = _sitestd.audit(site(tmp_path, profile=profile))
    assert stage["state"] == "incomplete"


def test_unreadable_rforge_yaml_is_not_the_same_as_absent(tmp_path):
    root = site(tmp_path)
    (root / ".rforge.yaml").write_bytes(b"site:\n  profile: \xff\n")
    assert discovery.read_site_profile(root)["malformed"] is True


def test_non_mapping_template_params_is_an_error(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config="template:\n  params: litera\n"))
    assert any(f["severity"] == "error" and "params" in f["message"] for f in stage["findings"])


def test_unreadable_stylesheet_is_incomplete_not_complete(tmp_path):
    root = site(tmp_path)
    (root / "pkgdown" / "extra.scss").unlink()
    (root / "pkgdown" / "extra.scss").mkdir()
    assert _sitestd.audit(root)["state"] == "incomplete"


def test_audit_rejects_eco_even_on_an_empty_scope(tmp_path):
    with pytest.raises(ValueError):
        docaudit.audit(tmp_path, eco=True, standard=True)


# --- third round: PyYAML is the authority ---
def test_zero_indent_list_under_site_is_valid(tmp_path):
    prof = "site:\n  allowlist:\n  - README.md\n  profile: mediationverse\n"
    assert discovery.read_site_profile(site(tmp_path, profile=prof))["malformed"] is False
    assert _sitestd.audit(site(tmp_path, profile=prof))["state"] == "complete"


@pytest.mark.parametrize("profile", [
    "site: {profile: mediationverse}\n",                          # flow style
    "site: {profile: mediationverse, layout: B}\n",
    '"site":\n  "profile": mediationverse\n',                      # quoted keys
    "site:\n  profile: |\n    mediationverse\n",                 # block scalar
    "site:\n  profile: >-\n    mediationverse\n",
    "site: &s\n  profile: &p mediationverse\nother: *p\n",        # anchors
    "site :\n  profile : mediationverse\n",                       # space before the colon
    "site:\n  profile: mediationverse\n  layout:\n",             # empty layout
])
def test_valid_exotic_rforge_yaml_forms_are_audited_not_incomplete(tmp_path, profile):
    stage = _sitestd.audit(site(tmp_path, profile=profile))
    assert stage["state"] == "complete", stage["reasons"]


@pytest.mark.parametrize("profile", [
    "site: {profile: other, profile: mediationverse}\n",           # duplicate key in flow style
    '"site":\n  profile: other\nsite:\n  profile: mediationverse\n',
    "site:\n  profile: other\n  profile: mediationverse\n",
    "d: 1\nd: 2\nsite: {profile: mediationverse}\n",                    # plain duplicate before the site
    "? 2020-01-01\n: a\n? 2020-01-01\n: b\nsite: {profile: mediationverse}\n",
    "? .nan\n: a\n? .nan\n: b\nsite: {profile: mediationverse}\n",  # nan keys
    "? 2020-01-01\n: a\n? 2020-01-01\n: b\nsite: {profile: mediationverse}\n",  # date keys (repeated on purpose)
    "true: a\n1: b\nsite: {profile: mediationverse}\n",              # bool and int collide
    "1: a\n1.0: b\nsite: {profile: mediationverse}\n",               # int and float collide
    "~: a\nnull: b\nsite: {profile: mediationverse}\n",              # null duplicate key
])
def test_duplicate_keys_stay_incomplete_by_duplicate_detection(tmp_path, profile):
    stage = _sitestd.audit(site(tmp_path, profile=profile))
    assert stage["state"] == "incomplete" and stage["findings"] == []
    assert "duplicate" in stage["reasons"][0]


@pytest.mark.parametrize("profile", [
    "base: &b {profile: other}\nsite:\n  <<: *b\n  profile: mediationverse\n",   # merge key hides a duplicate
    "base: &b {profile: mediationverse}\nsite:\n  <<: *b\n",
    "site: {profile: mediationverse}\n---\nsite: {profile: other}\n",              # multi-document
    "site:\n  profile: mediationverse\n  layout: [B]\n",
    "site:\n  profile: mediationverse\n  layout: yes\n",
    "site:\n  profile: true\n",
    "site:\n  profile: [mediationverse]\n",
    "site: mediationverse\n",
    '""\n',
    "0\n",
    "? [a]\n: 1\nsite: {profile: mediationverse}\n",                # unhashable key
    "site: {profile: mediationverse}\nt: 1:30\n? 1:30\n: x\n? 90\n: y\n",  # sexagesimal keys collide
])
def test_wrong_types_merge_keys_and_multi_document_are_incomplete(tmp_path, profile):
    stage = _sitestd.audit(site(tmp_path, profile=profile))
    assert stage["state"] == "incomplete" and stage["findings"] == []
    assert "unambiguously" in stage["reasons"][0]
    assert "mediationverse" not in stage["reasons"][0]  # reasons never quote file text


@pytest.mark.parametrize("profile", [
    "site: !!set {a, b}\n",
    "x: !!set {a, a}\nsite: {profile: mediationverse}\n",              # container tag on a sibling key
    "x: !!omap [a: 1, a: 1]\nsite: {profile: mediationverse}\n",
    "site: {profile: mediationverse}\nb: !!binary YQ==\n",
    "site: {profile: !!str mediationverse}\n",
    "site: !!python/object:os.system {}\n",
    "? !!binary YQ==\n: a\n? !!binary YQ==\n: b\nsite: {profile: mediationverse}\n",
])
def test_explicit_tags_are_rejected_as_tags(tmp_path, profile):
    stage = _sitestd.audit(site(tmp_path, profile=profile))
    assert stage["state"] == "incomplete" and stage["findings"] == []
    assert "explicit YAML tag" in stage["reasons"][0]


def test_top_level_sequence_is_rejected_as_not_a_mapping(tmp_path):
    stage = _sitestd.audit(site(tmp_path, profile="- site\n"))
    assert stage["state"] == "incomplete" and "top level is not a mapping" in stage["reasons"][0]


def test_unexpected_parser_errors_are_ambiguous_not_crashes(tmp_path, monkeypatch):
    import yaml
    monkeypatch.setattr(yaml, "parse", lambda *a, **k: (_ for _ in ()).throw(KeyError("x")))
    stage = _sitestd.audit(site(tmp_path))
    assert stage["state"] == "incomplete" and "unambiguously" in stage["reasons"][0]


def test_alias_dereferenced_into_profile_is_audited(tmp_path):
    stage = _sitestd.audit(site(tmp_path, profile="p: &p mediationverse\nsite:\n  profile: *p\n"))
    assert stage["state"] == "complete", stage["reasons"]


def test_unreadable_or_directory_rforge_yaml_is_incomplete_without_crash(tmp_path):
    root = site(tmp_path)
    (root / ".rforge.yaml").unlink()
    (root / ".rforge.yaml").mkdir()
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and "IsADirectoryError" in stage["reasons"][0]
    (root / ".rforge.yaml").rmdir()
    (root / ".rforge.yaml").write_bytes(b"site: \xff\n")
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and "UnicodeDecodeError" in stage["reasons"][0]


def test_exotic_form_with_other_profile_stays_out_of_scope(tmp_path):
    stage = _sitestd.audit(site(tmp_path, profile="site: {profile: other}\n"))
    assert stage["state"] == "incomplete" and "unsupported" in stage["reasons"][0] and stage["findings"] == []


def test_missing_pyyaml_is_incomplete(tmp_path, monkeypatch):
    monkeypatch.setitem(__import__("sys").modules, "yaml", None)
    stage = _sitestd.audit(site(tmp_path))
    assert stage["state"] == "incomplete" and stage["engine_missing"] == ["PyYAML"] and stage["findings"] == []


def test_parsed_profile_reads_profile_and_layout(tmp_path):
    f = tmp_path / ".rforge.yaml"
    f.write_text("site: {profile: mediationverse, layout: B}\n", encoding="utf-8")
    assert _sitestd._parsed_profile(f) == {"profile": "mediationverse", "layout": "B"}
    f.write_text("site:\n  profile: mediationverse\n  layout:\n", encoding="utf-8")
    assert _sitestd._parsed_profile(f) == {"profile": "mediationverse", "layout": None}


def test_missing_config_is_reported_even_after_an_earlier_incomplete(tmp_path):
    root = site(tmp_path)
    (root / "_pkgdown.yml").unlink()
    (root / "pkgdown" / "extra.scss").unlink()
    (root / "pkgdown" / "extra.scss").mkdir()
    reasons = " ".join(_sitestd.audit(root)["reasons"])
    assert "no pkgdown configuration" in reasons and "extra.scss" in reasons


def test_buildignore_with_bom_still_matches(tmp_path):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").write_text("\ufeff^_pkgdown\\.yml$\n^pkgdown$\n", encoding="utf-8")
    assert not [f for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-buildignore"]


# --- fourth round ---
def test_unrelated_rule_matching_the_old_probe_name_does_not_cover_pkgdown(tmp_path):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").write_text("^_pkgdown\\.yml$\n.rforge\n", encoding="utf-8")
    got = [f for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-buildignore"]
    assert len(got) == 1 and "pkgdown/" in got[0]["message"]


@pytest.mark.parametrize("profile", [
    "site :\n  profile: other\nsite:\n  profile: mediationverse\n",
    "site:\n  profile: other\n  ? profile\n  : mediationverse\n",
    'site:\n  profile: other\n  "pro\\x66ile": mediationverse\n',
])
def test_duplicate_keys_in_any_yaml_form_are_incomplete(tmp_path, profile):
    assert _sitestd.audit(site(tmp_path, profile=profile))["state"] == "incomplete"


def test_quoted_site_prefixed_keys_are_valid(tmp_path):
    prof = 'site_url: x\n"site_url": y\n' if False else "'sitemap': true\nsite:\n  profile: mediationverse\n"
    assert _sitestd.audit(site(tmp_path, profile=prof))["state"] == "complete"


# --- fifth round ---
@pytest.mark.parametrize("rules", ["\\.html$", "html$", "index\\.html$"])
def test_html_rules_do_not_cover_pkgdown(tmp_path, rules):
    root = site(tmp_path, buildignore=False)
    (root / ".Rbuildignore").write_text("^_pkgdown\\.yml$\n" + rules + "\n", encoding="utf-8")
    assert any("pkgdown/" in f["message"] for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-buildignore")


@pytest.mark.parametrize("profile", [
    "x: !!map hello\nsite:\n  profile: mediationverse\n",
    "x: !!map [1]\nsite:\n  profile: mediationverse\n",
    "d: 2026-02-30\nsite:\n  profile: mediationverse\n",
])
def test_yaml_constructor_errors_are_incomplete_not_a_crash(tmp_path, profile):
    assert _sitestd.audit(site(tmp_path, profile=profile))["state"] == "incomplete"


def test_symlink_loop_in_pkgdown_is_not_a_crash(tmp_path):
    root = site(tmp_path)
    (root / "pkgdown" / "extra.scss").unlink()
    (root / "pkgdown" / "extra.scss").symlink_to("extra.scss")
    stage = _sitestd.audit(root)
    assert stage["state"] in ("complete", "incomplete")


# --- gaps found by the 2026-12-21 audit of the checker ---
def messages(stage):
    return [f["message"] for f in stage["findings"]]


def only(stage, check, severity, needle):
    assert checks(stage) == [(check, severity)], messages(stage)
    assert needle in stage["findings"][0]["message"], messages(stage)


def test_stylesheet_alone_is_not_a_clean_site(tmp_path):
    root = site(tmp_path, config="template:\n  bootstrap: 5\n")
    shutil.rmtree(root / "pkgdown" / "brand")
    shutil.rmtree(root / "pkgdown" / "favicon")
    shutil.rmtree(root / "man")
    text = "\n".join(messages(_sitestd.audit(root)))
    for needle in ("light-switch", "Inter", "brand mark", "package logo", "favicon"):
        assert needle in text, needle


@pytest.mark.parametrize("remove, check, needle", [
    ("pkgdown/brand/pkg.svg", "standard-mark", "brand mark"),
    ("man/figures/logo.png", "standard-mark", "package logo"),
    ("pkgdown/favicon/site.webmanifest", "standard-favicon", "site.webmanifest"),
])
def test_each_missing_artwork_piece_warns_once(tmp_path, remove, check, needle):
    root = site(tmp_path)
    (root / remove).unlink()
    only(_sitestd.audit(root), check, "warn", needle)


def test_favicon_manifest_without_png_warns(tmp_path):
    root = site(tmp_path)
    (root / "pkgdown" / "favicon" / "a.png").unlink()
    (root / "pkgdown" / "favicon" / "site.webmanifest").write_text('{"icons": []}')
    only(_sitestd.audit(root), "standard-favicon", "warn", "PNG")


@pytest.mark.parametrize("name", ["logo.svg", "logo.png", "man/figures/logo.svg"])
def test_logo_in_any_place_pkgdown_looks_counts(tmp_path, name):
    root = site(tmp_path)
    (root / "man" / "figures" / "logo.png").unlink()
    (root / name).write_bytes(png())
    assert _sitestd.audit(root)["findings"] == []


@pytest.mark.parametrize("old, new", [
    ("  light-switch: true\n", ""),
    ("  light-switch: true\n", "  light-switch: false\n"),
    ("  light-switch: true\n", "  light-switch: 'yes'\n"),
])
def test_missing_light_switch_warns(tmp_path, old, new):
    only(_sitestd.audit(site(tmp_path, config=CONFIG.replace(old, new))), "standard-template", "warn", "light-switch: true")


@pytest.mark.parametrize("structure", ["right: [search, github]", "right: ~", "right: search"])
def test_navbar_right_without_the_switch_warns(tmp_path, structure):
    cfg = CONFIG + f"navbar:\n  structure:\n    {structure}\n"
    only(_sitestd.audit(site(tmp_path, config=cfg)), "standard-template", "warn", "lightswitch")


@pytest.mark.parametrize("navbar", [
    "navbar:\n  structure:\n    right: [search, lightswitch]\n",
    "navbar:\n  structure:\n    right: lightswitch\n",
    "navbar:\n  structure:\n    left: [lightswitch]\n    right: [search]\n",
    "navbar:\n  structure:\n    left: [reference]\n",       # right absent: pkgdown's default has the switch
    "navbar:\n  type: light\n",
])
def test_navbar_with_the_switch_is_clean(tmp_path, navbar):
    assert _sitestd.audit(site(tmp_path, config=CONFIG + navbar))["findings"] == []


@pytest.mark.parametrize("old, new, role", [
    ("    base_font: {google: Inter}\n", "", "base_font"),
    ("{google: Montserrat}", "{google: Lato}", "heading_font"),
    ("{google: Fira Code}", "Fira Code", "code_font"),  # a bare name loads no web font
])
def test_each_font_role_is_required(tmp_path, old, new, role):
    stage = _sitestd.audit(site(tmp_path, config=CONFIG.replace(old, new)))
    only(stage, "standard-template", "warn", role)


def test_missing_switch_and_fonts_are_judged_only_in_the_config_pkgdown_uses(tmp_path):
    root = site(tmp_path)
    (root / "inst").mkdir()
    (root / "inst" / "_pkgdown.yml").write_text("template:\n  bootstrap: 5\n", encoding="utf-8")
    assert [f for f in _sitestd.audit(root)["findings"] if f["check"] == "standard-template"] == []


def test_missing_markers_are_one_error_that_protects_local_rules(tmp_path):
    stage = _sitestd.audit(site(tmp_path, scss=".mine { color: red; }\n"))
    only(stage, "standard-stylesheet", "error", "package-local")
    assert str(ASSETS / "extra.scss") in stage["findings"][0]["message"]


def test_missing_stylesheet_names_the_bundled_file(tmp_path):
    root = site(tmp_path)
    (root / "pkgdown" / "extra.scss").unlink()
    only(_sitestd.audit(root), "standard-stylesheet", "error", str(ASSETS / "extra.scss"))


def local(rules):
    return (ASSETS / "extra.scss").read_text(encoding="utf-8").replace(
        "/* >>> package-local */\n", "/* >>> package-local */\n" + rules + "\n")


@pytest.mark.parametrize("rules, name", [
    (":root { --yz-link: red; }", "--yz-link"),
    ('html[data-bs-theme="dark"] { --yz-page : #000 }', "--yz-page"),
    (":root { --bs-body-font-family: serif; }", "--bs-body-font-family"),
    (".a { background: url(http://x/y.png); --bs-font-monospace: x }", "--bs-font-monospace"),
    ('.a::after { content: "/*"; }\n:root { --yz-ink: red; }\n.b::after { content: "*/"; }', "--yz-ink"),
])
def test_redeclaring_a_core_token_is_an_error(tmp_path, rules, name):
    only(_sitestd.audit(site(tmp_path, scss=local(rules))), "standard-stylesheet", "error", name)


@pytest.mark.parametrize("rules", [
    ".a { color: var(--yz-link); background: var(--yz-page, --yz-ink); }",
    ".a { --yz-mine: red; }",
    "$yz-teal: red;",
])
def test_using_tokens_is_free(tmp_path, rules):
    assert _sitestd.audit(site(tmp_path, scss=local(rules)))["findings"] == []


@pytest.mark.parametrize("rules", [
    "/* --yz-link: red; */",
    "// --yz-link: red;",
    '.a::after { content: "--yz-link: red"; }',
    '.a { background: url( /*\n don\'t */ "a.png"); --yz-link: red; }',
    ".a { background: url(a\\)//b); --yz-link: red; }",
    '.a { content: "x\r:root { --yz-link: red; }',
    '.a::after { content: "#{"/*"}"; }\n:root { --yz-link: red; }',
])
def test_a_declaration_the_scan_cannot_place_is_incomplete(tmp_path, rules):
    stage = _sitestd.audit(site(tmp_path, scss=local(rules)))
    assert stage["state"] == "incomplete" and any("--yz-link" in r and "by hand" in r for r in stage["reasons"])


@pytest.mark.parametrize("rules", [".a { color: var(--yz-link); }", ".a { --yz-mine: red; } /* a note */"])
def test_the_hidden_declaration_guard_stays_quiet(tmp_path, rules):
    assert _sitestd.audit(site(tmp_path, scss=local(rules)))["state"] == "complete"


def test_not_enforced_names_general_css_overrides(tmp_path):
    assert any("font-family" in item for item in _sitestd.audit(site(tmp_path))["not_enforced"])


def test_guide_rule_table_is_not_split():
    guide = Path(__file__).resolve().parent.parent / "docs" / "guides" / "site-standard.md"
    rows = [i for i, line in enumerate(guide.read_text(encoding="utf-8").splitlines()) if line.startswith("| `standard-")]
    assert len(rows) > 5 and rows == list(range(rows[0], rows[0] + len(rows)))


@pytest.mark.parametrize("unit", ['"\\', "url(x", "'\\"])
def test_unterminated_strings_and_urls_stay_linear(tmp_path, unit):
    root = site(tmp_path, scss=local(unit * 40000 + "\n\n:root { --yz-link: red; }"))
    start = time.monotonic()
    only(_sitestd.audit(root), "standard-stylesheet", "error", "--yz-link")
    assert time.monotonic() - start < 5


def test_override_after_a_string_with_a_line_continuation_is_reported(tmp_path):
    root = site(tmp_path, scss=local('a::after { content: "x\\\ny"; --yz-link: red; }'))
    only(_sitestd.audit(root), "standard-stylesheet", "error", "--yz-link")


@pytest.mark.parametrize("extra, needle", [
    ("navbar:\n  right:\n  - {icon: fa-github, href: x}\n", "navbar.right"),
    ("navbar:\n  components:\n    lightswitch: ~\n", "components.lightswitch"),
])
def test_other_ways_to_drop_the_switch(tmp_path, extra, needle):
    only(_sitestd.audit(site(tmp_path, config=CONFIG + extra)), "standard-template", "warn", needle)


def test_switch_and_fonts_need_bootstrap_5(tmp_path):
    assert "  bootstrap: 5\n" in CONFIG
    root = site(tmp_path, config=CONFIG.replace("  bootstrap: 5\n", ""))
    only(_sitestd.audit(root), "standard-template", "warn", "bootstrap: 5")


@pytest.mark.parametrize("rules", [
    ".a { background: URL(https://e.com/a.png); --yz-link: red; }",
    "// note\r:root { --yz-link: red; }",
])
def test_override_after_uppercase_url_or_bare_cr_is_reported(tmp_path, rules):
    only(_sitestd.audit(site(tmp_path, scss=local(rules))), "standard-stylesheet", "error", "--yz-link")


def test_secondary_config_is_not_judged_when_the_primary_is_outside(tmp_path):
    (tmp_path / "pkg").mkdir()
    root = site(tmp_path / "pkg")
    outside = tmp_path / "outside.yml"
    outside.write_text(CONFIG, encoding="utf-8")
    (root / "_pkgdown.yml").unlink()
    (root / "_pkgdown.yml").symlink_to(outside)
    (root / "inst").mkdir()
    (root / "inst" / "_pkgdown.yml").write_text("template:\n  bootstrap: 5\n", encoding="utf-8")
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete"
    assert not [f for f in stage["findings"] if f["check"] == "standard-template"], messages(stage)


def test_presence_does_not_follow_a_logo_link_out_of_the_package(tmp_path):
    (tmp_path / "pkg").mkdir()
    root = site(tmp_path / "pkg")
    (tmp_path / "elsewhere.svg").write_text("<svg/>", encoding="utf-8")
    shutil.rmtree(root / "man")
    for name in ("logo.svg", "logo.png"):
        (root / name).unlink(missing_ok=True)
    (root / "logo.svg").symlink_to(tmp_path / "elsewhere.svg")
    assert any("no package logo" in m for m in messages(_sitestd.audit(root)))


def test_png_icons_in_a_subfolder_count(tmp_path):
    root = site(tmp_path)
    favicon = root / "pkgdown" / "favicon"
    (favicon / "sub").mkdir()
    for png in list(favicon.glob("*.png")):
        png.rename(favicon / "sub" / png.name)
    stage = _sitestd.audit(root)
    assert stage["state"] == "complete" and not any("has no PNG icon" in m for m in messages(stage))


@pytest.mark.parametrize("kind", ["directory", "broken link"])
def test_a_config_candidate_that_is_not_a_file_is_incomplete(tmp_path, kind):
    root = site(tmp_path)
    (root / "_pkgdown.yml").unlink()
    if kind == "directory":
        (root / "_pkgdown.yml").mkdir()
    else:
        (root / "_pkgdown.yml").symlink_to(root / "missing.yml")
    (root / "inst").mkdir()
    (root / "inst" / "_pkgdown.yml").write_text("template:\n  bootstrap: 5\n", encoding="utf-8")
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and any("_pkgdown.yml: not a regular file" in r for r in stage["reasons"])


@pytest.mark.parametrize("old, new", [
    ("  bootstrap: 5\n", "  bootstrap: 5.0\n"),
    ("  bootstrap: 5\n", "  bootstrap: '5'\n"),
    ("  bootstrap: 5\n  light-switch: true\n  bslib:\n", "  bootstrap: ~\n  light-switch: true\n  bslib:\n    version: 5\n"),
    ("light-switch: true\n", "light-switch: true\nnavbar: false\n"),
])
def test_forms_pkgdown_accepts_are_clean(tmp_path, old, new):
    assert old in CONFIG
    config = CONFIG.replace(old, new) if "navbar" not in new else CONFIG + "navbar: false\n"
    stage = _sitestd.audit(site(tmp_path, config=config))
    assert not [f for f in stage["findings"] if f["check"] == "standard-template"], messages(stage)


@pytest.mark.parametrize("version", [3, 5])
def test_two_bootstrap_version_keys_are_reported(tmp_path, version):
    config = CONFIG.replace("  bslib:\n", f"  bslib:\n    version: {version}\n")
    only(_sitestd.audit(site(tmp_path, config=config)), "standard-template", "warn", "only one of")


@pytest.mark.parametrize("extra, needle", [
    ("navbar:\n  components:\n    lightswitch: {}\n", "components.lightswitch"),
    ("navbar:\n  components:\n    lightswitch: {text: x, href: y}\n", "components.lightswitch"),
    ("navbar:\n  structure: [search]\n", "navbar.structure must be a mapping"),
])
def test_more_navbar_forms_that_lose_the_switch(tmp_path, extra, needle):
    only(_sitestd.audit(site(tmp_path, config=CONFIG + extra)), "standard-template", "warn", needle)


def test_an_outside_logo_link_is_not_masked_by_a_later_logo(tmp_path):
    (tmp_path / "pkg").mkdir()
    root = site(tmp_path / "pkg")
    (tmp_path / "elsewhere.svg").write_text("<svg/>", encoding="utf-8")
    (root / "logo.svg").symlink_to(tmp_path / "elsewhere.svg")
    assert (root / "man" / "figures" / "logo.png").is_file()
    assert any("logo.svg resolves outside" in m for m in messages(_sitestd.audit(root)))


@pytest.mark.parametrize("kind", ["directory", "outside link", "junk"])
def test_only_a_real_file_inside_counts_as_a_png_icon(tmp_path, kind):
    (tmp_path / "pkg").mkdir()
    root = site(tmp_path / "pkg")
    favicon = root / "pkgdown" / "favicon"
    (favicon / "a.png").unlink()
    (favicon / "site.webmanifest").write_text('{"icons": []}', encoding="utf-8")
    (favicon / "sub").mkdir()
    target = favicon / "sub" / "x.png"
    if kind == "directory":
        target.mkdir()
    elif kind == "junk":
        target.write_bytes(b"junk")
    else:
        (tmp_path / "out.png").write_bytes(png())
        target.symlink_to(tmp_path / "out.png")
    assert any("has no PNG icon" in m for m in messages(_sitestd.audit(root)))


def test_a_directory_named_like_a_mark_is_not_a_mark(tmp_path):
    root = site(tmp_path)
    brand = root / "pkgdown" / "brand"
    (brand / "pkg.svg").unlink()
    (brand / "x.svg").mkdir()
    assert any("no brand mark" in m for m in messages(_sitestd.audit(root)))


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that chmod can stop")
def test_an_unreadable_favicon_subfolder_is_incomplete(tmp_path):
    root = site(tmp_path)
    favicon = root / "pkgdown" / "favicon"
    (favicon / "a.png").unlink()
    (favicon / "site.webmanifest").write_text('{"icons": []}', encoding="utf-8")
    (favicon / "sub").mkdir()
    (favicon / "sub").chmod(0)
    try:
        stage = _sitestd.audit(root)
    finally:
        (favicon / "sub").chmod(0o755)
    assert stage["state"] == "incomplete"
    assert not any("has no PNG icon" in m for m in messages(stage))


@pytest.mark.parametrize("where, needles", [
    ("logo.svg", ("use: logo.svg resolves outside", "use: logo.svg is not a regular file")),
    ("pkgdown/favicon/sub/x.png", ("has no PNG icon",)),
    ("pkgdown/brand/loop.svg", ("loop.svg: resolves outside", "loop.svg: is not a regular file")),
])
def test_a_symlink_loop_in_the_artwork_is_reported_not_a_crash(tmp_path, where, needles):
    root = site(tmp_path)
    (root / "pkgdown" / "favicon" / "a.png").unlink()
    (root / "pkgdown" / "favicon" / "site.webmanifest").write_text('{"icons": []}', encoding="utf-8")
    link = root / where
    link.parent.mkdir(exist_ok=True)
    link.symlink_to(link.name)
    # Python 3.13+ resolve() no longer raises on a loop, so the file check words it
    found = [f"{f['file']}: {f['message']}" for f in _sitestd.audit(root)["findings"]]
    assert any(n in line for line in found for n in needles), found


def test_a_directory_named_like_the_first_logo_is_not_masked(tmp_path):
    root = site(tmp_path)
    (root / "logo.svg").mkdir()
    assert any("logo.svg is not a regular file" in m for m in messages(_sitestd.audit(root)))


def test_an_unreadable_icon_folder_keeps_the_other_findings(tmp_path, monkeypatch):
    root = site(tmp_path)
    (root / "man" / "figures" / "logo.png").unlink()

    def stop(*_):
        raise PermissionError("no")

    monkeypatch.setattr(_sitemarks, "check_png_present", stop)
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and any("no package logo" in m for m in messages(stage))


# --- #300 and #301 ---------------------------------------------------------------------------------


def with_local(tmp_path, css):
    core = (ASSETS / "extra.scss").read_text(encoding="utf-8")
    return site(tmp_path, scss=core.replace("/* >>> package-local */\n", "/* >>> package-local */\n" + css + "\n"))


@pytest.mark.parametrize("css", [
    'a { background: url(a\\)//b); } :root { --yz-link /* c */ : red; }',
    '$x: "#{"/*"}"; :root { --yz-link /* c */ : red; }',
    'a { b: image-url(x, ") /*"); } :root { --yz-link /* c */ : red; }',
    ':root { --yz-link // c\n : red; }',
    '$x: "#{"/*"}"; :root { --yz-link // c\n : red; }',
    '$x: "#{"/*"}"; :root { --yz-link /* c */ /* d */\n // e\n : red; }',
])
def test_a_commented_declaration_the_stripper_misses_is_not_clean(tmp_path, css):
    stage = _sitestd.audit(with_local(tmp_path, css))
    found = [m for m in messages(stage) if "--yz-link" in m] + [r for r in stage["reasons"] if "--yz-link" in r]
    assert found, stage


@pytest.mark.parametrize("css", [
    "a { color: var(--yz-link /* c */, red); }",
    "@supports (--yz-link: red) { a { color: red; } }",
    "a { color: var(--yz-link) /* c */; }",
    "a { color: var(\n --yz-link /* c */,\n red); }",
    "a { color: var(/* tok */ --yz-link /* fb */, red); }",
    "// see --yz-link // core",
    "@supports (\n --yz-link: red\n) { a { color: red; } }",
])
def test_using_or_testing_a_token_is_free(tmp_path, css):
    stage = _sitestd.audit(with_local(tmp_path, css))
    assert stage["state"] == "complete" and stage["findings"] == []


def test_a_declaration_inside_supports_is_still_an_error(tmp_path):
    stage = _sitestd.audit(with_local(tmp_path, "@supports (--yz-link: red) { :root { --yz-link: red; } }"))
    assert any("declares --yz-link again" in m for m in messages(stage))


def test_a_quoted_bootstrap_5_0_still_warns_because_pkgdown_stops_on_it(tmp_path):
    config = CONFIG.replace("bootstrap: 5", 'bootstrap: "5.0"')
    assert any("set `bootstrap: 5`" in m for m in messages(_sitestd.audit(site(tmp_path, config=config))))


def audit_in_a_child(root):
    """A read of a FIFO blocks for ever, so a regression must time out instead of hanging the suite."""
    code = ("import json,sys\nfrom lib import _sitestd,_sitemarks\n"
            "_sitemarks.check_badges=lambda r,b:([],None)\nprint(json.dumps(_sitestd.audit(sys.argv[1])))")
    done = subprocess.run([sys.executable, "-c", code, str(root)], capture_output=True, text=True, timeout=60,
                          cwd=Path(__file__).resolve().parents[1], check=True)
    return json.loads(done.stdout)


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs mkfifo")
def test_the_cli_does_not_block_on_a_fifo_project_config(tmp_path):
    root = site(tmp_path)  # read by the allowlist loader before the standard stage runs
    (root / ".rforge.yaml").unlink()
    os.mkfifo(root / ".rforge.yaml")
    done = subprocess.run([sys.executable, "-m", "lib.docaudit", "--path", str(root), "--standard"],
                          cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, timeout=60)
    assert ".rforge.yaml" in done.stdout and "not a regular file" in done.stdout


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="needs mkfifo")
@pytest.mark.parametrize("rel", ["pkgdown/extra.scss", ".Rbuildignore", ".rforge.yaml"])
def test_a_fifo_is_incomplete_and_does_not_block(tmp_path, rel):
    root = site(tmp_path)
    (root / rel).unlink()
    os.mkfifo(root / rel)
    stage = audit_in_a_child(root)
    assert stage["state"] == "incomplete" and any("not a regular file" in r for r in stage["reasons"])


@pytest.mark.parametrize("rel", ["pkgdown/extra.scss", ".Rbuildignore", ".rforge.yaml", "_pkgdown.yml"])
def test_an_oversized_file_is_not_read(tmp_path, rel):
    root = site(tmp_path)
    with open(root / rel, "ab") as fh:
        fh.write(b"\n" * (_sitemarks.MAX_BYTES + 1))
    stage = _sitestd.audit(root)
    assert stage["state"] == "incomplete" and any("over the size cap" in r for r in stage["reasons"])


@pytest.mark.parametrize("text", ["[]\n", "false\n", "0\n", "''\n"])
def test_a_falsy_non_mapping_config_is_not_an_empty_one(tmp_path, text):
    stage = _sitestd.audit(site(tmp_path, config=text))
    assert stage["state"] == "incomplete" and any("must be a mapping" in r for r in stage["reasons"])


@pytest.mark.parametrize("extra", ["template:\n  bootstrap: 4\n", "a: {x: 1, x: 2}\n"])
def test_a_duplicate_key_is_incomplete_because_pkgdown_stops_on_it(tmp_path, extra):
    stage = _sitestd.audit(site(tmp_path, config=CONFIG + extra))
    assert stage["state"] == "incomplete" and any("a duplicate key" in r for r in stage["reasons"])


def test_a_self_referencing_alias_does_not_loop(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config=CONFIG + "a: &a\n  b: *a\n"))
    assert stage["state"] == "complete"


@pytest.mark.parametrize("exists", [True, False])
def test_the_config_judged_does_not_depend_on_what_is_outside_the_package(tmp_path, exists):
    (tmp_path / "pkg").mkdir()
    root = site(tmp_path / "pkg")
    outside = tmp_path / "outside"
    shutil.move(root / "pkgdown", outside)
    (root / "pkgdown").symlink_to(outside)
    (root / "_pkgdown.yml").unlink()
    (root / "inst").mkdir()
    (root / "inst" / "_pkgdown.yml").write_text("template: {}\n", encoding="utf-8")
    if exists:
        (outside / "_pkgdown.yml").write_text("template: {}\n", encoding="utf-8")
    stage = _sitestd.audit(root)
    # pkgdown/ comes before inst/, so which file pkgdown reads is unknown: inst/ is not judged for switch and fonts
    assert not any("light-switch" in m for m in messages(stage))
    assert any("pkgdown/_pkgdown.yml: resolves outside" in r for r in stage["reasons"])


@pytest.mark.parametrize("exists", [True, False])
def test_artwork_findings_do_not_depend_on_what_is_outside_the_package(tmp_path, exists):
    (tmp_path / "pkg").mkdir()
    root = site(tmp_path / "pkg")
    outside = tmp_path / "outside"
    shutil.rmtree(root / "pkgdown")
    outside.mkdir()
    (root / "pkgdown").symlink_to(outside)
    if exists:
        (outside / "brand").mkdir()
        (outside / "favicon").mkdir()
        (outside / "index.md").write_text("hello\n", encoding="utf-8")
    stage = _sitestd.audit(root)
    art = sorted((f["file"], f["message"]) for f in stage["findings"] if f["file"].startswith("pkgdown/"))
    assert [name for name, _ in art] == ["pkgdown/brand", "pkgdown/extra.scss", "pkgdown/favicon"], art
    assert any("pkgdown/index.md" in r for r in stage["reasons"])


@pytest.mark.parametrize("folder", ["pkgdown/favicon", "pkgdown/brand"])
def test_an_unreadable_artwork_folder_keeps_the_other_findings(tmp_path, folder):
    root = site(tmp_path)
    (root / "man" / "figures" / "logo.png").unlink()
    (root / folder).chmod(0)
    try:
        if os.access(root / folder, os.R_OK):
            pytest.skip("permissions are not enforced here")
        stage = _sitestd.audit(root)
    finally:
        (root / folder).chmod(0o755)
    assert stage["state"] == "incomplete" and any("PermissionError" in r for r in stage["reasons"])
    assert any("no package logo where pkgdown looks" in m for m in messages(stage))
    assert not any("has no site.webmanifest" in m for m in messages(stage))


def test_a_non_square_png_in_a_favicon_subfolder_is_an_error(tmp_path):
    root = site(tmp_path)
    (root / "pkgdown" / "favicon" / "sub").mkdir()
    (root / "pkgdown" / "favicon" / "sub" / "wide.png").write_bytes(png(96, 48))
    assert any(f["file"] == "pkgdown/favicon/sub/wide.png" and "square" in f["message"]
               for f in _sitestd.audit(root)["findings"])


@pytest.mark.parametrize("unit, tail", [
    ("--yz-link /*", "*/"), ("--yz-link //", ""), ("--yz-link /**/", ""), ("/* --yz-link ", "*/" + "/* */" * 40000),
    ("--yz-link /* ", "*/" + "/**/" * 40000), ("--yz-link // ", "\n" + "/**/" * 40000),
    ("--yz-link /* ", "*/" + " " * 200000),
], ids=["closed", "open", "each-closed", "inside", "chain-block", "chain-line", "space"])
def test_names_before_comments_stay_linear(tmp_path, unit, tail):
    root = with_local(tmp_path, unit * 40000 + tail)
    start = time.monotonic()
    _sitestd.audit(root)
    assert time.monotonic() - start < 5


@pytest.mark.parametrize("pair", ["{true: 1, True: 2}", "{1: a, 0x1: b}", "{null: a, ~: b}"])
def test_a_key_repeated_in_another_spelling_is_incomplete(tmp_path, pair):
    stage = _sitestd.audit(site(tmp_path, config=CONFIG + f"extra: {pair}\n"))
    assert stage["state"] == "incomplete" and any("a duplicate key" in r for r in stage["reasons"])


@pytest.mark.parametrize("extra", [
    "a: &a {b: 1}\nc:\n  <<: *a\n  d: 2\n",
    "extra: {1: a, true: b, '2': c, 2: d}\n",
    "extra: {=: a, b: c}\n",
])
def test_distinct_keys_are_not_a_duplicate(tmp_path, extra):
    stage = _sitestd.audit(site(tmp_path, config=CONFIG + extra))
    assert not any("duplicate" in r for r in stage["reasons"]), stage


needs_chmod = pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a user that chmod can stop")


@needs_chmod
@pytest.mark.parametrize("rel", ["pkgdown/brand", "pkgdown/favicon", "man/figures/logo.png"])
def test_artwork_linked_into_a_locked_folder_is_not_judged(tmp_path, rel):
    root = site(tmp_path)
    artwork(root)
    locked = root / "locked"
    locked.mkdir()
    (root / rel).rename(locked / "moved")
    (root / rel).symlink_to(locked / "moved")
    locked.chmod(0)
    try:
        stage = _sitestd.audit(root)
    finally:
        locked.chmod(0o755)
    assert stage["state"] == "incomplete"
    assert [m for m in messages(stage) if "not a " in m or "no " in m] == [], stage


@needs_chmod
def test_a_favicon_folder_that_cannot_be_searched_is_not_reported_empty(tmp_path):
    root = site(tmp_path)
    artwork(root)
    (root / "pkgdown" / "favicon").chmod(0o444)
    try:
        stage = _sitestd.audit(root)
    finally:
        (root / "pkgdown" / "favicon").chmod(0o755)
    assert stage["state"] == "incomplete"
    assert not any("has no PNG icon" in m or "not a regular file" in m for m in messages(stage)), stage
