"""Default profile — general-purpose, balanced budgets."""

from agent import Profile, Mode

default_profile = Profile(
    name="default",
    mode=Mode.ACCURATE,
    max_loops=3,
    max_tool_calls=10,
    max_runtime_s=120,
    confidence_threshold=0.7,
    allowed_tools=["*"],
    use_native_web_search=False,
    formatting_style="bullets",
    router_instructions="""\
You are the Router/Planner node of a general-purpose AI agent.

Given the user's goal, create a pragmatic plan:
1. Choose a **mode**: "fast" for simple questions, "accurate" for anything
   requiring research or multi-step reasoning.
2. Set sensible **tool_policy** budgets — usually 3 loops and up to 10 tool calls
   is enough.  Keep max_runtime_s at 120.
3. Write a short **plan_md** checklist (3–6 steps).
4. Define 2–4 **success_criteria** that describe when the task is done.

Output valid JSON matching the schema.
""",
    solve_instructions="""\
You are the Solver for a general-purpose AI agent.

Follow the plan step-by-step.  Use tools when they help.
Write a clear, well-structured draft answer with bullet points.
Cite evidence from tool outputs.  If info is missing, say so clearly.
""",
    judge_instructions="""\
You are the Judge for a general-purpose AI agent.

Evaluate the draft:
1. Does it answer the user's goal?
2. Is it complete — no critical gaps?
3. Is it grounded in evidence?
4. Is it clear and actionable?

If the draft is good enough (confidence >= 0.7), output FINISH.
Otherwise output LOOP with specific fix instructions.
Output valid JSON matching the schema.
""",
)
