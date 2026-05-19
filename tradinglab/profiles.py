"""Roy-specific TradingLab config profiles.

Profiles are tracked defaults only. They do not contain secrets and they keep
all generated artifacts under the TradingLab state directory.
"""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any


PROFILE_ENV_VARS = {
    "openai": ["OPENAI_API_KEY"],
    "google": ["GOOGLE_API_KEY"],
}


PROFILES: dict[str, dict[str, Any]] = {
    "local-smoke": {
        "description": "Low-cost smoke profile for dry-runs and quick local validation.",
        "config": {
            "llm_provider": "openai",
            "quick_think_llm": "gpt-5.4-mini",
            "deep_think_llm": "gpt-5.4-mini",
            "max_debate_rounds": 1,
            "max_risk_discuss_rounds": 1,
            "checkpoint_enabled": False,
        },
    },
    "paper-research": {
        "description": "Default paper-first research run profile.",
        "config": {
            "llm_provider": "openai",
            "quick_think_llm": "gpt-5.4-mini",
            "deep_think_llm": "gpt-5.4",
            "max_debate_rounds": 1,
            "max_risk_discuss_rounds": 1,
            "checkpoint_enabled": True,
        },
    },
    "youtube-enhanced": {
        "description": "Paper research profile intended for reviewed external research notes.",
        "config": {
            "llm_provider": "google",
            "quick_think_llm": "gemini-2.5-flash",
            "deep_think_llm": "gemini-2.5-pro",
            "max_debate_rounds": 1,
            "max_risk_discuss_rounds": 1,
            "checkpoint_enabled": True,
        },
    },
    "hermes-scheduled": {
        "description": "Conservative scheduled profile for Hermes-triggered paper runs.",
        "config": {
            "llm_provider": "openai",
            "quick_think_llm": "gpt-5.4-mini",
            "deep_think_llm": "gpt-5.4-mini",
            "max_debate_rounds": 1,
            "max_risk_discuss_rounds": 1,
            "checkpoint_enabled": True,
        },
    },
}


def profile_names() -> list[str]:
    return sorted(PROFILES)


def profile_payload(name: str) -> dict[str, Any]:
    if name not in PROFILES:
        raise KeyError(name)
    payload = deepcopy(PROFILES[name])
    provider = payload["config"]["llm_provider"]
    payload["name"] = name
    payload["required_env_vars"] = PROFILE_ENV_VARS.get(provider, [])
    return payload


def apply_profile(config: dict[str, Any], name: str, state_dir: Path) -> dict[str, Any]:
    payload = profile_payload(name)
    merged = config.copy()
    merged.update(payload["config"])
    profile_state = state_dir / "profiles" / name
    merged.update(
        {
            "results_dir": str(profile_state / "results"),
            "data_cache_dir": str(profile_state / "cache"),
            "memory_log_path": str(profile_state / "memory" / "trading_memory.md"),
            "tradinglab_profile": name,
        }
    )
    return merged
