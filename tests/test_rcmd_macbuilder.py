"""Python wiring for the macOS builder kinds (issue #161, unit T2).

Hermetic: ``rcmd._invoke_r`` is mocked everywhere, so nothing here runs the R
functions in lib/r/macbuilder.R and nothing ever reaches ``devtools::check_mac_*``
(which uploads the package to a public service). The few tests that start
``Rscript`` only ``parse()`` the generated snippet or run the missing-package
guard against fake package names, both before any builder code could run.

Contract under test (the R side is built separately):
  mac_preview -> {package, version, maintainer, tarball_name, members, digest, algo}
  mac_submit  -> {submitted: true, url, flavor, digest} on success, or
                 {submitted: false, refused: true, reason, differing} on refusal.
``dispatched`` is awarded only on exit 0 + parsed dict + ``submitted is True`` +
a string url on https://mac.r-project.org/.
"""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from lib import rcmd
from lib import rsnippets

ROOT = Path(__file__).resolve().parents[1]
DIGEST = "ab" * 32
URL = "https://mac.r-project.org/macbuilder/results/1234-abc/"

PREVIEW_RAW = {
    "package": "foo", "version": "0.2.0", "maintainer": "A B <a@b.org>",
    "tarball_name": "foo_0.2.0.tar.gz", "members": ["foo/DESCRIPTION", "foo/R/a.R"],
    "digest": DIGEST, "algo": "sha256", "flavor": "release",
}
SUBMIT_OK = {"submitted": True, "url": URL, "flavor": "release", "digest": DIGEST}


def _write_desc(tmp_path: Path, name="foo", version="0.2.0"):
    (tmp_path / "DESCRIPTION").write_text(
        textwrap.dedent(f"Package: {name}\nVersion: {version}\nTitle: Test\n"))
    return tmp_path


def _mock_r(monkeypatch, stdout, code=0):
    """Mock _invoke_r; returns the list of (snippet, timeout) calls."""
    calls = []

    def fake(snippet, *, timeout=None):
        calls.append((snippet, timeout))
        return (stdout if isinstance(stdout, str) else json.dumps(stdout), code)

    monkeypatch.setattr(rcmd, "_invoke_r", fake)
    return calls


def _submit(tmp_path, **kw):
    kw.setdefault("approved_digest", DIGEST)
    return rcmd.run("macbuilder", str(_write_desc(tmp_path)), **kw)


# --------------------------------------------------------------- snippet text

@pytest.mark.parametrize("flavor", ["release", "devel"])
def test_submit_snippet_text(flavor):
    src = rcmd.r_snippet("macbuilder", "/tmp/pkg dir", mac_flavor=flavor,
                         approved_digest=DIGEST)
    script = str(ROOT / "lib" / "r" / "macbuilder.R")
    assert f"source({json.dumps(script)})" in src
    for pkg in ("devtools", "httr2", "jsonlite"):
        assert f'"{pkg}"' in src
    assert "requireNamespace" in src and "engine_missing" in src
    assert (f'mac_submit("/tmp/pkg dir", "{flavor}", "{DIGEST}")') in src
    assert src.rstrip().endswith(
        'cat(jsonlite::toJSON(mac_submit("/tmp/pkg dir", '
        f'"{flavor}", "{DIGEST}"), auto_unbox = TRUE, null = "list"))')
    assert "check_mac_" not in src  # the R side owns the devtools call


@pytest.mark.parametrize("flavor", ["release", "devel"])
def test_preview_snippet_binds_the_flavor(flavor):
    """The approval digest is bound to the builder the user is shown (release or devel)."""
    src = rcmd.r_snippet("macbuilder-preview", "/tmp/pkg", mac_flavor=flavor)
    assert src.rstrip().endswith(
        f'cat(jsonlite::toJSON(mac_preview("/tmp/pkg", "{flavor}"), '
        'auto_unbox = TRUE, null = "list"))')


def test_preview_snippet_rejects_unknown_flavor():
    with pytest.raises(ValueError, match="mac_flavor"):
        rcmd.r_snippet("macbuilder-preview", "/tmp/pkg", mac_flavor="oldrel")


def test_preview_snippet_text():
    src = rcmd.r_snippet("macbuilder-preview", "/tmp/pkg")
    assert f"source({json.dumps(str(ROOT / 'lib' / 'r' / 'macbuilder.R'))})" in src
    for pkg in ("devtools", "httr2", "jsonlite"):
        assert f'"{pkg}"' in src
    assert src.rstrip().endswith(
        'cat(jsonlite::toJSON(mac_preview("/tmp/pkg", "release"), auto_unbox = TRUE, null = "list"))')
    assert "mac_submit" not in src and "approved" not in src


@pytest.mark.parametrize("kind,kw", [
    ("macbuilder-preview", {}),
    ("macbuilder", {"mac_flavor": "release", "approved_digest": DIGEST}),
    ("macbuilder", {"mac_flavor": "devel", "approved_digest": DIGEST}),
])
def test_no_snippet_passes_quiet_true(kind, kw):
    # quiet = TRUE would hide the build log the user needs; the R side owns it.
    src = rcmd.r_snippet(kind, "/tmp/pkg", **kw)
    assert not re.search(r"\bquiet\s*=\s*TRUE", src)


def test_mac_flavor_is_not_the_devel_or_flavor_parameter():
    # devel= and flavor= mean other things (pkgdown, check flavors): ignored here.
    a = rcmd.r_snippet("macbuilder", "/p", approved_digest=DIGEST)
    b = rcmd.r_snippet("macbuilder", "/p", approved_digest=DIGEST,
                       devel=True, flavor="suggests")
    assert a == b and '"release"' in a


@pytest.mark.parametrize("bad", [None, "", "not hex", 'ab"); system("x"); ("', "abc;"])
def test_snippet_rejects_non_hex_digest(bad):
    with pytest.raises(ValueError):
        rcmd.r_snippet("macbuilder", "/p", approved_digest=bad)


def test_snippet_rejects_unknown_flavor():
    with pytest.raises(ValueError):
        rcmd.r_snippet("macbuilder", "/p", mac_flavor="oldrel", approved_digest=DIGEST)


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript not installed")
def test_snippets_are_valid_r_syntax():
    for kind, kw in (("macbuilder-preview", {}),
                     ("macbuilder", {"mac_flavor": "devel", "approved_digest": DIGEST})):
        src = rcmd.r_snippet(kind, "/tmp/a path/with'quote", **kw)
        proc = subprocess.run(
            ["Rscript", "-e",
             "invisible(parse(text=commandArgs(TRUE)[1])); cat('PARSE_OK')",
             "--args", src], capture_output=True, text=True, timeout=60)
        assert proc.stdout.strip() == "PARSE_OK", proc.stderr


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript not installed")
def test_guard_all_names_every_missing_package_and_skips_body():
    src = rsnippets._guard_all(["nopkg_rforge_a", "stats", "nopkg_rforge_b"],
                               'cat("BODY_RAN")')
    proc = subprocess.run(["Rscript", "-e", src], capture_output=True, text=True,
                          timeout=60)
    assert proc.returncode == 0
    assert json.loads(proc.stdout) == {"engine_missing": ["nopkg_rforge_a", "nopkg_rforge_b"]}
    ok = subprocess.run(["Rscript", "-e", rsnippets._guard_all(["stats"], 'cat("BODY_RAN")')],
                        capture_output=True, text=True, timeout=60)
    assert ok.stdout == "BODY_RAN"


# ------------------------------------------------------------------ envelopes

def test_preview_envelope_ok(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, PREVIEW_RAW)
    env = rcmd.run("macbuilder-preview", str(_write_desc(tmp_path)))
    assert env["status"] == "ok" and env["kind"] == "macbuilder-preview"
    assert env["macbuilder_preview"] == {
        "package": "foo", "version": "0.2.0", "maintainer": "A B <a@b.org>",
        "members": ["foo/DESCRIPTION", "foo/R/a.R"], "digest": DIGEST, "algo": "sha256",
        "flavor": "release"}
    assert calls[0][1] == 900


def test_preview_single_member_scalar_becomes_list(tmp_path, monkeypatch):
    # jsonlite auto_unbox collapses a length-1 vector to a scalar.
    _mock_r(monkeypatch, {**PREVIEW_RAW, "members": "foo/DESCRIPTION"})
    env = rcmd.run("macbuilder-preview", str(_write_desc(tmp_path)))
    assert env["macbuilder_preview"]["members"] == ["foo/DESCRIPTION"]


@pytest.mark.parametrize("stdout,code", [
    ("not json at all", 0),
    ("", 0),
    (json.dumps({k: v for k, v in PREVIEW_RAW.items() if k != "digest"}), 0),
    (json.dumps({**PREVIEW_RAW, "digest": ""}), 0),
    (json.dumps(PREVIEW_RAW), 1),
])
def test_preview_without_a_digest_or_with_failure_is_error(tmp_path, monkeypatch, stdout, code):
    _mock_r(monkeypatch, stdout, code)
    env = rcmd.run("macbuilder-preview", str(_write_desc(tmp_path)))
    assert env["status"] == "error"


def test_submit_success_is_dispatched(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    env = _submit(tmp_path)
    assert env["status"] == "dispatched" and env["kind"] == "macbuilder"
    assert env["macbuilder"] == {"submitted": True, "url": URL, "flavor": "release",
                                 "reason": None, "differing": []}
    assert env["package"] == "foo" and env["engine_missing"] == []
    assert calls[0][1] == 900
    assert f'"{DIGEST}"' in calls[0][0] and '"release"' in calls[0][0]


def test_submit_passes_devel_flavor(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, {**SUBMIT_OK, "flavor": "devel"})
    env = _submit(tmp_path, mac_flavor="devel")
    assert env["status"] == "dispatched" and env["macbuilder"]["flavor"] == "devel"
    assert 'mac_submit(' in calls[0][0] and '"devel"' in calls[0][0]


def test_build_log_before_json_line_is_tolerated(tmp_path, monkeypatch):
    log = "* checking for file 'foo/DESCRIPTION' ... OK\n{not: json}\n"
    _mock_r(monkeypatch, log + json.dumps(SUBMIT_OK))
    assert _submit(tmp_path)["status"] == "dispatched"


_ERROR_CASES = [
    ("non-json", "Error in curl: could not resolve host", 0),
    ("empty-stdout", "", 0),
    ("no-url", json.dumps({"submitted": True, "flavor": "release"}), 0),
    ("url-empty-list", json.dumps({"submitted": True, "url": [], "flavor": "release"}), 0),
    ("url-null", json.dumps({"submitted": True, "url": None}), 0),
    ("url-empty-string", json.dumps({"submitted": True, "url": ""}), 0),
    ("submitted-false", json.dumps({"submitted": False, "refused": True,
                                    "reason": "digest differs", "differing": ["foo/R/a.R"]}), 0),
    ("submitted-false-with-url", json.dumps({"submitted": False, "url": URL}), 0),
    ("submitted-missing", json.dumps({"url": URL}), 0),
    ("submitted-truthy-string", json.dumps({"submitted": "TRUE", "url": URL}), 0),
    ("submitted-one", json.dumps({"submitted": 1, "url": URL}), 0),
    ("other-host", json.dumps({"submitted": True, "url": "https://evil.example.org/x/"}), 0),
    ("http-not-https", json.dumps({"submitted": True,
                                   "url": "http://mac.r-project.org/macbuilder/x/"}), 0),
    ("host-suffix-spoof", json.dumps({"submitted": True,
                                      "url": "https://mac.r-project.org.evil.example/x/"}), 0),
    ("userinfo-spoof", json.dumps({"submitted": True,
                                   "url": "https://mac.r-project.org@evil.example/x/"}), 0),
    ("no-path", json.dumps({"submitted": True, "url": "https://mac.r-project.org"}), 0),
    ("nonzero-exit", json.dumps(SUBMIT_OK), 1),
    ("r-error-folded", 'Error: boom\nExecution halted', 1),
    ("timeout", '{"timed_out": true}', 124),
]


@pytest.mark.parametrize("label,stdout,code", _ERROR_CASES,
                         ids=[c[0] for c in _ERROR_CASES])
def test_submit_error_cases(tmp_path, monkeypatch, label, stdout, code):
    _mock_r(monkeypatch, stdout, code)
    env = _submit(tmp_path)
    assert env["status"] == "error", label
    assert env["macbuilder"]["submitted"] is False, label


def test_refusal_surfaces_reason_and_differing_members(tmp_path, monkeypatch):
    _mock_r(monkeypatch, {"submitted": False, "refused": True,
                          "reason": "tarball no longer matches the approved digest",
                          "differing": ["foo/R/a.R", "foo/NEW.R"]})
    env = _submit(tmp_path)
    assert env["status"] == "error"
    assert env["macbuilder"]["reason"].startswith("tarball no longer matches")
    assert env["macbuilder"]["differing"] == ["foo/R/a.R", "foo/NEW.R"]
    assert any("no longer matches" in m for m in env["messages"])


def test_refusal_single_differing_member_scalar_becomes_list(tmp_path, monkeypatch):
    _mock_r(monkeypatch, {"submitted": False, "refused": True, "reason": "r",
                          "differing": "foo/R/a.R"})
    assert _submit(tmp_path)["macbuilder"]["differing"] == ["foo/R/a.R"]


def test_timeout_is_error_and_warns_upload_may_have_happened(tmp_path, monkeypatch):
    _mock_r(monkeypatch, '{"timed_out": true}', 124)
    env = _submit(tmp_path)
    text = " ".join(env["messages"])
    assert env["status"] == "error"
    assert "timed out after 900 s" in text and "may or may not" in text
    assert "NOT submitted" not in text and "no upload was confirmed" not in text


def test_preview_timeout_is_error(tmp_path, monkeypatch):
    _mock_r(monkeypatch, '{"timed_out": true}', 124)
    env = rcmd.run("macbuilder-preview", str(_write_desc(tmp_path)))
    assert env["status"] == "error"
    assert "timed out after 900 s" in " ".join(env["messages"])


def test_valid_url_but_nonzero_exit_is_not_blamed_on_the_url(tmp_path, monkeypatch):
    _mock_r(monkeypatch, SUBMIT_OK, 1)
    env = _submit(tmp_path)
    text = " ".join(env["messages"])
    assert env["status"] == "error" and "code 1" in text and "unconfirmed" in text
    assert "no valid" not in text


def test_submitted_true_with_bad_url_says_outcome_unconfirmed(tmp_path, monkeypatch):
    _mock_r(monkeypatch, {"submitted": True, "url": []})
    env = _submit(tmp_path)
    assert env["status"] == "error"
    assert any("unconfirmed" in m for m in env["messages"])


def test_status_for_macbuilder_is_its_own_branch():
    """Not the winbuilder/rhub rule (exit 0 alone) and no submitted default."""
    sf = rcmd._status_for
    assert sf("winbuilder", {}, 0) == "dispatched"  # the rule we must not inherit
    assert sf("macbuilder", {}, 0) == "error"
    assert sf("macbuilder", {"submitted": False, "url": URL}, 0) == "error"
    assert sf("macbuilder", SUBMIT_OK, 0) == "dispatched"
    assert sf("macbuilder", SUBMIT_OK, 1) == "error"
    assert sf("macbuilder", {**SUBMIT_OK, "engine_missing": ["httr2"]}, 0) == "error"


# ------------------------------------------------------------- engine_missing

@pytest.mark.parametrize("kind", ["macbuilder-preview", "macbuilder"])
@pytest.mark.parametrize("pkg", ["devtools", "httr2", "jsonlite"])
def test_engine_missing_is_warn_with_install_hint(tmp_path, monkeypatch, kind, pkg):
    _mock_r(monkeypatch, {"engine_missing": [pkg]})
    env = rcmd.run(kind, str(_write_desc(tmp_path)), approved_digest=DIGEST)
    assert env["status"] == "warn" and env["engine_missing"] == [pkg]
    assert f'install.packages("{pkg}")' in " ".join(env["messages"])


def test_engine_missing_lists_every_missing_package(tmp_path, monkeypatch):
    _mock_r(monkeypatch, {"engine_missing": ["httr2", "jsonlite"]})
    env = _submit(tmp_path)
    assert env["status"] == "warn" and env["engine_missing"] == ["httr2", "jsonlite"]
    assert env["macbuilder"]["submitted"] is False


def test_httr2_has_an_install_hint():
    assert rcmd.INSTALL_HINT["httr2"] == 'install.packages("httr2")'


def test_jsonlite_missing_stays_an_error_for_other_kinds(tmp_path, monkeypatch):
    # The warn downgrade for jsonlite is scoped to the macbuilder kinds.
    monkeypatch.setattr(rcmd, "_invoke_r", lambda s: ('{"engine_missing":["jsonlite"]}', 0))
    assert rcmd.run("load", str(_write_desc(tmp_path)))["status"] == "error"


# --------------------------------------------------------- run() preconditions

def test_run_without_digest_never_invokes_r(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    env = rcmd.run("macbuilder", str(_write_desc(tmp_path)))
    assert env["status"] == "error" and calls == []
    bad = rcmd.run("macbuilder", str(tmp_path), approved_digest="zz; quit()")
    assert bad["status"] == "error" and calls == []


def test_run_rejects_unknown_flavor_without_invoking_r(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, PREVIEW_RAW)
    env = rcmd.run("macbuilder-preview", str(_write_desc(tmp_path)), mac_flavor="oldrel")
    assert env["status"] == "error" and calls == []


def test_run_without_description_is_error(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    assert rcmd.run("macbuilder", str(tmp_path), approved_digest=DIGEST)["status"] == "error"
    assert calls == []


def test_non_mac_kinds_still_call_invoke_r_without_timeout(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(rcmd, "_invoke_r", lambda s: seen.append(s) or ("{}", 0))
    rcmd.run("load", str(_write_desc(tmp_path)))
    assert len(seen) == 1


# ------------------------------------------------------------------------ CLI

def test_cli_kinds_listed_in_help():
    out = subprocess.run([sys.executable, "-m", "lib.rcmd", "--help"], cwd=ROOT,
                         capture_output=True, text=True).stdout
    kinds = set(re.search(r"--kind \{([^}]+)\}", out).group(1).split(","))
    assert {"macbuilder", "macbuilder-preview"} <= kinds
    assert "--mac-flavor" in out and "--approved-digest" in out


def test_cli_macbuilder_requires_approved_digest(tmp_path, monkeypatch, capsys):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    _write_desc(tmp_path)
    with pytest.raises(SystemExit) as exc:
        rcmd.main(["--kind", "macbuilder", "--path", str(tmp_path)])
    assert exc.value.code == 2 and calls == []
    assert "--approved-digest" in capsys.readouterr().err


def test_cli_macbuilder_requires_approved_digest_subprocess(tmp_path):
    _write_desc(tmp_path)
    proc = subprocess.run([sys.executable, "-m", "lib.rcmd", "--kind", "macbuilder",
                           "--path", str(tmp_path)], cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2 and "--approved-digest" in proc.stderr


def test_cli_preview_does_not_take_a_digest(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, PREVIEW_RAW)
    with pytest.raises(SystemExit) as exc:
        rcmd.main(["--kind", "macbuilder-preview", "--path", str(_write_desc(tmp_path)),
                   "--approved-digest", DIGEST])
    assert exc.value.code == 2 and calls == []


def test_cli_changed_is_rejected_for_mac_kinds(tmp_path, monkeypatch):
    calls = _mock_r(monkeypatch, PREVIEW_RAW)
    with pytest.raises(SystemExit) as exc:
        rcmd.main(["--kind", "macbuilder-preview", "--path", str(_write_desc(tmp_path)),
                   "--changed"])
    assert exc.value.code == 2 and calls == []


def test_cli_engine_missing_submit_exits_nonzero(tmp_path, monkeypatch, capsys):
    """warn (engine_missing) uploaded nothing: it must not exit 0 like success."""
    _mock_r(monkeypatch, {"engine_missing": ["httr2"]})
    rc = rcmd.main(["--kind", "macbuilder", "--path", str(_write_desc(tmp_path)),
                    "--approved-digest", DIGEST])
    assert json.loads(capsys.readouterr().out)["status"] == "warn" and rc == 1


@pytest.mark.parametrize("flags", [["--mac-flavor", "devel"], ["--approved-digest", DIGEST]])
def test_cli_mac_flags_rejected_for_other_kinds(tmp_path, flags):
    proc = subprocess.run([sys.executable, "-m", "lib.rcmd", "--kind", "winbuilder",
                           "--path", str(_write_desc(tmp_path)), *flags],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2 and "macbuilder" in proc.stderr


def test_cli_rejects_bad_mac_flavor(tmp_path):
    proc = subprocess.run([sys.executable, "-m", "lib.rcmd", "--kind", "macbuilder-preview",
                           "--mac-flavor", "oldrel", "--path", str(_write_desc(tmp_path))],
                          cwd=ROOT, capture_output=True, text=True)
    assert proc.returncode == 2


def test_cli_submit_end_to_end_with_mock(tmp_path, monkeypatch, capsys):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    rc = rcmd.main(["--kind", "macbuilder", "--path", str(_write_desc(tmp_path)),
                    "--mac-flavor", "devel", "--approved-digest", DIGEST])
    env = json.loads(capsys.readouterr().out)
    assert rc == 0 and env["status"] == "dispatched"
    assert '"devel"' in calls[0][0] and f'"{DIGEST}"' in calls[0][0]


def test_cli_default_flavor_is_release(tmp_path, monkeypatch, capsys):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    rcmd.main(["--kind", "macbuilder", "--path", str(_write_desc(tmp_path)),
               "--approved-digest", DIGEST])
    capsys.readouterr()
    assert '"release"' in calls[0][0]


def test_cli_refusal_exits_nonzero(tmp_path, monkeypatch, capsys):
    _mock_r(monkeypatch, {"submitted": False, "refused": True, "reason": "x",
                          "differing": []})
    rc = rcmd.main(["--kind", "macbuilder", "--path", str(_write_desc(tmp_path)),
                    "--approved-digest", DIGEST])
    assert rc == 1 and json.loads(capsys.readouterr().out)["status"] == "error"


def test_cli_preview_end_to_end_with_mock(tmp_path, monkeypatch, capsys):
    _mock_r(monkeypatch, PREVIEW_RAW)
    rc = rcmd.main(["--kind", "macbuilder-preview", "--path", str(_write_desc(tmp_path))])
    env = json.loads(capsys.readouterr().out)
    assert rc == 0 and env["macbuilder_preview"]["digest"] == DIGEST


# ------------------------------------------------- orchestrator safety taxonomy

def _guard_module():
    spec = importlib.util.spec_from_file_location(
        "_check_agent_engines", str(ROOT / "tests" / "_check_agent_engines.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize("kind", ["macbuilder", "macbuilder-preview"])
def test_mac_kinds_not_in_safe_autorun(kind):
    cae = _guard_module()
    assert kind not in cae.SAFE_AUTORUN
    assert kind in cae.UPLOAD_KINDS


@pytest.mark.parametrize("kind", ["macbuilder", "macbuilder-preview"])
def test_orchestrator_auto_run_recipe_for_mac_kinds_is_rejected(kind):
    cae = _guard_module()
    recipe = f"Run `python3 -m lib.rcmd --kind {kind} --path <pkg>` to submit."
    assert cae.unsafe_kinds(recipe) == {kind}
    # ...and the same kind named on a recommend-only line is not read as a recipe.
    assert cae.unsafe_kinds(
        f"Never auto-run `--kind {kind}`; recommend /rforge:r:macbuilder.") == set()
    # Existing safe kinds are unaffected.
    assert cae.unsafe_kinds("`python3 -m lib.rcmd --kind check --path .`") == set()


def test_agent_guard_script_still_passes():
    proc = subprocess.run([sys.executable, "tests/_check_agent_engines.py"], cwd=ROOT,
                          capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr


def test_agent_guard_rejects_real_orchestrator_with_mac_auto_run(tmp_path, monkeypatch):
    """Positive control: plant a --kind macbuilder auto-run recipe in a copy of the
    orchestrator and the guard's main() must fail."""
    cae = _guard_module()
    planted = tmp_path / "orchestrator.md"
    planted.write_text(cae.AGENT.read_text(encoding="utf-8")
                       + "\n| MAC | `python3 -m lib.rcmd --kind macbuilder --path <pkg>` |\n",
                       encoding="utf-8")
    monkeypatch.setattr(cae, "AGENT", planted)
    assert cae.main() == 1


# ------------------------------------------------- --preview is not a submit flag

def test_submit_snippet_rejects_the_preview_flag():
    """r_snippet(kind="macbuilder", preview=True) used to build mac_submit(...) and upload."""
    with pytest.raises(ValueError, match="macbuilder-preview"):
        rcmd.r_snippet("macbuilder", "/tmp/pkg", mac_flavor="release",
                       approved_digest=DIGEST, preview=True)


def test_run_refuses_preview_for_the_submit_kind_before_invoking_r(tmp_path, monkeypatch):
    """A valid approved digest plus --preview must not submit; R is never started."""
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    env = _submit(tmp_path, preview=True)
    assert env["status"] == "error", env
    assert calls == [], "R was invoked: a submit could have been sent"
    assert "macbuilder-preview" in " ".join(env["messages"])
    assert "nothing was uploaded" in " ".join(env["messages"])


def test_cli_refuses_preview_for_the_submit_kind(tmp_path, monkeypatch, capsys):
    calls = _mock_r(monkeypatch, SUBMIT_OK)
    with pytest.raises(SystemExit) as exc:
        rcmd.main(["--kind", "macbuilder", "--path", str(_write_desc(tmp_path)),
                   "--approved-digest", DIGEST, "--preview"])
    assert exc.value.code != 0
    assert calls == []
    assert "macbuilder-preview" in capsys.readouterr().err
