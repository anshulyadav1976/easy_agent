# minimal-agent

A minimal-but-powerful agent framework designed for **vibe-coding teams**: predictable, debuggable, and extendable without requiring users to understand complex agent libraries.

## Features

- **One-file core** — `agent.py` runs a robust 3-node loop (Router → Solve → Judge)
- **OpenAI Responses API** — uses the latest recommended API with built-in web search, function calling, and structured outputs
- **Tool-friendly** — drop tools into `tools/` following a tiny interface
- **Profiles** — pre-built configs for research, support, coding, and more
- **Plug-and-play providers** — works with OpenAI, OpenRouter (base_url swap), and any OpenAI-compatible endpoint
- **Async-first** — async core with sync wrappers for convenience
- **Streaming** — stream events as the agent thinks, calls tools, and writes
- **Observability** — execution trace, work log, plan checkboxes, and tool call tracking

## Quick start

```bash
pip install openai pydantic httpx
export OPENAI_API_KEY="sk-..."
```

```python
from agent import Agent

agent = Agent(model="gpt-4o")
result = agent.run("What are the benefits of TypeScript over JavaScript?")
print(result.final_answer)
```

## With tools

```python
from agent import Agent
from tools.web_search import WebSearchTool

agent = Agent(model="gpt-4o", tools=[WebSearchTool()])
result = agent.run("What happened in AI this week?")
```

## With profiles

```python
from agent import Agent
from profiles import research_profile

agent = Agent(model="gpt-4o", profile=research_profile)
result = agent.run("Compare React and Vue.js in 2026")
```

## With OpenRouter

```python
from agent import Agent

agent = Agent(
    base_url="https://openrouter.ai/api/v1",
    api_key="or-...",
    model="anthropic/claude-sonnet-4",
)
result = agent.run("Hello!")
```

## Streaming

```python
from agent import Agent

agent = Agent(model="gpt-5-nano")
for event in agent.stream("Write a poem about Python"):
    if event.type == "draft_delta":
        print(event.text, end="", flush=True)
print()
```

## How it works

```
User Input
    │
    ▼
┌─────────────────────┐
│  (1) Router/Planner  │  ← classifies intent, sets budgets, writes plan
└──────────┬──────────┘
           ▼
┌─────────────────────┐
│  (2) Solve/Execute   │  ← follows plan, calls tools, writes draft
└──────────┬──────────┘
           ▼
┌─────────────────────┐
│  (3) Judge/Gatekeeper│  ← rubric check → FINISH or LOOP
└──────┬─────┬────────┘
       │     │
       ▼     └──→ LOOP back to Router or Solve
    OUTPUT
```

Each node uses the **OpenAI Responses API** with:
- **Router**: structured output (JSON schema) for plan generation
- **Solve**: function calling for tool usage + text generation for the draft
- **Judge**: structured output (JSON schema) for the verdict

## Project structure

```
minimal-agent/
  agent.py              # One-file core (public API)
  tools/
    base.py             # Tool interface + registry
    web_search.py       # DuckDuckGo search (free)
    http_request.py     # HTTP GET/POST
    read_file.py        # Local file reader
  profiles/
    default.py          # General purpose
    research.py         # Retrieval-first + web search
    support.py          # Customer support
    coding.py           # Programming tasks
  examples/
    hello_world.py
    custom_tool.py
    custom_profile.py
  docs/
    quickstart.md
    tools.md
    profiles.md
```

## Documentation

- [Quickstart](docs/quickstart.md) — get running in 5 minutes
- [Tool authoring](docs/tools.md) — create your own tools
- [Profile authoring](docs/profiles.md) — customize agent behaviour

## Requirements

- Python 3.11+
- `openai` >= 1.60.0
- `pydantic` >= 2.0.0
- `httpx` >= 0.27.0
- `duckduckgo-search` >= 7.0.0 (optional, for web search tool)

## License

MIT
