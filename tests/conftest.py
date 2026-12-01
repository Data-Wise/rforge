"""Shared pytest fixtures for lib/ tests."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable

import pytest

# Make the repo root importable so `from lib.discovery import ...` works
# regardless of pytest's invocation cwd. lib/ is a real Python package
# (lib/__init__.py); we add the package's *parent* directory.
_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))


def pytest_addoption(parser: pytest.Parser) -> None:
    # Registered here, not in tests/a2/conftest.py: a subdirectory conftest is not an initial conftest when
    # `pytest tests/` is the argument, so the option would register too late for its getoption() call.
    parser.addoption(
        "--a2-release",
        action="store_true",
        help="Require the locked A2 R runtime; skips cannot satisfy release evidence.",
    )
    parser.addoption(
        "--shard",
        default=None,
        metavar="I/N",
        help="Run only shard I of N (1-based); an xdist group never splits.",
    )


# Wall-clock deadline tests run serially within an xdist group under
# `--dist loadgroup`. Two groups of about equal length (guardian ~52 s, the
# other three ~52 s) halve the longest worker versus one ~104 s group.
# Marked here, not via `pytestmark` in each file: those files are sha256-pinned
# in tests/a2/required.json, and the marker does not change node IDs.
_SERIAL_TIMING_GROUPS = {
    "test_guardian.py": "serial-timing-guardian",
    "test_group_pin.py": "serial-timing",
    "test_site_http.py": "serial-timing",
    "test_examples_cli.py": "serial-timing",
}


# tryfirst: xdist's loadgroup scheduler reads xdist_group markers in its own
# collection hook; a marker added after that is ignored.
@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    for item in items:
        group = _SERIAL_TIMING_GROUPS.get(item.path.name)
        if group and item.path.parent.name == "a2":
            item.add_marker(pytest.mark.xdist_group(group))
    shard = config.getoption("--shard")
    if shard:
        keep = shard_items(items, *_parse_shard(shard))
        kept = set(map(id, keep))
        config.hook.pytest_deselected(items=[i for i in items if id(i) not in kept])
        items[:] = keep


def _parse_shard(value: str) -> tuple[int, int]:
    try:
        index, total = (int(v) for v in value.split("/"))
    except ValueError:
        raise pytest.UsageError(f"--shard expects I/N, got {value!r}") from None
    if not 1 <= index <= total:
        raise pytest.UsageError(f"--shard {value}: need 1 <= I <= N")
    return index, total


def _unit(item: pytest.Item) -> str:
    """The indivisible scheduling unit: the xdist group, else the test itself.

    Per test, not per file: tests/test_docsite.py alone is about three
    quarters of the suite's CPU time.
    """
    marker = item.get_closest_marker("xdist_group")
    if marker and marker.args:
        return f"group:{marker.args[0]}"
    return f"test:{item.nodeid}"


def shard_items(items: list[pytest.Item], index: int, total: int) -> list[pytest.Item]:
    """Items in shard `index` of `total`, balanced by test count.

    Deterministic: xdist groups go first, largest first, then single tests
    in name order, each on the least-loaded shard, so every process and
    runner computes the same split.
    """
    units: dict[str, list[pytest.Item]] = {}
    for item in items:
        units.setdefault(_unit(item), []).append(item)
    load = [0] * total
    owner: dict[str, int] = {}
    for name in sorted(units, key=lambda u: (not u.startswith("group:"), -len(units[u]), u)):
        target = min(range(total), key=lambda s: (load[s], s))
        owner[name] = target
        load[target] += len(units[name])
    return [i for i in items if owner[_unit(i)] == index - 1]


@pytest.fixture
def make_pkg(tmp_path: Path) -> Callable[..., Path]:
    """Factory: create a minimal R package directory with a DESCRIPTION file.

    Returns the package path.
    """

    def _make(
        name: str,
        version: str = "0.1.0",
        imports: list[str] | None = None,
        depends: list[str] | None = None,
        suggests: list[str] | None = None,
        linking_to: list[str] | None = None,
        parent: Path | None = None,
        extra_fields: dict[str, str] | None = None,
    ) -> Path:
        pkg_dir = (parent or tmp_path) / name
        pkg_dir.mkdir(parents=True, exist_ok=True)
        lines = [
            f"Package: {name}",
            f"Version: {version}",
            f"Title: {name} test package",
            "Description: synthetic package for pytest",
            "License: MIT",
        ]
        for field_name, value in (
            ("Imports", imports),
            ("Depends", depends),
            ("Suggests", suggests),
            ("LinkingTo", linking_to),
        ):
            if value:
                lines.append(f"{field_name}: {', '.join(value)}")
        for k, v in (extra_fields or {}).items():
            lines.append(f"{k}: {v}")
        (pkg_dir / "DESCRIPTION").write_text("\n".join(lines) + "\n", encoding="utf-8")
        return pkg_dir

    return _make
