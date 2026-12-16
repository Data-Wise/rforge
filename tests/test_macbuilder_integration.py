"""Integration test for r:macbuilder (#161): rcmd.run -> real Rscript -> lib/r/macbuilder.R.

The two halves are unit-tested separately (tests/test_rcmd_macbuilder.py mocks R;
tests/test_macbuilder_r.py drives R directly). This file closes the gap between them:
the real ``rcmd.run`` builds the snippet, a real ``Rscript`` runs it with real
pkgbuild and real ``devtools::check_mac_release``, and the envelope that comes back
is what the command file would read.

The HTTP layer is ALWAYS mocked. The mock is installed in the Rscript subprocess
through R_PROFILE_USER as ``options(httr2_mock = ...)``, i.e. *outside*
``mac_submit``; ``mac_submit`` hands it a request only after the manifest digest
has been verified, so a refused submit must leave the mock's log empty (nothing was
sent). Nothing here reaches the network. Skips when R or its packages are missing.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from lib import rcmd

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / "tests" / "fixtures" / "macbuilder" / "tinypkg"
GOOD_URL = "https://mac.r-project.org/macbuilder/results/x/"
PKGS = ("devtools", "httr2", "pkgbuild", "jsonlite")


def _r_ready():
    if shutil.which("Rscript") is None:
        return "Rscript not installed"
    expr = "quit(status = !all(vapply(c(%s), requireNamespace, NA, quietly = TRUE)))" % ",".join(
        '"%s"' % p for p in PKGS
    )
    proc = subprocess.run(["Rscript", "--vanilla", "-e", expr], capture_output=True, text=True)
    return None if proc.returncode == 0 else "R packages missing (need %s)" % ", ".join(PKGS)


_SKIP = _r_ready()
pytestmark = pytest.mark.skipif(_SKIP is not None, reason=_SKIP or "")


def _profile(tmp_path: Path, url: str) -> tuple[dict, Path]:
    """R_PROFILE_USER env that installs a counting canned mock; returns (env, log)."""
    log = tmp_path / "mock-calls.log"
    prof = tmp_path / "mock-profile.R"
    prof.write_text(
        'options(httr2_mock = function(req) {\n'
        '  cat("call\\n", file = Sys.getenv("MAC_MOCK_LOG"), append = TRUE)\n'
        '  httr2::response_json(body = list(url = "%s"))\n'
        '})\n' % url
    )
    return {"R_PROFILE_USER": str(prof), "MAC_MOCK_LOG": str(log)}, log


def _calls(log: Path) -> int:
    return len(log.read_text().splitlines()) if log.exists() else 0


@pytest.fixture
def pkg(tmp_path):
    dest = tmp_path / "work" / "tinypkg"
    shutil.copytree(FIXTURE, dest)
    return dest


@pytest.fixture
def mock_env(tmp_path, monkeypatch):
    def install(url: str = GOOD_URL) -> Path:
        env, log = _profile(tmp_path, url)
        for key, value in env.items():
            monkeypatch.setenv(key, value)
        monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
        # Per-test TMPDIR so a stale preview record from an earlier run cannot mask a
        # missing write (the record sits beside R's tempdir).
        rtmp = tmp_path / "rtmp"
        rtmp.mkdir(exist_ok=True)
        monkeypatch.setenv("TMPDIR", str(rtmp))
        return log

    return install


def preview(pkg, flavor="release"):
    env = rcmd.run("macbuilder-preview", str(pkg), mac_flavor=flavor)
    assert env["status"] == "ok", env
    assert env["macbuilder_preview"]["flavor"] == flavor
    return env["macbuilder_preview"]


def submit(pkg, digest, flavor="release"):
    return rcmd.run("macbuilder", str(pkg), mac_flavor=flavor, approved_digest=digest)


def test_preview_then_submit_with_matching_digest_is_dispatched(pkg, mock_env):
    log = mock_env()
    pv = preview(pkg)
    assert pv["package"] == "tinypkg" and len(pv["digest"]) in (32, 64)
    env = submit(pkg, pv["digest"])  # rebuilds: the Packaged: stamp differs, the digest must not
    assert env["status"] == "dispatched", env
    assert env["macbuilder"]["url"] == GOOD_URL and env["macbuilder"]["submitted"] is True
    assert _calls(log) == 1


@pytest.mark.parametrize("flavor", ["release", "devel"])
def test_both_flavors_dispatch(pkg, mock_env, flavor):
    mock_env()
    env = submit(pkg, preview(pkg, flavor)["digest"], flavor=flavor)
    assert env["status"] == "dispatched" and env["macbuilder"]["flavor"] == flavor


@pytest.mark.parametrize("previewed,submitted", [("release", "devel"), ("devel", "release")])
def test_a_digest_approved_for_one_flavor_cannot_submit_to_the_other(pkg, mock_env, previewed, submitted):
    log = mock_env()
    digest = preview(pkg, previewed)["digest"]
    env = submit(pkg, digest, flavor=submitted)
    assert env["status"] == "error", env
    assert env["macbuilder"]["submitted"] is False
    assert _calls(log) == 0, "the mocked builder received a request for an unapproved flavor"


def test_preview_flag_with_the_submit_kind_never_sends(pkg, mock_env):
    """`--kind macbuilder --preview` with a valid approved digest used to submit."""
    log = mock_env()
    digest = preview(pkg)["digest"]
    env = rcmd.run("macbuilder", str(pkg), mac_flavor="release", approved_digest=digest,
                   preview=True)
    assert env["status"] == "error", env
    assert _calls(log) == 0, "the mocked builder received a request"
    assert "macbuilder-preview" in " ".join(env["messages"])


def test_edited_file_after_preview_is_refused_and_nothing_is_sent(pkg, mock_env):
    log = mock_env()
    digest = preview(pkg)["digest"]
    with open(pkg / "R" / "f.R", "a") as fh:
        fh.write("g <- function() 2\n")
    env = submit(pkg, digest)
    assert env["status"] == "error", env
    assert env["macbuilder"]["submitted"] is False
    assert any("f.R" in member for member in env["macbuilder"]["differing"])
    assert _calls(log) == 0


def test_added_file_after_preview_is_refused_and_nothing_is_sent(pkg, mock_env):
    log = mock_env()
    digest = preview(pkg)["digest"]
    (pkg / "R" / "extra.R").write_text("h <- function() 3\n")
    env = submit(pkg, digest)
    assert env["status"] == "error" and env["macbuilder"]["submitted"] is False
    assert _calls(log) == 0


def test_removed_file_after_preview_is_refused_and_nothing_is_sent(pkg, mock_env):
    log = mock_env()
    digest = preview(pkg)["digest"]
    (pkg / "R" / "f.R").unlink()
    env = submit(pkg, digest)
    assert env["status"] == "error" and env["macbuilder"]["submitted"] is False
    assert _calls(log) == 0


def test_a_digest_that_was_never_previewed_is_refused(pkg, mock_env):
    log = mock_env()
    env = submit(pkg, "0" * 64)
    assert env["status"] == "error" and env["macbuilder"]["submitted"] is False
    assert _calls(log) == 0


def test_url_on_another_host_is_error_even_though_the_upload_was_approved(pkg, mock_env):
    mock_env("https://evil.example.com/results/x/")
    env = submit(pkg, preview(pkg)["digest"])
    assert env["status"] == "error", env  # the Python side rejects a non mac.r-project.org URL


def test_submit_without_a_digest_never_reaches_r(pkg, mock_env):
    log = mock_env()
    env = rcmd.run("macbuilder", str(pkg), mac_flavor="release")
    assert env["status"] == "error"
    assert _calls(log) == 0


def test_preview_is_read_only_and_leaves_the_package_untouched(pkg, mock_env):
    log = mock_env()
    before = sorted(p.relative_to(pkg).as_posix() for p in pkg.rglob("*") if p.is_file())
    preview(pkg)
    after = sorted(p.relative_to(pkg).as_posix() for p in pkg.rglob("*") if p.is_file())
    assert before == after and _calls(log) == 0
