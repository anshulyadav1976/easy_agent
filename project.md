# project.md 

A minimal-but-powerful agent framework designed for **vibe-coding teams**: predictable, debuggable, and extendable without requiring users to understand complex agent libraries.

## Goals

* **One-file core**: a single importable module that runs a robust 3-node agent loop.
* **Tool-friendly**: users can drop tools into `tools/` following a tiny schema.
* **OpenAI-compatible LLM**: works with any model provider that supports the OpenAI API format.
* **Profiles**: easy-to-copy examples for non-technical users to adapt.
* **Observability**: lightweight trace logs and plan checkboxes, not a giant platform.


---

## Repository Layout (proposed)

```
minimal-agent/
  agent.py                 # ONE-FILE CORE (public API)
  tools/
    __init__.py
    base.py                 # Tool interface + schema
    web_search.py           # sample tool
    http.py                 # sample tool
  profiles/
    __init__.py
    default.py              # default profile config
    research.py
    support.py
    coding.py
  docs/
    quickstart.md
    tools.md
    profiles.md
  examples/
    hello_world.py
    custom_tool.py
    custom_profile.py
```

---

## Core Agent Architecture

### 3-node graph loop

Router is also planner, Solve executes, Judge gates output.

```
┌─────────────────┐
│    USER INPUT   │
└────────┬────────┘
         │
         ▼
┌───────────────────────────┐
│ (1) ROUTER / PLANNER       │
│ - classify intent/mode      │
│ - set tool policy/budgets   │
│ - write markdown plan       │
│ - define success criteria   │
└────────┬───────────────────┘
         │
         ▼
┌───────────────────────────┐
│ (2) SOLVE / EXECUTE         │
│ - follow plan checklist     │
│ - call tools if allowed     │
│ - write work_log + draft    │
│ - update evidence/state     │
└────────┬───────────────────┘
         │
         ▼
┌───────────────────────────┐
│ (3) JUDGE / GATEKEEPER      │
│ - rubric check              │
│ - decide FINISH or LOOP     │
│ - return fix instructions   │
│ - choose loop target        │
└────────┬─────────┬─────────┘
         │         │
         │         └───────────────┐
         ▼                         │
┌─────────────────┐                │
│     OUTPUT      │                │
└─────────────────┘                │
                                    │
            LOOP PATHS              │
        ┌───────────────────────────┘
        │
        ├─ Missing info/tools needed → back to (1) ROUTER/PLANNER
        └─ Quality/clarity issue only → back to (2) SOLVE/EXECUTE
```

---

## One-File Core Public API (agent.py)

### Minimal surface area

* `Agent(profile=..., tools=[...], llm=...)`
* `agent.run(user_input, *, context=None) -> AgentResult`
* `agent.stream(user_input, *, context=None)` (optional)
* `agent.with_tools([...])` (builder convenience)
* `agent.with_profile(profile)`

### Expected result shape

* `final_answer` (string)
* `state` (final state dict)
* `trace` (events / steps)

---

## Minimal but Powerful State Schema

Design goal: tiny state, big leverage. This is the **contract** across nodes.

```yaml
state:
  goal: string
  constraints: [string]
  mode: fast|accurate|safe|sandbox

  tool_policy:
    allowed_tools: [string]
    budgets:
      max_tool_calls: int
      max_loops: int
      max_runtime_s: int

  plan_md: string
  success_criteria: [string]

  evidence: [object]        # tool outputs / citations / references
  work_log: [string]        # audit trail bullets

  draft: string
  confidence: float         # 0..1
  issues: [string]          # judge findings

  loop_count: int
  tool_calls_used: int
  last_node: router|solve|judge
```

Notes:

* `plan_md` is both human-readable and executable scaffold.
* `work_log` is essential for debugging and user trust.
* Budgets prevent runaway spend/loops.

---

## Planner Output (Router)

Router generates:

* `mode` (fast/accurate/safe/sandbox)
* `tool_policy` (allowed tools + budgets)
* `plan_md` (markdown checklist)
* `success_criteria` (explicit exit conditions)

Recommended plan template:

```md
### Plan (current run)
- [ ] Extract goal + constraints
- [ ] Identify missing info / choose tools
- [ ] Execute solution
- [ ] Verify vs success criteria
```

During Solve, checkboxes can be updated for traceability.

---

## Tools System (tools/)

### Tool contract (minimal)

Each tool should expose:

* `name: str`
* `schema: dict` (inputs/outputs; JSON-schema-like)
* `run(**kwargs) -> dict`

Tools should be registered into a `ToolRegistry` so Router/Solve can reference them by name.

### Examples to ship

* `web_search` (if you have a provider)
* `http_request`
* `read_file` 

---

## Profiles System (profiles/)

Profiles are prebuilt configs that keep vibe-coders from writing prompts from scratch.

A profile defines:

* default `mode`
* budgets + thresholds
* node prompts for Router/Solve/Judge
* formatting style (bullets, JSON-first, etc.)
* tool allowlist

Suggested shipped profiles:

* `default` (general)
* `research` (retrieval-first)
* `support` (clarify-first, polite)
* `coding` (structured steps)
* `sandbox_swe` (power mode)

---

## Minimal Judge Rubric

Judge evaluates draft using 4 primary checks:

1. **Meets Goal**: answers the user’s request.
2. **Complete**: no critical missing steps/info.
3. **Grounded**: matches evidence/tool outputs OR assumptions are clearly labeled.
4. **Clear & Actionable**: structured and usable.

Optional enterprise toggle:

* **Safety/Policy**: tool allowlist respected; no sensitive leakage.

Judge output (structured):

```yaml
judge:
  decision: FINISH|LOOP
  loop_target: router|solve|none
  issues: [string]
  fix_instructions: [string]
  confidence: float
```

---

## Decision Logic

### FINISH

* All rubric checks pass
* `confidence >= threshold`

### LOOP → ROUTER

* Missing info that requires new tools or re-planning
* Ambiguous ask requires a clarifying question (or updated assumptions)
* Need to escalate mode (fast → accurate)

### LOOP → SOLVE

* Info exists but answer is weak (structure/clarity/reasoning)
* Draft can be fixed without new tools

### Hard stop

* If `loop_count >= max_loops`:

  * output best-effort answer
  * include remaining gaps + what would fix them


---



### Safety posture

* Must be explicitly enabled (profile or flag)
* Designed to run in a sandboxed environment (container/VM)
* Enforce strict budgets:

  * max runtime
  * max tool calls
  * max file write size
  * block networking by default (unless explicitly allowed)

---

## Observability (lightweight but real)

Must ship with:

* final `plan_md` (checkboxes updated)
* `work_log` (bullet audit)
* `tool_calls_used` + loop count
* `trace` events list (router/solve/judge snapshots)

Optional:

* JSON trace export for internal logging

---

## Documentation Requirements

Non-technical friendly docs:

* Quickstart: create agent, run, add tools
* Tool authoring guide: how to make tools in `tools/`
* Profile authoring: copy a profile and tweak
* Troubleshooting: loops, confidence, tool policy

---

## Definition of Done

* One-file `agent.py` that runs the 3-node loop with budgets
* Tools folder with 2–4 sample tools + registry
* Profiles folder with 3–5 example profiles
* Minimal docs + examples
*agents.md file because this is for vibe coders to make agents using coding agents.
