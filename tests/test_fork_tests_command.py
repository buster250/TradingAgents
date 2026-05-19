from unittest.mock import MagicMock

import pytest

from tradinglab import fork_tests


@pytest.mark.unit
def test_fork_test_command_runs_only_fork_regressions(monkeypatch):
    captured = {}

    def fake_main(args):
        captured["args"] = args
        return 0

    monkeypatch.setattr(fork_tests.pytest, "main", fake_main)

    result = fork_tests.main()

    assert result == 0
    assert captured["args"] == [
        "-m",
        "fork",
        "tests/test_tradinglab_cli.py",
        "tests/test_decision_schema.py",
    ]
