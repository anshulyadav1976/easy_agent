"""Tool interface and registry for the minimal-agent framework.

Every tool is a subclass of ``Tool`` with three class-level attributes
(``name``, ``description``, ``parameters``) and one async method (``run``).
The ``ToolRegistry`` collects tools so the agent can discover them at runtime.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Tool(ABC):
    """Base class for all agent tools.

    Subclass this, set the three class attributes, and implement ``run()``.

    Example::

        class MyTool(Tool):
            name = "my_tool"
            description = "Does something useful."
            parameters = {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "The query"}
                },
                "required": ["query"],
                "additionalProperties": False,
            }

            async def run(self, **kwargs) -> dict[str, Any]:
                return {"result": kwargs["query"].upper()}
    """

    name: str
    description: str
    parameters: dict  # JSON Schema describing the function inputs

    @abstractmethod
    async def run(self, **kwargs: Any) -> dict[str, Any]:
        """Execute the tool and return a result dict."""
        ...

    def to_responses_tool(self) -> dict:
        """Convert to the Responses API *function* tool format.

        The Responses API uses a flat structure (no nested ``function`` key)::

            {"type": "function", "name": "...", "parameters": {...}}
        """
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "strict": True,
        }


class ToolRegistry:
    """Holds registered tools and converts them to API-ready definitions."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        """Register a tool instance by its ``name``."""
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        """Look up a tool by name.  Returns ``None`` if not found."""
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        """Return all registered tool instances."""
        return list(self._tools.values())

    def to_responses_tools(
        self, allowed: list[str] | None = None
    ) -> list[dict]:
        """Return Responses API tool definitions, optionally filtered.

        Pass ``allowed=["*"]`` (the default in profiles) to include all tools.
        Pass a list of tool names to restrict the set.
        """
        tools = self._tools.values()
        if allowed and "*" not in allowed:
            tools = [t for t in tools if t.name in allowed]
        return [t.to_responses_tool() for t in tools]
