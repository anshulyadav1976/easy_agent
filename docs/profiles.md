# Profiles

`easy_agent` ships with two presets:
- `default`
- `coding`

Profiles control:
- prompts (`system`, `router`, `solve`, `judge`)
- execution budgets (`max_loops`, `max_tool_calls`, `max_runtime_s`)
- recovery budgets (`max_recovery_attempts_per_tool`, `failed_strategy_memory`)
- hybrid loop toggles (`enable_router`, `enable_judge`, `router_every_loop`, `judge_every_loop`)
- tool allowlist

## Example

```python
from easy_agent import Profile, create

profile = Profile(
    name="minimal",
    enable_router=False,
    enable_judge=True,
    max_loops=3,
)
agent = create(profile=profile, environment_backend="local")
```
