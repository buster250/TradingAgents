"""Machine-readable CLI wrapper for Roy's Hermes trading lab."""

from __future__ import annotations

import datetime as _dt
import json
import os
from pathlib import Path
from typing import Any, Optional

import typer

from tradingagents.dataflows.utils import safe_ticker_component
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.trading_graph import TradingAgentsGraph

app = typer.Typer(
    name="tradinglab",
    help="Hermes-friendly JSON wrapper around TradingAgents.",
    add_completion=False,
)


DEFAULT_STATE_DIR = (
    Path.home() / "AgentWorkspaces" / "trading-lab" / "state"
)
VALID_ANALYSTS = {"market", "social", "news", "fundamentals"}


def _state_dir(output_dir: Optional[Path]) -> Path:
    raw = output_dir or Path(os.getenv("TRADINGLAB_STATE_DIR", DEFAULT_STATE_DIR))
    return raw.expanduser().resolve()


def _today() -> str:
    return _dt.date.today().isoformat()


def _timestamp() -> str:
    return _dt.datetime.now(_dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _json_out(payload: dict[str, Any]) -> None:
    typer.echo(json.dumps(payload, indent=2, sort_keys=True))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _parse_analysts(raw: str) -> list[str]:
    analysts = [item.strip().lower() for item in raw.split(",") if item.strip()]
    invalid = sorted(set(analysts) - VALID_ANALYSTS)
    if invalid:
        raise typer.BadParameter(
            f"unknown analyst(s): {', '.join(invalid)}; valid: {', '.join(sorted(VALID_ANALYSTS))}"
        )
    return analysts or ["market", "news"]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{path} is not valid JSON: {exc}") from exc


def _run_id(ticker: str, trade_date: str) -> str:
    return f"{_timestamp()}__{safe_ticker_component(ticker)}__{trade_date}"


@app.command()
def status(
    output_dir: Optional[Path] = typer.Option(
        None,
        "--output-dir",
        help="Trading lab state directory. Defaults to TRADINGLAB_STATE_DIR or ~/AgentWorkspaces/trading-lab/state.",
    ),
) -> None:
    """Return trading-lab artifact counts as JSON."""
    state_dir = _state_dir(output_dir)
    runs_dir = state_dir / "runs"
    proposals_dir = state_dir / "paper-proposals"
    summaries_dir = state_dir / "summaries"

    payload = {
        "schema_version": "0.1",
        "command": "status",
        "state_dir": str(state_dir),
        "runs": _count_json_files(runs_dir),
        "paper_proposals": _count_json_files(proposals_dir),
        "summaries": _count_json_files(summaries_dir),
        "artifact_dirs": {
            "runs": str(runs_dir),
            "paper_proposals": str(proposals_dir),
            "summaries": str(summaries_dir),
        },
    }
    _json_out(payload)


@app.command()
def run(
    ticker: str = typer.Argument(..., help="Ticker or symbol to analyze."),
    trade_date: str = typer.Option(_today(), "--date", help="Analysis date in YYYY-MM-DD format."),
    analysts: str = typer.Option(
        "market,news",
        "--analysts",
        help="Comma-separated analyst keys: market,social,news,fundamentals.",
    ),
    asset_type: str = typer.Option("stock", "--asset-type", help="Asset type passed to TradingAgents."),
    provider: Optional[str] = typer.Option(None, "--provider", help="LLM provider override."),
    quick_model: Optional[str] = typer.Option(None, "--quick-model", help="Quick-thinking model override."),
    deep_model: Optional[str] = typer.Option(None, "--deep-model", help="Deep-thinking model override."),
    research_depth: int = typer.Option(1, "--research-depth", min=1, help="Debate/risk discussion rounds."),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Create artifacts without invoking LLM agents."),
) -> None:
    """Run a TradingAgents analysis and write a Hermes-readable run artifact."""
    selected_analysts = _parse_analysts(analysts)
    state_dir = _state_dir(output_dir)
    run_id = _run_id(ticker, trade_date)
    run_dir = state_dir / "runs" / run_id
    results_dir = run_dir / "tradingagents-results"
    cache_dir = state_dir / "cache"
    memory_log_path = state_dir / "memory" / "trading_memory.md"

    config = DEFAULT_CONFIG.copy()
    config.update(
        {
            "results_dir": str(results_dir),
            "data_cache_dir": str(cache_dir),
            "memory_log_path": str(memory_log_path),
            "max_debate_rounds": research_depth,
            "max_risk_discuss_rounds": research_depth,
        }
    )
    if provider:
        config["llm_provider"] = provider.lower()
    if quick_model:
        config["quick_think_llm"] = quick_model
    if deep_model:
        config["deep_think_llm"] = deep_model

    final_state: Optional[dict[str, Any]] = None
    decision: Optional[str] = None
    status_value = "dry_run" if dry_run else "completed"
    error: Optional[str] = None

    run_dir.mkdir(parents=True, exist_ok=True)
    if not dry_run:
        try:
            graph = TradingAgentsGraph(
                selected_analysts=selected_analysts,
                config=config,
                debug=False,
            )
            final_state, decision = graph.propagate(ticker, trade_date, asset_type=asset_type)
        except Exception as exc:  # pragma: no cover - exercised in integration runs.
            status_value = "failed"
            error = str(exc)

    payload = {
        "schema_version": "0.1",
        "command": "run",
        "run_id": run_id,
        "status": status_value,
        "ticker": ticker,
        "trade_date": trade_date,
        "asset_type": asset_type,
        "analysts": selected_analysts,
        "decision": decision,
        "dry_run": dry_run,
        "error": error,
        "config": {
            "llm_provider": config["llm_provider"],
            "quick_think_llm": config["quick_think_llm"],
            "deep_think_llm": config["deep_think_llm"],
            "research_depth": research_depth,
        },
        "artifacts": {
            "run_dir": str(run_dir),
            "run_json": str(run_dir / "run.json"),
            "tradingagents_results_dir": str(results_dir),
            "memory_log_path": str(memory_log_path),
        },
    }
    if final_state is not None:
        final_state_path = run_dir / "final_state.json"
        _write_json(final_state_path, final_state)
        payload["artifacts"]["final_state_json"] = str(final_state_path)

    _write_json(run_dir / "run.json", payload)
    _json_out(payload)
    if status_value == "failed":
        raise typer.Exit(code=1)


@app.command()
def summarize(
    artifact: Path = typer.Argument(..., help="Path to a run JSON, final-state JSON, or artifact directory."),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
) -> None:
    """Summarize a trading-lab artifact into a small JSON envelope."""
    state_dir = _state_dir(output_dir)
    artifact = artifact.expanduser().resolve()
    source_payload: dict[str, Any] = {}
    files: list[str] = []

    if artifact.is_dir():
        files = [str(path) for path in sorted(artifact.rglob("*")) if path.is_file()]
        run_json = artifact / "run.json"
        if run_json.exists():
            source_payload = _read_json(run_json)
    elif artifact.is_file():
        files = [str(artifact)]
        if artifact.suffix.lower() == ".json":
            source_payload = _read_json(artifact)
    else:
        raise typer.BadParameter(f"artifact does not exist: {artifact}")

    summary_id = f"{_timestamp()}__{artifact.stem or artifact.name}"
    payload = {
        "schema_version": "0.1",
        "command": "summarize",
        "summary_id": summary_id,
        "artifact": str(artifact),
        "source_command": source_payload.get("command"),
        "source_status": source_payload.get("status"),
        "ticker": source_payload.get("ticker"),
        "trade_date": source_payload.get("trade_date"),
        "decision": source_payload.get("decision"),
        "file_count": len(files),
        "files": files[:50],
        "artifacts": {
            "summary_json": str(state_dir / "summaries" / f"{summary_id}.json"),
        },
    }
    _write_json(Path(payload["artifacts"]["summary_json"]), payload)
    _json_out(payload)


@app.command("paper-propose")
def paper_propose(
    ticker: str = typer.Argument(..., help="Ticker or symbol proposed for paper trading."),
    thesis: str = typer.Option(..., "--thesis", help="Plain-language thesis for the proposal."),
    action: str = typer.Option("watch", "--action", help="watch, long, short, avoid, or custom action."),
    source: Optional[str] = typer.Option(None, "--source", help="Source note, run ID, Linear issue, or URL."),
    confidence: str = typer.Option("low", "--confidence", help="low, medium, or high."),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
) -> None:
    """Create a paper-trading proposal JSON without placing any trade."""
    state_dir = _state_dir(output_dir)
    proposal_id = f"{_timestamp()}__{safe_ticker_component(ticker)}"
    payload = {
        "schema_version": "0.1",
        "command": "paper-propose",
        "proposal_id": proposal_id,
        "status": "proposed",
        "ticker": ticker,
        "action": action,
        "thesis": thesis,
        "source": source,
        "confidence": confidence,
        "live_trade": False,
        "requires_review": True,
        "artifacts": {
            "proposal_json": str(state_dir / "paper-proposals" / f"{proposal_id}.json"),
        },
    }
    _write_json(Path(payload["artifacts"]["proposal_json"]), payload)
    _json_out(payload)


def _count_json_files(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for item in path.rglob("*.json") if item.is_file())


if __name__ == "__main__":
    app()
