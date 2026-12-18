"""Phase 3: the 2026-12-18 standard badge set (two labeled rows, README and sidebar parity)."""

from pathlib import Path

import pytest

from lib import badges

FIXTURES = Path(__file__).parent / "fixtures/badges"
REPO_STATUS = "[![Repo status](https://www.repostatus.org/badges/latest/active.svg)](https://www.repostatus.org/#active)"
RHUB = (
    "[![R-hub](https://github.com/Data-Wise/medsim/actions/workflows/rhub.yaml/badge.svg)]"
    "(https://github.com/Data-Wise/medsim/actions/workflows/rhub.yaml)"
)


def standard(root, sidebar=True):
    """A medsim checkout with the merged standard README and sidebar."""
    source = root / "README.md"
    source.write_bytes((FIXTURES / "medsim.md").read_bytes() + b"\n## About\n\nKeep this text.\n")
    (root / "DESCRIPTION").write_text(
        "Package: medsim\nURL: https://github.com/Data-Wise/medsim\nLicense: GPL (>= 3)\n"
    )
    workflows = root / ".github/workflows"
    workflows.mkdir(parents=True)
    on = "on:\n  push:\n    branches: [main]\n"
    (workflows / "R-CMD-check.yaml").write_text("name: R-CMD-check\n" + on)
    (workflows / "pkgdown.yaml").write_text("name: pkgdown\n" + on)
    (workflows / "rhub.yaml").touch()
    if sidebar:
        (root / "_pkgdown.yml").write_bytes((FIXTURES / "medsim_pkgdown.yml").read_bytes())
    return source


def findings(root, **kwargs):
    return badges.audit(root, **kwargs)["findings"]


def rules(root):
    return {f["rule"] for f in findings(root)}


def test_standard_layout_is_clean(tmp_path):
    standard(tmp_path)
    report = badges.audit(tmp_path)
    assert report["badges"] == 9
    assert report["repo_status"] == REPO_STATUS
    assert "R-universe" in report["services"] and "coverage" in report["services"]
    assert [f for f in report["findings"] if f["severity"] != "info"] == []
    assert not badges.audit(tmp_path, sync=True)["diff"]


def test_repo_status_stays_in_readme(tmp_path):
    standard(tmp_path)
    assert "hub" not in rules(tmp_path)
    assert REPO_STATUS in badges.audit(tmp_path, sync=True)["proposed"]


def test_rhub_badge_is_dropped(tmp_path):
    src = standard(tmp_path)
    src.write_text(src.read_text().replace("<!-- badges: end -->", RHUB + "\n<!-- badges: end -->"))
    assert "rhub" in rules(tmp_path)
    proposed = badges.audit(tmp_path, sync=True)["proposed"]
    assert "rhub.yaml" not in proposed and REPO_STATUS in proposed


def test_rhub_image_badge_is_dropped(tmp_path):
    src = standard(tmp_path)
    old = "[![R-hub](https://badges.rhub.io/pkg/medsim)](https://example.org)"
    src.write_text(src.read_text().replace("<!-- badges: end -->", old + "\n<!-- badges: end -->"))
    assert "rhub" in rules(tmp_path)
    assert "badges.rhub.io" not in badges.audit(tmp_path, sync=True)["proposed"]


def test_order_within_row(tmp_path):
    src = standard(tmp_path)
    lines = src.read_text().splitlines(True)
    i = next(n for n, l in enumerate(lines) if l.startswith("[![Lifecycle]"))
    lines[i], lines[i + 1] = lines[i + 1], lines[i]
    src.write_text("".join(lines))
    messages = [f["message"] for f in findings(tmp_path) if f["rule"] == "standard"]
    assert messages and "Lifecycle" in messages[0]


def test_badge_in_wrong_row(tmp_path):
    src = standard(tmp_path)
    text = src.read_text()
    release = next(l for l in text.splitlines() if l.startswith("[![GitHub release]"))
    text = text.replace(release + "\n", "").replace("<!-- badges: end -->", release + "\n<!-- badges: end -->")
    src.write_text(text)
    assert any(
        f["rule"] == "standard" and "Install and cite" in f["message"] for f in findings(tmp_path)
    )


def test_missing_applicable_badge(tmp_path):
    src = standard(tmp_path)
    text = src.read_text()
    release = next(l for l in text.splitlines() if l.startswith("[![GitHub release]"))
    src.write_text(text.replace(release + "\n", ""))
    missing = [f for f in findings(tmp_path) if f["rule"] == "missing"]
    assert missing and "GitHub release" in missing[0]["message"]
    # Sync reports a missing badge but never invents one.
    assert badges.audit(tmp_path, sync=True)["proposed"].count("[![GitHub release]") == 0


def test_legacy_layout_is_informational(tmp_path):
    src = standard(tmp_path)
    text = src.read_text().replace("**Install and cite:**\n", "").replace("**Health:**\n", "")
    src.write_text(text.replace("<br>\n", "\n"))
    layout = [f for f in findings(tmp_path) if f["rule"] == "layout"]
    assert layout and layout[0]["severity"] == "info"


def test_sidebar_parity(tmp_path):
    standard(tmp_path)
    yml = tmp_path / "_pkgdown.yml"
    text = yml.read_text()
    codecov = next(l for l in text.splitlines() if "codecov" in l)
    yml.write_text(text.replace(codecov + "\n", ""))
    assert "sidebar" in rules(tmp_path)


def test_sidebar_row_mismatch(tmp_path):
    standard(tmp_path)
    yml = tmp_path / "_pkgdown.yml"
    text = yml.read_text()
    lic = next(l for l in text.splitlines() if 'alt="License"' in l)
    text = text.replace(lic + "\n", "").replace("<strong>Health</strong><br>\n", "<strong>Health</strong><br>\n" + lic + "\n")
    yml.write_text(text)
    assert "sidebar" in rules(tmp_path)


def test_sidebar_missing_block(tmp_path):
    standard(tmp_path, sidebar=False)
    (tmp_path / "_pkgdown.yml").write_text("url: https://example.org\n")
    assert "sidebar" in rules(tmp_path)
    (tmp_path / "_pkgdown.yml").unlink()
    assert "sidebar" not in rules(tmp_path)


def test_runiverse_dynamic_badge_identity(tmp_path):
    src = standard(tmp_path)
    src.write_text(src.read_text().replace("api%2Fpackages%2Fmedsim", "api%2Fpackages%2Fother"))
    assert any(f["rule"] == "identity" and "R-universe" in f["message"] for f in findings(tmp_path))


@pytest.mark.parametrize("label", ["**Install and cite:**", "**Health:**"])
def test_label_outside_block_is_rejected(tmp_path, label):
    src = standard(tmp_path)
    src.write_text(src.read_text().replace("## About\n", "## About\n\n" + label + "\n", 1))
    # A label in the body is ordinary prose, not a managed row.
    assert badges.audit(tmp_path)["badges"] == 9


def test_text_after_br_is_ambiguous(tmp_path):
    src = standard(tmp_path)
    src.write_text(src.read_text().replace("<br>\n", "<br> note\n", 1))
    with pytest.raises(ValueError, match="ambiguous"):
        badges.audit(tmp_path)


def test_dashboard_copies_readme_rows(tmp_path):
    standard(tmp_path)
    report = badges.audit(tmp_path)
    package, install, health, dev = badges._dashboard_row(report, {})
    assert package == "[medsim](https://github.com/Data-Wise/medsim)"
    assert install == " ".join(report["rows"]["Install and cite"]) and "<br>" not in install
    assert health == " ".join(report["rows"]["Health"]) and REPO_STATUS in health
    assert len(report["rows"]["Install and cite"]) == 3 and len(report["rows"]["Health"]) == 6
    assert dev == "No push"
