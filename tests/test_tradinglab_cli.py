import json

from typer.testing import CliRunner

from tradinglab.cli import app


runner = CliRunner()


def _json(result):
    assert result.exit_code == 0, result.output
    return json.loads(result.output)


def test_status_returns_machine_readable_json(tmp_path):
    result = runner.invoke(app, ["status", "--output-dir", str(tmp_path)])

    payload = _json(result)

    assert payload["command"] == "status"
    assert payload["state_dir"] == str(tmp_path.resolve())
    assert payload["runs"] == 0
    assert payload["paper_proposals"] == 0


def test_run_dry_run_writes_run_artifact(tmp_path):
    result = runner.invoke(
        app,
        [
            "run",
            "SPY",
            "--date",
            "2026-05-19",
            "--analysts",
            "market,news",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )

    payload = _json(result)
    run_json = tmp_path / "runs" / payload["run_id"] / "run.json"

    assert payload["command"] == "run"
    assert payload["status"] == "dry_run"
    assert payload["ticker"] == "SPY"
    assert payload["analysts"] == ["market", "news"]
    assert payload["artifacts"]["run_json"] == str(run_json)
    assert run_json.exists()
    assert json.loads(run_json.read_text(encoding="utf-8"))["run_id"] == payload["run_id"]


def test_run_rejects_unknown_analyst(tmp_path):
    result = runner.invoke(
        app,
        [
            "run",
            "SPY",
            "--analysts",
            "market,macro",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )

    assert result.exit_code != 0
    assert "unknown analyst" in result.output


def test_paper_propose_writes_review_required_artifact(tmp_path):
    result = runner.invoke(
        app,
        [
            "paper-propose",
            "NVDA",
            "--thesis",
            "Momentum idea to evaluate in paper trading.",
            "--action",
            "watch",
            "--source",
            "MON-13",
            "--output-dir",
            str(tmp_path),
        ],
    )

    payload = _json(result)
    proposal_json = tmp_path / "paper-proposals" / f"{payload['proposal_id']}.json"

    assert payload["command"] == "paper-propose"
    assert payload["live_trade"] is False
    assert payload["requires_review"] is True
    assert proposal_json.exists()


def test_summarize_run_directory(tmp_path):
    run_result = runner.invoke(
        app,
        [
            "run",
            "SPY",
            "--date",
            "2026-05-19",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )
    run_payload = _json(run_result)
    run_dir = tmp_path / "runs" / run_payload["run_id"]

    result = runner.invoke(
        app,
        ["summarize", str(run_dir), "--output-dir", str(tmp_path)],
    )

    payload = _json(result)

    assert payload["command"] == "summarize"
    assert payload["source_command"] == "run"
    assert payload["source_status"] == "dry_run"
    assert payload["ticker"] == "SPY"
    assert payload["file_count"] >= 1
