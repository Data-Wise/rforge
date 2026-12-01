"""The --shard split in tests/conftest.py: disjoint, complete, xdist groups whole."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.conftest import _parse_shard, shard_items

ROOT = Path(__file__).resolve().parent.parent
ARGS = ["tests/a2", "tests/harness", "tests/test_shard.py"]


class _Item:
    def __init__(self, nodeid: str, group: str | None = None):
        self.nodeid = nodeid
        self._group = group

    def get_closest_marker(self, name):
        if name == "xdist_group" and self._group:
            return pytest.mark.xdist_group(self._group).mark
        return None


def _items():
    out = [_Item(f"tests/a2/test_guardian.py::t{i}", "g") for i in range(30)]
    out += [_Item(f"tests/test_f{f}.py::t{i}") for f in range(9) for i in range(f + 1)]
    return out


@pytest.mark.parametrize("total", [1, 2, 3, 5])
def test_shards_disjoint_complete_and_groups_whole(total):
    items = _items()
    shards = [shard_items(items, k, total) for k in range(1, total + 1)]
    seen = [id(i) for s in shards for i in s]
    assert len(seen) == len(set(seen)) == len(items)
    owners = {k for k, s in enumerate(shards) for i in s if i._group == "g"}
    assert len(owners) == 1


def test_shard_order_independent():
    items = _items()
    a = {i.nodeid for i in shard_items(items, 1, 2)}
    b = {i.nodeid for i in shard_items(list(reversed(items)), 1, 2)}
    assert a == b


@pytest.mark.parametrize("bad", ["0/2", "3/2", "1-2", "x/2", "2"])
def test_parse_shard_rejects(bad):
    with pytest.raises(pytest.UsageError):
        _parse_shard(bad)


def _collect(*extra):
    out = subprocess.run(
        [sys.executable, "-m", "pytest", *ARGS, "--collect-only", "-q", "-p", "no:cacheprovider", *extra],
        cwd=ROOT, capture_output=True, text=True, env={"PATH": "", "PYTHONPATH": str(ROOT)},
    ).stdout
    return {line for line in out.splitlines() if "::" in line}


def test_real_collection_partitions():
    full = _collect()
    one, two = _collect("--shard", "1/2"), _collect("--shard", "2/2")
    assert full and one and two
    assert one.isdisjoint(two) and one | two == full
