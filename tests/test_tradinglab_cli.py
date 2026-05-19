import json

import pytest
from typer.testing import CliRunner

from tradingagents.agents.utils.agent_utils import build_external_research_context
from tradinglab.cli import app


pytestmark = [pytest.mark.unit, pytest.mark.fork]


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
    assert payload["experiments"] == 0
    assert payload["profile"] == "local-smoke"
    assert "/profiles/local-smoke/" in payload["profile_config"]["data_cache_dir"]


def test_profiles_lists_secret_free_profile_metadata():
    result = runner.invoke(app, ["profiles"])

    payload = _json(result)
    names = {item["name"] for item in payload["profiles"]}
    youtube = next(item for item in payload["profiles"] if item["name"] == "youtube-enhanced")

    assert {"local-smoke", "paper-research", "youtube-enhanced", "hermes-scheduled"} <= names
    assert youtube["config"]["llm_provider"] == "google"
    assert youtube["required_env_vars"] == ["GOOGLE_API_KEY"]
    serialized = json.dumps(payload)
    assert "sk-" not in serialized
    assert "AIza" not in serialized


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
    assert payload["profile"] == "local-smoke"
    assert payload["ticker"] == "SPY"
    assert payload["analysts"] == ["market", "news"]
    assert payload["artifacts"]["run_json"] == str(run_json)
    assert run_json.exists()
    assert json.loads(run_json.read_text(encoding="utf-8"))["run_id"] == payload["run_id"]


def test_run_profile_overrides_provider_and_isolates_cache(tmp_path):
    result = runner.invoke(
        app,
        [
            "run",
            "SPY",
            "--date",
            "2026-05-19",
            "--profile",
            "youtube-enhanced",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )

    payload = _json(result)

    assert payload["profile"] == "youtube-enhanced"
    assert payload["config"]["llm_provider"] == "google"
    assert payload["config"]["quick_think_llm"] == "gemini-2.5-flash"
    assert "/profiles/youtube-enhanced/" in payload["config"]["data_cache_dir"]


def test_run_rejects_unknown_profile(tmp_path):
    result = runner.invoke(
        app,
        [
            "run",
            "SPY",
            "--profile",
            "unknown",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )

    assert result.exit_code != 0
    assert "unknown profile" in result.output


def test_run_accepts_reviewed_research_notes(tmp_path):
    notes_dir = tmp_path / "research-notes"
    notes_dir.mkdir()
    (notes_dir / "youtube-breakout.md").write_text(
        "# Breakout idea\n\nSource: reviewed YouTube note.\nClaim: wait for volume confirmation.",
        encoding="utf-8",
    )

    result = runner.invoke(
        app,
        [
            "run",
            "QQQ",
            "--date",
            "2026-05-19",
            "--research-note",
            "youtube-breakout",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )

    payload = _json(result)
    run_json = tmp_path / "runs" / payload["run_id"] / "run.json"
    saved = json.loads(run_json.read_text(encoding="utf-8"))

    assert payload["research_notes"][0]["id"] == "youtube-breakout"
    assert payload["research_notes"][0]["label"] == "youtube-breakout.md"
    assert payload["research_notes"][0]["truncated"] is False
    assert saved["research_notes"] == payload["research_notes"]
    assert saved["artifacts"]["research_notes_dir"] == str(notes_dir)


def test_run_rejects_unsafe_research_note_path(tmp_path):
    result = runner.invoke(
        app,
        [
            "run",
            "QQQ",
            "--research-note",
            "../secret",
            "--output-dir",
            str(tmp_path),
            "--dry-run",
        ],
    )

    assert result.exit_code != 0
    assert "must not contain '..'" in result.output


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


def test_external_research_context_marks_notes_as_claims_not_market_data():
    context = build_external_research_context(
        {
            "external_research_context": "### Source: note.md\nClaim: test this setup.",
        }
    )

    assert "Reviewed External Research Notes" in context
    assert "hypotheses and source context" in context
    assert "not as market data" in context
    assert "Do not copy trade calls" in context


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


def _write_run_json(tmp_path, *, rating="Buy", action="buy", confidence="medium", thesis="Valid thesis."):
    run_json = tmp_path / "runs" / "run_001" / "run.json"
    run_json.parent.mkdir(parents=True)
    run_json.write_text(
        json.dumps(
            {
                "command": "run",
                "run_id": "run_001",
                "ticker": "NVDA",
                "asset_type": "stock",
                "trade_date": "2026-05-19",
                "decision": rating,
                "structured_decision": {
                    "ticker": "NVDA",
                    "asset_type": "stock",
                    "trade_date": "2026-05-19",
                    "action": action,
                    "rating": rating,
                    "confidence": confidence,
                    "thesis": thesis,
                    "source_ids": ["note_001"],
                },
            }
        ),
        encoding="utf-8",
    )
    return run_json


def test_paper_from_run_accepts_review_required_buy(tmp_path):
    run_json = _write_run_json(tmp_path, rating="Buy", action="buy")

    result = runner.invoke(
        app,
        [
            "paper-from-run",
            str(run_json),
            "--decision-ledger",
            "ledger_001",
            "--output-dir",
            str(tmp_path),
        ],
    )

    payload = _json(result)
    proposal_json = tmp_path / "paper-proposals" / f"{payload['proposal_id']}.json"

    assert payload["command"] == "paper-from-run"
    assert payload["status"] == "proposed"
    assert payload["action"] == "buy"
    assert payload["risk_rules"]["accepted"] is True
    assert payload["risk_rules"]["rejection_reasons"] == []
    assert payload["source"]["run_id"] == "run_001"
    assert payload["source"]["decision_ledger"] == "ledger_001"
    assert payload["source"]["source_ids"] == ["note_001"]
    assert payload["live_trade"] is False
    assert payload["requires_review"] is True
    assert proposal_json.exists()


def test_paper_from_run_rejects_low_confidence_buy(tmp_path):
    run_json = _write_run_json(tmp_path, rating="Buy", action="buy", confidence="low")

    result = runner.invoke(
        app,
        ["paper-from-run", str(run_json), "--output-dir", str(tmp_path)],
    )

    payload = _json(result)

    assert payload["status"] == "rejected"
    assert payload["risk_rules"]["accepted"] is False
    assert payload["risk_rules"]["rejection_reasons"] == ["low_confidence"]


def test_paper_from_run_rejects_hold_no_action(tmp_path):
    run_json = _write_run_json(tmp_path, rating="Hold", action="hold", confidence="low")

    result = runner.invoke(
        app,
        ["paper-from-run", str(run_json), "--output-dir", str(tmp_path)],
    )

    payload = _json(result)

    assert payload["status"] == "rejected"
    assert payload["action"] == "hold"
    assert payload["risk_rules"]["rejection_reasons"] == ["hold_no_action"]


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


def test_experiment_log_writes_record_and_ledger(tmp_path):
    result = runner.invoke(
        app,
        [
            "experiment-log",
            "--hypothesis",
            "A volatility filter improves QQQ breakout expectancy.",
            "--status",
            "retry",
            "--linear-issue",
            "MON-53",
            "--input-source",
            "docs/source-note.md",
            "--changed-file",
            "strategy_specs/qqq-breakout.yaml",
            "--research-note",
            "note_001",
            "--strategy-spec",
            "strategy_specs/qqq-breakout.yaml",
            "--backtest-result",
            "backtests/exp_001.json",
            "--metrics-before",
            '{"profit_factor": 1.1, "max_drawdown": -0.08}',
            "--metrics-after",
            '{"profit_factor": 1.3, "max_drawdown": -0.09}',
            "--decision-reason",
            "Improved profit factor but needs more symbols.",
            "--next-idea",
            "Test the filter on SPY and IWM.",
            "--output-dir",
            str(tmp_path),
        ],
    )

    payload = _json(result)
    record_json = tmp_path / "experiments" / "records" / f"{payload['experiment_id']}.json"
    ledger_jsonl = tmp_path / "experiments" / "ledger.jsonl"

    assert payload["command"] == "experiment-log"
    assert payload["status"] == "retry"
    assert payload["linear_issue"] == "MON-53"
    assert payload["live_trade"] is False
    assert payload["requires_review"] is True
    assert payload["metrics"]["before"]["profit_factor"] == 1.1
    assert payload["metrics"]["after"]["profit_factor"] == 1.3
    assert payload["links"]["research_notes"] == ["note_001"]
    assert payload["links"]["strategy_specs"] == ["strategy_specs/qqq-breakout.yaml"]
    assert payload["links"]["backtest_results"] == ["backtests/exp_001.json"]
    assert record_json.exists()
    assert ledger_jsonl.exists()
    assert json.loads(ledger_jsonl.read_text(encoding="utf-8"))["experiment_id"] == payload["experiment_id"]


def test_experiment_log_rejects_unknown_status(tmp_path):
    result = runner.invoke(
        app,
        [
            "experiment-log",
            "--hypothesis",
            "Invalid status should fail.",
            "--status",
            "approved",
            "--output-dir",
            str(tmp_path),
        ],
    )

    assert result.exit_code != 0
    assert "unknown status" in result.output


def test_experiment_export_writes_markdown_summary_table(tmp_path):
    first = runner.invoke(
        app,
        [
            "experiment-log",
            "--hypothesis",
            "First idea.",
            "--status",
            "keep",
            "--linear-issue",
            "MON-53",
            "--decision-reason",
            "Met keep bar.",
            "--next-idea",
            "Try a bounded follow-up.",
            "--output-dir",
            str(tmp_path),
        ],
    )
    second = runner.invoke(
        app,
        [
            "experiment-log",
            "--hypothesis",
            "Second idea.",
            "--status",
            "discard",
            "--linear-issue",
            "MON-53",
            "--decision-reason",
            "Worsened drawdown.",
            "--next-idea",
            "Drop this path.",
            "--output-dir",
            str(tmp_path),
        ],
    )
    assert first.exit_code == 0, first.output
    assert second.exit_code == 0, second.output

    result = runner.invoke(
        app,
        ["experiment-export", "--format", "markdown", "--output-dir", str(tmp_path)],
    )

    payload = _json(result)
    markdown_path = payload["artifacts"]["export_markdown"]
    markdown = open(markdown_path, encoding="utf-8").read()

    assert payload["command"] == "experiment-export"
    assert payload["format"] == "markdown"
    assert payload["record_count"] == 2
    assert payload["status_counts"]["keep"] == 1
    assert payload["status_counts"]["discard"] == 1
    assert "| Experiment | Status | Linear | Hypothesis | Decision | Next idea |" in markdown
    assert "First idea." in markdown
