"""`lib/_sitestd.py`: stylesheet and template rules, and the INCOMPLETE contract (#262, T4 to T6)."""
import builtins
import shutil
from pathlib import Path

import pytest

from lib import _sitestd

ASSETS = Path(_sitestd.__file__).resolve().parent / "sitestd_assets"
CONFIG = "template:\n  bootstrap: 5\n  bslib:\n    primary: '#0054AD'\n"


def site(tmp_path, config=CONFIG, scss=None, profile="site:\n  profile: mediationverse\n", buildignore=True):
    (tmp_path / "DESCRIPTION").write_text("Package: pkg\nVersion: 0.1.0\n", encoding="utf-8")
    (tmp_path / ".rforge.yaml").write_text(profile, encoding="utf-8")
    (tmp_path / "_pkgdown.yml").write_text(config, encoding="utf-8")
    (tmp_path / "pkgdown").mkdir(exist_ok=True)
    (tmp_path / "pkgdown" / "extra.scss").write_text(
        scss if scss is not None else (ASSETS / "extra.scss").read_text(encoding="utf-8"), encoding="utf-8", newline="")
    if buildignore:
        (tmp_path / ".Rbuildignore").write_text("^_pkgdown\\.yml$\n^pkgdown$\n", encoding="utf-8")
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


def test_light_switch_and_unknown_keys_warn(tmp_path):
    stage = _sitestd.audit(site(tmp_path, config="template:\n  light-switch: true\n  mystery: 1\nnavbar:\n  structure:\n    right: [search, lightswitch]\n"))
    assert [f["severity"] for f in stage["findings"]].count("warn") == 3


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
    assert _sitestd.audit(site(tmp_path, profile="site: {profile: mediationverse}\n"))["state"] == "incomplete"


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
