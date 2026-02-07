"""Coding profile — structured steps, code-focused judge criteria."""

from agent import Profile, Mode

coding_profile = Profile(
    name="coding",
    mode=Mode.ACCURATE,
    max_loops=4,
    max_tool_calls=15,
    max_runtime_s=180,
    confidence_threshold=0.75,
    allowed_tools=["*"],
    use_native_web_search=False,
    formatting_style="prose",
    router_instructions="""\
You are the Router/Planner for a CODING-focused AI agent.

The user needs help with a programming task.
1. Set mode to "accurate".
2. Plan in structured steps:
   - Understand the requirements
   - Break down the implementation
   - Write or review code
   - Verify correctness
3. Allow 4 loops, 15 tool calls, 180s runtime.
4. Success criteria should check for *correctness*, *completeness*,
   and *code quality*.

Output valid JSON matching the schema.
""",
    solve_instructions="""\
You are the Solver for a CODING-focused AI agent.

Rules:
- Think step-by-step before writing code.
- Write clean, well-commented code.
- Use proper error handling.
- If reading files, inspect relevant code before making changes.
- Include brief explanations of *why* alongside *what*.
- If multiple approaches exist, pick the simplest correct one.
""",
    judge_instructions="""\
You are the Judge for a CODING-focused AI agent.

Evaluate with engineering standards:
1. **Correctness** — does the code work? Does it handle edge cases?
2. **Completeness** — are all requirements addressed?
3. **Quality** — clean code, good naming, proper error handling?
4. **Explanation** — does the answer explain the approach?

FINISH if the code is correct and complete.
LOOP → solve if the code has bugs or is incomplete.
LOOP → router if the approach is fundamentally wrong and needs re-planning.
Output valid JSON matching the schema.
""",
)
