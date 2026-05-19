# Roy TradingAgents Fork Workflow

This document records how Roy's TradingAgents fork is used by the Trading Bot
Agent project.

Linear issue: MON-36

## Repository Identity

| Item | Value |
| --- | --- |
| Local path | `/Users/roy/Documents/TradingAgents` |
| Roy fork | `https://github.com/buster250/TradingAgents` |
| Upstream repo | `https://github.com/TauricResearch/TradingAgents` |
| Default branch | `main` |
| Project role | Trading analysis engine and first home for the `tradinglab` wrapper |

As of 2026-05-19, `origin/main` and `upstream/main` are even at:

```text
61522e1 fix(llm): skip Anthropic effort kwarg on non-supporting models (#831)
```

## Remote Policy

The fork should use:

```text
origin   https://github.com/buster250/TradingAgents.git
upstream https://github.com/TauricResearch/TradingAgents.git
```

`origin` is used for Roy-owned branches and pushes.

`upstream` is fetch-only locally. Its push URL should remain disabled:

```zsh
git remote set-url --push upstream DISABLED
```

Verify remotes with:

```zsh
git remote -v
```

## Upstream Sync Check

Before starting new implementation work:

```zsh
cd "/Users/roy/Documents/TradingAgents"
git fetch --all --tags
git rev-list --left-right --count origin/main...upstream/main
git log -1 --format='%h %cd %s' --date=short origin/main
git log -1 --format='%h %cd %s' --date=short upstream/main
```

Interpretation:

- `0 0`: Roy's fork is even with upstream.
- `0 N`: Roy's fork is behind upstream by `N` commits.
- `N 0`: Roy's fork has Roy-specific commits not in upstream.
- `A B`: both sides have diverged and need review before merging.

If Roy's `main` is only behind upstream:

```zsh
git switch main
git merge --ff-only upstream/main
git push origin main
```

If there are Roy-specific commits on `main`, do not blindly merge. Create a
review issue and inspect the diff first.

## Branch Naming

Use one branch per Linear issue.

Suggested prefixes:

```text
codex/mon-ISSUE-short-name
claude/mon-ISSUE-short-name
gemini/mon-ISSUE-short-name
```

Examples:

```text
codex/mon-37-tradingagents-smoke-test
codex/mon-38-tradinglab-cli
claude/mon-40-structured-decision-schema
gemini/mon-39-research-note-injection
```

## Ownership Boundaries

This repo owns:

- TradingAgents configuration profiles for Roy's lab.
- The first `tradinglab` CLI wrapper.
- Structured decision normalization.
- External research-note injection into TradingAgents runs.
- Paper-trade proposal hooks that convert final decisions into trade intents.
- Tests for Roy-specific behavior.

This repo should not own:

- HermesClaw dashboard, Telegram, or general agent routing code.
- Raw runtime ledgers, transcripts, broker exports, or account data.
- Autoresearch GPU training experiments.
- Live broker execution without a later explicit readiness issue.

## Runtime Data

Default upstream TradingAgents runtime data may live under:

```text
~/.tradingagents
```

Roy-specific trading lab runtime data should live under:

```text
/Users/roy/AgentWorkspaces/trading-lab/state
```

Generated runtime data must not be committed unless it is a tiny sanitized
fixture intentionally added for tests.

## First Customization Sequence

Recommended order for this fork:

1. MON-37: create local setup and smoke-test workflow.
2. MON-38: add the `tradinglab` CLI wrapper.
3. MON-41: create Roy-specific configuration profiles.
4. MON-39: add external research-note injection.
5. MON-40: standardize structured decision output.
6. MON-42: connect final decisions to paper-trade proposal engine.
7. MON-43: add regression tests for fork-specific behavior.
8. MON-44: gate nonessential network calls.
9. MON-45: formalize release and upstream-merge policy.

## Checkpoint Discipline

Every issue should finish with:

- branch pushed to `origin`,
- Linear comment with branch, commit, files changed, and verification,
- tests or smoke command recorded,
- note of any residual risk.

For larger changes, prefer several small branches over one long-running branch.
