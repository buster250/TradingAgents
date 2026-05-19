import pytest

from tradingagents.graph.decision_schema import normalize_decision


pytestmark = [pytest.mark.unit, pytest.mark.fork]


def _decision_markdown(rating: str) -> str:
    return f"""**Rating**: {rating}

**Executive Summary**: Summary for {rating}.

**Investment Thesis**: Thesis for {rating}.

**Confidence**: High

**Time Horizon**: 2-4 weeks

**Risks**:
- Risk one
- Risk two

**Invalidation**: Break below support.

**Suggested Entry**: Above prior high.

**Suggested Exit**: At price target.

**Suggested Stop**: Below support.
"""


def test_normalizes_buy_decision():
    payload = normalize_decision(
        ticker="NVDA",
        asset_type="stock",
        trade_date="2026-05-19",
        final_trade_decision=_decision_markdown("Buy"),
        source_ids=["note_001"],
    )

    assert payload["rating"] == "Buy"
    assert payload["action"] == "buy"
    assert payload["confidence"] == "high"
    assert payload["horizon"] == "2-4 weeks"
    assert payload["thesis"] == "Thesis for Buy."
    assert payload["risks"] == ["Risk one", "Risk two"]
    assert payload["invalidation"] == "Break below support."
    assert payload["suggested_entry"] == "Above prior high."
    assert payload["suggested_exit"] == "At price target."
    assert payload["suggested_stop"] == "Below support."
    assert payload["source_ids"] == ["note_001"]
    assert payload["human_report"].startswith("**Rating**: Buy")
    assert payload["fallback_used"] is False


def test_normalizes_overweight_decision():
    payload = normalize_decision(
        ticker="QQQ",
        asset_type="stock",
        trade_date="2026-05-19",
        final_trade_decision=_decision_markdown("Overweight"),
    )

    assert payload["rating"] == "Overweight"
    assert payload["action"] == "increase"


def test_normalizes_hold_decision():
    payload = normalize_decision(
        ticker="SPY",
        asset_type="stock",
        trade_date="2026-05-19",
        final_trade_decision=_decision_markdown("Hold"),
    )

    assert payload["rating"] == "Hold"
    assert payload["action"] == "hold"


def test_normalizes_underweight_decision():
    payload = normalize_decision(
        ticker="TSLA",
        asset_type="stock",
        trade_date="2026-05-19",
        final_trade_decision=_decision_markdown("Underweight"),
    )

    assert payload["rating"] == "Underweight"
    assert payload["action"] == "reduce"


def test_normalizes_sell_decision():
    payload = normalize_decision(
        ticker="AAPL",
        asset_type="stock",
        trade_date="2026-05-19",
        final_trade_decision=_decision_markdown("Sell"),
    )

    assert payload["rating"] == "Sell"
    assert payload["action"] == "sell"


def test_fallback_plain_prose_preserves_report_and_defaults_to_hold():
    payload = normalize_decision(
        ticker="MSFT",
        asset_type="stock",
        trade_date="2026-05-19",
        final_trade_decision="No clear directional recommendation.",
    )

    assert payload["rating"] == "Hold"
    assert payload["action"] == "hold"
    assert payload["confidence"] == "low"
    assert payload["thesis"] == "No clear directional recommendation."
    assert payload["fallback_used"] is True
