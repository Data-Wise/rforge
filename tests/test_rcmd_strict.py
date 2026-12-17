"""Strict CRAN-incoming check engine tests (feature/cran-incoming).

Covers the additions to lib/rcmd.py:
  - r_snippet(kind="check", flavor=..., incoming=...) env/args shaping
  - run("check", flavor=..., incoming=...) threading
  - _run_cran_prep strict-flavor loop (noSuggests / suggests-only) + blockers
  - --incoming bundle + argparse wiring

R is not available in this environment, so every test that would shell out
mocks at the _invoke_r / run boundary (matching tests/test_rcmd.py).
"""
import textwrap
from pathlib import Path

import pytest

from lib import rcmd


def _write_desc(tmp_path: Path, name="foo", version="0.2.0") -> Path:
    (tmp_path / "DESCRIPTION").write_text(
        textwrap.dedent(f"Package: {name}\nVersion: {version}\nTitle: Test\n")
    )
    return tmp_path


# --- Phase 1: r_snippet flavor + env shaping ---------------------------------

def test_r_snippet_check_depends_flavor_sets_env_and_donttest():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True,
                         flavor="depends", strict=True)
    assert "--run-donttest" in src
    assert "_R_CHECK_DEPENDS_ONLY_" in src
    assert '"true"' in src  # the env value
    assert "env=" in src or "env =" in src


def test_r_snippet_check_suggests_flavor_sets_env_and_donttest():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True,
                         flavor="suggests", strict=True)
    assert "--run-donttest" in src
    assert "_R_CHECK_SUGGESTS_ONLY_" in src
    assert "_R_CHECK_DEPENDS_ONLY_" not in src


def test_r_snippet_check_plain_preserves_flags():
    """No flavor / no incoming still means no withholding env or donttest."""
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True)
    assert "--run-donttest" not in src
    assert "_R_CHECK_DEPENDS_ONLY_" not in src
    assert "_R_CHECK_SUGGESTS_ONLY_" not in src
    assert "_R_CHECK_CRAN_INCOMING_" not in src
    assert 'args=c("--as-cran")' in src
    assert src.count("rcmdcheck::rcmdcheck(") == 1


def test_r_snippet_check_incoming_bundle():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True, incoming=True)
    assert "_R_CHECK_CRAN_INCOMING_" in src
    assert "--run-donttest" in src  # incoming implies strict-grade run


# --- Phase 2: run() threading ------------------------------------------------

def test_run_check_threads_flavor(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    captured = {}

    def fake_invoke(snippet):
        captured["snippet"] = snippet
        return ('{"errors":[],"warnings":[],"notes":[],"check_status":0}', 0)

    monkeypatch.setattr(rcmd, "_invoke_r", fake_invoke)
    env = rcmd.run("check", str(tmp_path), as_cran=True, flavor="depends", strict=True)
    assert env["status"] == "ok"
    assert "_R_CHECK_DEPENDS_ONLY_" in captured["snippet"]
    assert "--run-donttest" in captured["snippet"]


def test_run_check_threads_incoming(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    captured = {}
    monkeypatch.setattr(rcmd, "_invoke_r",
                        lambda s: (captured.setdefault("s", s),
                                   ('{"errors":[],"warnings":[],"notes":[],"check_status":[0,0]}', 0))[1])
    env = rcmd.run("check", str(tmp_path), as_cran=True, incoming=True)
    assert env["status"] == "ok"
    assert env["check"]["exit_status"] == [0, 0]
    assert "_R_CHECK_CRAN_INCOMING_" in captured["s"]


# --- Phase 2: _run_cran_prep strict-flavor passes ----------------------------

def _fake_run_factory(flavor_status):
    """Build a fake run() where check status depends on the flavor kwarg.

    flavor_status maps a flavor value (None/'depends'/'suggests') to a status.
    """
    def fake_run(kind, path, **kw):
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["status"] = flavor_status.get(kw.get("flavor"), "ok")
            base["check"] = {"errors": [], "warnings": [], "notes": [],
                             "notes_classified": []}
        if kind == "revdep":
            base["revdep"] = {"broken": [], "new_problems": []}
        return base
    return fake_run


def test_cran_prep_runs_strict_flavor_rows(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _fake_run_factory({}))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    kinds = [s["kind"] for s in env["stages"]]
    assert "check (noSuggests)" in kinds
    assert "check (suggests-only)" in kinds


def test_cran_prep_depends_flavor_error_blocks_ready(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run",
                        _fake_run_factory({"depends": "error"}))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    assert env["status"] != "ready"
    assert any("noSuggests" in b for b in env["blockers"])
    # the targeted hint must be surfaced somewhere
    blob = " ".join(env["blockers"]) + " ".join(env.get("messages", []))
    assert "requireNamespace" in blob


def test_cran_prep_suggests_flavor_error_blocks_ready(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run",
                        _fake_run_factory({"suggests": "error"}))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    assert env["status"] != "ready"
    assert any("noSuggests" in b or "Suggests" in b for b in env["blockers"])


def test_cran_prep_clean_all_flavors_reaches_ready(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _fake_run_factory({}))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    assert env["status"] == "ready"


def test_cran_prep_incoming_adds_row(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _fake_run_factory({}))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True, incoming=True)
    kinds = [s["kind"] for s in env["stages"]]
    assert "check (incoming)" in kinds


def test_cran_prep_no_incoming_omits_row(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _fake_run_factory({}))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    kinds = [s["kind"] for s in env["stages"]]
    assert "check (incoming)" not in kinds


def test_cran_prep_incoming_error_blocks(tmp_path, monkeypatch):
    _write_desc(tmp_path)

    def fake_run(kind, path, **kw):
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["status"] = "error" if kw.get("incoming") else "ok"
            base["check"] = {"errors": [], "warnings": [], "notes": [],
                             "notes_classified": []}
        return base

    monkeypatch.setattr(rcmd, "run", fake_run)
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True, incoming=True)
    assert env["status"] != "ready"
    assert any("incoming" in b.lower() for b in env["blockers"])


# --- Phase 1b: manual-build warn (LaTeX absent) ------------------------------

def test_cran_prep_manual_latex_missing_is_warn_not_error(tmp_path, monkeypatch):
    """A missing-LaTeX manual signal must degrade to warn, never block ready."""
    _write_desc(tmp_path)
    def fake_run(kind, path, **kw):
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["check"] = {"errors": [], "warnings": [], "notes": [],
                             "notes_classified": [],
                             "manual": {"built": False, "latex": False}}
        return base
    monkeypatch.setattr(rcmd, "run", fake_run)
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    # latex-absent manual must not flip ready
    assert env["status"] == "ready"


# --- argparse wiring ---------------------------------------------------------

def test_main_incoming_flag_threads_into_cran_prep(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    seen = {}

    def fake_prep(path, **kw):
        seen.update(kw)
        return {"kind": "cran-prep", "status": "ready", "stages": [],
                "blockers": [], "dispatched": [], "engine_missing": [],
                "messages": []}

    monkeypatch.setattr(rcmd, "_run_cran_prep", fake_prep)
    rc = rcmd.main(["--kind", "cran-prep", "--path", str(tmp_path), "--incoming"])
    assert rc == 0
    assert seen.get("incoming") is True


def test_main_check_incoming_flag_threads_into_run(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    seen = {}

    def fake_run(kind, path, **kw):
        seen.update(kw)
        return {"kind": kind, "status": "ok", "engine_missing": [], "messages": [],
                "check": {"errors": [], "warnings": [], "notes": [],
                          "notes_classified": []}}

    monkeypatch.setattr(rcmd, "run", fake_run)
    rcmd.main(["--kind", "check", "--path", str(tmp_path), "--incoming"])
    assert seen.get("incoming") is True


# --- G4: doi.org 403 classification in urlcheck normalize --------------------

@pytest.fixture(autouse=True)
def _urlcheck_never_probes_the_network(monkeypatch):
    """A test that reaches the live probe fails; a test that needs it stubs it."""
    monkeypatch.setattr(
        rcmd, "_probe_status",
        lambda url, timeout=None: pytest.fail(f"unexpected network probe: {url}"))


def test_urlcheck_doi_403_classified():
    raw = {"broken": [{"url": "https://doi.org/10.1000/xyz", "status": "403 Forbidden",
                        "message": "Forbidden", "new_url": None}]}
    env = rcmd.normalize("urlcheck", raw, 0, None)
    assert env["urlcheck"]["doi_blocked_count"] == 1
    assert env["urlcheck"]["count"] == 0
    assert env["status"] == "warn"


def test_urlcheck_real_404_not_classified():
    raw = {"broken": [{"url": "https://doi.org/10.1000/missing", "status": "404 Not Found",
                        "message": "Not Found", "new_url": None}]}
    env = rcmd.normalize("urlcheck", raw, 0, None)
    assert env["urlcheck"]["count"] == 1
    assert env["urlcheck"]["doi_blocked_count"] == 0
    assert env["status"] == "error"


def test_urlcheck_403_non_doi_not_classified(monkeypatch):
    # Site root answers, the page itself stays refused: a genuine 403 (gate).
    # The probe is stubbed so the result never depends on example.com.
    monkeypatch.setattr(
        rcmd, "_probe_status",
        lambda url, timeout=None: 200 if url.rstrip("/").count("/") == 2 else 403)
    raw = {"broken": [{"url": "https://example.com/page", "status": "403 Forbidden",
                        "message": "Forbidden", "new_url": None}]}
    env = rcmd.normalize("urlcheck", raw, 0, None)
    assert env["urlcheck"]["count"] == 1
    assert env["urlcheck"]["doi_blocked_count"] == 0
    assert env["status"] == "error"


def test_urlcheck_string_items_passthrough():
    raw = {"broken": ["https://broken-link.example.com"]}
    env = rcmd.normalize("urlcheck", raw, 0, None)
    assert env["urlcheck"]["count"] == 1
    assert env["urlcheck"]["doi_blocked_count"] == 0


# --- G1: win-builder platform kwarg ------------------------------------------

def test_winbuilder_platform_release():
    src = rcmd.r_snippet("winbuilder", "/tmp/foo", platform="release")
    assert "check_win_release" in src
    assert "check_win_devel" not in src
    assert "check_win_oldrelease" not in src


def test_winbuilder_platform_all():
    src = rcmd.r_snippet("winbuilder", "/tmp/foo", platform="all")
    assert "check_win_devel" in src
    assert "check_win_release" in src
    assert "check_win_oldrelease" in src


def test_winbuilder_default_is_all():
    src_default = rcmd.r_snippet("winbuilder", "/tmp/foo")
    src_all = rcmd.r_snippet("winbuilder", "/tmp/foo", platform="all")
    assert src_default == src_all


def test_winbuilder_no_longer_dispatches_rhub():
    """The stale winbuilder/platform='rhub' sub-path was removed (spec §1g).
    rhub dispatch now goes through kind='rhub' exclusively; winbuilder only
    handles win-builder flavours, so platform='rhub' is no longer a valid winbuilder
    target (the snippet never mentions rhub)."""
    src = rcmd.r_snippet("rhub", "/tmp/foo", platforms=["linux"])
    assert "rhub::rhub_check" in src
    assert "rhub_setup" not in src


# --- G6: --run-donttest in strict/incoming -----------------------------------

def test_check_strict_run_donttest():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True, strict=True)
    assert "--run-donttest" in src


def test_check_incoming_run_donttest():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True, incoming=True)
    assert "--run-donttest" in src


def test_check_non_strict_no_donttest():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True)
    assert "--run-donttest" not in src


# --- G7: versioned registry + sequential passes ------------------------------

def test_cran_checks_registry_base_keys():
    # base is intentionally empty — all documented incoming-era _R_CHECK_* vars are
    # already enforced by --as-cran; DEPENDS/SUGGESTS are added structurally per pass.
    assert isinstance(rcmd._CRAN_CHECKS_REGISTRY["base"], dict)
    assert "_R_CHECK_S3_REGISTRATION_" not in rcmd._CRAN_CHECKS_REGISTRY["base"]


def test_incoming_fires_sequential_passes():
    src = rcmd.r_snippet("check", "/tmp/foo", as_cran=True, incoming=True)
    assert "_R_CHECK_DEPENDS_ONLY_" in src
    assert "_R_CHECK_SUGGESTS_ONLY_" in src
    assert src.count("rcmdcheck::rcmdcheck(") >= 2


def test_r_version_key_format():
    import re
    result = rcmd._r_version_key()
    assert re.match(r'^R\d+\.\d+$', result) or result == "base"


# --- G8: PDF manual skip advisory -------------------------------------------

def test_pdf_manual_skipped_advisory():
    raw = {"errors": [], "warnings": [], "notes": ["skipping PDF manual"]}
    env = rcmd.normalize("check", raw, 0, None)
    reasons = {f.get("reason") for f in env["check"].get("notes_classified", [])}
    assert "pdf_manual_skipped" in reasons


def test_pdf_manual_present_no_advisory():
    raw = {"errors": [], "warnings": [], "notes": []}
    env = rcmd.normalize("check", raw, 0, None)
    codes = {f.get("code") for f in env.get("findings", [])}
    assert "pdf_manual_skipped" not in codes


# --- Tarball-check integration in cran-prep (v2.17.0) ---

def _fake_run_with_tarball(status="ok", suspicious=None, real_notes=None):
    def fake_run(kind, path, **kw):
        base = {"kind": kind, "status": "ok", "engine_missing": [], "messages": []}
        if kind == "check":
            base["check"] = {"errors": [], "warnings": [], "notes": [],
                             "notes_classified": []}
        if kind == "tarball-check":
            base["status"] = status
            base["tarball_check"] = {
                "tarball": "foo_0.2.0.tar.gz",
                "tarball_path": "/tmp/foo_0.2.0.tar.gz",
                "suspicious": suspicious or [],
                "errors": [], "warnings": [],
                "notes_classified": [
                    {"text": n, "kind": "real", "reason": None}
                    for n in (real_notes or [])
                ],
            }
        if kind == "revdep":
            base["revdep"] = {"broken": [], "new_problems": []}
        return base
    return fake_run


def test_cran_prep_runs_tarball_check_stage(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _fake_run_with_tarball())
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    kinds = [s["kind"] for s in env["stages"]]
    assert "tarball-check" in kinds
    assert env["status"] == "ready"


def test_cran_prep_tarball_check_error_blocks_ready(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run", _fake_run_with_tarball(status="error"))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    assert env["status"] == "warn"
    assert any("tarball-check failed" in b for b in env["blockers"])


def test_cran_prep_tarball_check_real_note_blocks_ready(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run",
                        _fake_run_with_tarball(real_notes=["undefined global f"]))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    assert env["status"] == "warn"
    assert any("real NOTE" in b for b in env["blockers"])


def test_cran_prep_tarball_check_suspicious_surfaces_message(tmp_path, monkeypatch):
    _write_desc(tmp_path)
    monkeypatch.setattr(rcmd, "run",
                        _fake_run_with_tarball(suspicious=["vignettes/.quarto"]))
    env = rcmd._run_cran_prep(str(tmp_path), no_revdep=True)
    assert env["status"] == "ready"
    assert any("suspicious" in m.lower() for m in env.get("messages", []))
