import json
from types import SimpleNamespace

from easy_agent.loop import AgentLoop
from easy_agent.profile import Profile
from easy_agent.tools import ToolRegistry
from easy_agent.types import Decision


class FakeModel:
    def __init__(self):
        self.route_calls = 0
        self.judge_calls = 0

    async def create_json(self, *, instructions, input_items, schema_name, schema_model):
        if schema_name == "router_output":
            self.route_calls += 1
            return json.dumps(
                {
                    "mode": "accurate",
                    "tool_policy": {
                        "allowed_tools": ["read_file", "edit_file", "run_shell"],
                        "max_tool_calls": 2,
                        "max_loops": 2,
                        "max_runtime_s": 30,
                    },
                    "plan_md": "# Run Plan\n- [ ] Draft answer",
                    "success_criteria": ["Answer directly"],
                }
            )
        self.judge_calls += 1
        return json.dumps(
            {
                "decision": "FINISH",
                "loop_target": "none",
                "issues": [],
                "fix_instructions": [],
                "replan_required": False,
                "confidence": 0.95,
            }
        )

    async def create(self, **kwargs):
        return SimpleNamespace(output_text="Hello from hybrid loop", output=[])


async def _run(profile: Profile):
    model = FakeModel()
    registry = ToolRegistry()
    loop = AgentLoop(profile=profile, model=model, registry=registry)
    result = await loop.run("Say hello")
    return result, model


def test_hybrid_loop_with_router_and_judge():
    profile = Profile(name="default", enable_router=True, enable_judge=True, judge_every_loop=True)
    result, model = __import__("asyncio").run(_run(profile))

    assert result.final_answer == "Hello from hybrid loop"
    assert result.state.confidence == 0.95
    assert model.route_calls == 1
    assert model.judge_calls == 1


def test_linear_loop_without_judge():
    profile = Profile(name="default", enable_router=False, enable_judge=False)
    result, model = __import__("asyncio").run(_run(profile))

    assert result.final_answer == "Hello from hybrid loop"
    assert result.state.last_node is not None
    assert model.route_calls == 0
    assert model.judge_calls == 0
