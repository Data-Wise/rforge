"""Offline fixtures for the ecosystem, harness and opt-in live badge checks."""

import json
import socket
import subprocess

import pytest

from lib import badges, harness


@pytest.fixture
def eco(tmp_path, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("network"))
    (tmp_path / ".rforge.yaml").write_text("manifest: manifest.yaml\n")
    manifest = "packages:\n"
    for pkg in ["mediationverse", "RMediation"]:
        slug = pkg.lower()
        manifest += f"  - name: {slug}\n    repo: Data-Wise/{slug}\n    path: {slug}\n    cran: none\n"
        root = tmp_path / slug
        files = root / ".github/workflows"
        files.mkdir(parents=True)
        (files / "check.yml").write_text("name: R-CMD-check\non:\n  push:\n    branches: [main, dev]\n")
        (files / "pkgdown.yaml").touch()
        (root / "DESCRIPTION").write_text(f"Package: {pkg}\nURL: https://github.com/Data-Wise/{slug}\n")
        (root / "README.md").write_text(f"""# {pkg}
<!-- badges: start -->
[![core: stable](https://img.shields.io/badge/core-stable-green.svg)](https://example.org/core) [![new: experimental](https://img.shields.io/badge/new-experimental-orange.svg)](https://example.org/new)
[![Website](https://github.com/Data-Wise/{slug}/actions/workflows/pkgdown.yaml/badge.svg)](https://data-wise.github.io/{slug}/)
[![R-universe](https://data-wise.r-universe.dev/badges/{pkg})](https://data-wise.r-universe.dev/{pkg})
<!-- badges: end -->
""")
    (tmp_path / "manifest.yaml").write_text(manifest)
    status = tmp_path / "mediationverse/STATUS.md"
    status.write_bytes(
        b"# Hub\r\n\r\n<!-- rforge:badges start -->\r\n| Package | Lifecycle |\r\n| --- | --- |\r\n<!-- rforge:badges end -->\r\n\r\nKeep me.\r\n"
    )
    return tmp_path


def test_dashboard(eco):
    status = eco / "mediationverse/STATUS.md"
    before = status.read_bytes()
    report = badges.ecosystem(eco, sync=True)
    assert status.read_bytes() == before
    assert len(report["packages"]) == 2
    assert not any(f["severity"] == "error" for f in report["findings"])
    text = report["proposed"]
    assert text.startswith("# Hub\r\n\r\n") and text.endswith("\r\n\r\nKeep me.\r\n")
    assert "RMediation" in text and "check.yml?branch=dev" in text
    assert "core: stable" in text and "new: experimental" in text
    assert "badges/RMediation" in text
    status.write_bytes(text.encode())
    assert not badges.ecosystem(eco, sync=True)["diff"]


def test_harness_advisory(eco):
    root = eco / "rmediation"
    report = harness.review(root, fail_on="error")
    assert harness.exit_code(report) == 0
    assert report["badges"]["findings"]
    assert "check.yml" in harness.format_text(report)
    assert "check.yml" in harness.format_eco_text(harness.review_eco(eco))


@pytest.mark.parametrize("bad", ["escape", "missing", "duplicate", "markers", "link"])
def test_fail_closed(eco, bad):
    path = eco / "manifest.yaml"
    status = eco / "mediationverse/STATUS.md"
    if bad == "escape":
        path.write_text(path.read_text().replace("path: rmediation", "path: ../other"))
    if bad == "missing":
        (eco / "rmediation/README.md").unlink()
    if bad == "duplicate":
        path.write_text(path.read_text() + "  - name: RMediation\n    path: rmediation\n")
    if bad == "markers":
        status.write_text("<!-- rforge:badges start -->\n")
    if bad == "link":
        status.rename(eco / "other")
        status.symlink_to(eco / "other")
    with pytest.raises(ValueError):
        badges.ecosystem(eco, sync=True)


def test_eco_write(eco, monkeypatch):
    hub = eco / "mediationverse"
    before = (eco / "rmediation/README.md").read_bytes()
    for args in [["init", "-qb", "feature"], ["add", "."], ["commit", "-qm", "pilot"]]:
        subprocess.run(
            ["git", "-C", str(hub), "-c", "user.email=test@example.invalid", "-c", "user.name=Test", *args],
            check=True,
        )
    monkeypatch.setattr("builtins.input", lambda prompt: "yes")
    assert badges.main(["--path", str(eco), "--eco", "--sync", "--write"]) == 0
    assert not badges.ecosystem(eco, sync=True)["diff"]
    assert before == (eco / "rmediation/README.md").read_bytes()


@pytest.mark.parametrize(
    "status,conclusion,sha,expected",
    [
        ("completed", "success", "abc", "passing"),
        ("completed", "failure", "abc", "failing"),
        ("completed", "success", "def", "stale"),
        ("queued", None, "abc", "pending"),
        ("completed", "cancelled", "abc", "unknown"),
        ("completed", None, None, "unknown"),
    ],
)
def test_run(status, conclusion, sha, expected):
    run = {
        "event": "push",
        "head_branch": "main",
        "head_sha": sha,
        "status": status,
        "conclusion": conclusion,
    }
    assert badges._run_state(run, "abc", "main") == expected
    assert badges._run_state(dict(run, event="pull_request"), "abc", "main") == "unknown"


@pytest.fixture
def live(eco, monkeypatch):
    def get(url):
        if "/branches?" in url:
            return [{"name": "main", "commit": {"sha": "abc"}}]
        if "rhub.yaml" in url:
            return {
                "workflow_runs": [
                    {
                        "event": "workflow_dispatch",
                        "status": "completed",
                        "created_at": "2026-12-01",
                        "head_branch": "main",
                        "conclusion": "success",
                    }
                ]
            }
        if "runs?" in url:
            return {
                "workflow_runs": [
                    {
                        "event": "push",
                        "head_branch": "main",
                        "head_sha": "def",
                        "status": "completed",
                        "conclusion": "success",
                    }
                ]
            }
        return {}

    monkeypatch.setattr(badges, "_json", get)
    monkeypatch.setattr(
        badges.cranstatus, "fetch_status", lambda pkg: {"headline": "CLEAN", "current_version": "1.0"}
    )
    monkeypatch.setattr(
        badges.runiverse,
        "fetch_status",
        lambda owner, pkg: (
            "ok",
            {
                "Package": pkg,
                "_binaries": [{"status": "success", "os": "linux"}, {"status": "failure", "os": "win"}],
            },
        ),
    )
    (eco / "rmediation/.github/workflows/rhub.yaml").touch()
    return eco


def test_live(live, capsys):
    args = ["--path", str(live), "--eco", "--sync", "--format", "json"]
    assert badges.main(args) == 0
    before = json.loads(capsys.readouterr().out)
    assert badges.main([*args, "--live"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["diff"] == before["diff"]
    data = result["packages"][1]["live"]
    assert data["main"]["state"] == "stale" and data["dev"]["state"] == "absent"
    assert data["R-hub"]["date"] == "2026-12-01"
    assert data["R-universe"]["state"] == "mixed"
    assert data["CRAN"]["version"] == "1.0"
    assert data["observed_at"] and data["main"]["source"].startswith("https://")
    assert "publication" in {f["rule"] for f in result["findings"]}


def test_outage(live, monkeypatch, capsys):
    monkeypatch.setattr(badges, "_json", lambda url: None)
    monkeypatch.setattr(badges.cranstatus, "fetch_status", lambda pkg: {"headline": "INCOMPLETE"})
    monkeypatch.setattr(badges.runiverse, "fetch_status", lambda owner, pkg: ("network", None))
    assert badges.main(["--path", str(live / "rmediation"), "--live", "--format", "json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert all(report["live"][k]["state"] == "unknown" for k in ("CRAN", "main", "dev", "R-universe"))
    assert report["incomplete"]
    assert not any(f["rule"] == "publication" for f in report["findings"])


def test_preserve_repository_status_and_history(eco):
    root = eco / "mediationverse"
    (root / ".github/workflows/rhub.yaml").touch()
    src = root / "README.md"
    status = (
        "[![Repo Status](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)"
    )
    src.write_text(src.read_text().replace("<!-- badges: end -->", status + "\n<!-- badges: end -->"))
    first = badges.ecosystem(eco, sync=True)["proposed"]
    # The badge standard drops R-hub links; repository status stays.
    assert status in first and "/actions/workflows/rhub.yaml" not in first
    (root / "STATUS.md").write_text(first)
    src.write_text(src.read_text().replace(status, ""))
    assert badges.ecosystem(eco, sync=True)["proposed"] == first


def test_harness_never_changes_on_advisory_failure(eco, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("bad input")

    monkeypatch.setattr(badges, "audit", broken)
    report = harness.review(eco / "rmediation")
    assert harness.exit_code(report) == 0
    assert "Badge audit incomplete" in harness.format_text(report)


def test_no_incomplete_manifest_replacement(eco):
    status = eco / "mediationverse/STATUS.md"
    status.write_text(badges.ecosystem(eco, sync=True)["proposed"])
    m = eco / "manifest.yaml"
    m.write_text(m.read_text().split("  - name: rmediation")[0])
    with pytest.raises(ValueError):
        badges.ecosystem(eco, sync=True)


def test_malformed_service_is_not_absent(live, monkeypatch, capsys):
    monkeypatch.setattr(badges, "_json", lambda url: [{"name": "main", "commit": {}}])
    assert badges.main(["--path", str(live / "rmediation"), "--live", "--format", "json"]) == 2
    report = json.loads(capsys.readouterr().out)
    assert report["live"]["dev"]["state"] == "unknown"


def test_site_build_link(eco):
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert "[Site build](https://github.com/Data-Wise/rmediation/actions/workflows/pkgdown.yaml)" in text
    assert "[Website](" not in text


def test_legacy_migration(eco):
    path = eco / "mediationverse/STATUS.md"
    status = (
        "[![Repo Status](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)"
    )
    readme = eco / "mediationverse/README.md"
    declared = status.replace("wip", "active")
    readme.write_text(readme.read_text().replace("<!-- badges: end -->", declared + "\n<!-- badges: end -->"))
    path.write_text(
        "Intro\n"
        + badges._LEGACY
        + "\n|"
        + "---|" * 8
        + f"\n| [RMediation](url) | — | {status} | — | — | — | — | — |\nAfter\n"
    )
    legacy = path.read_text()
    wrong = "[![Coverage](https://codecov.io/gh/Data-Wise/other/graph/badge.svg)](https://codecov.io/gh/Data-Wise/other)"
    path.write_text(legacy.replace(status, wrong))
    with pytest.raises(ValueError, match="coverage identity"):
        badges.ecosystem(eco, sync=True)
    path.write_text(legacy)
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert status not in text
    assert text.count(declared) == 1
    assert text.startswith("Intro\n") and text.endswith("\nAfter\n")
    path.write_text(text)
    assert not badges.ecosystem(eco, sync=True)["diff"]
    path.write_text(text.replace("| --- |", "| custom note |"))
    with pytest.raises(ValueError):
        badges.ecosystem(eco, sync=True)


def test_master(live, monkeypatch):
    path = live / "rmediation/.github/workflows/check.yml"
    path.write_text(path.read_text().replace("main", "master"))
    report = badges.ecosystem(live, sync=True)
    assert "branch=master" in report["proposed"]
    assert "master" in badges._observe(report["packages"][1])


def test_manual_and_registry_warnings(live, monkeypatch):
    original = badges._json
    monkeypatch.setattr(
        badges,
        "_json",
        lambda url: (
            {
                "workflow_runs": [
                    {
                        "event": "workflow_dispatch",
                        "status": "completed",
                        "created_at": "2026-12-02",
                        "conclusion": "cancelled",
                    }
                ]
            }
            if "rhub.yaml" in url
            else original(url)
        ),
    )
    monkeypatch.setattr(badges.cranstatus, "fetch_status", lambda pkg: {"headline": "WARNINGS"})
    report = badges.audit(live / "rmediation")
    badges._verify(report)
    messages = [f["message"] for f in report["findings"] if f["rule"] == "live"]
    assert any("CRAN" in m for m in messages) and any("R-hub" in m for m in messages)


def test_inline_parity(eco):
    root = eco / "rmediation"
    (root / "README.qmd").write_bytes((root / "README.md").read_bytes())
    md = root / "README.md"
    md.write_text("<!-- README.md generated from README.qmd -->\n" + md.read_text())
    assert all(f["rule"] != "render-required" for f in badges.audit(root)["findings"])


def test_dashboard_only_coverage(eco):
    path = eco / "mediationverse/STATUS.md"
    table = badges.ecosystem(eco, sync=True)["proposed"]
    repo = "data-wise/rmediation"
    badge = f"[![Codecov](https://codecov.io/gh/{repo}/graph/badge.svg)](https://codecov.io/gh/{repo})"
    row = next(line for line in table.split("\r\n") if line.startswith("| [RMediation]"))
    cells = row.split(" | ")
    cells[2] = badge + " " + cells[2]
    path.write_text(table.replace(row, " | ".join(cells)))
    result = badges.ecosystem(eco, sync=True)
    assert "coverage" in result["packages"][1]["services"]
    assert "codecov.io/gh/Data-Wise/rmediation" not in result["proposed"]


@pytest.mark.parametrize(
    "events,state,label",
    [
        ("  workflow_dispatch:", "manual-only", "Manual only"),
        (
            "  # PR gate\n  pull_request:\n    branches: [main]\n  workflow_dispatch:",
            "pr-manual",
            "PR/manual",
        ),
        ("  push:\n  workflow_dispatch:", "unknown", "Unknown"),
        ("  schedule:\n    - cron: '0 0 * * *'\n  workflow_dispatch:", "unknown", "Unknown"),
    ],
)
def test_workflow_policy(live, events, state, label):
    path = live / "rmediation/.github/workflows/check.yml"
    path.write_text(f"name: R-CMD-check\non:\n{events}\njobs:\n  test: {{}}\n")
    report = badges.ecosystem(live, sync=True)
    dev = "Manual only" if state == "pr-manual" else label
    # The production state is in the Health row; dev has its own hub-only column.
    assert f"main: {label} | {dev} |" in report["proposed"]
    if state != "unknown":
        messages = [f["message"] for f in report["packages"][1]["findings"] if "check.yml" in f["message"]]
        assert messages == [f"check.yml uses {state} triggers without push checks"]
    data = badges._observe(report["packages"][1])
    assert data["main"]["state"] == state
    assert data["dev"]["state"] == "absent"


@pytest.mark.parametrize(
    "response,state",
    [
        ({"total_count": 0, "workflow_runs": []}, "no-runs"),
        ({"total_count": 1, "workflow_runs": []}, "unknown"),
        ({"total_count": 0}, "unknown"),
        (None, "unknown"),
    ],
)
def test_empty_run_history(live, monkeypatch, response, state):
    original = badges._json
    monkeypatch.setattr(badges, "_json", lambda url: response if "runs?" in url else original(url))
    report = badges.ecosystem(live, sync=True)
    before = report["diff"]
    badges._verify(report)
    data = report["packages"][1]["live"]
    assert data["main"]["state"] == data["R-hub"]["state"] == state
    assert report["incomplete"] == (state == "unknown")
    assert report["diff"] == before


@pytest.mark.parametrize(
    "results,metadata,state",
    [
        ({"count": 0, "results": []}, {"active": False}, "inactive"),
        ({"count": 0, "results": []}, {"active": True}, "unknown"),
        ({"count": 0, "results": []}, None, "unknown"),
        (None, {"active": False}, "unknown"),
        ({"results": [{"commitid": "def", "branch": "main", "totals": {"coverage": 96.77}}]}, None, "stale"),
        ({"results": [{"commitid": "abc", "branch": "main", "totals": {"coverage": 0}}]}, None, "current"),
    ],
)
def test_coverage_evidence(live, monkeypatch, results, metadata, state):
    original = badges._json

    def get(url):
        if "api.codecov.io" in url:
            return results if "commits/" in url else metadata
        return original(url)

    monkeypatch.setattr(badges, "_json", get)
    report = badges.audit(live / "rmediation")
    report["services"].append("coverage")
    badges._verify(report)
    assert report["live"]["coverage"]["state"] == state
    assert report["incomplete"] == (state == "unknown")
    if state in ("inactive", "stale"):
        assert any(f["message"].startswith(f"coverage is {state}") for f in report["findings"])


@pytest.mark.parametrize(
    "trigger,action,eligible",
    [
        ("  push:\n    branches: [main]", "codecov/codecov-action@v5", True),
        ("  push:\n    branches: [dev]", "codecov/codecov-action@v5", False),
        ("  workflow_dispatch:", "codecov/codecov-action@v5", False),
        ("  push:\n    branches: [main]", "actions/checkout@v4 # codecov/codecov-action@v5", False),
    ],
)
def test_coverage_requires_production_upload(eco, trigger, action, eligible):
    root = eco / "rmediation"
    readme = root / "README.md"
    badge = "[![Codecov](https://codecov.io/gh/Data-Wise/rmediation/graph/badge.svg)](https://app.codecov.io/gh/Data-Wise/rmediation)"
    readme.write_text(readme.read_text().replace("<!-- badges: end -->", badge + "\n<!-- badges: end -->"))
    # Reuse the existing fixture workflow. The check workflow pushes to both branches.
    (root / ".github/workflows/pkgdown.yaml").write_text(
        f"on:\n{trigger}\njobs:\n  test:\n    steps:\n      - uses: {action}\n"
    )
    result = badges.ecosystem(eco, sync=True)
    assert "coverage" in result["packages"][1]["services"]
    assert ("codecov.io/gh/Data-Wise/rmediation" in result["proposed"]) == eligible
    if eligible:
        assert "/branch/main/graph/badge.svg" in result["proposed"]
    (eco / "mediationverse/STATUS.md").write_bytes(result["proposed"].encode())
    assert not badges.ecosystem(eco, sync=True)["diff"]
    assert badge in readme.read_text()


@pytest.mark.parametrize(
    "events,main,dev",
    [
        ("  pull_request:\n    branches: [main]", "pr-manual", "manual-only"),
        ("  pull_request:\n    branches:\n      - dev", "manual-only", "pr-manual"),
        ("  pull_request:", "pr-manual", "pr-manual"),
        ("  pull_request:\n    branches-ignore: [main]", "unknown", "unknown"),
        ("  push:\n    branches: [main]\n  pull_request:\n    branches: [main]", "stale", "manual-only"),
    ],
)
def test_branch_specific_checks(live, monkeypatch, events, main, dev):
    path = live / "rmediation/.github/workflows/check.yml"
    path.write_text(f"name: R-CMD-check\non:\n{events}\n  workflow_dispatch:\n")
    original = badges._json
    monkeypatch.setattr(
        badges,
        "_json",
        lambda url: (
            [{"name": b, "commit": {"sha": "abc"}} for b in ("main", "dev")]
            if "/branches?" in url
            else original(url)
        ),
    )
    report = badges.ecosystem(live, sync=True)
    row = next(line for line in report["proposed"].splitlines() if line.startswith("| [RMediation]"))
    data = badges._observe(report["packages"][1])
    labels = {
        "pr-manual": "PR/manual",
        "manual-only": "Manual only",
        "unknown": "Unknown",
        "stale": "[![main]",
    }
    health, dev_cell = row.split(" | ")[2:4]
    assert data["main"]["state"] == main and data["dev"]["state"] == dev
    assert labels[main] in health
    assert dev_cell.strip().startswith(labels[dev])


def test_split_dashboard(live):
    path = live / "mediationverse/STATUS.md"
    path.write_text(
        "## Package Status Overview\n\n"
        + path.read_text().split("# Hub\n\n")[1]
        + "\n## Quick Links\n\n### GitHub Actions\n"
        "- [RMediation workflows](https://github.com/data-wise/rmediation/actions)\n"
        "- [mediationverse workflows](https://github.com/data-wise/mediationverse/actions)\n\nNotes.\n"
    )
    text = badges.ecosystem(live, sync=True)["proposed"]
    assert "Package Status Overview" not in text and "## Development" not in text
    assert "| Package | Install and cite | Health | dev |" in text
    tables, links = text.split("## Quick Links")
    assert tables.count("| [RMediation]") == 1
    assert "Site build" not in tables and "R-hub history" not in tables
    # The badge standard drops the R-hub history link.
    assert links.count("[Site build]") == 2 and links.count("[R-hub history]") == 0
    assert links.count("[RMediation workflows]") == 1 and links.endswith("Notes.\n")
    path.write_text(text)
    assert not badges.ecosystem(live, sync=True)["diff"]


def test_split_dashboard_rejects_damage(eco):
    path = eco / "mediationverse/STATUS.md"
    text = badges.ecosystem(eco, sync=True)["proposed"]
    end = "<!-- rforge:badges end -->"
    for bad in ("Keep my note", "## Other", "| [Extra](url) | — |"):
        path.write_text(text.replace(end, bad + "\r\n" + end))
        with pytest.raises(ValueError):
            badges.ecosystem(eco, sync=True)


def test_unfamiliar_workflow_link_is_preserved(eco):
    path = eco / "mediationverse/STATUS.md"
    text = badges.ecosystem(eco, sync=True)["proposed"]
    path.write_text(text.replace("data-wise/rmediation/actions)", "data-wise/other/actions)"))
    with pytest.raises(ValueError, match="workflow"):
        badges.ecosystem(eco, sync=True)


def test_old_managed_table_preserves_status_and_following_notes(eco):
    path = eco / "mediationverse/STATUS.md"
    badge = "[![Status](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)"
    path.write_text(
        "<!-- rforge:badges start -->\n"
        "| Package | Lifecycle | CRAN | R-universe | main | dev | Coverage |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        f"| [RMediation](url) {badge} | Unknown | — | — | — | — | — |\n"
        "<!-- rforge:badges end -->\n\n- Keep my note.\n"
    )
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert text.count(badge) == 1 and text.endswith("\n\n- Keep my note.\n")
    path.write_text(text)
    assert not badges.ecosystem(eco, sync=True)["diff"]


@pytest.mark.parametrize("position, note", [(1, " hold"), (2, " hold"), (-1, " hold"), (1, "[Hold](#hold)")])
def test_migration_rejects_legacy_notes(eco, position, note):
    path = eco / "mediationverse/STATUS.md"
    cells = ["", "[RMediation](url)"] + ["—"] * 7 + [""]
    cells[position] += note
    row = " | ".join(cells).strip()
    path.write_text(badges._LEGACY + "\n|" + "---|" * 8 + "\n" + row + "\n")
    with pytest.raises(ValueError):
        badges.ecosystem(eco, sync=True)


def test_migration_rejects_unknown_columns(eco):
    path = eco / "mediationverse/STATUS.md"
    path.write_text(
        "<!-- rforge:badges start -->\n| Package | Lifecycle | Notes |\n"
        "| --- | --- | --- |\n| [RMediation](url) | — | Hold release |\n"
        "<!-- rforge:badges end -->\n"
    )
    with pytest.raises(ValueError):
        badges.ecosystem(eco, sync=True)


@pytest.mark.parametrize("fence", ["~~~", "````"])
@pytest.mark.parametrize("managed", [True, False])
def test_migration_rejects_fenced_examples(eco, fence, managed):
    path = eco / "mediationverse/STATUS.md"
    legacy = badges._LEGACY + "\n|" + "---|" * 8 + "\n"
    example = path.read_text() if managed else legacy
    path.write_text(f"  {fence}markdown\n{example}{fence}\n" + (legacy if managed else ""))
    with pytest.raises(ValueError):
        badges.ecosystem(eco, sync=True)


@pytest.mark.parametrize("fence", ["~~~", "````"])
def test_four_spaces_do_not_close_dashboard_example(eco, fence):
    path = eco / "mediationverse/STATUS.md"
    example = path.read_text()
    path.write_text(f"{fence}markdown\n    {fence}\n{example}{fence}\n")
    with pytest.raises(ValueError, match="code fence"):
        badges.ecosystem(eco, sync=True)


@pytest.mark.parametrize("indent", ["", " ", "  ", "   "])
@pytest.mark.parametrize("heading", ["## Quick Links", "### GitHub Actions", "both"])
def test_migration_preserves_heading_spaces(eco, heading, indent):
    path = eco / "mediationverse/STATUS.md"
    text = badges.ecosystem(eco, sync=True)["proposed"]
    for title in ("## Quick Links", "### GitHub Actions"):
        if heading in (title, "both"):
            text = text.replace(title, indent + title + "  ")
    path.write_bytes(text.encode())
    assert not badges.ecosystem(eco, sync=True)["diff"]


def test_indented_code_does_not_open_dashboard_fence(eco):
    path = eco / "mediationverse/STATUS.md"
    path.write_text("    ~~~\n\n" + path.read_text())
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert text.startswith("    ~~~\n\n# Hub")


@pytest.mark.parametrize("column", range(1, 8))
@pytest.mark.parametrize(
    "badge",
    [
        "[![Status](image.svg)](target)[Hold](#hold)",
        "[![Status](image.svg)[Hold](#hold)](target)",
    ],
)
def test_migration_rejects_link_in_legacy_badge_cell(eco, column, badge):
    path = eco / "mediationverse/STATUS.md"
    cells = ["[RMediation](url)"] + ["—"] * 7
    cells[column] = badge
    path.write_text(badges._LEGACY + "\n|" + "---|" * 8 + "\n| " + " | ".join(cells) + " |\n")
    with pytest.raises(ValueError, match="handwritten"):
        badges.ecosystem(eco, sync=True)


def test_inline_backticks_preserved_before_dashboard(eco):
    path = eco / "mediationverse/STATUS.md"
    note = "```Keep `this` note```\r\n\r\n"
    path.write_bytes(note.encode() + path.read_bytes())
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert text.startswith(note)
    path.write_bytes(text.encode())
    assert not badges.ecosystem(eco, sync=True)["diff"]


@pytest.mark.parametrize("prefix", [" | ", "   | ", ""])
def test_migration_rejects_partial_legacy_table(eco, prefix):
    path = eco / "mediationverse/STATUS.md"
    header = badges._LEGACY + "\n|" + "---|" * 8 + "\n"
    row = "[RMediation](url)" + " | —" * 7 + " |\n"
    path.write_text(header + "| [mediationverse](url)" + " | —" * 7 + " |\n" + prefix + row)
    with pytest.raises(ValueError, match="dashboard rows"):
        badges.ecosystem(eco, sync=True)


def test_inline_marker_example_survives_legacy_migration(eco):
    path = eco / "mediationverse/STATUS.md"
    note = "Use `<!-- rforge:badges start -->` to mark tables.\r\n\r\n"
    header = badges._LEGACY + "\r\n|" + "---|" * 8 + "\r\n"
    path.write_bytes((note + header).encode())
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert text.startswith(note) and badges._TABLE_HEADER in text
    path.write_bytes(text.encode())
    assert not badges.ecosystem(eco, sync=True)["diff"]


def test_wrong_registry(eco):
    readme = eco / "rmediation/README.md"
    readme.write_text(readme.read_text().replace("data-wise.r-universe.dev", "wrong.r-universe.dev"))
    findings = badges.audit(readme.parent)["findings"]
    assert any(f["rule"] == "identity" and "R-universe" in f["message"] for f in findings)


@pytest.mark.parametrize("hint", [None, "none", "on-cran"])
def test_missing_cran_badge_target(monkeypatch, hint):
    report = {"cran": hint, "services": ["CRAN"], "findings": [], "package": "x", "path": "README.md"}
    monkeypatch.setattr(badges, "_observe", lambda _: {"CRAN": {"state": "not-on-cran"}})
    badges._verify(report)
    assert [f["rule"] for f in report["findings"]] == ["publication"]


@pytest.mark.parametrize(
    "job,step,expected",
    [
        ("    if: github.event_name == 'workflow_dispatch'\n", "", False),
        ("", "        if: github.event_name == 'workflow_dispatch'\n", False),
        ("", "        if: github.event_name == 'push'\n", True),
        ("", "      - if: github.event_name == 'workflow_dispatch'\n        run: echo manual\n", True),
    ],
)
def test_upload_conditions(tmp_path, job, step, expected):
    path = tmp_path / "ci.yml"
    path.write_text(
        "on:\n  push:\n    branches: [main]\n  workflow_dispatch:\njobs:\n  test:\n"
        f"{job}    steps:\n      - uses: codecov/codecov-action@v5\n{step}"
    )
    assert badges._coverage_upload({path.name: path}, "main") is expected


def test_two_table_layout_migrates(eco):
    path = eco / "mediationverse/STATUS.md"
    status = "[![Repo Status](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)"
    path.write_text(
        "<!-- rforge:badges start -->\n## Package status\n\n"
        + badges._STATUS_HEADER
        + "\n"
        + badges._SEPARATOR
        + f"\n| [RMediation](url) {status} | Unknown | — | — |\n\n## Development\n\n"
        + badges._DEV_HEADER.format("main")
        + "\n"
        + badges._SEPARATOR
        + "\n| [RMediation](url) | — | — | — |\n<!-- rforge:badges end -->\n\nAfter\n"
    )
    text = badges.ecosystem(eco, sync=True)["proposed"]
    assert "## Development" not in text and badges._TABLE_HEADER in text
    assert text.count(status) == 1 and text.endswith("\n\nAfter\n")
    path.write_text(text)
    assert not badges.ecosystem(eco, sync=True)["diff"]
