"""Run only Roy-specific TradingLab fork regression tests."""

from __future__ import annotations

from typing import Sequence

import pytest


FORK_TEST_ARGS = [
    "-m",
    "fork",
    "tests/test_tradinglab_cli.py",
    "tests/test_decision_schema.py",
]


def main(argv: Sequence[str] | None = None) -> int:
    args = list(argv) if argv is not None else FORK_TEST_ARGS
    return pytest.main(args)
