from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from easy_agent.environment.base import Environment

_DEFAULT_TIMEOUT_S = 60
_MAX_TIMEOUT_S = 600

class Tool(ABC):
    name: str
    description: str
    parameters: dict

    @abstractmethod
    async def run(self, **kwargs: Any) -> dict[str, Any]:
        ...

    def to_responses_tool(self) -> dict[str, Any]:
        return {
            "type": "function",
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
            "strict": True,
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def list_tools(self) -> list[Tool]:
        return list(self._tools.values())

    def to_responses_tools(self, allowed: list[str] | None = None) -> list[dict[str, Any]]:
        tools = self._tools.values()
        if allowed:
            tools = [t for t in tools if t.name in allowed]
        return [t.to_responses_tool() for t in tools]


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read text file content from the active environment."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "max_lines": {"type": "integer"},
        },
        "required": ["path", "max_lines"],
        "additionalProperties": False,
    }

    def __init__(self, env: Environment) -> None:
        self.env = env

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        return await self.env.read(path=kwargs["path"], max_lines=int(kwargs.get("max_lines", 200)))


class EditFileTool(Tool):
    name = "edit_file"
    description = "Write, append, or replace text in a file in the active environment."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "operation": {"type": "string", "enum": ["write", "append", "replace_text"]},
            "content": {"type": ["string", "null"]},
            "old_text": {"type": ["string", "null"]},
            "new_text": {"type": ["string", "null"]},
            "create_dirs": {"type": "boolean"},
        },
        "required": ["path", "operation", "content", "old_text", "new_text", "create_dirs"],
        "additionalProperties": False,
    }

    def __init__(self, env: Environment) -> None:
        self.env = env

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        return await self.env.edit(
            path=kwargs["path"],
            operation=kwargs["operation"],
            content=kwargs.get("content"),
            old_text=kwargs.get("old_text"),
            new_text=kwargs.get("new_text"),
            create_dirs=bool(kwargs.get("create_dirs", True)),
        )


class RunShellTool(Tool):
    name = "run_shell"
    description = "Run shell commands in the active environment."
    parameters = {
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "working_directory": {"type": ["string", "null"]},
            "timeout_s": {"type": "integer"},
        },
        "required": ["command", "working_directory", "timeout_s"],
        "additionalProperties": False,
    }

    def __init__(self, env: Environment) -> None:
        self.env = env

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        timeout_s = int(kwargs.get("timeout_s", _DEFAULT_TIMEOUT_S))
        timeout_s = max(1, min(timeout_s, _MAX_TIMEOUT_S))
        return await self.env.run(
            command=kwargs["command"],
            cwd=kwargs.get("working_directory"),
            timeout_s=timeout_s,
        )


def default_tools(env: Environment) -> list[Tool]:
    return [ReadFileTool(env), EditFileTool(env), RunShellTool(env)]
