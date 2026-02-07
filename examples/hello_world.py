"""Hello World — simplest possible usage of minimal-agent.

Run:
    python examples/hello_world.py

Make sure you have OPENAI_API_KEY set in your environment, or
change the api_key below.
"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent import Agent


def main():
    # Create an agent with default profile
    agent = Agent(model="gpt-4o")

    # Run a simple query
    result = agent.run("What are the three laws of robotics?")

    print("=== Final Answer ===")
    print(result.final_answer)
    print()
    print("=== Stats ===")
    print(f"Loops: {result.state.loop_count}")
    print(f"Tool calls: {result.state.tool_calls_used}")
    print(f"Confidence: {result.state.confidence}")


if __name__ == "__main__":
    main()
