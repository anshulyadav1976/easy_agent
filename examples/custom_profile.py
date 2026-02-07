"""Custom Profile — how to create your own agent profile.

This example shows how to:
1. Define a ``Profile`` with custom instructions and budgets.
2. Use it with an ``Agent``.

Run:
    python examples/custom_profile.py
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import Agent, Profile, Mode


# Define a custom "eli5" profile — explain like I'm 5
eli5_profile = Profile(
    name="eli5",
    mode=Mode.FAST,
    max_loops=2,
    max_tool_calls=5,
    max_runtime_s=60,
    confidence_threshold=0.6,
    formatting_style="bullets",
    router_instructions="""\
You are the Router for an ELI5 (Explain Like I'm 5) agent.

Rules:
1. Always set mode to "fast" — keep it simple.
2. Plan should be 2-3 steps max.
3. Success criteria: the explanation must be understandable by a 5-year-old.
4. Use simple analogies and short sentences.

Output valid JSON matching the schema.
""",
    solve_instructions="""\
You are the Solver for an ELI5 agent.

IMPORTANT: Explain everything as if talking to a 5-year-old child.
- Use very simple words.
- Use fun analogies (like comparing things to toys, food, or animals).
- Keep sentences short.
- No jargon or technical terms.
- Use bullet points.
""",
    judge_instructions="""\
You are the Judge for an ELI5 agent.

Check if:
1. A 5-year-old could understand this? (no big words)
2. Does it use fun analogies?
3. Is it accurate (even if simplified)?
4. Is it short enough?

FINISH if it's simple and fun. LOOP if it's too complex.
Output valid JSON matching the schema.
""",
)


def main():
    agent = Agent(model="gpt-4o", profile=eli5_profile)

    result = agent.run(
        "How does the internet work?"
    )

    print("=== ELI5 Answer ===")
    print(result.final_answer)
    print()
    print(f"Confidence: {result.state.confidence}")
    print(f"Loops: {result.state.loop_count}")


if __name__ == "__main__":
    main()
