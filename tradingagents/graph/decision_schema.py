"""Canonical decision schema for downstream ledgers and paper workflows."""

from __future__ import annotations

import re
from typing import Any, Optional

from tradingagents.agents.utils.rating import parse_rating


ACTION_BY_RATING = {
    "Buy": "buy",
    "Overweight": "increase",
    "Hold": "hold",
    "Underweight": "reduce",
    "Sell": "sell",
}


def normalize_decision(
    *,
    ticker: str,
    asset_type: str,
    trade_date: str,
    final_trade_decision: str,
    source_ids: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Map Portfolio Manager markdown or fallback prose into stable JSON."""
    text = final_trade_decision or ""
    rating = parse_rating(text)
    return {
        "schema_version": "0.1",
        "ticker": ticker,
        "asset_type": asset_type,
        "trade_date": str(trade_date),
        "action": ACTION_BY_RATING.get(rating, "hold"),
        "rating": rating,
        "confidence": _confidence(text, rating),
        "horizon": _first_section(text, ["Time Horizon", "Horizon"]),
        "thesis": _first_section(text, ["Investment Thesis", "Thesis", "Executive Summary"]) or text.strip(),
        "risks": _split_items(_first_section(text, ["Risks", "Key Risks", "Risk"])),
        "invalidation": _first_section(text, ["Invalidation", "Invalidation Criteria"]),
        "suggested_entry": _first_section(text, ["Suggested Entry", "Entry", "Entry Price"]),
        "suggested_exit": _first_section(text, ["Suggested Exit", "Exit", "Price Target"]),
        "suggested_stop": _first_section(text, ["Suggested Stop", "Stop", "Stop Loss"]),
        "source_ids": source_ids or [],
        "human_report": text,
        "fallback_used": not _has_rating_label(text),
    }


def _has_rating_label(text: str) -> bool:
    return re.search(r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?rating(?:\*\*)?\s*[:\-]", text) is not None


def _confidence(text: str, rating: str) -> str:
    explicit = _first_section(text, ["Confidence", "Conviction"])
    if explicit:
        lowered = explicit.lower()
        if "high" in lowered:
            return "high"
        if "low" in lowered:
            return "low"
        if "medium" in lowered or "moderate" in lowered:
            return "medium"
    if rating in {"Buy", "Sell"}:
        return "medium"
    if rating in {"Overweight", "Underweight"}:
        return "medium"
    return "low"


def _first_section(text: str, headings: list[str]) -> Optional[str]:
    sections = _sections(text)
    for heading in headings:
        value = sections.get(_norm_heading(heading))
        if value:
            return value
    return None


def _sections(text: str) -> dict[str, str]:
    matches = list(
        re.finditer(
            r"(?im)^\s*(?:[-*]\s*)?(?:\*\*)?(?P<head>[A-Za-z][A-Za-z /_-]{1,50})(?:\*\*)?\s*[:\-]\s*(?P<body>.*)$",
            text,
        )
    )
    sections: dict[str, str] = {}
    for index, match in enumerate(matches):
        heading = _norm_heading(match.group("head"))
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        inline_body = match.group("body").strip()
        following_body = text[start:end].strip()
        body = "\n".join(part for part in [inline_body, following_body] if part).strip()
        if body:
            sections[heading] = body
    return sections


def _norm_heading(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip().lower())


def _split_items(value: Optional[str]) -> list[str]:
    if not value:
        return []
    lines = [line.strip(" -*\t") for line in value.splitlines()]
    items = [line for line in lines if line]
    if len(items) > 1:
        return items
    return [item.strip() for item in re.split(r";|\n", value) if item.strip()]
