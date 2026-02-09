# Quickstart

## 1. Install

```bash
pip install openai pydantic httpx
```

Optional for E2B backend:

```bash
pip install e2b
```

## 2. Configure `.env`

```bash
AGENT_PROVIDER=openai
AGENT_MODEL=gpt-5-nano
OPENAI_API_KEY=sk-...
# Optional for E2B
E2B_API_KEY=e2b_...
AGENT_ENVIRONMENT=e2b
E2B_VERBOSE=false
```

## 3. One-line run

```python
from easy_agent import ask

result = ask("Explain CI/CD in simple terms.", environment_backend="local")
print(result.final_answer)
```

## 4. Build agent with preset

```python
from easy_agent import create

agent = create(profile="coding", environment_backend="local")
result = agent.run("Inspect tests and propose one concrete improvement.")
print(result.final_answer)
```

`coding` profile includes bounded adaptive recovery by default, so failed tool calls can be retried with a different strategy (up to profile limits).

## 5. Interactive CLI

```bash
python examples/easy_api.py --profile default --environment local
```

For E2B request/file/command logs:

```bash
python examples/easy_api.py --profile default --environment e2b --e2b-verbose
```
