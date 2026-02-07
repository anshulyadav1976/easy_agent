"""Custom Tool — how to create and register your own tool.

This example shows how to:
1. Subclass ``Tool`` with a name, description, and JSON Schema parameters.
2. Implement the async ``run()`` method.
3. Pass the tool to an ``Agent``.

Run:
    python examples/custom_tool.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from typing import Any

from agent import Agent
from tools.base import Tool


class CalculatorTool(Tool):
    """A simple calculator that evaluates math expressions."""

    name = "calculator"
    description = (
        "Evaluate a mathematical expression and return the result. "
        "Supports basic arithmetic: +, -, *, /, **, parentheses."
    )
    parameters = {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "The math expression to evaluate, e.g. '2 + 3 * 4'.",
            },
        },
        "required": ["expression"],
        "additionalProperties": False,
    }

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        expr = kwargs["expression"]
        try:
            # WARNING: eval is unsafe for production — use a proper math parser
            result = eval(expr, {"__builtins__": {}})
            return {"expression": expr, "result": str(result)}
        except Exception as e:
            return {"expression": expr, "error": str(e)}


def main():
    # Create an agent with our custom calculator tool
    agent = Agent(
        model="gpt-4o",
        tools=[CalculatorTool()],
    )

    result = agent.run(
        "What is 42 * 17 + 99 / 3? Show your work."
    )

    print("=== Final Answer ===")
    print(result.final_answer)
    print()
    print("=== Tool Calls ===")
    for ev in result.state.evidence:
        print(f"  {ev['tool']}({ev['args']}) → {ev['result']}")


if __name__ == "__main__":
    main()
