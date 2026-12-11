"""Git calls in `lib.harness` must not run commands configured by the (untrusted) repository."""

from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

import pytest

from lib import harness
from tests.test_harness_setup_plan import AGENT, init_git, refused, snap, stale_agent, written


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch, tmp_path_factory):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path_factory.mktemp("xdg")))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)


def _stale_repo(tmp_path: Path) -> Path:
    """A committed package whose generated agent is stale: setup would rewrite it, so git status must run."""
    root = written(tmp_path)
    init_git(root)
    stale_agent(root)
    return root


def _config(root: Path, key: str, value: str) -> None:
    subprocess.run(["git", "-C", str(root), "config", "--local", key, value], check=True, capture_output=True)


def _marker_script(tmp_path: Path) -> tuple[Path, Path]:
    marker = tmp_path / "ran"
    script = tmp_path / "hook.sh"
    script.write_text(f"#!/bin/sh\ntouch '{marker}'\ncat\n", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return script, marker


def test_helper_argv_disables_fsmonitor_and_hooks():
    argv = harness._git_argv("/x", "status")
    assert argv[argv.index("-c") + 1] == "core.fsmonitor=false"
    assert "--no-optional-locks" in argv
    env = harness._git_env()
    assert env["GIT_CONFIG_NOSYSTEM"] == "1" and env["GIT_OPTIONAL_LOCKS"] == "0" and env["GIT_ATTR_NOSYSTEM"] == "1"


def test_helper_drops_inherited_git_location_variables(monkeypatch):
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.setenv(name, "/nonexistent")
    assert not {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"} & set(harness._git_env())


def test_plain_git_runs_the_repo_configured_fsmonitor_command(tmp_path):
    """Positive control: without hardening the marker appears, so the hardened test below can fail."""
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    _config(root, "core.fsmonitor", str(script))
    subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, check=False)
    if not marker.exists():
        pytest.skip("this git version does not run core.fsmonitor commands on status")


def test_hardened_status_does_not_run_the_fsmonitor_command(tmp_path):
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    _config(root, "core.fsmonitor", str(script))
    run = harness._git(str(root), "status", "--porcelain")
    assert run.returncode == 0
    assert not marker.exists()


def test_plan_setup_refuses_a_clean_filter_and_never_runs_it(tmp_path):
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    (root / ".gitattributes").write_text("* filter=x\n", encoding="utf-8")
    _config(root, "filter.x.clean", str(script))
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "untrusted-git-config", root, before)
    finding = [f for f in plan["refusals"] if f["id"] == "untrusted-git-config"][0]
    assert "filter.x.clean" in finding["message"] and str(script) not in finding["message"]
    assert not marker.exists()


def test_plan_setup_refuses_a_filter_for_the_write_path_too(tmp_path):
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    _config(root, "filter.x.clean", str(script))
    before = snap(root)
    result = harness.apply_setup(root)
    assert result["status"] == "refused" and result["written"] == []
    assert snap(root) == before and not marker.exists()


def test_clean_repo_still_plans_normally(tmp_path):
    root = _stale_repo(tmp_path)
    _config(root, "core.fsmonitor", "false")  # explicitly off is fine
    _config(root, "user.name", "someone")
    plan = harness.plan_setup(root)
    assert "untrusted-git-config" not in [f["id"] for f in plan["refusals"]]
    assert any(r["action"] == "UPDATE" and r["path"] == AGENT for r in plan["plan"])
    # git status really ran: the stale (uncommitted) agent is reported as the ordinary dirty-target refusal
    assert [f["path"] for f in plan["refusals"] if f["id"] == "dirty-target"] == [AGENT]


@pytest.mark.parametrize("key,value", [
    ("filter.x.smudge", "true"),
    ("filter.x.process", "true"),
    ("diff.external", "true"),
    ("diff.d.textconv", "true"),
    ("core.sshCommand", "true"),
    ("core.fsmonitor", "/bin/true"),
    ("include.path", "other"),
    ("includeIf.gitdir:/x/.path", "other"),
])
def test_each_key_family_is_refused_by_key_name(tmp_path, key, value):
    root = _stale_repo(tmp_path)
    _config(root, key, value)
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "untrusted-git-config", root, before)
    message = [f for f in plan["refusals"] if f["id"] == "untrusted-git-config"][0]["message"]
    assert key.split(".")[0].lower() in message.lower() and "run setup from a trusted checkout" in message
    assert f"`{value}`" not in message


def test_plain_git_runs_the_repo_configured_clean_filter(tmp_path):
    """Positive control for the filter test: unhardened git status executes the filter."""
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    (root / ".gitattributes").write_text("* filter=x\n", encoding="utf-8")
    _config(root, "filter.x.clean", str(script))
    (root / "DESCRIPTION").write_text("Package: demo.pkg\nVersion: 0.0.2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, check=False)
    assert marker.exists()
