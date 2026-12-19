"""Release evidence and comment audits (#165). Never contact CRAN."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import pytest

from lib import _cranio, rcmd

FIX = Path(__file__).parent / "fixtures" / "cranstatus"


@pytest.fixture(autouse=True)
def private_tempdir(tmp_path, monkeypatch):
    """Keep temp drafts and release trees inside pytest's own tree, not the system TMPDIR."""
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))
    return scratch


@pytest.fixture
def pkg(tmp_path, monkeypatch):
    root = tmp_path / "package with spaces"
    root.mkdir()
    (root / "DESCRIPTION").write_text("Package: medfit\nVersion: 0.1.2\n")

    def fetch(url):
        name = "flavors.html" if url.endswith("check_flavors.html") else "mixed_version.html"
        return {"status": 200, "body": (FIX / name).read_text(), "error": None}

    monkeypatch.setattr(_cranio, "http_get", fetch)
    return root


def audit(pkg, capsys, text, *extra):
    path = pkg / "cran-comments.md"
    path.write_text(text)
    before = path.stat().st_mtime_ns
    code = rcmd.main(["--kind", "cran-prep", "--path", str(pkg), "--check", *extra])
    assert path.read_text() == text and path.stat().st_mtime_ns == before
    return code, json.loads(capsys.readouterr().out)








def block(read="2026-12-03", not_run=("r-release-macos-x86_64",)):
    lines = ["```rforge-cran"]
    if read is not None:
        lines.append(f"read: {read}")
    lines += [f"not-run: {n}" for n in not_run]
    return "\n".join(lines + ["```", ""])


def rules(env):
    return [f["rule"] for f in env["findings"]]


def test_block_exact_flavors_map(pkg, capsys):
    code, env = audit(pkg, capsys, block(not_run=("r-release-macos-x86_64", "r-devel-windows-x86_64")))
    assert code == 0 and env["not_run"] == ["r-devel-windows-x86_64", "r-release-macos-x86_64"]
    assert "manual-review" in rules(env) and "manual_claims" not in env


def test_block_unknown_flavor_warns(pkg, capsys):
    code, env = audit(pkg, capsys, block(not_run=("macOS Ventura",)))
    assert code == 1 and "unknown-platform" in rules(env) and env["not_run"] == []


@pytest.mark.parametrize("text", [
    "```rforge-cran\nread: 2026-12-03\n",
    "```rforge-cran\nread: 2026-12-03\nread: 2026-12-04\n```\n",
    "```rforge-cran\nread: 2026-12-03\nplatform: x\n```\n",
    "```rforge-cran\nread: 2026-12-03\n```\n```rforge-cran\nread: 2026-12-03\n```\n",
    "```rforge-cran\nread: yesterday\n```\n",
    "```rforge-cran\nread: 2026-12-03\nnot-run:\n```\n",
    "  ```rforge-cran\nread: 2026-12-03\n  ```\n",
    "```rforge-cran extra\nread: 2026-12-03\n```\n",
    "```rforge-cran\n```\n",
])
def test_block_malformed_is_incomplete(pkg, capsys, text):
    code, env = audit(pkg, capsys, text)
    assert code == 2 and env["status"] == "incomplete" and "malformed-block" in rules(env)
    assert env["not_run"] is None


def test_no_block_not_run_is_null(pkg, capsys):
    code, env = audit(pkg, capsys, "Nothing declared.\n")
    assert code == 1 and env["status"] == "warn" and env["not_run"] is None and "no-declaration" in rules(env)


def test_offline_not_run_is_null_and_incomplete(pkg, capsys, monkeypatch):
    monkeypatch.setattr(_cranio, "http_get", lambda url: {"status": 503})
    code, env = audit(pkg, capsys, block())
    assert code == 2 and env["not_run"] is None and "cran-unavailable" in rules(env)


def test_legacy_prose_not_run_warns_and_is_never_parsed(pkg, capsys):
    code, env = audit(pkg, capsys, "Not run:\n- macOS Ventura\n- r-devel-windows-x86_64\n")
    assert code == 1 and "legacy-not-run" in rules(env) and env["not_run"] is None


@pytest.mark.parametrize("prose", [
    "CRAN checks: r-release-windows-x86_64 still shows 0.1.2 OK.\n",
    "As of 2099-01-01, four Windows rows still show 0.1.1.\n",
    "All 13 flavors are OK on macOS Ventura.\n",
    "## CRAN checks read 2026-12-01 and 2026-12-02\n- Fine.\n",
])
def test_prose_never_yields_gap_or_date_verdict(pkg, capsys, prose):
    code, env = audit(pkg, capsys, prose)
    assert code == 1 and "no-declaration" in rules(env) and env["not_run"] is None
    assert not {"undated", "stale-date", "ambiguous-date", "manual-claim", "unknown-platform"} & set(rules(env))


@pytest.mark.parametrize("read", ["2099-01-01", "2000-01-01"])
def test_read_date_stale_or_future(pkg, capsys, read):
    (pkg / "00check.log").touch()
    code, env = audit(pkg, capsys, block(read=read))
    assert code == 1 and "stale-date" in rules(env)


@pytest.mark.parametrize("text", [
    "\\`\\`\\`rforge-cran\nread: TODO\n\\`\\`\\`\n",
    "``rforge-cran\nread: TODO\n``\n",
    "read: TODO\nnot-run: TODO\n",
    "- Not run: TODO\n",
    "```yaml\nread: TODO\n```\n",
])
def test_unrecognized_declarations_never_read_as_clean(pkg, capsys, text):
    code, env = audit(pkg, capsys, text)
    assert code != 0 and env["status"] != "ok"


def test_other_fences_ignored(pkg, capsys):
    text = ("```\nNot run:\nDays since last update: 9\nread: nonsense\n```\n"
            "~~~r\n## Not run:\n~~~\n" + block())
    code, env = audit(pkg, capsys, text)
    assert code == 0 and not {"legacy-not-run", "day-count", "malformed-block"} & set(rules(env))
    assert env["not_run"] == ["r-release-macos-x86_64"]


def test_day_count_still_warns_outside_fences(pkg, capsys):
    code, env = audit(pkg, capsys, "**Days since last update:** 3\n" + block())
    assert code == 1 and "day-count" in rules(env)


def test_unfilled_todo_block_is_incomplete(pkg, capsys):
    code, env = audit(pkg, capsys, "```rforge-cran\nread: TODO\nnot-run: TODO\n```\n")
    assert code == 2 and "unfilled-block" in rules(env) and env["not_run"] is None


def test_new_package_404_does_not_skip_flavors(pkg, capsys, monkeypatch):
    real = _cranio.http_get

    def fetch(url):
        if url.endswith("check_flavors.html"):
            return real(url)
        return {"status": 404, "body": "", "error": None}

    monkeypatch.setattr(_cranio, "http_get", fetch)
    code, env = audit(pkg, capsys, block(not_run=("r-release-macos-x86_64",)))
    assert code == 0 and env["not_run"] == ["r-release-macos-x86_64"] and "not-on-cran" in rules(env)


def test_render_then_audit_roundtrip_is_incomplete_not_ok(pkg, capsys):
    text = rcmd.render_cran_comments("medfit", "0.1.2", {"check": {}}, None)
    assert "```rforge-cran" in text
    code, env = audit(pkg, capsys, text)
    assert code == 2 and env["status"] == "incomplete" and "unfilled-block" in rules(env)


@pytest.mark.parametrize("head", [
    "```\n",                       # unclosed backtick fence swallows the block
    "~~~\n",
    "````\n",
])
def test_unclosed_other_fence_cannot_hide_the_block(pkg, capsys, head):
    code, env = audit(pkg, capsys, head + "```rforge-cran\nread: TODO\nnot-run: TODO\n```\n")
    assert code == 2 and "malformed-block" in rules(env)


@pytest.mark.parametrize("opener", [
    "```rforge-cran``` inline",
    "```0 errors | 0 warnings``` here",
])
def test_inline_triple_backticks_do_not_open_a_fence(pkg, capsys, opener):
    code, env = audit(pkg, capsys, opener + "\n```rforge-cran\nread: TODO\n```\n")
    assert code == 2 and "unfilled-block" in rules(env)


def test_mixed_fence_characters_do_not_close_the_block(pkg, capsys):
    code, env = audit(pkg, capsys, "```rforge-cran\nread: 2026-12-03\n`~~\nnot-run: TODO\n```\n")
    assert code == 2 and "malformed-block" in rules(env)


@pytest.mark.parametrize("header", [
    "```RFORGE-CRAN", "```{rforge-cran}", "```rforge-cran:", "```rforge-cran\textra",
    "    ```rforge-cran", "> ```rforge-cran", "\t```rforge-cran",
])
def test_variant_block_headers_are_malformed_not_ignored(pkg, capsys, header):
    code, env = audit(pkg, capsys, header + "\nread: 2026-12-03\n```\n")
    assert code == 2 and "malformed-block" in rules(env)


@pytest.mark.parametrize("text", [
    "```yaml rforge-cran\nread: TODO\nnot-run: bogus\n```\n",
    "```{yaml rforge-cran}\nread: TODO\n```\n",
    "```language-rforge-cran\nread: TODO\n```\n",
    "```rforge_cran\nread: TODO\n```\n",
    "```rforge cran\nread: TODO\n```\n",
    "```r-forge-cran\nread: TODO\n```\n",
    "```rforgecran\nread: TODO\n```\n",
    "> ``` `rforge-cran`\n> read: TODO\n> ```\n",
    "    ``` `rforge-cran`\n    read: TODO\n    ```\n",
    "~~~\n``` `rforge-cran`\nread: TODO\n```\n~~~\n",
    "``` `rforge-cran`\nread: TODO\n```\n0 errors\n```\n",
    block() + "```yaml rforge-cran\nread: TODO\n```\n",
])
def test_any_spelling_of_the_header_is_malformed_not_ignored(pkg, capsys, text):
    code, env = audit(pkg, capsys, text)
    assert code == 2 and "malformed-block" in rules(env)


def test_leading_byte_order_mark_does_not_hide_the_block(pkg, capsys):
    code, env = audit(pkg, capsys, "\ufeff" + block())
    assert code == 0 and env["not_run"] == ["r-release-macos-x86_64"]


def test_lowercase_todo_is_unfilled(pkg, capsys):
    code, env = audit(pkg, capsys, "```rforge-cran\nread: todo\nnot-run: Todo\n```\n")
    assert code == 2 and "unfilled-block" in rules(env)


def test_badly_formed_flavor_name_warns_even_offline(pkg, capsys, monkeypatch):
    from lib import _crancomments as cc
    path = pkg / "cran-comments.md"
    path.write_text(block(not_run=("macOS Ventura",)))
    env = cc.audit(pkg, "medfit", live=False)
    assert env["status"] == "warn" and "unknown-platform" in rules(env)


def test_missing_check_log_is_noted_not_silent(pkg, capsys):
    code, env = audit(pkg, capsys, block(read="2000-01-01"))
    assert code == 0 and "no-check-log" in rules(env)


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), "-c", "user.name=Fixture",
                                    "-c", "user.email=test@example.invalid", *args], text=True).strip()


def tag_package(pkg):
    git(pkg, "init", "-q")
    git(pkg, "add", ".")
    git(pkg, "commit", "-qm", "fixture")
    git(pkg, "tag", "-a", "v0.1.2", "-m", "release")
    return git(pkg, "rev-parse", "HEAD")


@pytest.mark.parametrize("tag", ["HEAD", "main", "v0.1.2~0", "--help", "absent"])
def test_requires_exact_tag(pkg, tag, monkeypatch):
    tag_package(pkg)
    monkeypatch.setattr(rcmd, "run", lambda *a, **kw: pytest.fail("ran engine"))
    env = rcmd._run_cran_prep(str(pkg), tag=tag)
    assert env["status"] == "blocked"
    assert not (pkg / "cran-comments.md").exists()


def test_tag_guard_and_no_overwrite(pkg, monkeypatch):
    sha = tag_package(pkg)
    comments = pkg / "cran-comments.md"
    comments.write_text("Days since last update: 3")
    assert rcmd._run_cran_prep(str(pkg), tag="v0.1.2", multi_platform=True)["status"] == "blocked"
    paths = []

    def engine(kind, path, **kw):
        assert kind not in {"document", "winbuilder", "rhub"}
        assert Path(path) != pkg
        paths.append(Path(path))
        return {"status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2", no_cran_tests=True)
    assert paths and not paths[0].exists()
    assert env["source"]["commit"] == sha
    assert comments.read_text() == "Days since last update: 3"
    assert "day-count" in str(env["messages"])
    draft = Path(env["cran_comments_path"]).read_text()
    assert sha in draft and "not measured" in draft and "0 tests" not in draft


def test_empty_check_log_never_prepares(pkg, capsys, monkeypatch):
    called = []
    monkeypatch.setattr(rcmd, "_prepare_source", lambda *a, **k: called.append(1))
    (pkg / "cran-comments.md").write_text("keep\n")
    code = rcmd.main(["--kind", "cran-prep", "--path", str(pkg), "--check-log", ""])
    assert code != 0 and not called
    assert (pkg / "cran-comments.md").read_text() == "keep\n"


def _stub_engine(monkeypatch, calls):
    def engine(kind, path, **kw):
        calls.append(kind)
        status = "dispatched" if kind in {"winbuilder", "rhub"} else "ok"
        return {"status": status, "kind": kind, "check": {}, "revdep": {"broken": []}}
    monkeypatch.setattr(rcmd, "run", engine)


def test_unreadable_comments_block_before_any_dispatch(pkg, monkeypatch):
    calls = []
    _stub_engine(monkeypatch, calls)
    (pkg / "cran-comments.md").write_bytes(b"\xff\xfe bad")
    env = rcmd._run_cran_prep(str(pkg), multi_platform=True, no_cran_tests=True)
    assert env["status"] == "blocked" and not calls
    assert env["dispatched"] == []


def test_write_failure_keeps_dispatch_receipts(pkg, monkeypatch):
    calls = []
    _stub_engine(monkeypatch, calls)

    def boom(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(rcmd._crancomments, "write_draft", boom)
    env = rcmd._run_cran_prep(str(pkg), multi_platform=True, no_cran_tests=True)
    assert env["status"] == "blocked"
    assert env["dispatched"] == ["winbuilder", "rhub"]
    assert any(st["kind"] == "winbuilder" for st in env["stages"])
    assert "disk full" in str(env["blockers"])


def test_rhub_failure_keeps_winbuilder_receipt(pkg, monkeypatch):
    def engine(kind, path, **kw):
        if kind == "rhub":
            raise OSError("unreadable rhub.yaml")
        status = "dispatched" if kind == "winbuilder" else "ok"
        return {"status": status, "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), multi_platform=True, no_cran_tests=True)
    assert env["status"] == "blocked" and env["dispatched"] == ["winbuilder"]
    assert "rhub dispatch failed" in str(env["blockers"])




def test_failed_tagged_write_leaves_no_partial_file(pkg, monkeypatch):
    from lib import _crancomments as cc
    real = os.fdopen

    def failing(fd, *a, **k):
        f = real(fd, *a, **k)
        f.write = lambda text: (_ for _ in ()).throw(OSError("disk full"))
        return f

    monkeypatch.setattr(cc.os, "fdopen", failing)
    with pytest.raises(OSError):
        cc.write_draft(pkg, "text", True)
    assert not (pkg / "cran-comments.md").exists()
    assert not list(pkg.glob(".cran-comments-*"))
    monkeypatch.undo()
    assert cc.write_draft(pkg, "text", True) == pkg / "cran-comments.md"
    assert not list(pkg.glob(".cran-comments-*"))


def test_rhub_error_envelope_is_not_ready_and_keeps_receipt(pkg, monkeypatch):
    def engine(kind, path, **kw):
        if kind == "rhub":
            return {"status": "error", "kind": kind, "messages": ["no rhub workflow"]}
        status = "dispatched" if kind == "winbuilder" else "ok"
        return {"status": status, "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), multi_platform=True, no_cran_tests=True)
    assert env["status"] != "ready" and env["dispatched"] == ["winbuilder"]
    assert "rhub did not dispatch" in str(env["blockers"])
    assert "[rhub] no rhub workflow" in env["messages"]


def test_failed_tagged_check_keeps_log_paths_and_source(pkg, monkeypatch):
    sha = tag_package(pkg)

    def engine(kind, path, **kw):
        if kind == "check":
            return {"status": "error", "kind": kind, "check": {"log_paths": ["/retained/00check.log"]}}
        return {"status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2", no_cran_tests=True)
    assert env["status"] == "blocked" and env["failed_stage"] == "check"
    assert env["check_logs"] == ["/retained/00check.log"]
    assert env["source"]["commit"] == sha


@pytest.mark.parametrize("comments,rule", [
    ("Days since last update: 3\n", "day-count"),
    ("Source commit: 0000000\n", "source-mismatch"),
])
def test_failed_comment_audit_is_not_ready(pkg, monkeypatch, comments, rule):
    tag_package(pkg)
    (pkg / "cran-comments.md").write_text(comments)

    def engine(kind, path, **kw):
        return {"status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2", no_cran_tests=True)
    assert env["status"] != "ready"
    assert "failed its audit" in str(env["blockers"])
    assert any(f"[{rule}]" in m for m in env["messages"])


def test_clean_comment_audit_stays_ready(pkg, monkeypatch):
    tag_package(pkg)
    monkeypatch.setattr(rcmd, "run", lambda kind, path, **kw: {
        "status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}})
    (pkg / "cran-comments.md").write_text(block(read="2999-01-01")[:0] + "```rforge-cran\nread: " + __import__("datetime").date.today().isoformat() + "\n```\n")
    env = rcmd._run_cran_prep(str(pkg), no_cran_tests=True)
    assert env["status"] == "ready" and not env["blockers"]








def test_check_tag_reports_the_real_path(pkg, capsys):
    tag_package(pkg)
    (pkg / "cran-comments.md").write_text("Source commit: x\n")
    rcmd.main(["--kind", "cran-prep", "--path", str(pkg), "--check", "--tag", "v0.1.2"])
    assert json.loads(capsys.readouterr().out)["path"] == str(pkg.resolve())








@pytest.mark.parametrize("failing", ["lint", "check"])
def test_early_failure_keeps_tagged_test_evidence(pkg, monkeypatch, failing):
    tag_package(pkg)
    measured = {"kind": "cran-tests", "status": "warn", "outcome": "measured",
                "messages": ["1 file all-skipped"], "findings": [], "counts": {}}
    monkeypatch.setattr(rcmd._crantests, "run", lambda path: measured)

    def engine(kind, path, **kw):
        status = "error" if kind == failing else "ok"
        return {"status": status, "kind": kind, "check": {}, "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2")
    assert env["status"] == "blocked" and measured in env["stages"]
    assert "[cran-tests] 1 file all-skipped" in env["messages"]


@pytest.mark.parametrize("failing", ["lint", "check"])
def test_raised_engine_error_keeps_evidence(pkg, monkeypatch, failing):
    sha = tag_package(pkg)
    measured = {"kind": "cran-tests", "status": "warn", "outcome": "measured",
                "messages": ["1 file all-skipped"], "findings": [], "counts": {}}
    monkeypatch.setattr(rcmd._crantests, "run", lambda path: measured)

    def engine(kind, path, **kw):
        if kind == failing:
            raise OSError("engine crashed")
        return {"status": "ok", "kind": kind, "check": {"log_paths": ["/kept/00check.log"]},
                "revdep": {"broken": []}}

    monkeypatch.setattr(rcmd, "run", engine)
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2")
    assert env["status"] == "blocked" and "engine crashed" in str(env["blockers"])
    assert measured in env["stages"] and env["source"]["commit"] == sha
    assert "[cran-tests] 1 file all-skipped" in env["messages"]
    if failing == "check":
        assert any(st["kind"] == "lint" for st in env["stages"])


def test_replacement_refs_cannot_change_the_exported_source(pkg):
    sha = tag_package(pkg)
    (pkg / "DESCRIPTION").write_text("Package: medfit\nVersion: 9.9.9\n")
    git(pkg, "commit", "-qam", "other")
    other = git(pkg, "rev-parse", "HEAD")
    git(pkg, "replace", sha, other)
    from lib import _crancomments as cc
    with cc.release_tree(pkg, "v0.1.2") as (tree, source):
        assert source["commit"] == sha
        assert "Version: 0.1.2" in (tree / "DESCRIPTION").read_text()


def test_tagged_r_engines_start_in_the_extracted_tree(pkg, monkeypatch):
    tag_package(pkg)
    (pkg / ".Rprofile").write_text("stop('uncommitted startup code')\n")
    seen = []
    monkeypatch.setattr(rcmd.shutil, "which", lambda name: "/fake/Rscript")

    class Proc:
        stdout, stderr, returncode = "{}", "", 0

    real_run = subprocess.run

    def fake_run(cmd, **kw):
        if cmd[0] == "git":
            return real_run(cmd, **kw)
        seen.append(kw.get("cwd"))
        return Proc()

    monkeypatch.setattr(rcmd.subprocess, "run", fake_run)
    monkeypatch.setattr(rcmd, "run", lambda kind, path, **kw: (rcmd._invoke_r("1"), {
        "status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}})[1])
    rcmd._run_cran_prep(str(pkg), tag="v0.1.2", no_cran_tests=True)
    assert seen and all(c and Path(c) != pkg for c in seen)
    assert rcmd._R_CWD.get() is None




def test_existing_comments_draft_goes_to_the_private_tempdir(pkg, private_tempdir, monkeypatch):
    tag_package(pkg)
    (pkg / "cran-comments.md").write_text("keep\n")
    monkeypatch.setattr(rcmd, "run", lambda kind, path, **kw: {
        "status": "ok", "kind": kind, "check": {}, "revdep": {"broken": []}})
    env = rcmd._run_cran_prep(str(pkg), tag="v0.1.2", no_cran_tests=True)
    draft = Path(env["cran_comments_path"])
    assert (pkg / "cran-comments.md").read_text() == "keep\n"
    assert draft.parent.parent == private_tempdir and draft.is_file()


# --- #257/#258: the tagged export is built from the tree object, not `git archive` ---

def _hash(pkg, data):
    return subprocess.run(["git", "-C", str(pkg), "hash-object", "-w", "--stdin"], input=data,
                          check=True, capture_output=True).stdout.decode().strip()


def _build_tree(pkg, spec):
    """spec maps name -> bytes (file), dict (directory), ("symlink", bytes) or ("commit", sha)."""
    rows = b""
    for name, val in spec.items():
        if isinstance(val, dict):
            mode, kind, sha = "040000", "tree", _build_tree(pkg, val)
        elif isinstance(val, tuple) and val[0] == "symlink":
            mode, kind, sha = "120000", "blob", _hash(pkg, val[1])
        elif isinstance(val, tuple):
            mode, kind, sha = "160000", "commit", val[1]
        else:
            mode, kind, sha = "100644", "blob", _hash(pkg, val)
        rows += f"{mode} {kind} {sha}\t".encode() + name.encode("utf-8") + b"\0"
    return subprocess.run(["git", "-C", str(pkg), "mktree", "-z"], input=rows, check=True,
                          capture_output=True).stdout.decode().strip()


def _tag_spec(pkg, spec, tag="v0.1.2"):
    git(pkg, "init", "-q")
    commit = git(pkg, "commit-tree", _build_tree(pkg, spec), "-m", "fixture")
    git(pkg, "tag", "-a", tag, "-m", "release", commit)
    return commit


def _export(pkg):
    from lib import _crancomments as cc
    with cc.release_tree(pkg, "v0.1.2") as (tree, source):
        return {str(p.relative_to(tree)): p.read_bytes() for p in tree.rglob("*") if p.is_file()}


DESC = b"Package: medfit\nVersion: 0.1.2\n"


def test_tag_export_ignores_export_ignore(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, ".gitattributes": b"tests export-ignore\n",
                    "tests": {"a.R": b"1\n"}})
    assert "tests/a.R" in _export(pkg)


def test_tag_export_blob_bytes_ignore_export_subst(pkg):
    raw = b"$Format:%h$ marker\n"
    _tag_spec(pkg, {"DESCRIPTION": DESC, ".gitattributes": b"R/b.R export-subst\n",
                    "R": {"b.R": raw}})
    assert _export(pkg)["R/b.R"] == raw


def test_tag_export_binary_blob_roundtrip(pkg):
    raw = bytes(range(256)) + b"\0\xff\n"
    _tag_spec(pkg, {"DESCRIPTION": DESC, "data.bin": raw})
    assert _export(pkg)["data.bin"] == raw


def test_tag_export_keeps_the_executable_bit(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, "configure": b"#!/bin/sh\n"})
    git(pkg, "update-index", "--add", "--cacheinfo", "100755," + _hash(pkg, b"#!/bin/sh\n") + ",configure")
    tree = git(pkg, "write-tree")
    commit = git(pkg, "commit-tree", tree, "-m", "x")
    git(pkg, "tag", "-fa", "v0.1.2", "-m", "r", commit)
    from lib import _crancomments as cc
    with cc.release_tree(pkg, "v0.1.2") as (tree_dir, source):
        assert os.access(tree_dir / "configure", os.X_OK)


@pytest.mark.parametrize("name", [".GIT", ".Git", ".git.", ".git ", ".\u200cgit", "GIT~1", ".git\u200d"])
def test_tag_export_rejects_dotgit_variants(pkg, name):
    _tag_spec(pkg, {"DESCRIPTION": DESC, name: {"config": b"[core]\n"}})
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


def test_tag_export_rejects_symlink_and_submodule(pkg):
    from lib import _crancomments as cc
    _tag_spec(pkg, {"DESCRIPTION": DESC, "link": ("symlink", b"/etc/passwd")})
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass
    shutil_rmtree = __import__("shutil").rmtree
    shutil_rmtree(pkg / ".git")
    _tag_spec(pkg, {"DESCRIPTION": DESC, "sub": ("commit", "1" * 40)})
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


def test_tag_export_case_collision_blocks(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, "R": {"a.R": b"1\n", "A.R": b"2\n"}})
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


def test_tag_export_blob_level_git_replace_is_ignored(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, "R": {"a.R": b"original\n"}})
    git(pkg, "replace", _hash(pkg, b"original\n"), _hash(pkg, b"replaced\n"))
    assert _export(pkg)["R/a.R"] == b"original\n"


@pytest.mark.parametrize("name", ["C:", "a:b", "C:evil", "D:\\x"])
def test_tag_export_rejects_drive_and_stream_components(pkg, name):
    _tag_spec(pkg, {"DESCRIPTION": DESC, name: {"x.R": b"1\n"}})
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


def test_tag_export_case_variant_directories_block(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, "Data": {"first.csv": b"1\n"}, "data": {"second.csv": b"2\n"}})
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


def test_tag_export_streams_large_blobs_in_chunks(pkg, monkeypatch):
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_CHUNK", 7)
    raw = bytes(range(256)) * 5 + b"tail\n"
    _tag_spec(pkg, {"DESCRIPTION": DESC, "big.bin": raw, "empty": b""})
    out = _export(pkg)
    assert out["big.bin"] == raw and out["empty"] == b""


def test_tag_export_never_holds_every_blob_at_once(pkg, monkeypatch):
    from lib import _crancomments as cc
    seen = []
    real = cc._copy_exact

    def spy(src, dst, size):
        seen.append(size)
        return real(src, dst, size)

    monkeypatch.setattr(cc, "_copy_exact", spy)
    _tag_spec(pkg, {"DESCRIPTION": DESC, "a": b"x" * 10, "b": b"y" * 20})
    _export(pkg)
    assert sorted(seen) == sorted([len(DESC), 10, 20])


@pytest.mark.parametrize("name", ["data.csv.", "data.csv ", "R. "])
def test_tag_export_rejects_trailing_dot_or_space_components(pkg, name):
    _tag_spec(pkg, {"DESCRIPTION": DESC, name: b"1\n"})
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


def test_tag_entry_validation_scales_linearly(pkg, monkeypatch):
    import time
    from lib import _crancomments as cc
    rows = b"".join(f"100644 blob {'a' * 40}\tR/dir{i}/sub{i}/file{i}.R\0".encode() for i in range(20000))
    monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: _FakeProc(rows))
    start = time.monotonic()
    assert len(cc._tree_entries(pkg, "0" * 40)) == 20000
    assert time.monotonic() - start < 3


def _refuses(pkg):
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        with cc.release_tree(pkg, "v0.1.2"):
            pass


@pytest.mark.parametrize("name", ["CON", "nul.R", "COM1.txt", "lpt9", "aux.tar.gz", "Prn"])
def test_tag_export_rejects_windows_device_names(pkg, name):
    _tag_spec(pkg, {"DESCRIPTION": DESC, name: b"1\n"})
    _refuses(pkg)


@pytest.mark.parametrize("name", ["a<b", "a|b", "a?b", "a*b", 'a"b', "a\x01b"])
def test_tag_export_rejects_windows_illegal_characters(pkg, name):
    _tag_spec(pkg, {"DESCRIPTION": DESC, name: b"1\n"})
    _refuses(pkg)


def test_tag_export_rejects_ntfs_hash_short_names_for_dotgit(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, "gi7eba~1": {"config": b"x\n"}})
    _refuses(pkg)


def test_tag_export_ignorable_characters_cannot_split_a_directory(pkg):
    _tag_spec(pkg, {"DESCRIPTION": DESC, "Data": {"a.R": b"1\n"}, "Data\u200c": {"b.R": b"2\n"}})
    _refuses(pkg)


def test_tag_export_caps_entry_count(pkg, monkeypatch):
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_MAX_ENTRIES", 2)
    _tag_spec(pkg, {"DESCRIPTION": DESC, "a": b"1", "b": b"2"})
    _refuses(pkg)


def test_tag_export_caps_total_bytes(pkg, monkeypatch):
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_MAX_BYTES", 40)
    _tag_spec(pkg, {"DESCRIPTION": DESC, "big": b"x" * 30})
    _refuses(pkg)


class _FakeProc:
    def __init__(self, data):
        import io
        self.stdout = io.BytesIO(data)

    def kill(self):
        pass

    def wait(self):
        return 0

    def poll(self):
        return 0


def test_write_blobs_rejects_a_bad_size_header(pkg, tmp_path, monkeypatch):
    from lib import _crancomments as cc
    sha = "a" * 40
    for size in (b"-5", b"abc", b"1e3"):
        monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: _FakeProc(sha.encode() + b" blob " + size + b"\nx\n"))
        with pytest.raises(ValueError, match="Cannot read tagged blob"):
            cc._write_blobs(pkg, [("100644", sha, "f")], tmp_path)


def test_write_blobs_reports_a_timeout_as_a_timeout(pkg, tmp_path, monkeypatch):
    from lib import _crancomments as cc

    class Instant:
        def __init__(self, _secs, fn):
            self.fn = fn

        def start(self):
            self.fn()

        def cancel(self):
            pass

    monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: _FakeProc(b""))
    monkeypatch.setattr(cc.threading, "Timer", Instant)
    with pytest.raises(ValueError, match="timed out"):
        cc._write_blobs(pkg, [("100644", "a" * 40, "f")], tmp_path)


def test_tree_entries_reject_non_utf8_paths_and_file_folder_clashes(pkg, monkeypatch):
    from lib import _crancomments as cc

    def listing(rows):
        monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: _FakeProc(rows))

    sha = b"a" * 40
    listing(b"100644 blob " + sha + b"\t\xff\xfe\0")
    with pytest.raises(ValueError, match="UTF-8"):
        cc._tree_entries(pkg, "0" * 40)
    listing(b"100644 blob " + sha + b"\tR\x00100644 blob " + sha + b"\tR/a.R\0")
    with pytest.raises(ValueError, match="collide"):
        cc._tree_entries(pkg, "0" * 40)
    listing(b"160000 commit " + sha + b"\tsub\0")
    with pytest.raises(ValueError, match="Unsupported"):
        cc._tree_entries(pkg, "0" * 40)


class _Endless:
    """A stream that never ends, counting what was read."""

    def __init__(self, record):
        self.record, self.read_bytes, self.n = record, 0, 0

    def read(self, n=-1):
        self.n += 1
        out = self.record.replace(b"@", str(self.n).encode())
        self.read_bytes += len(out)
        return out

    def close(self):
        pass


class _EndlessProc(_FakeProc):
    def __init__(self, record):
        self.stdout = _Endless(record)
        self.killed = False

    def kill(self):
        self.killed = True

    def poll(self):
        return None

    def wait(self):
        return -9


def test_tree_listing_stops_at_the_entry_cap_without_reading_it_all(pkg, monkeypatch):
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_MAX_ENTRIES", 5)
    proc = _EndlessProc(b"100644 blob " + b"a" * 40 + b"\tR/f@\0")
    monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: proc)
    with pytest.raises(ValueError, match="more than 5 files"):
        cc._tree_entries(pkg, "0" * 40)
    assert proc.killed and proc.stdout.read_bytes < 1 << 20


def test_tree_listing_stops_at_the_byte_cap_without_a_separator(pkg, monkeypatch):
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_MAX_LISTING", 1000)
    proc = _EndlessProc(b"x" * 100)
    monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: proc)
    with pytest.raises(ValueError, match="listing"):
        cc._tree_entries(pkg, "0" * 40)
    assert proc.killed and proc.stdout.read_bytes <= 2000


def test_tree_listing_failure_is_a_value_error(pkg):
    from lib import _crancomments as cc
    with pytest.raises(ValueError):
        cc._tree_entries(pkg, "0" * 40)


@pytest.mark.parametrize("name", ["CON .txt", "COM\u00b9", "lpt\u00b3.R", "nul  .x"])
def test_tag_export_rejects_spaced_and_superscript_devices(pkg, name):
    _tag_spec(pkg, {"DESCRIPTION": DESC, name: b"1\n"})
    _refuses(pkg)


def test_copy_exact_reads_in_bounded_chunks(monkeypatch):
    import io
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_CHUNK", 7)

    class Spy(io.BytesIO):
        sizes = []

        def read(self, n=-1):
            self.sizes.append(n)
            return super().read(n)

    out = io.BytesIO()
    cc._copy_exact(Spy(b"z" * 30), out, 30)
    assert out.getvalue() == b"z" * 30
    assert Spy.sizes and max(Spy.sizes) <= 7 and len(Spy.sizes) >= 5


def test_write_blobs_kills_a_hung_git_and_reports_a_timeout(pkg, tmp_path, monkeypatch):
    import threading
    from lib import _crancomments as cc
    monkeypatch.setattr(cc, "_TIMEOUT", 0.2)
    gate = threading.Event()

    class Hung(_FakeProc):
        def __init__(self):
            class Out:
                def readline(_):
                    gate.wait(10)
                    return b""

                def read(_, n=-1):
                    gate.wait(10)
                    return b""

                def close(_):
                    pass
            self.stdout, self.killed = Out(), False

        def kill(self):
            self.killed = True
            gate.set()

        def poll(self):
            return None if not self.killed else 0

    proc = Hung()
    monkeypatch.setattr(cc.subprocess, "Popen", lambda *a, **k: proc)
    with pytest.raises(ValueError, match="timed out"):
        cc._write_blobs(pkg, [("100644", "a" * 40, "f")], tmp_path)
    assert proc.killed


def test_tag_export_refuses_a_submodule_as_unsupported_not_as_missing(pkg):
    from lib import _crancomments as cc
    _tag_spec(pkg, {"DESCRIPTION": DESC, "sub": ("commit", "1" * 40)})
    with pytest.raises(ValueError, match="Unsupported tagged entry"):
        with cc.release_tree(pkg, "v0.1.2"):
            pass
