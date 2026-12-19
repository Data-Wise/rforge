"""The bundled Yazd reference stylesheet and its manifest agree (T2, #262)."""
import hashlib
import json
import re
from pathlib import Path

ASSETS = Path(__file__).resolve().parent.parent / "lib" / "sitestd_assets"
BEGIN = "/* >>> yazd-standard v1 (do not edit) */"
END = "/* <<< yazd-standard v1 */"


def _manifest():
    return json.loads((ASSETS / "manifest.json").read_text(encoding="utf-8"))


def _core(text):
    return text[text.index(BEGIN):text.index(END) + len(END)]


def test_manifest_names_the_bundle_and_its_sources():
    m = _manifest()
    assert m["bundle"] == "yazd-standard v1"
    assert m["files"]["extra.scss"]["sources"], "sources must record repo and commit"
    for src in m["files"]["extra.scss"]["sources"]:
        assert src["repo"].startswith("Data-Wise/") and len(src["commit"]) == 40


def test_stylesheet_hashes_match_the_manifest():
    raw = (ASSETS / "extra.scss").read_bytes()
    entry = _manifest()["files"]["extra.scss"]
    assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
    core = _core(raw.decode("utf-8")).replace("\r\n", "\n")
    assert hashlib.sha256(core.encode("utf-8")).hexdigest() == entry["core_sha256"]


def test_markers_appear_once_in_order_with_an_empty_local_zone():
    text = (ASSETS / "extra.scss").read_text(encoding="utf-8")
    for marker in (BEGIN, END, "/* >>> package-local */", "/* <<< package-local */"):
        assert text.count(marker) == 1, marker
    assert text.index(BEGIN) < text.index(END) < text.index("/* >>> package-local */") < text.index("/* <<< package-local */")


def test_core_follows_decision_d3():
    core = _core((ASSETS / "extra.scss").read_text(encoding="utf-8"))
    assert "p.package-badges" in core  # badge-paragraph rule
    assert "prefers-reduced-motion" in core  # reduced motion
    assert ".tldr" not in core and ".time-line" not in core  # hub-local, stays out
    assert "@import" not in core  # no remote fonts (D20)
    urls = re.findall(r"url\(\s*[\"']?([^)\"']*)", core)
    assert all(u.startswith("data:image/svg+xml") for u in urls), urls  # inline pattern only, no font files
