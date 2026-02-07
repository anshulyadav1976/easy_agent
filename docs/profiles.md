# Profile Authoring Guide

How to create custom profiles for **minimal-agent**.

## What is a profile?

A profile is a configuration object that shapes how the agent behaves. It controls:

- **Mode** — fast, accurate, safe, or sandbox
- **Budgets** — max loops, tool calls, and runtime
- **Instructions** — system prompts for each node (Router, Solve, Judge)
- **Tool policy** — which tools are allowed
- **Formatting** — how the answer should be structured

## Built-in profiles

| Profile | File | Mode | Loops | Tools | Style |
|---------|------|------|-------|-------|-------|
| `default` | `profiles/default.py` | accurate | 3 | all | bullets |
| `research` | `profiles/research.py` | accurate | 5 | all + web search | prose |
| `support` | `profiles/support.py` | safe | 2 | all | bullets |
| `coding` | `profiles/coding.py` | accurate | 4 | all | prose |

## Creating a custom profile

### 1. Copy an existing profile

```bash
cp profiles/default.py profiles/my_profile.py
```

### 2. Edit the Profile

```python
from agent import Profile, Mode

my_profile = Profile(
    name="my_profile",
    mode=Mode.FAST,
    max_loops=2,
    max_tool_calls=5,
    max_runtime_s=60,
    confidence_threshold=0.6,
    formatting_style="bullets",

    router_instructions="...",
    solve_instructions="...",
    judge_instructions="...",

    allowed_tools=["web_search"],  # or ["*"] for all
    use_native_web_search=False,
)
```

### 3. Use it

```python
from agent import Agent
from profiles.my_profile import my_profile

agent = Agent(model="gpt-4o", profile=my_profile)
result = agent.run("Your query here")
```

## Profile fields reference

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `name` | str | "default" | Human-readable profile name |
| `mode` | Mode | ACCURATE | Operating mode |
| `max_loops` | int | 3 | Maximum Router→Solve→Judge iterations |
| `max_tool_calls` | int | 10 | Maximum tool calls per run |
| `max_runtime_s` | int | 120 | Maximum wall-clock seconds |
| `confidence_threshold` | float | 0.7 | Minimum confidence for FINISH |
| `router_instructions` | str | "" | System prompt for the Router node |
| `solve_instructions` | str | "" | System prompt for the Solve node |
| `judge_instructions` | str | "" | System prompt for the Judge node |
| `allowed_tools` | list | ["*"] | Which tools the agent can use |
| `use_native_web_search` | bool | False | Add OpenAI's web_search_preview tool |
| `formatting_style` | str | "bullets" | Answer format: bullets, json, or prose |

## Writing good instructions

- **Be specific** — tell the node exactly what to do and what not to do.
- **Set expectations** — mention the user persona (e.g. "the user is a developer").
- **Define output format** — the Router and Judge output JSON; remind them.
- **Keep it concise** — long prompts cost tokens and can confuse the model.

## Tips

- Start by copying the `default` profile and tweaking one thing at a time.
- The Judge's `confidence_threshold` has a big impact — lower it for faster responses, raise it for higher quality.
- Use `allowed_tools` to restrict which tools are available (security).
- Set `use_native_web_search=True` for research-heavy profiles.
