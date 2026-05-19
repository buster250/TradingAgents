# TradingLab Profiles

Linear issue: MON-41

TradingLab profiles are tracked, secret-free defaults for Roy's paper-first
TradingAgents workflows. They select provider/model defaults and isolate
generated state under the TradingLab workspace.

List profiles:

```sh
tradinglab profiles
```

Use a profile:

```sh
tradinglab status --profile local-smoke
tradinglab run SPY --profile paper-research --dry-run
```

You can also set:

```sh
export TRADINGLAB_PROFILE=local-smoke
```

## Profiles

| Profile | Purpose | Provider | Required env vars |
| --- | --- | --- | --- |
| `local-smoke` | Low-cost dry-runs and quick local validation | OpenAI | `OPENAI_API_KEY` for non-dry runs |
| `paper-research` | Default paper-first research runs | OpenAI | `OPENAI_API_KEY` |
| `youtube-enhanced` | Runs with reviewed YouTube/Gemini/Jem notes | Google | `GOOGLE_API_KEY` |
| `hermes-scheduled` | Conservative Hermes-triggered scheduled runs | OpenAI | `OPENAI_API_KEY` |

No keys or secrets are stored in tracked files. Environment variables are
documented only so operators know which provider credentials are needed before
non-dry runs.

## State Isolation

The default state root is:

```text
~/AgentWorkspaces/trading-lab/state
```

Profile cache and memory paths live under:

```text
~/AgentWorkspaces/trading-lab/state/profiles/<profile>/
```

Run results still live inside the run artifact bundle:

```text
~/AgentWorkspaces/trading-lab/state/runs/<run_id>/tradingagents-results/
```

This keeps trading lab state separate from generic Hermes state and avoids
committing runtime artifacts, raw notes, provider secrets, or broker data.

## Safety

Profiles do not enable live trading, broker routing, or credential loading.
They only configure paper/research defaults for TradingAgents and Hermes-facing
CLI commands.
