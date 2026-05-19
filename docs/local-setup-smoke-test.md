# Local Setup And Smoke Test

This document records the local setup workflow for Roy's TradingAgents fork.

Linear issue: MON-37

## Local Environment Decision

Use a repo-local virtual environment with Homebrew Python 3.13.

Reason:

- The project requires Python `>=3.10`.
- The macOS system `python3` currently reports Python `3.9.6`.
- `uv` is not currently on PATH on this machine.
- `/opt/homebrew/bin/python3.13` is available and satisfies the project
  requirement.
- A repo-local `.venv` keeps TradingAgents dependencies out of HermesClaw and
  other repos.

## Setup Commands

From the host:

```zsh
cd "/Users/roy/Documents/TradingAgents"
/opt/homebrew/bin/python3.13 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e . pytest
```

Do not commit `.venv`.

## Test Command

Run the local test suite with:

```zsh
cd "/Users/roy/Documents/TradingAgents"
.venv/bin/python -m pytest -q
```

Current result on 2026-05-19:

```text
231 passed, 1 skipped, 8 warnings, 75 subtests passed in 12.11s
```

The skipped test was:

```text
tests/test_deepseek_reasoning.py:210
DEEPSEEK_API_KEY not set (or placeholder); skipping live API call
```

Warnings observed:

- One `SyntaxWarning` in `cli/utils.py` for an invalid escape sequence in a
  string containing backticks.
- Several expected `RuntimeWarning`s from tests that intentionally validate
  unknown Anthropic model behavior.

## No-Credential Smoke Test

Use this fast smoke check before making fork-specific changes:

```zsh
cd "/Users/roy/Documents/TradingAgents"
.venv/bin/python -m pytest -q \
  tests/test_signal_processing.py \
  tests/test_structured_agents.py \
  tests/test_model_validation.py \
  tests/test_ticker_symbol_handling.py
```

This checks structured decision parsing, schema rendering, model validation,
and ticker handling without real LLM calls.

## Optional Provider Smoke Test

The repo includes `scripts/smoke_structured_output.py` for a low-surface real
LLM provider smoke test. It exercises the Research Manager, Trader, Portfolio
Manager, and SignalProcessor without running the full `propagate()` workflow.

Examples:

```zsh
OPENAI_API_KEY=... .venv/bin/python scripts/smoke_structured_output.py openai
GOOGLE_API_KEY=... .venv/bin/python scripts/smoke_structured_output.py google
ANTHROPIC_API_KEY=... .venv/bin/python scripts/smoke_structured_output.py anthropic
DEEPSEEK_API_KEY=... .venv/bin/python scripts/smoke_structured_output.py deepseek
```

Use this only when intentional provider spend is acceptable.

## Required And Optional API Keys

The unit tests run without real API keys because test fixtures provide
placeholders and skip live calls.

For real runs, configure only the providers you intend to use:

| Provider | Environment variable |
| --- | --- |
| OpenAI / OpenAI-compatible defaults | `OPENAI_API_KEY` |
| Google Gemini | `GOOGLE_API_KEY` |
| Anthropic | `ANTHROPIC_API_KEY` |
| DeepSeek | `DEEPSEEK_API_KEY` |
| Alpha Vantage market data | `ALPHA_VANTAGE_API_KEY` |

Do not commit `.env`, shell history with secrets, or copied credentials.

## First Implementation Gate

Before starting any TradingAgents fork implementation issue, run:

```zsh
cd "/Users/roy/Documents/TradingAgents"
git fetch --all --tags
git rev-list --left-right --count origin/main...upstream/main
.venv/bin/python -m pytest -q
```

If the fork has diverged from upstream or the tests fail, update the relevant
Linear issue before making code changes.
