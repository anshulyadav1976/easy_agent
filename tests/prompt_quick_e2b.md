You are running in an E2B environment.

Task (keep it short and robust):
1. Create a folder `tmp/quick-e2b-check`.
2. Write a Python script `tmp/quick-e2b-check/main.py` that:
   - creates a small in-memory list of 12 integers (mixed values),
   - computes: count, sum, mean, min, max,
   - writes these metrics to `tmp/quick-e2b-check/result.json`.
3. Run the script with Python.
4. Read `result.json`.
5. Return a final answer with:
   - the exact metrics,
   - one-sentence sanity check confirming `mean == sum / count`,
   - paths of files created.

Rules:
- Use only the available tools.
- Keep commands simple and shell-safe.
- If a command fails once, fix and retry with a safer command.
- Do not do any internet browsing for this task.
