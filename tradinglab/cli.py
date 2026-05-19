"""Machine-readable CLI wrapper for Roy's Hermes trading lab."""

from __future__ import annotations

import datetime as _dt
import json
import os
import uuid
from pathlib import Path
from typing import Any, Optional

import typer

from tradingagents.dataflows.utils import safe_ticker_component
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.decision_schema import normalize_decision
from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradinglab.profiles import apply_profile, profile_names, profile_payload

app = typer.Typer(
    name="tradinglab",
    help="Hermes-friendly JSON wrapper around TradingAgents.",
    add_completion=False,
)


DEFAULT_STATE_DIR = (
    Path.home() / "AgentWorkspaces" / "trading-lab" / "state"
)
VALID_ANALYSTS = {"market", "social", "news", "fundamentals"}
VALID_EXPERIMENT_STATUSES = {"proposed", "running", "keep", "discard", "retry", "crash"}
RESEARCH_NOTE_SUFFIXES = (".md", ".txt", ".json")
MAX_RESEARCH_NOTE_CHARS = 6000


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


def _profile_name(raw: Optional[str]) -> str:
    return raw or os.getenv("TRADINGLAB_PROFILE", "local-smoke")


def _profile_config(base_config: dict[str, Any], profile: str, state_dir: Path) -> dict[str, Any]:
    try:
        return apply_profile(base_config, profile, state_dir)
    except KeyError as exc:
        raise typer.BadParameter(
            f"unknown profile: {profile}; valid: {', '.join(profile_names())}"
        ) from exc


def _read_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{path} is not valid JSON: {exc}") from exc


def _run_id(ticker: str, trade_date: str) -> str:
    return f"{_timestamp()}__{safe_ticker_component(ticker)}__{trade_date}"


def _research_notes_dir(state_dir: Path) -> Path:
    return state_dir / "research-notes"


def _resolve_research_note_path(note_id: str, notes_dir: Path) -> Path:
    if Path(note_id).is_absolute() or ".." in Path(note_id).parts:
        raise typer.BadParameter("research note IDs must be relative and must not contain '..'")

    candidate = notes_dir / note_id
    if candidate.suffix:
        if candidate.exists() and candidate.is_file():
            return candidate
        raise typer.BadParameter(f"research note not found: {note_id}")

    for suffix in RESEARCH_NOTE_SUFFIXES:
        suffixed = candidate.with_suffix(suffix)
        if suffixed.exists() and suffixed.is_file():
            return suffixed
    raise typer.BadParameter(f"research note not found: {note_id}")


def _load_research_notes(note_ids: list[str], state_dir: Path) -> tuple[str, list[dict[str, Any]]]:
    if not note_ids:
        return "", []

    notes_dir = _research_notes_dir(state_dir)
    blocks = []
    metadata = []
    for note_id in note_ids:
        path = _resolve_research_note_path(note_id, notes_dir)
        raw = path.read_text(encoding="utf-8")
        truncated = len(raw) > MAX_RESEARCH_NOTE_CHARS
        content = raw[:MAX_RESEARCH_NOTE_CHARS]
        relative_path = path.relative_to(notes_dir)
        label = str(relative_path)
        metadata.append(
            {
                "id": note_id,
                "label": label,
                "path": str(path),
                "truncated": truncated,
                "characters_loaded": len(content),
            }
        )
        blocks.append(
            "\n".join(
                [
                    f"### Source: {label}",
                    "",
                    "<external_research_note>",
                    content,
                    "</external_research_note>",
                    "",
                ]
            )
        )

    return "\n".join(blocks).strip(), metadata


def _experiment_id(linear_issue: Optional[str]) -> str:
    issue = safe_ticker_component(linear_issue) if linear_issue else "experiment"
    return f"{_timestamp()}__{issue}__{uuid.uuid4().hex[:8]}"


def _parse_json_object(raw: Optional[str], field_name: str) -> dict[str, Any]:
    if raw is None:
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise typer.BadParameter(f"{field_name} must be valid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise typer.BadParameter(f"{field_name} must be a JSON object")
    return parsed


def _append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def _load_experiment_records(ledger_path: Path) -> list[dict[str, Any]]:
    if not ledger_path.exists():
        return []
    records = []
    for line_number, line in enumerate(ledger_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise typer.BadParameter(f"{ledger_path}:{line_number} is not valid JSON: {exc}") from exc
        if isinstance(payload, dict):
            records.append(payload)
    return records


def _status_counts(records: list[dict[str, Any]]) -> dict[str, int]:
    counts = {status: 0 for status in sorted(VALID_EXPERIMENT_STATUSES)}
    for record in records:
        status = str(record.get("status") or "proposed")
        counts[status] = counts.get(status, 0) + 1
    return counts


def _markdown_table(records: list[dict[str, Any]]) -> str:
    rows = [
        "| Experiment | Status | Linear | Hypothesis | Decision | Next idea |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for record in records:
        decision = record.get("decision") or {}
        rows.append(
            "| {experiment_id} | {status} | {linear_issue} | {hypothesis} | {reason} | {next_idea} |".format(
                experiment_id=_md_cell(record.get("experiment_id")),
                status=_md_cell(record.get("status")),
                linear_issue=_md_cell(record.get("linear_issue")),
                hypothesis=_md_cell(record.get("hypothesis")),
                reason=_md_cell(decision.get("reason")),
                next_idea=_md_cell(decision.get("next_idea")),
            )
        )
    return "\n".join(rows)


def _md_cell(value: Any) -> str:
    text = "" if value is None else str(value)
    return text.replace("|", "\\|").replace("\n", " ")


def _experiments_dir(state_dir: Path) -> Path:
    return state_dir / "experiments"


def _paper_intent_from_decision(decision: dict[str, Any]) -> dict[str, Any]:
    action = decision.get("action") or "hold"
    rating = decision.get("rating") or "Hold"
    confidence = str(decision.get("confidence") or "low").lower()
    thesis = str(decision.get("thesis") or "").strip()
    rejection_reasons = []

    if action == "hold":
        rejection_reasons.append("hold_no_action")
    if action in {"reduce", "sell"}:
        rejection_reasons.append("requires_existing_paper_position")
    if confidence == "low" and action in {"buy", "increase"}:
        rejection_reasons.append("low_confidence")
    if action in {"buy", "increase"} and not thesis:
        rejection_reasons.append("missing_thesis")

    return {
        "action": action,
        "rating": rating,
        "confidence": confidence,
        "accepted": not rejection_reasons,
        "rejection_reasons": rejection_reasons,
    }


@app.command()
def status(
    output_dir: Optional[Path] = typer.Option(
        None,
        "--output-dir",
        help="Trading lab state directory. Defaults to TRADINGLAB_STATE_DIR or ~/AgentWorkspaces/trading-lab/state.",
    ),
    profile: Optional[str] = typer.Option(None, "--profile", help="TradingLab profile name."),
) -> None:
    """Return trading-lab artifact counts as JSON."""
    state_dir = _state_dir(output_dir)
    profile = _profile_name(profile)
    config = _profile_config(DEFAULT_CONFIG, profile, state_dir)
    runs_dir = state_dir / "runs"
    proposals_dir = state_dir / "paper-proposals"
    summaries_dir = state_dir / "summaries"

    payload = {
        "schema_version": "0.1",
        "command": "status",
        "state_dir": str(state_dir),
        "profile": profile,
        "runs": _count_json_files(runs_dir),
        "paper_proposals": _count_json_files(proposals_dir),
        "summaries": _count_json_files(summaries_dir),
        "experiments": _count_json_files(_experiments_dir(state_dir) / "records"),
        "artifact_dirs": {
            "runs": str(runs_dir),
            "paper_proposals": str(proposals_dir),
            "summaries": str(summaries_dir),
            "experiments": str(_experiments_dir(state_dir)),
            "research_notes": str(_research_notes_dir(state_dir)),
        },
        "profile_config": {
            "llm_provider": config["llm_provider"],
            "quick_think_llm": config["quick_think_llm"],
            "deep_think_llm": config["deep_think_llm"],
            "results_dir": config["results_dir"],
            "data_cache_dir": config["data_cache_dir"],
            "memory_log_path": config["memory_log_path"],
        },
    }
    _json_out(payload)


@app.command()
def profiles() -> None:
    """List available TradingLab config profiles."""
    _json_out(
        {
            "schema_version": "0.1",
            "command": "profiles",
            "profiles": [profile_payload(name) for name in profile_names()],
        }
    )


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
    profile: Optional[str] = typer.Option(None, "--profile", help="TradingLab profile name."),
    research_note: list[str] = typer.Option(
        [],
        "--research-note",
        help="Reviewed research note ID from state/research-notes. Repeatable.",
    ),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Create artifacts without invoking LLM agents."),
) -> None:
    """Run a TradingAgents analysis and write a Hermes-readable run artifact."""
    selected_analysts = _parse_analysts(analysts)
    state_dir = _state_dir(output_dir)
    run_id = _run_id(ticker, trade_date)
    run_dir = state_dir / "runs" / run_id
    results_dir = run_dir / "tradingagents-results"
    external_research_context, external_research_notes = _load_research_notes(
        research_note, state_dir
    )
    profile = _profile_name(profile)

    config = _profile_config(DEFAULT_CONFIG, profile, state_dir)
    cache_dir = Path(config["data_cache_dir"])
    memory_log_path = Path(config["memory_log_path"])
    config.update(
        {
            "results_dir": str(results_dir),
            "data_cache_dir": str(cache_dir),
            "memory_log_path": str(memory_log_path),
            "max_debate_rounds": research_depth,
            "max_risk_discuss_rounds": research_depth,
            "external_research_context": external_research_context,
            "external_research_notes": external_research_notes,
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
    structured_decision: Optional[dict[str, Any]] = None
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
            structured_decision = final_state.get("structured_decision")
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
        "research_notes": external_research_notes,
        "decision": decision,
        "structured_decision": structured_decision,
        "dry_run": dry_run,
        "error": error,
        "profile": profile,
        "config": {
            "llm_provider": config["llm_provider"],
            "quick_think_llm": config["quick_think_llm"],
            "deep_think_llm": config["deep_think_llm"],
            "research_depth": research_depth,
            "results_dir": config["results_dir"],
            "data_cache_dir": config["data_cache_dir"],
            "memory_log_path": config["memory_log_path"],
        },
        "artifacts": {
            "run_dir": str(run_dir),
            "run_json": str(run_dir / "run.json"),
            "tradingagents_results_dir": str(results_dir),
            "memory_log_path": str(memory_log_path),
            "research_notes_dir": str(_research_notes_dir(state_dir)),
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


@app.command("paper-from-run")
def paper_from_run(
    run_artifact: Path = typer.Argument(..., help="Path to a tradinglab run.json artifact."),
    decision_ledger: Optional[str] = typer.Option(
        None,
        "--decision-ledger",
        help="Optional decision ledger entry ID or path to link from the proposal.",
    ),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
) -> None:
    """Convert a TradingAgents run artifact into a reviewed paper proposal."""
    state_dir = _state_dir(output_dir)
    run_artifact = run_artifact.expanduser().resolve()
    run_payload = _read_json(run_artifact)
    ticker = run_payload.get("ticker")
    trade_date = run_payload.get("trade_date")
    asset_type = run_payload.get("asset_type") or "stock"
    structured_decision = run_payload.get("structured_decision")

    if not ticker or not trade_date:
        raise typer.BadParameter("run artifact must include ticker and trade_date")
    if not isinstance(structured_decision, dict):
        structured_decision = normalize_decision(
            ticker=ticker,
            asset_type=asset_type,
            trade_date=trade_date,
            final_trade_decision=str(run_payload.get("decision") or ""),
            source_ids=[],
        )

    intent = _paper_intent_from_decision(structured_decision)
    proposal_id = f"{_timestamp()}__{safe_ticker_component(ticker)}__from_run"
    proposal_path = state_dir / "paper-proposals" / f"{proposal_id}.json"
    status_value = "proposed" if intent["accepted"] else "rejected"
    payload = {
        "schema_version": "0.1",
        "command": "paper-from-run",
        "proposal_id": proposal_id,
        "status": status_value,
        "ticker": ticker,
        "asset_type": asset_type,
        "trade_date": trade_date,
        "action": intent["action"],
        "rating": intent["rating"],
        "confidence": intent["confidence"],
        "thesis": structured_decision.get("thesis"),
        "risk_rules": {
            "accepted": intent["accepted"],
            "rejection_reasons": intent["rejection_reasons"],
            "paper_only": True,
            "requires_review": True,
        },
        "source": {
            "run_id": run_payload.get("run_id"),
            "run_json": str(run_artifact),
            "decision_ledger": decision_ledger,
            "source_ids": structured_decision.get("source_ids", []),
        },
        "structured_decision": structured_decision,
        "live_trade": False,
        "requires_review": True,
        "artifacts": {
            "proposal_json": str(proposal_path),
        },
    }
    _write_json(proposal_path, payload)
    _json_out(payload)


@app.command("experiment-log")
def experiment_log(
    hypothesis: str = typer.Option(..., "--hypothesis", help="One bounded experiment hypothesis."),
    status_value: str = typer.Option(
        "proposed",
        "--status",
        help="Experiment status: proposed, running, keep, discard, retry, or crash.",
    ),
    linear_issue: Optional[str] = typer.Option(None, "--linear-issue", help="Linked Linear issue, e.g. MON-53."),
    input_source: list[str] = typer.Option(
        [],
        "--input-source",
        help="Research note, source URL, source note ID, or other input reference. Repeatable.",
    ),
    changed_file: list[str] = typer.Option(
        [],
        "--changed-file",
        help="File changed by this experiment. Repeatable.",
    ),
    research_note: list[str] = typer.Option([], "--research-note", help="Linked research note path or ID. Repeatable."),
    strategy_spec: list[str] = typer.Option([], "--strategy-spec", help="Linked strategy spec path or ID. Repeatable."),
    backtest_result: list[str] = typer.Option(
        [],
        "--backtest-result",
        help="Linked backtest result path or ID. Repeatable.",
    ),
    metrics_before: Optional[str] = typer.Option(
        None,
        "--metrics-before",
        help='JSON object of baseline metrics, e.g. \'{"profit_factor":1.1}\'.',
    ),
    metrics_after: Optional[str] = typer.Option(
        None,
        "--metrics-after",
        help='JSON object of result metrics, e.g. \'{"profit_factor":1.3}\'.',
    ),
    decision_reason: str = typer.Option("", "--decision-reason", help="Why this is keep, discard, retry, etc."),
    next_idea: str = typer.Option("", "--next-idea", help="Next bounded experiment idea."),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
) -> None:
    """Append a paper-only autonomous experiment record to the ledger."""
    status_value = status_value.lower()
    if status_value not in VALID_EXPERIMENT_STATUSES:
        raise typer.BadParameter(
            f"unknown status: {status_value}; valid: {', '.join(sorted(VALID_EXPERIMENT_STATUSES))}"
        )

    state_dir = _state_dir(output_dir)
    experiments_dir = _experiments_dir(state_dir)
    experiment_id = _experiment_id(linear_issue)
    record_path = experiments_dir / "records" / f"{experiment_id}.json"
    ledger_path = experiments_dir / "ledger.jsonl"

    payload = {
        "schema_version": "0.1",
        "command": "experiment-log",
        "experiment_id": experiment_id,
        "status": status_value,
        "hypothesis": hypothesis,
        "input_sources": input_source,
        "changed_files": changed_file,
        "metrics": {
            "before": _parse_json_object(metrics_before, "metrics-before"),
            "after": _parse_json_object(metrics_after, "metrics-after"),
        },
        "decision": {
            "outcome": status_value,
            "reason": decision_reason,
            "next_idea": next_idea,
        },
        "links": {
            "linear_issue": linear_issue,
            "research_notes": research_note,
            "strategy_specs": strategy_spec,
            "backtest_results": backtest_result,
        },
        "linear_issue": linear_issue,
        "live_trade": False,
        "requires_review": True,
        "created_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "artifacts": {
            "record_json": str(record_path),
            "ledger_jsonl": str(ledger_path),
        },
    }

    _write_json(record_path, payload)
    _append_jsonl(ledger_path, payload)
    _json_out(payload)


@app.command("experiment-export")
def experiment_export(
    export_format: str = typer.Option("markdown", "--format", help="Export format: markdown or json."),
    output_dir: Optional[Path] = typer.Option(None, "--output-dir", help="Trading lab state directory."),
) -> None:
    """Export experiment ledger records for Hermes reports."""
    export_format = export_format.lower()
    if export_format not in {"markdown", "json"}:
        raise typer.BadParameter("format must be markdown or json")

    state_dir = _state_dir(output_dir)
    experiments_dir = _experiments_dir(state_dir)
    ledger_path = experiments_dir / "ledger.jsonl"
    records = _load_experiment_records(ledger_path)
    counts = _status_counts(records)
    export_id = _timestamp()
    report_dir = experiments_dir / "reports"
    json_path = report_dir / f"{export_id}__experiments.json"
    markdown_path = report_dir / f"{export_id}__experiments.md"

    payload = {
        "schema_version": "0.1",
        "command": "experiment-export",
        "status": "completed",
        "record_count": len(records),
        "status_counts": counts,
        "records": records,
        "artifacts": {
            "ledger_jsonl": str(ledger_path),
            "export_json": str(json_path),
            "export_markdown": str(markdown_path),
        },
    }
    _write_json(json_path, payload)

    markdown = "\n".join(
        [
            "# Trading Experiment Ledger",
            "",
            f"Records: {len(records)}",
            "",
            "## Status Counts",
            "",
            "| Status | Count |",
            "| --- | ---: |",
            *[f"| {status} | {count} |" for status, count in sorted(counts.items())],
            "",
            "## Progress Table",
            "",
            _markdown_table(records),
            "",
        ]
    )
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text(markdown, encoding="utf-8")

    if export_format == "markdown":
        _json_out(
            {
                "schema_version": "0.1",
                "command": "experiment-export",
                "format": "markdown",
                "record_count": len(records),
                "status_counts": counts,
                "artifacts": payload["artifacts"],
            }
        )
    else:
        _json_out(payload)


def _count_json_files(path: Path) -> int:
    if not path.exists():
        return 0
    return sum(1 for item in path.rglob("*.json") if item.is_file())


if __name__ == "__main__":
    app()
