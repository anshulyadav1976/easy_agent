# AGENTS.md - Guide for AI Coding Assistants

This repository is a minimal agent framework with one public API and a hybrid loop:

`Router (optional) -> Solve -> Judge (optional)`

## Core layout

```text
easy_agent/
  agent.py          # EasyAgent + create/ask + CLI runtime
  loop.py           # Hybrid loop orchestration
  model.py          # Responses API adapter
  profile.py        # Profile model and built-in presets
  tools.py          # Minimal built-in tools + registry
  environment/
    base.py         # Environment protocol
    e2b.py          # E2B-first backend
    local.py        # Local backend for dev/tests
  session.py        # Session artifacts and chat exports
  types.py          # State/result/event contracts
```

All model calls use `AsyncOpenAI.responses.create()`.

## Built-in profiles

Only two built-in profiles are supported:
- `default`
- `coding`

## Built-in tools

Only three built-in tools are included:
- `read_file`
- `edit_file`
- `run_shell`

## Easy API

Primary exports from `easy_agent`:
- `EasyAgent`
- `Profile`
- `create(...)`
- `ask(...)`
- `run_cli(...)`

## CLI

Primary CLI/runtime implementation lives in `easy_agent/agent.py` via `run_cli(...)`.
`examples/easy_api.py` is a thin wrapper that calls `run_cli()`.

It provides:
- clean Router/Solve/Judge terminal sections
- tool-level visibility (args + results)
- structured session artifacts under `.agent-sessions/`
- chat exports on exit
- per-tool elapsed timings + end-of-turn runtime/model summaries

## Tool contract rules

- strict JSON Schema parameters
- `additionalProperties: False`
- tools return dicts
- return `{"error": "..."}` instead of raising
- `run_shell` timeout is clamped for safety
- failed strategy memory prevents repeating identical failing tool calls
- adaptive recovery attempts are bounded by profile (`max_recovery_attempts_per_tool`)

## Runtime safety and observability

- E2B path operations are constrained to configured workspace root
- one-shot automatic retry exists for common tool path/cwd failures
- bounded multi-attempt recovery exists for common tool failures with distinct strategy requirement
- model metrics are captured (`model_calls`, latency, token usage when available)
- artifacts are schema-validated on write for key JSON files

## Do not

- Do not switch away from the Responses API
- Do not add broad, overlapping tool categories by default
- Do not weaken sandbox/workspace safety checks without reason
