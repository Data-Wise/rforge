"""Offline badge fixtures are header excerpts, never executable inputs."""

import json
import socket
import subprocess
from pathlib import Path

import pytest

from lib import badges


def pilot(root, name="missingmed"):
    ext = "qmd" if name == "probmed" else "md"
    source = root / ("README." + ext)
    header = (Path(__file__).parent / "fixtures/badges" / f"{name}.{ext}").read_bytes()
    source.write_bytes(header + b"\n## About\n\nKeep this text.\n")
    if ext == "qmd":
        (root / "README.md").write_bytes(header)
    (root / "DESCRIPTION").write_text(f"Package: {name}\nURL: https://github.com/Data-Wise/{name}\n")
    workflows = root / ".github/workflows"
    workflows.mkdir(parents=True)
    check = "check.yml" if name == "missingmed" else "R-CMD-check.yaml"
    (workflows / check).write_text("name: R-CMD-check\non:\n  push:\n    branches: [main]\n")
    for other in ["pkgdown.yaml", "rhub.yaml"]:
        (workflows / other).touch()
    return source


@pytest.mark.parametrize("name,count", [("medfit", 6), ("probmed", 6), ("missingmed", 4)])
def test_discovery(tmp_path, name, count):
    source = pilot(tmp_path, name)
    report = badges.audit(tmp_path)
    assert report["path"] == source.name
    assert report["badges"] == count
    assert report["workflow"] == ("check.yml" if name == "missingmed" else "R-CMD-check.yaml")


def test_ambiguous_source(tmp_path):
    pilot(tmp_path)
    (tmp_path / "README.Rmd").touch()
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path)


def rules(root):
    return {f["rule"] for f in badges.audit(root)["findings"]}


def test_audit_offline(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("network"))
    src = pilot(tmp_path)
    args = ["--path", str(tmp_path), "--format", "json"]
    assert badges.main(args + ["--fail-on", "warn"]) == 1
    env = json.loads(capsys.readouterr().out)
    assert env["findings"][0]["line"] == 4
    # The two-row layout is advisory for a README that predates the standard.
    assert rules(tmp_path) == {"branch", "layout"}
    src.write_text(src.read_text().replace("check.yml", "bad.yaml").replace("/Data-Wise/", "/other/"))
    assert {"workflow", "identity"} <= rules(tmp_path)
    assert badges.main(args + ["--fail-on", "error"]) == 1


def test_qualified(tmp_path):
    src = pilot(tmp_path, "probmed")
    assert "lifecycle" not in rules(tmp_path)
    src.write_text(
        src.read_text().replace(
            "<!-- badges: end -->",
            "[![Lifecycle: stable](https://img.shields.io/badge/lifecycle-stable-green.svg)](https://lifecycle.r-lib.org)\n<!-- badges: end -->",
        )
    )
    assert "lifecycle" in rules(tmp_path)


def test_duplicates_and_targets(tmp_path):
    src = pilot(tmp_path, "medfit")
    cran = src.read_text().splitlines()[2]
    src.write_text(
        src.read_text()
        .replace(cran, cran + "\n" + cran.replace("=medfit", "=foo"))
        .replace("badges/medfit", "badges/other")
    )
    assert {"duplicate", "identity"} <= rules(tmp_path)


def test_preview_preserves_custom(tmp_path):
    src = pilot(tmp_path)
    before = src.read_bytes().replace(b"\n", b"\r\n")
    src.write_bytes(before)
    report = badges.audit(tmp_path, sync=True)
    assert report["diff"] and src.read_bytes() == before
    assert report["proposed"].encode() == before.replace(b"badge.svg)", b"badge.svg?branch=main)")


def test_preview_medfit(tmp_path):
    pilot(tmp_path, "medfit")
    result = badges.audit(tmp_path, sync=True)["proposed"]
    assert result.count("CRAN status") == 1
    assert result.index("badges: start") < result.index("CRAN status")
    assert "branch=main" in result


def test_no_push(tmp_path):
    pilot(tmp_path, "probmed")
    (tmp_path / ".github/workflows/R-CMD-check.yaml").write_text(
        "on:\n  pull_request:\n    branches: [main]\n"
    )
    result = badges.audit(tmp_path, sync=True)
    assert "R-CMD-check.yaml" not in result["proposed"]
    assert "modern estimands: experimental" in result["proposed"]
    assert "pmed() core: stable" in result["proposed"]


@pytest.mark.parametrize("replacement", ["", "<!-- badges: start -->"])
def test_bad_markers(tmp_path, replacement):
    src = pilot(tmp_path)
    src.write_text(src.read_text().replace("<!-- badges: end -->", replacement))
    with pytest.raises(ValueError, match="markers"):
        badges.audit(tmp_path, sync=True)


def git(root, *args):
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.email=t@example.invalid",
            "-c",
            "user.name=Test",
            *args,
        ],
        check=True,
        capture_output=True,
    )


def checkout(root, name="missingmed", branch="feature"):
    src = pilot(root, name)
    git(root, "init", "-q", "-b", branch)
    git(root, "add", ".")
    git(root, "commit", "-qm", "fixture")
    return src


def write(root):
    return badges.main(["--path", str(root), "--sync", "--write"])


def test_apply(tmp_path, monkeypatch):
    src = checkout(tmp_path)
    (tmp_path / "other").write_text("private")
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert write(tmp_path) == 0
    assert "branch=main" in src.read_text()
    assert not badges.audit(tmp_path, sync=True)["diff"]
    assert (tmp_path / "other").read_text() == "private"


@pytest.mark.parametrize("why", ["main", "dirty", "symlink", "decline", "drift", "branch"])
def test_refuse(tmp_path, monkeypatch, why):
    src = checkout(tmp_path, branch="main" if why == "main" else "feature")
    if why == "dirty":
        src.write_text(src.read_text() + "mine")
    if why == "symlink":
        src.rename(tmp_path / "other")
        src.symlink_to(tmp_path / "other")
    before = src.read_bytes()

    def confirm(prompt):
        if why == "drift":
            (tmp_path / "DESCRIPTION").write_text("Package: other\n")
        if why == "branch":
            git(tmp_path, "switch", "-c", "another")
        return "no" if why == "decline" else "yes"

    monkeypatch.setattr("builtins.input", confirm)
    assert write(tmp_path) == 2
    assert src.read_bytes() == before


def test_render_required(tmp_path, monkeypatch, capsys):
    src = checkout(tmp_path, "probmed")
    target = tmp_path / "README.md"
    original = target.read_bytes()
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert write(tmp_path) == 0
    assert "render-required" in capsys.readouterr().out
    assert target.read_bytes() == original
    assert "render-required" in rules(tmp_path)
    target.write_bytes(src.read_bytes())
    assert "render-required" not in rules(tmp_path)


def test_new_block(tmp_path):
    src = pilot(tmp_path)
    src.write_text("# missingmed\n\n## About\n")
    src.write_text(badges.audit(tmp_path, sync=True)["proposed"])
    assert "check.yml?branch=main" in src.read_text()
    assert not badges.audit(tmp_path, sync=True)["diff"]


def test_custom_bytes(tmp_path):
    src = pilot(tmp_path)
    src.write_text(
        src.read_text().replace(
            "<!-- badges: start -->",
            "<!-- badges: start -->\n[![custom](https://example.com/b)](https://example.com)",
        )
    )
    assert "[![custom]" in badges.audit(tmp_path, sync=True)["proposed"]


def test_write_needs_sync(tmp_path):
    assert badges.main(["--path", str(tmp_path), "--write"]) == 2


def test_manifest_and_shields(tmp_path):
    src = pilot(tmp_path)
    (tmp_path / ".rforge.yaml").write_text("manifest: ecosystem.yaml\n")
    (tmp_path / "ecosystem.yaml").write_text(
        "packages:\n  - name: missingmed\n    repo: Example/project\n    cran: on-cran\n"
    )
    assert {"identity", "cran"} <= rules(tmp_path)
    src.write_text(
        src.read_text()
        .replace("Data-Wise/missingmed", "Example/project")
        .replace("data-wise.r-universe.dev", "example.r-universe.dev")
        .replace(
            "https://github.com/Example/project/actions/workflows/check.yml/badge.svg",
            "https://img.shields.io/github/actions/workflow/status/Example/project/check.yml?label=Build",
        )
    )
    assert "label=Build&branch=main" in badges.audit(tmp_path, sync=True)["proposed"]


def test_unmarked_no_heading(tmp_path):
    src = pilot(tmp_path)
    src.write_text("Plain prose\n")
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path, sync=True)


def test_no_body_edits(tmp_path):
    src = pilot(tmp_path)
    suffix = "\n## Details\n" + src.read_text().splitlines()[3] + "\n"
    src.write_text(src.read_text() + suffix)
    assert badges.audit(tmp_path, sync=True)["proposed"].endswith(suffix)


def test_single_source_and_fenced_example(tmp_path):
    src = pilot(tmp_path)
    example = "\n~~~md\n" + src.read_text().splitlines()[3] + "\n~~~\n"
    src.write_text(src.read_text().replace("<!-- badges: start -->", example + "<!-- badges: start -->"))
    assert example in badges.audit(tmp_path, sync=True)["proposed"]


def test_misleading_check(tmp_path):
    src = pilot(tmp_path)
    src.write_text(src.read_text().replace("check.yml", "pkgdown.yaml"))
    assert "workflow" in rules(tmp_path)


def test_block_ambiguous_relocation(tmp_path):
    src = pilot(tmp_path, "medfit")
    src.write_text(
        src.read_text().replace("<!-- badges: start -->", "About this project.\n<!-- badges: start -->")
    )
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path, sync=True)


def test_no_lifecycle_inference(tmp_path):
    src = pilot(tmp_path)
    src.write_text("# missingmed\n")
    assert "lifecycle" in rules(tmp_path)
    assert "lifecycle" not in badges.audit(tmp_path, sync=True)["proposed"]


def test_custom_github_image(tmp_path):
    src = pilot(tmp_path)
    custom = "[![Logo](https://github.com/Example/custom/raw/main/logo.png)](https://example.org)"
    src.write_text(src.read_text().replace("<!-- badges: end -->", custom + "\n<!-- badges: end -->"))
    assert custom in badges.audit(tmp_path, sync=True)["proposed"]


def test_check_branch_in_block_list(tmp_path):
    pilot(tmp_path)
    (tmp_path / ".github/workflows/check.yml").write_text(
        "name: R-CMD-check\non:\n  push:\n    branches:\n      - main\n      - dev\n"
    )
    assert "branch=main" in badges.audit(tmp_path, sync=True)["proposed"]


def test_unmanaged_block_is_reported(tmp_path):
    pilot(tmp_path, "medfit")
    assert "outside" in rules(tmp_path)


def test_block_markers_in_fence(tmp_path):
    src = pilot(tmp_path)
    example = "\n~~~md\n<!-- badges: start -->\n<!-- badges: end -->\n~~~\n"
    src.write_text(src.read_text() + example)
    assert badges.audit(tmp_path, sync=True)["proposed"].endswith(example)


def test_unrelated_body_markdown(tmp_path):
    src = pilot(tmp_path)
    body = "\n### Example\n\n" + src.read_text().splitlines()[3] + "\n"
    src.write_text(src.read_text().split("## About")[0] + body)
    assert badges.audit(tmp_path, sync=True)["proposed"].endswith(body)


def test_rmd_notice(tmp_path):
    src = pilot(tmp_path)
    (tmp_path / "README.Rmd").write_bytes(src.read_bytes())
    src.write_text(
        "<!-- README.md is generated from README.Rmd. Please edit that file -->\n" + src.read_text()
    )
    assert badges.audit(tmp_path)["path"] == "README.Rmd"


def test_legacy_rhub(tmp_path):
    src = pilot(tmp_path)
    old = "[![R-hub](https://badges.rhub.io/pkg/missingmed)](https://example.org)"
    src.write_text(src.read_text().replace("<!-- badges: end -->", old + "\n<!-- badges: end -->"))
    assert "rhub" in rules(tmp_path)
    assert old not in badges.audit(tmp_path, sync=True)["proposed"]


def test_adjacent_inline_badges_cannot_drop_custom_link(tmp_path):
    src = pilot(tmp_path, "probmed")
    src.write_text(
        src.read_text().replace(
            "active.svg)](https://www.repostatus.org/#active)\n",
            "active.svg)](https://www.repostatus.org/#active)",
        )
    )
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path, sync=True)


def test_conflicting_generated_notices(tmp_path):
    pilot(tmp_path, "probmed")
    (tmp_path / "README.Rmd").touch()
    md = tmp_path / "README.md"
    md.write_text("<!-- README.md generated from README.Rmd -->\n" + md.read_text())
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path)


def test_qualified_lifecycle_never_mislabeled(tmp_path):
    src = pilot(tmp_path)
    src.write_text(src.read_text().replace("Lifecycle: experimental", "Lifecycle: stable"))
    assert "lifecycle" in rules(tmp_path)


def test_no_duplicate_generated_block(tmp_path):
    src = pilot(tmp_path)
    src.write_text("# missingmed\n\n## Status\n" + src.read_text())
    with pytest.raises(ValueError, match="markers"):
        badges.audit(tmp_path, sync=True)


@pytest.mark.parametrize(
    "suffix", ["[Notes](https://example.org/notes)", "(archived)", "<https://example.org/notes>(docs)"]
)
def test_status_badge_with_adjacent_text_is_ambiguous(tmp_path, suffix):
    path = pilot(tmp_path)
    inserted = (
        "[![Repo Status](https://www.repostatus.org/badges/latest/wip.svg)]"
        f"(https://www.repostatus.org/#wip){suffix}\n"
    )
    end = "<!-- badges: end -->"
    path.write_text(path.read_text().replace(end, inserted + end))
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path, sync=True)


@pytest.mark.parametrize("indent", [False, True], ids=["long-fence", "indented"])
def test_preserve_example_before_real_markers(tmp_path, indent):
    path = pilot(tmp_path)
    header, block = path.read_text().split("\n\n", 1)
    sample = block.split("\n## About")[0]
    if indent:
        example = "".join("    " + line for line in sample.splitlines(True))
    else:
        example = "````markdown\n```\n" + sample + "````\n"
    path.write_text(header + "\n\n" + example + "\n" + block)
    proposed = badges.audit(tmp_path, sync=True)["proposed"]
    assert example in proposed
    assert proposed.count("badge.svg?branch=main") == 1


def test_no_marker_insertion_at_example_title(tmp_path):
    path = pilot(tmp_path)
    path.write_text("```markdown\n# Example\n```\n")
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path, sync=True)


def test_setext_h2_before_markers_is_outside_header(tmp_path):
    path = pilot(tmp_path)
    head, rest = path.read_text().split("\n\n", 1)
    path.write_text(head + "\n\nExamples\n---\n\n" + rest)
    with pytest.raises(ValueError, match="outside README header"):
        badges.audit(tmp_path, sync=True)


def test_parentheses_in_badge_urls_survive(tmp_path):
    path = pilot(tmp_path)
    custom = "[![pmed()](https://img.shields.io/badge/pmed()-blue)](https://example.org/pmed())"
    end = "<!-- badges: end -->"
    path.write_text(path.read_text().replace(end, custom + "\n" + end))
    assert badges.audit(tmp_path, sync=True)["proposed"].count(custom) == 1


def test_thematic_break_after_title_is_not_setext(tmp_path):
    path = pilot(tmp_path)
    head, rest = path.read_text().split("\n\n", 1)
    path.write_text(head + "\n---\n\n" + rest)
    assert "badge.svg?branch=main" in badges.audit(tmp_path, sync=True)["proposed"]


@pytest.mark.parametrize(
    "text",
    [
        "---\ntitle: Example\n# Render options\nformat: gfm\n---\n\nIntro\n",
        "---\n\n# pkg\n\nExamples\n---\n<!-- badges: start -->\n<!-- badges: end -->\n",
        (
            "# pkg\n\n<!-- badges: start -->\n"
            r"[![Status](https://www.repostatus.org/badges/latest/wip.svg)](https://example.org/\(old)archived)"
            "\n<!-- badges: end -->\n"
        ),
    ],
    ids=["yaml-comment", "leading-rule", "escaped-paren"],
)
def test_refuse_ambiguous_readme(tmp_path, text):
    pilot(tmp_path).write_text(text)
    with pytest.raises(ValueError, match="ambiguous|outside README header"):
        badges.audit(tmp_path, sync=True)


@pytest.mark.parametrize("opener", ["- ```markdown", "1. ~~~md"])
def test_list_fenced_example(tmp_path, opener):
    path = pilot(tmp_path)
    fence = "```" if "```" in opener else "~~~"
    example = f"{opener}\n   <!-- badges: start -->\n   <!-- badges: end -->\n   {fence}\n"
    path.write_text("# pkg\n\n" + example)
    proposed = badges.audit(tmp_path, sync=True)["proposed"]
    assert proposed.endswith(example)
    assert "check.yml" in proposed


def test_yaml_comment_before_real_title(tmp_path):
    path = pilot(tmp_path)
    metadata = "---\n# Render options\nformat: gfm\n---\n"
    path.write_text(metadata + "# pkg\n")
    assert badges.audit(tmp_path, sync=True)["proposed"].startswith(metadata + "# pkg\n")


@pytest.mark.parametrize(
    "text",
    [
        "\ufeff---\ntitle: pkg\n# options\n---\nIntro\n",
        "---\n# pkg\nhttps://example.org\nExamples\n---\n<!-- badges: start -->\n<!-- badges: end -->\n",
    ],
)
def test_ambiguous_release_header(tmp_path, text):
    pilot(tmp_path).write_text(text)
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path, sync=True)


def test_numbered_fence_before_badges(tmp_path):
    path = pilot(tmp_path)
    head, rest = path.read_text().split("\n\n", 1)
    path.write_text(head + "\n\n10. ~~~md\n    Example\n    ~~~\n\n" + rest)
    proposed = badges.audit(tmp_path, sync=True)["proposed"]
    assert proposed.count("<!-- badges: start -->") == 1


@pytest.mark.parametrize("branch", ["main", "master"])
def test_guard_rejects_branch_shadowed_by_tag(tmp_path, branch):
    src = checkout(tmp_path, branch=branch)
    git(tmp_path, "tag", branch)
    with pytest.raises(ValueError, match="feature branch"):
        badges._guard(tmp_path, src.name)


def test_local_audit_rejects_fifo_description(tmp_path, monkeypatch):
    import os

    pilot(tmp_path)
    desc = tmp_path / "DESCRIPTION"
    desc.unlink()
    os.mkfifo(desc)
    monkeypatch.setattr(badges.discovery, "read_description", lambda *_: pytest.fail("FIFO read"))
    with pytest.raises(ValueError, match="Unsafe DESCRIPTION"):
        badges.audit(tmp_path, local=True)
