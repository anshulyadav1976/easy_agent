import json
from types import SimpleNamespace

from easy_agent.loop import AgentLoop
from easy_agent.profile import Profile
from easy_agent.tools import ToolRegistry


class _FakeModel:
    async def create_json(self, *, instructions, input_items, schema_name, schema_model):
        if schema_name == "router_output":
            return json.dumps(
                {
                    "mode": "accurate",
                    "tool_policy": {
                        "allowed_tools": ["read_file", "edit_file", "run_shell"],
                        "max_tool_calls": 2,
                        "max_loops": 2,
                        "max_runtime_s": 30,
                    },
                    "plan_md": "# Run Plan\n- [ ] Answer",
                    "success_criteria": ["answers user"],
                }
            )
        return json.dumps(
            {
                "decision": "FINISH",
                "loop_target": "none",
                "issues": [],
                "fix_instructions": [],
                "replan_required": False,
                "confidence": 0.9,
            }
        )

    async def create(self, **kwargs):
        return SimpleNamespace(output_text="hi", output=[])


def test_simple_loop_smoke():
    loop = AgentLoop(profile=Profile(), model=_FakeModel(), registry=ToolRegistry())
    result = __import__("asyncio").run(loop.run("say hi"))
    assert result.final_answer == "hi"
    assert result.state.confidence == 0.9
