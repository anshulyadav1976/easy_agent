# Tool Authoring Guide

How to create custom tools for **minimal-agent**.

## The Tool contract

Every tool is a Python class that:
1. Subclasses `Tool` from `tools.base`
2. Sets three class attributes: `name`, `description`, `parameters`
3. Implements one async method: `run(**kwargs) -> dict`

That's it.

## Step-by-step

### 1. Create a new file in `tools/`

```
tools/
  my_tool.py    ← your new tool
```

### 2. Write the tool class

```python
from typing import Any
from tools.base import Tool


class MyTool(Tool):
    name = "my_tool"
    description = "A one-line description of what this tool does."
    parameters = {
        "type": "object",
        "properties": {
            "input_field": {
                "type": "string",
                "description": "What this field is for.",
            },
        },
        "required": ["input_field"],
        "additionalProperties": False,
    }

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        value = kwargs["input_field"]
        # ... your logic here ...
        return {"result": value.upper()}
```

### 3. Register it with the agent

```python
from agent import Agent
from tools.my_tool import MyTool

agent = Agent(model="gpt-4o", tools=[MyTool()])
```

Or add it later with the builder:

```python
agent = Agent(model="gpt-4o").with_tools([MyTool()])
```

## Parameters schema

The `parameters` dict is a **JSON Schema** that tells the LLM what arguments your tool accepts. Rules for strict mode:

- Must be `"type": "object"` at the top level
- All properties must be listed in `"required"`
- Must include `"additionalProperties": False`
- Use `"type": ["string", "null"]` for optional fields

## Tips

- **Keep tools focused** — one tool, one responsibility.
- **Return dicts** — the agent serializes them to JSON for the LLM.
- **Handle errors gracefully** — return `{"error": "message"}` instead of raising.
- **Use lazy imports** — import heavy libraries inside `run()` so the tool doesn't slow down startup.
- **Document well** — the `description` is shown to the LLM, so make it clear.

## Built-in tools

| Tool | File | Description |
|------|------|-------------|
| `web_search` | `tools/web_search.py` | DuckDuckGo search (free, no API key) |
| `http_request` | `tools/http_request.py` | HTTP GET/POST requests |
| `read_file` | `tools/read_file.py` | Read local files |

## Alternative: Native web search

Instead of the DuckDuckGo tool, you can use built-in web search from your LLM provider:

- **OpenAI**: Set `use_native_web_search=True` in your Profile — this adds `{"type": "web_search_preview"}` to the tools list automatically.
- **OpenRouter**: Use the `:online` model suffix: `model="openai/gpt-4o:online"`.
