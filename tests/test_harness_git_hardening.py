"""Git calls in `lib.harness` must not run commands configured by the (untrusted) repository."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

from lib import harness
from tests.harness_review_helpers import write


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


def _trap_repo(tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "pkg"
    root.mkdir()
    (root / "DESCRIPTION").write_text("Package: demo.pkg\nVersion: 0.0.1\n", encoding="utf-8")
    marker = tmp_path / "fsmonitor-ran"
    hook = tmp_path / "hook.sh"
    hook.write_text(f"#!/bin/sh\ntouch '{marker}'\nprintf '\\0'\n", encoding="utf-8")
    hook.chmod(hook.stat().st_mode | stat.S_IXUSR)
    run = lambda *a: subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@example.org",
                                     "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
    run("init", "-q")
    run("add", "-A")
    run("commit", "-q", "-m", "x")
    run("config", "core.fsmonitor", str(hook))
    write(root, ".gitignore", "_agents_workspace/\n")  # dirty target the dirty check must inspect
    return root, marker


def test_helper_argv_disables_fsmonitor_and_hooks():
    argv = harness._git_argv("/x", "status")
    assert "core.fsmonitor=false" in argv
    assert argv[argv.index("-c") + 1] == "core.fsmonitor=false"
    assert "--no-optional-locks" in argv
    env = harness._git_env()
    assert env["GIT_CONFIG_NOSYSTEM"] == "1" and env["GIT_OPTIONAL_LOCKS"] == "0"


def test_helper_drops_inherited_git_location_variables(monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.setenv(name, "/nonexistent")
    env = harness._git_env()
    assert not {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"} & set(env)


def test_plain_git_runs_the_repo_configured_fsmonitor_command(tmp_path):
    """Positive control: without hardening the marker appears, so the test below can fail."""
    root, marker = _trap_repo(tmp_path)
    subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, check=False)
    if not marker.exists():
        pytest.skip("this git version does not run core.fsmonitor commands on status")
    assert marker.exists()


def test_hardened_calls_do_not_run_the_fsmonitor_command(tmp_path):
    root, marker = _trap_repo(tmp_path)
    state, _ = harness._git_dirty(str(root), [".gitignore", "DESCRIPTION"])
    assert state == "ok"
    harness.plan_setup(root)
    assert harness._git_is_toplevel(str(root)) is True
    assert not marker.exists()
