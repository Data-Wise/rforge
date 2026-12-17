"""Tests for r:rhub pre-flight checks and dispatch logic in lib/rcmd.py."""
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import lib.rcmd as rcmd
import lib.rhub as rhub


# ── _check_rhub_yaml tests ──────────────────────────────────────────────────

def test_rhub_yaml_missing_pak_version_fires(tmp_path):
    """setup-deps block without pak-version: stable → rhub_pak_devel_regression."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
        "          job-config: ${{ matrix.config.job-config }}\n"
    )
    findings = rhub._check_rhub_yaml(str(tmp_path))
    codes = {f["code"] for f in findings}
    assert "rhub_pak_devel_regression" in codes
    # Must use 'advisory' severity (not 'warn')
    pak_finding = next(f for f in findings if f["code"] == "rhub_pak_devel_regression")
    assert pak_finding["severity"] == "advisory"


def test_rhub_yaml_with_pak_stable_clean(tmp_path):
    """setup-deps block with pak-version: stable → no pak findings."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          pak-version: stable\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
        "          job-config: ${{ matrix.config.job-config }}\n"
    )
    findings = rhub._check_rhub_yaml(str(tmp_path))
    pak_findings = [f for f in findings if f["code"] == "rhub_pak_devel_regression"]
    assert pak_findings == []


def test_rhub_yaml_missing_entirely_no_findings(tmp_path):
    """No rhub.yaml → _check_rhub_yaml returns [] (preflight handles absence)."""
    findings = rhub._check_rhub_yaml(str(tmp_path))
    assert findings == []


def test_rhub_yaml_multiple_blocks_one_missing(tmp_path):
    """Two setup-deps blocks; second missing pak-version → finding for block 2 only."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          pak-version: stable\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          job-config: ${{ matrix.config.job-config }}\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )
    findings = rhub._check_rhub_yaml(str(tmp_path))
    pak_findings = [f for f in findings if f["code"] == "rhub_pak_devel_regression"]
    assert len(pak_findings) == 1
    assert pak_findings[0]["block"] == 2
    # Block 1 must NOT have a finding
    block_1_findings = [f for f in pak_findings if f.get("block") == 1]
    assert block_1_findings == []


def test_rhub_yaml_default_broken_platform_advisory(tmp_path):
    """default config field with 'macos' → rhub_yaml_default_broken_platform advisory."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "on:\n"
        "  workflow_dispatch:\n"
        "    inputs:\n"
        "      config:\n"
        "        default: 'linux,windows,macos'\n"
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          pak-version: stable\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )
    findings = rhub._check_rhub_yaml(str(tmp_path))
    codes = {f["code"] for f in findings}
    assert "rhub_yaml_default_broken_platform" in codes
    default_finding = next(
        f for f in findings if f["code"] == "rhub_yaml_default_broken_platform"
    )
    assert default_finding["severity"] == "advisory"
    assert "macos" in default_finding["platforms"]


# ── _rhub_preflight tests ───────────────────────────────────────────────────

def test_preflight_yaml_missing_hard_blocks(tmp_path):
    """No rhub.yaml → preflight returns error finding, hard-blocks."""
    findings = rhub._rhub_preflight(str(tmp_path), ["linux"])
    errors = [f for f in findings if f["severity"] == "error"]
    assert len(errors) == 1
    assert errors[0]["code"] == "rhub_yaml_missing"


def test_preflight_broken_platform_hard_blocks(tmp_path):
    """Requesting broken platform 'macos' → error finding."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          pak-version: stable\n"
    )
    findings = rhub._rhub_preflight(str(tmp_path), ["linux", "macos"])
    errors = [f for f in findings if f["severity"] == "error"]
    codes = {f["code"] for f in errors}
    assert "rhub_broken_platform" in codes
    broken = next(f for f in errors if f["code"] == "rhub_broken_platform")
    assert broken["platform"] == "macos"


def test_preflight_clean_yaml_no_findings(tmp_path):
    """Clean rhub.yaml, no broken platforms → empty findings list."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          pak-version: stable\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )
    findings = rhub._rhub_preflight(str(tmp_path), ["linux", "windows", "macos-arm64"])
    assert findings == []


def test_preflight_advisory_does_not_block(tmp_path):
    """Advisory (pak_version missing) does not produce error severity."""
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )
    findings = rhub._rhub_preflight(str(tmp_path), ["linux"])
    errors = [f for f in findings if f["severity"] == "error"]
    advisories = [f for f in findings if f["severity"] == "advisory"]
    assert errors == []
    assert len(advisories) >= 1  # pak advisory present


# ── Preset resolution tests ─────────────────────────────────────────────────

def test_preset_cran_submission_includes_atlas():
    """cran-submission preset must include 'atlas' per Q6."""
    preset = rhub._RHUB_PRESETS["cran-submission"]
    assert "atlas" in preset
    assert "linux" in preset
    assert "windows" in preset
    assert "macos-arm64" in preset
    assert "macos" not in preset  # broken platform excluded


def test_preset_cran_submission_strict_includes_clang_asan():
    """cran-submission-strict adds clang-asan."""
    preset = rhub._RHUB_PRESETS["cran-submission-strict"]
    assert "clang-asan" in preset
    assert "atlas" in preset


def test_preset_numerics_platforms():
    """numerics = the reference run plus the arithmetic platforms (atlas, noLD, MKL)."""
    assert rhub._RHUB_PRESETS["numerics"] == ["linux", "atlas", "nold", "mkl"]


def test_preset_numerics_is_not_default():
    """nold and mkl cost run time and queue; keep them out of the submission presets."""
    for name in ("cran-submission", "cran-submission-strict"):
        assert "nold" not in rhub._RHUB_PRESETS[name]
        assert "mkl" not in rhub._RHUB_PRESETS[name]


def test_broken_platform_in_broken_dict():
    """'macos' is in _RHUB_BROKEN_PLATFORMS; 'macos-arm64' is not."""
    assert "macos" in rhub._RHUB_BROKEN_PLATFORMS
    assert "macos-arm64" not in rhub._RHUB_BROKEN_PLATFORMS


# ── Sequence ordering test ──────────────────────────────────────────────────

def test_preflight_yaml_missing_stops_before_broken_platform(tmp_path):
    """yaml_missing hard-stops immediately; broken_platform check never runs."""
    # No rhub.yaml at all
    findings = rhub._rhub_preflight(str(tmp_path), ["macos"])  # broken platform
    # Should only get yaml_missing, not rhub_broken_platform
    codes = {f["code"] for f in findings}
    assert "rhub_yaml_missing" in codes
    assert "rhub_broken_platform" not in codes


# ── rc_submit snippet test ──────────────────────────────────────────────────

def test_rc_submit_snippet_has_no_platforms():
    """r_snippet with rc_mode=True dispatches rc_submit() with no platforms= arg."""
    snippet = rcmd.r_snippet("rhub", ".", rc_mode=True)
    assert "rc_submit" in snippet
    assert "platforms=" not in snippet


# ── rhub_check snippet invariants ───────────────────────────────────────────

def test_rhub_check_snippet_explicit_platforms_no_setup():
    """rhub_check snippet passes platforms explicitly; never rhub_setup or NULL."""
    snippet = rcmd.r_snippet("rhub", ".", platforms=["linux", "windows"])
    assert "rhub_check" in snippet
    assert 'platforms=c("linux", "windows")' in snippet
    assert "rhub_setup" not in snippet  # would create a spurious commit
    assert "NULL" not in snippet         # would open an interactive menu / hang


def test_rhub_check_snippet_default_platforms_when_none():
    """No platforms → snippet falls back to the cran-submission preset list."""
    snippet = rcmd.r_snippet("rhub", ".")
    for plat in rhub._RHUB_PRESETS["cran-submission"]:
        assert f'"{plat}"' in snippet


def test_rhub_check_snippet_uses_setwd_not_positional_path(tmp_path):
    """Issue #66: rhub::rhub_check()'s first param is gh_url, not path — a local
    path passed positionally is misinterpreted as a GitHub URL and rejected.
    The package dir must be set via setwd() instead, with rhub_check() called
    with only named args."""
    snippet = rcmd.r_snippet("rhub", str(tmp_path), platforms=["linux"])
    assert f'setwd({rcmd.json.dumps(str(tmp_path))})' in snippet
    # No positional first argument before platforms= inside rhub_check(...).
    call_start = snippet.index("rhub::rhub_check(") + len("rhub::rhub_check(")
    assert snippet[call_start:call_start + len("platforms=")] == "platforms="


def test_rc_submit_snippet_still_passes_path_positionally():
    """rhub::rc_submit()'s first param IS path (unlike rhub_check) — verified
    live against rhub::rc_submit's real signature (path=".", platforms=NULL,
    email=NULL, confirmation=NULL). This branch must NOT get the setwd() fix;
    it was never broken."""
    snippet = rcmd.r_snippet("rhub", "/tmp/mypkg", rc_mode=True)
    assert 'rhub::rc_submit("/tmp/mypkg")' in snippet


# ── run() / _run_rhub wire-in ───────────────────────────────────────────────

def _write_desc(path):
    (path / "DESCRIPTION").write_text("Package: testpkg\nVersion: 0.1.0\n")


def test_run_unknown_preset_errors(tmp_path):
    """run(rhub, preset=bogus) → error envelope, no dispatch."""
    _write_desc(tmp_path)
    env = rcmd.run("rhub", str(tmp_path), preset="bogus")
    assert env["status"] == "error"
    assert "Unknown preset" in env["messages"][0]
    # the error must list every preset, including numerics
    for name in rhub._RHUB_PRESETS:
        assert name in env["messages"][0]
    assert "numerics" in env["messages"][0]


def test_run_advisory_rides_along_into_findings(tmp_path, monkeypatch):
    """Advisory (missing pak-version) does not block dispatch; lands in findings."""
    _write_desc(tmp_path)
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )
    monkeypatch.setattr(rcmd, "_invoke_r", lambda *a, **k: ('{"submitted":true}', 0))
    monkeypatch.setattr(rhub, "_rhub_actions_url", lambda p: "")  # no browser launch
    env = rcmd.run("rhub", str(tmp_path), platforms=["linux"])
    assert env["status"] == "dispatched"
    codes = {f["code"] for f in env.get("findings", [])}
    assert "rhub_pak_devel_regression" in codes


# ── mkl advisory ────────────────────────────────────────────────────────────

def _clean_rhub_pkg(tmp_path):
    """A package whose rhub.yaml passes pre-flight with no advisories."""
    _write_desc(tmp_path)
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          pak-version: stable\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )


def _mock_dispatch(monkeypatch):
    """Structural mock: no real R or R-hub call and no browser; records snippets."""
    calls = []

    def fake_invoke(snippet, *a, **k):
        calls.append(snippet)
        return ('{"submitted":true}', 0)

    monkeypatch.setattr(rcmd, "_invoke_r", fake_invoke)
    monkeypatch.setattr(rhub, "_rhub_actions_url", lambda p: "")
    return calls


def _codes(env):
    return {f["code"] for f in env.get("findings", [])}


def test_preset_numerics_resolves_and_dispatches(tmp_path, monkeypatch):
    """--preset numerics sends the four platforms and carries the mkl advisory."""
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="numerics")
    assert env["status"] == "dispatched"
    assert len(calls) == 1
    for plat in ("linux", "atlas", "nold", "mkl"):
        assert f'"{plat}"' in calls[0] or f"'{plat}'" in calls[0]
    assert "rhub_mkl_weak_evidence" in _codes(env)
    adv = [f for f in env["findings"] if f["code"] == "rhub_mkl_weak_evidence"][0]
    assert adv["severity"] == "advisory"
    assert "N-8" in adv["message"]
    assert "BLAS-independence" in adv["message"]


def test_mkl_advisory_for_explicit_platforms(tmp_path, monkeypatch):
    """Explicit --platforms with mkl also gets the advisory; without mkl it does not."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    with_mkl = rcmd.run("rhub", str(tmp_path), platforms=["linux", "mkl"])
    assert with_mkl["status"] == "dispatched"
    assert "rhub_mkl_weak_evidence" in _codes(with_mkl)
    without = rcmd.run("rhub", str(tmp_path), platforms=["linux"])
    assert without["status"] == "dispatched"
    assert "rhub_mkl_weak_evidence" not in _codes(without)


def test_mkl_advisory_not_in_default_preset(tmp_path, monkeypatch):
    """The default run (cran-submission) has no mkl, so no advisory."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path))
    assert "rhub_mkl_weak_evidence" not in _codes(env)


def test_mkl_advisory_never_blocks_and_keeps_preflight_advisories(tmp_path, monkeypatch):
    """The mkl advisory is appended after the pre-flight advisories, not instead of them."""
    _write_desc(tmp_path)
    wf = tmp_path / ".github" / "workflows"
    wf.mkdir(parents=True)
    (wf / "rhub.yaml").write_text(
        "      - uses: r-hub/actions/setup-deps@v1\n"
        "        with:\n"
        "          token: ${{ secrets.RHUB_TOKEN }}\n"
    )
    _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="numerics")
    assert env["status"] == "dispatched"
    assert {"rhub_pak_devel_regression", "rhub_mkl_weak_evidence"} <= _codes(env)


def test_mkl_dispatch_makes_no_real_calls(tmp_path, monkeypatch):
    """Structural mock: one mocked R call, no browser launch, no network access."""
    import webbrowser
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    opened = []
    monkeypatch.setattr(webbrowser, "open", lambda *a, **k: opened.append(a))
    rcmd.run("rhub", str(tmp_path), preset="numerics")
    assert len(calls) == 1
    assert opened == []


# ── rc-mode ignores platforms ───────────────────────────────────────────────

def test_rc_mode_ignores_preset_with_advisory(tmp_path, monkeypatch):
    """--rc-mode --preset numerics: advisory says it was ignored; no mkl advisory."""
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="numerics", rc_mode=True)
    assert env["status"] == "dispatched"
    codes = _codes(env)
    assert "rhub_rc_mode_ignores_platforms" in codes
    assert "rhub_mkl_weak_evidence" not in codes
    assert len(calls) == 1
    assert "rc_submit" in calls[0]
    assert "platforms" not in calls[0]
    adv = [f for f in env["findings"] if f["code"] == "rhub_rc_mode_ignores_platforms"][0]
    assert adv["severity"] == "advisory"
    assert "nold" in adv["message"] and "mkl" in adv["message"]
    assert "did not run" in adv["message"]


def test_rc_mode_ignores_explicit_platforms_with_advisory(tmp_path, monkeypatch):
    """The same silent drop for explicit --platforms and for the existing presets."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    for kwargs in ({"platforms": ["linux", "windows"]}, {"preset": "cran-submission"}):
        env = rcmd.run("rhub", str(tmp_path), rc_mode=True, **kwargs)
        assert env["status"] == "dispatched"
        assert "rhub_rc_mode_ignores_platforms" in _codes(env)


def test_rc_mode_without_platform_choice_has_no_advisory(tmp_path, monkeypatch):
    """Bare --rc-mode never chose platforms, so there is nothing to warn about."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), rc_mode=True)
    assert env["status"] == "dispatched"
    assert "rhub_rc_mode_ignores_platforms" not in _codes(env)


def test_non_rc_mode_never_gets_rc_advisory(tmp_path, monkeypatch):
    """The ignored-platforms advisory is specific to --rc-mode."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="numerics")
    assert "rhub_rc_mode_ignores_platforms" not in _codes(env)


def test_empty_platforms_list_means_no_choice(tmp_path, monkeypatch):
    """platforms=[] is no choice: no rc-mode advisory, and the default preset runs."""
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    rc = rcmd.run("rhub", str(tmp_path), platforms=[], rc_mode=True)
    assert rc["status"] == "dispatched"
    assert "rhub_rc_mode_ignores_platforms" not in _codes(rc)
    plain = rcmd.run("rhub", str(tmp_path), platforms=[])
    assert plain["status"] == "dispatched"
    for plat in rhub._RHUB_PRESETS["cran-submission"]:
        assert f'"{plat}"' in calls[-1]


def test_clang23_is_not_rejected_as_unknown_platform(tmp_path, monkeypatch):
    """clang23 is a live R-hub platform (rhub 2.0.1); validation must let it through."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), platforms=["clang23"])
    assert env["status"] == "dispatched"
    assert not any("Unknown platform" in m for m in env.get("messages", []))


# ── --platforms overrides --preset (issue #232) ─────────────────────────────

def test_platforms_override_preset_when_both_given(tmp_path, monkeypatch):
    """--preset numerics --platforms linux runs only linux; no nold/mkl, no mkl advisory."""
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="numerics", platforms=["linux"])
    assert env["status"] == "dispatched"
    assert 'platforms=c("linux")' in calls[0]
    for plat in ("atlas", "nold", "mkl"):
        assert f'"{plat}"' not in calls[0]
    assert "rhub_mkl_weak_evidence" not in _codes(env)


def test_unknown_preset_still_errors_when_platforms_given(tmp_path, monkeypatch):
    """A typo'd preset is not silently ignored just because --platforms won."""
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="bogus", platforms=["linux"])
    assert env["status"] == "error"
    assert "Unknown preset" in env["messages"][0]
    assert calls == []


def test_rc_mode_advisory_names_the_platforms_the_user_typed(tmp_path, monkeypatch):
    """With both flags under --rc-mode the advisory lists --platforms, not the preset."""
    _clean_rhub_pkg(tmp_path)
    _mock_dispatch(monkeypatch)
    env = rcmd.run("rhub", str(tmp_path), preset="numerics", platforms=["linux"],
                   rc_mode=True)
    adv = [f for f in env["findings"] if f["code"] == "rhub_rc_mode_ignores_platforms"][0]
    assert adv["platforms"] == ["linux"]
    assert "mkl" not in adv["message"]


def test_preset_alone_still_resolves_to_its_list(tmp_path, monkeypatch):
    """Unchanged: with no --platforms the preset supplies the list."""
    _clean_rhub_pkg(tmp_path)
    calls = _mock_dispatch(monkeypatch)
    rcmd.run("rhub", str(tmp_path), preset="sanitizers")
    assert 'platforms=c("clang-asan", "atlas")' in calls[0]

