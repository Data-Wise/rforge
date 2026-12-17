"""#161: guard test for commands/r/macbuilder.md.

The command uploads a package to a public service, so the safety properties live in
its text: preview, then an explicit yes, then submit bound to the previewed digest;
no bypass flag; the public-exposure notice; and no unverified claim about the
builder's OS. Pure text checks, no R and no network.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
COMMAND = ROOT / "commands" / "r" / "macbuilder.md"
ORCHESTRATOR = ROOT / "agents" / "orchestrator.md"


@pytest.fixture(scope="module")
def text() -> str:
    return COMMAND.read_text()


@pytest.fixture(scope="module")
def body(text: str) -> str:
    """Body with whitespace collapsed, so phrases survive line wrapping."""
    return " ".join(text.split("\n---\n", 1)[1].split())


def test_steps_appear_in_order_preview_confirm_submit(body):
    process = body.split("## Process", 1)[1].split("## Refusals", 1)[0]
    preview = re.search(r"--kind macbuilder-preview", process)
    confirm = re.search(r"explicit yes", process, re.I)
    submit = re.search(r"--kind macbuilder(?!-)", process)
    assert preview and confirm and submit
    assert preview.start() < confirm.start() < submit.start()


def test_submit_carries_the_previewed_digest(body):
    submit = re.search(r"--kind macbuilder(?!-) .*?--approved-digest", body)
    assert submit, "submit command must carry --approved-digest"
    submit = submit.group(0)
    assert "--approved-digest" in submit
    assert "--mac-flavor" in submit


def test_confirmation_names_package_version_and_maintainer(body):
    ask = body.split("Ask for an explicit yes", 1)[1].split("5. **Submit**", 1)[0]
    for word in ("package", "version", "maintainer"):
        assert word in ask
    assert "Anything other than a clear yes means stop; nothing was uploaded." in body
    assert "Do not infer consent from the original request" in body
    assert "**Submit**, only after the yes" in body


def test_public_exposure_notice_present(body):
    low = body.lower()
    assert "anyone who knows or guesses" in low
    assert "package source" in low
    assert "latex" in low


def test_no_bypass_flag(text):
    assert "--yes" not in text
    assert not re.search(r"--(force|no-confirm|assume-yes|skip-confirm)\b", text)


def test_flavor_flags_are_mutually_exclusive_and_default_release(text, body):
    fm = yaml.safe_load(text.split("\n---\n", 1)[0].removeprefix("---\n"))
    args = {a["name"]: a for a in fm["arguments"]}
    assert args["release"]["default"] is True
    assert args["devel"]["default"] is False
    assert "mutually exclusive" in args["release"]["description"].lower()
    assert "mutually exclusive" in args["devel"]["description"].lower()
    assert "If both are given, stop with a usage error and run nothing." in body


def test_frontmatter_arguments_match_usage(text):
    fm, body = text.split("\n---\n", 1)
    names = re.findall(r"^  - name: (\S+)", fm, re.M)
    assert names == ["package", "release", "devel"]
    usage = body.split("## Usage", 1)[1].split("## Process", 1)[0]
    assert "[package] [--release | --devel]" in usage


def test_fixed_reminder_text(body):
    assert "weak evidence for older macOS" in body
    assert "/rforge:r:cran-status" in body
    assert "the OS the builder's own log reports" in body


def test_mismatch_refusal_wording(body):
    assert "The package changed since the preview; nothing was uploaded; re-run the preview." in body


def test_url_is_printed_first(body):
    out = body.split("## Output Format", 1)[1]
    assert out.index("macbuilder.url") < out.index("weak evidence")


@pytest.mark.parametrize("pattern", [
    r"Tahoe", r"Sequoia", r"Sonoma", r"Ventura", r"Monterey", r"Big Sur",
    r"macOS\s*\d", r"OS X", r"macos-\d",
])
def test_no_builder_os_string(text, pattern):
    assert not re.search(pattern, text, re.I), pattern


def test_never_quiet_true(text):
    assert not re.search(r"quiet\s*=\s*TRUE", text.replace("Never pass `quiet = TRUE`", ""))


def test_orchestrator_lists_it_as_recommend_only():
    orch = ORCHESTRATOR.read_text()
    m = re.search(r"External uploads / network:.*?(?=\n- )", orch, re.S)
    assert m and "/rforge:r:macbuilder" in m.group(0)
    assert "public service" in m.group(0)


def test_preview_and_submit_name_the_same_flavor(body):
    """The approval digest is bound to the flavor, so the preview must be run for it."""
    process = body.split("## Process", 1)[1].split("## Refusals", 1)[0]
    prev = re.search(r"--kind macbuilder-preview[^`]*", process)
    assert prev and "--mac-flavor <release|devel>" in prev.group(0), prev and prev.group(0)
    assert "digest is bound to the flavor" in process
    assert "needs a fresh preview" in process


def test_preview_flag_is_not_a_submit_flag(body):
    assert "--preview" in body
    assert "never pass `--preview`" in body.replace("Never pass", "never pass")
