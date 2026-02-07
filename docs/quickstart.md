# Quickstart

Get up and running with **minimal-agent** in under 5 minutes.

## 1. Install

```bash
pip install openai pydantic httpx

# Optional: DuckDuckGo search tool
pip install duckduckgo-search
```

## 2. Set your API key

```bash
# OpenAI
export OPENAI_API_KEY="sk-..."

# Or OpenRouter (just swap the base_url later)
export OPENROUTER_API_KEY="or-..."
```

## 3. Run your first agent

```python
from agent import Agent

agent = Agent(model="gpt-5-nano")
result = agent.run("Explain quantum computing in simple terms")

print(result.final_answer)
```

That's it! The agent will:
1. **Route** — plan how to answer your question
2. **Solve** — generate a draft answer (using tools if available)
3. **Judge** — check the answer quality and loop if needed

## 4. Add tools

```python
from agent import Agent
from tools.web_search import WebSearchTool

agent = Agent(
    model="gpt-5-nano",
    tools=[WebSearchTool()],
)

result = agent.run("What happened in tech news today?")
print(result.final_answer)
```

## 5. Use a profile

```python
from agent import Agent
from profiles.research import research_profile

agent = Agent(
    model="gpt-5-nano",
    profile=research_profile,
)

result = agent.run("Compare Python and Rust for backend development")
print(result.final_answer)
```

## 6. Use OpenRouter instead of OpenAI

```python
from agent import Agent

agent = Agent(
    base_url="https://openrouter.ai/api/v1",
    api_key="or-...",
    model="openai/gpt-5-nano",
)

result = agent.run("Hello!")
```

## 7. Stream output

```python
from agent import Agent

agent = Agent(model="gpt-5-nano")

for event in agent.stream("Write a haiku about coding"):
    if event.type == "draft_delta":
        print(event.text, end="", flush=True)
    elif event.type == "finished":
        print("\n\nDone!")
```

## Next steps

- [Tool authoring guide](tools.md) — make your own tools
- [Profile authoring guide](profiles.md) — create custom profiles
- Check out the `examples/` folder for more code samples
