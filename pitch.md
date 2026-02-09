# easy_agent Pitch (Standup Notes)

- Problem we solve:
  - Non-technical teammates want to build useful coding agents.
  - Most agent frameworks are too heavy (steep learning curve, too many abstractions).
  - Pure "ask AI to code everything" often creates messy, hard-to-debug systems.

- What easy_agent is:
  - A minimal coding-agent framework with a clear loop: `Router -> Solve -> Judge`.
  - Small, understandable surface area for vibe-coding and fast iteration.
  - Built for practical SWE tasks, not framework complexity.

- Why this is strong for our company:
  - Low onboarding cost for non-engineers.
  - Easy to explain in training sessions (few core concepts, clear tool flow).
  - Easier to review outputs and teach good agent patterns (loop discipline, tool discipline).

- Core product strengths:
  - `easy_api` entrypoints (`ask(...)`, `coding(...)`, `run_cli(...)`) for quick start.
  - Strict tool contracts (JSON schema, deterministic error shapes) for reliability.
  - Structured session artifacts in `.agent-sessions/` for visibility and debugging.
  - E2B support for isolated code execution in cloud sandboxes.
  - Judge guardrails and loop controls (`max_loops`, confidence thresholds, retries).

- Why this beats "just one giant prompt + scripts":
  - Separation of concerns: routing, solving, and judging are explicit.
  - Better recovery behavior when tools fail (not just one-shot generation).
  - Traceability: we can inspect why an answer failed, not just that it failed.

- Business value:
  - Faster internal prototyping of domain-specific agents.
  - Better governance and auditability than ad-hoc agent scripts.
  - Training-friendly path from beginner to production-minded workflows.

- Near-term roadmap (high impact):
  - Improve final-answer reliability after successful tool runs (reduce "No answer generated" endings).
  - Harden shell command construction/parsing to reduce malformed command attempts.
  - Add a compact "known-good prompt pack" for demos, onboarding, and regression checks.
  - Add summary dashboards from session artifacts (success rate, retries, common failure modes).

- Standup message (short version):
  - We are building a minimal, teachable coding-agent framework that non-technical teams can actually use.
  - It already supports real tool execution, E2B sandboxing, and observable run artifacts.
  - Next focus is reliability hardening so successful tool execution consistently becomes strong final answers.
