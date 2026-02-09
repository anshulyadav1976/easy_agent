import asyncio
import json

from easy_agent.loop import AgentLoop
from easy_agent.profile import Profile
from easy_agent.tools import Tool, ToolRegistry
from easy_agent.types import AgentState


class _FakeModel:
    async def create_json(self, **kwargs):
        return "{}"

    async def create(self, **kwargs):
        class R:
            output = []
            output_text = ""

        return R()

    def metrics(self):
        return {}


class _PathSensitiveReadTool(Tool):
    name = "read_file"
    description = ""
    parameters = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}

    def __init__(self):
        self.calls = 0

    async def run(self, **kwargs):
        self.calls += 1
        path = kwargs.get("path", "")
        if str(path).startswith("/workspace/"):
            return {"error": "file not found"}
        return {"content": "ok", "path": path}


def _make_loop(tool: Tool, profile: Profile | None = None):
    registry = ToolRegistry()
    registry.register(tool)
    return AgentLoop(profile=profile or Profile(), model=_FakeModel(), registry=registry)


def test_adaptive_recovery_rewrites_path_once():
    tool = _PathSensitiveReadTool()
    loop = _make_loop(tool, Profile(max_recovery_attempts_per_tool=3))
    state = AgentState(goal="test")

    result = asyncio.run(
        loop._execute_tool(
            state,
            "read_file",
            json.dumps({"path": "/workspace/sample.txt", "max_lines": 10}),
        )
    )

    assert "error" not in result
    assert result["path"] == "sample.txt"
    assert result.get("_recovery_attempts") == 1
    assert tool.calls == 2


def test_repeated_failed_strategy_is_blocked():
    tool = _PathSensitiveReadTool()
    profile = Profile(max_recovery_attempts_per_tool=1, failed_strategy_memory=20)
    loop = _make_loop(tool, profile)
    state = AgentState(goal="test")

    args = {"path": "/workspace/sample.txt", "max_lines": 10}
    sig = loop._strategy_signature("read_file", args)
    state.failed_attempts.append({"tool": "read_file", "args": args, "error": "file not found", "signature": sig})

    result = asyncio.run(loop._execute_tool(state, "read_file", json.dumps(args)))

    assert "error" in result
    assert "Repeated failed strategy" in result["error"]
    assert tool.calls == 0
