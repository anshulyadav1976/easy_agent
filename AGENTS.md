# AGENTS.md — Guide for AI Coding Assistants

This file helps AI coding assistants (Cursor, Copilot, Codex, etc.) understand
how to work with this codebase effectively.

## What this project is

A minimal agent framework with a 3-node loop: **Router → Solve → Judge**.
The core lives in `agent.py`.  Tools go in `tools/`.  Profiles go in `profiles/`.

## Architecture at a glance

```
agent.py          ← Agent class, Pydantic models, the 3-node loop
tools/base.py     ← Tool ABC + ToolRegistry
tools/*.py        ← Individual tool implementations
profiles/*.py     ← Profile configs (instructions + budgets)
```

All LLM calls go through the **OpenAI Responses API** (`client.responses.create`).

## Key patterns

### Adding a new tool

1. Create `tools/my_tool.py`
2. Subclass `Tool` from `tools.base`
3. Set `name`, `description`, `parameters` (JSON Schema, strict-mode compatible)
4. Implement `async def run(self, **kwargs) -> dict`
5. Register with the agent: `Agent(tools=[MyTool()])`

Example skeleton:

```python
from typing import Any
from tools.base import Tool

class MyTool(Tool):
    name = "my_tool"
    description = "What it does in one line."
    parameters = {
        "type": "object",
        "properties": {
            "arg1": {"type": "string", "description": "..."},
        },
        "required": ["arg1"],
        "additionalProperties": False,
    }

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        return {"result": kwargs["arg1"]}
```

### Adding a new profile

1. Create `profiles/my_profile.py`
2. Import `Profile` and `Mode` from `agent`
3. Instantiate a `Profile` with custom instructions and budgets
4. Use it: `Agent(profile=my_profile)`

Copy `profiles/default.py` as a starting point.

### Key classes in agent.py

| Class | Purpose |
|-------|---------|
| `Agent` | Main entry point — `.run()`, `.arun()`, `.stream()`, `.astream()` |
| `Profile` | Config — mode, budgets, node instructions, tool policy |
| `AgentState` | Shared state across all 3 nodes |
| `AgentResult` | Final output — `final_answer`, `state`, `trace` |
| `Tool` | Abstract base for tools (re-exported from `tools.base`) |
| `ToolRegistry` | Collects tools, converts to API format |

### The 3-node loop

1. **Router** (`_route`) — LLM call with structured output → produces plan, mode, budgets
2. **Solve** (`_solve`) — LLM call with function calling → executes tools, writes draft
3. **Judge** (`_judge`) — LLM call with structured output → FINISH or LOOP

### LLM calls

All calls use `AsyncOpenAI.responses.create()`:
- Router & Judge: `text.format` with `json_schema` for structured output
- Solve: `tools` parameter for function calling + `max_tool_calls` for budgets

### Provider switching

Change `base_url` and `api_key` in the Agent constructor:
- OpenAI: default (no base_url needed)
- OpenRouter: `base_url="https://openrouter.ai/api/v1"`
- Ollama: `base_url="http://localhost:11434/v1"`

## Important conventions

- **Tool parameters must use strict JSON Schema**: `additionalProperties: False`, all fields in `required`
- **Tools return dicts**, never raise exceptions (return `{"error": "..."}` instead)
- **Profiles use empty string** for default instructions — the Agent falls back to built-in defaults
- **State is a Pydantic model** — use `.model_dump()` for serialization
- **Imports**: tools import from `tools.base`, profiles import from `agent`

## Debugging

- Check `result.trace` — list of `TraceEvent` snapshots at each node
- Check `result.state.work_log` — bullet-point audit trail
- Check `result.state.evidence` — all tool outputs
- Check `result.state.plan_md` — the plan with checkboxes
- Check `result.state.loop_count` / `tool_calls_used` — budget consumption

## Do NOT

- Do not modify `agent.py` structure without understanding the 3-node loop
- Do not add dependencies without updating `pyproject.toml`
- Do not use `chat.completions.create` — we use the Responses API exclusively
- Do not skip `additionalProperties: False` in tool parameter schemas
