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
    ("merge.x.driver", "true"),
    ("core.sshCommand", "true"),
    ("core.fsmonitor", "/bin/true"),
    ("core.hooksPath", "hooks"),
    ("core.attributesFile", "attrs"),
    ("include.path", "other"),
    ("includeIf.gitdir:/x/.path", "other"),
    ("remote.origin.promisor", "true"),
    ("remote.origin.partialclonefilter", "blob:none"),
    ("url.x.insteadOf", "y"),
    ("credential.helper", "true"),
    ("extensions.partialClone", "origin"),
])
def test_each_refused_family_is_refused_by_key_name(tmp_path, key, value):
    root = _stale_repo(tmp_path)
    _config(root, key, value)
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "untrusted-git-config", root, before)
    message = [f for f in plan["refusals"] if f["id"] == "untrusted-git-config"][0]["message"]
    assert key.lower() in message.lower() and "run setup from a trusted checkout" in message
    assert f"`{value}`" not in message


def test_merge_driver_command_is_never_run(tmp_path):
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    _config(root, "merge.x.driver", f"{script} %O %A %B")
    harness.plan_setup(root)
    assert not marker.exists()


def test_worktree_config_filter_is_refused_and_never_run(tmp_path):
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    _config(root, "core.repositoryformatversion", "1")
    _config(root, "extensions.worktreeConfig", "true")
    (root / ".git" / "config.worktree").write_text(f'[filter "y"]\n\tclean = {script}\n', encoding="utf-8")
    (root / ".gitattributes").write_text("* filter=y\n", encoding="utf-8")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "untrusted-git-config", root, before)
    assert "filter.y.clean" in plan["refusals"][0]["message"]
    assert not marker.exists()


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read a mode-000 file")
def test_unreadable_worktree_config_is_refused(tmp_path):
    root = _stale_repo(tmp_path)
    _config(root, "core.repositoryformatversion", "1")
    _config(root, "extensions.worktreeConfig", "true")
    target = root / ".git" / "config.worktree"
    target.write_text("[user]\n\tname = a\n", encoding="utf-8")
    target.chmod(0)
    try:
        plan = harness.plan_setup(root)
    finally:
        target.chmod(0o644)
    assert plan["status"] == "refused" and plan["_writes"] == []
    assert "untrusted-git-config" in [f["id"] for f in plan["refusals"]]


def test_typical_repo_config_still_plans_normally(tmp_path):
    root = _stale_repo(tmp_path)
    _config(root, "user.name", "someone")
    _config(root, "user.email", "s@example.org")
    _config(root, "remote.origin.url", "https://example.org/x.git")
    _config(root, "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    _config(root, "branch.main.remote", "origin")
    _config(root, "branch.main.merge", "refs/heads/main")
    _config(root, "core.fsmonitor", "false")
    plan = harness.plan_setup(root)
    assert "untrusted-git-config" not in [f["id"] for f in plan["refusals"]]
    assert [f["path"] for f in plan["refusals"] if f["id"] == "dirty-target"] == [AGENT]  # git status really ran


def test_only_git_config_runs_before_the_guard_passes(tmp_path, monkeypatch):
    root = _stale_repo(tmp_path)
    _config(root, "filter.x.clean", "true")
    seen: list[str] = []
    real = harness._git

    def spy(r, *args, **kw):
        seen.append(args[0])
        return real(r, *args, **kw)

    monkeypatch.setattr(harness, "_git", spy)
    harness.plan_setup(root)
    assert seen and set(seen) == {"config"}


def test_plain_git_runs_the_repo_configured_clean_filter(tmp_path):
    """Positive control for the filter test: unhardened git status executes the filter."""
    root = _stale_repo(tmp_path)
    script, marker = _marker_script(tmp_path)
    (root / ".gitattributes").write_text("* filter=x\n", encoding="utf-8")
    _config(root, "filter.x.clean", str(script))
    (root / "DESCRIPTION").write_text("Package: demo.pkg\nVersion: 0.0.2\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, check=False)
    assert marker.exists()


def _git_run(root: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(root), "-c", "protocol.file.allow=always", "-c", "user.name=t",
                           "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false", *args],
                          check=True, capture_output=True, text=True)
    return done.stdout.strip()


def test_submodule_with_a_command_filter_is_never_run(tmp_path):
    root = written(tmp_path)
    init_git(root)
    upstream = tmp_path / "upstream"
    upstream.mkdir()
    _git_run(upstream, "init", "-q")
    (upstream / "f.txt").write_text("one\n", encoding="utf-8")
    _git_run(upstream, "add", "-A")
    _git_run(upstream, "commit", "-q", "-m", "x")
    _git_run(root, "submodule", "add", "-q", str(upstream), "vendor/sub")
    _git_run(root, "commit", "-q", "-m", "add submodule")
    script, marker = _marker_script(tmp_path)
    sub = root / "vendor" / "sub"
    (sub / ".gitattributes").write_text("* filter=x\n", encoding="utf-8")
    _git_run(sub, "config", "filter.x.clean", str(script))
    (sub / "f.txt").write_text("two\n", encoding="utf-8")  # a modified file inside the submodule
    stale_agent(root)
    plan = harness.plan_setup(root)
    assert not marker.exists()
    assert "untrusted-git-config" not in [f["id"] for f in plan["refusals"]]
    assert [f["path"] for f in plan["refusals"] if f["id"] == "dirty-target"] == [AGENT]  # ordinary plan, git status ran
    # control: plain `git status` recurses into the submodule and runs its filter
    subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, check=False)
    if not marker.exists():
        pytest.skip("this git version does not run the submodule filter on status")


def test_harness_target_inside_a_gitlink_is_refused(tmp_path):
    root = _stale_repo(tmp_path)
    head = _git_run(root, "rev-parse", "HEAD")
    _git_run(root, "rm", "-r", "-q", "--cached", ".claude/agents")
    _git_run(root, "update-index", "--add", "--cacheinfo", f"160000,{head},.claude/agents")
    before = snap(root)
    plan = harness.plan_setup(root)
    refused(plan, "untrusted-git-config", root, before)
    finding = [f for f in plan["refusals"] if f["id"] == "untrusted-git-config"][0]
    assert finding["path"] == ".claude/agents" and "submodule" in finding["message"]
