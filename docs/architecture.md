# Architecture

`easy_agent` keeps one public API with a modular core:

- `EasyAgent`: public facade
- `AgentLoop`: hybrid Router/Solve/Judge orchestrator
- `ResponsesModel`: OpenAI Responses API adapter
- `Environment`: pluggable execution backend (`E2BEnvironment`, `LocalEnvironment`)
- `SessionStore`: CLI/session artifact persistence

Control flow:

1. Router (optional) creates/updates `plan.md`
2. Solve executes tools and drafts answer
3. Judge (optional) gates finish vs loop

Recovery behavior:

- Tool failures are recorded as failed strategies.
- Solver receives recent failure context to propose a different approach.
- Runtime enforces bounded retries with distinct strategy signatures (no infinite loops).
