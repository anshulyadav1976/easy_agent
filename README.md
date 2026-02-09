# easy_agent

A minimal coding agent framework with one public agent API and a hybrid loop:

`Router (optional) -> Solve -> Judge (optional)`

Defaults are pragmatic:
- 3 built-in tools: `read_file`, `edit_file`, `run_shell`
- E2B-first environment backend (with local fallback for dev/tests)
- Built-in CLI observability and session artifacts
- Runtime guardrails: shell timeout clamping, workspace path restrictions, and bounded adaptive recovery for common tool failures
- Adaptive recovery: bounded multi-attempt retries with failed-strategy memory to avoid repeating the same broken tactic
- Session observability: per-tool elapsed time, model-call/token/latency metrics, compact event logs

## Install

```bash
pip install openai pydantic httpx
```

Optional for E2B runtime:

```bash
pip install e2b
```

## Quick start

```python
from easy_agent import ask

result = ask(
    "Find one bug in this repo and suggest a fix.",
    profile="coding",
    environment_backend="local",
)
print(result.final_answer)
```

## CLI

```bash
python examples/easy_api.py --profile default --environment local
```

CLI features:
- Router/Solve/Judge terminal sections
- tool call args + result summaries
- per-tool elapsed timing and end-of-turn runtime summary (tool failures, model metrics, sandbox id)
- per-session artifacts under `.agent-sessions/YYYY-MM-DD/run-HHMMSS-<profile>/`
- chat exports on exit

## Public API

```python
from easy_agent import EasyAgent, Profile, create, ask, run_cli
```

## Project layout

```text
easy_agent/
  __init__.py
  agent.py
  profile.py
  types.py
  model.py
  loop.py
  tools.py
  session.py
  environment/
    base.py
    e2b.py
    local.py
```

## Current status

- Core architecture migrated to modular `easy_agent/` package.
- E2B adapter validated with live smoke tests and verbose logs.
- Artifact writing now includes schema validation for key JSON outputs.
- Bounded adaptive recovery is enabled (no infinite retries): retry attempts are profile-configurable.
- Test suite includes local runtime checks, hybrid loop smoke tests, adaptive recovery tests, and E2B adapter tests (live test gated by `E2B_API_KEY`).

## License

MIT




