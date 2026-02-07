"""minimal-agent — One-file core for a predictable 3-node agent loop.

Uses the **OpenAI Responses API** (``client.responses.create``) for all LLM
interactions.  Drop-in compatible with OpenRouter and any provider that
exposes the Responses API via a ``base_url`` swap.

Public surface area
-------------------
* ``Agent(profile, tools, model, base_url, api_key)``
* ``agent.run(user_input)``   → ``AgentResult``
* ``agent.arun(user_input)``  → ``AgentResult``  (async)
* ``agent.stream(user_input)``  → ``Generator[StreamEvent]``
* ``agent.astream(user_input)`` → ``AsyncGenerator[StreamEvent]``
* ``agent.with_tools([...])`` / ``agent.with_profile(profile)``
"""

from __future__ import annotations

import asyncio
import json
import time
from copy import deepcopy
from datetime import datetime, timezone
from enum import Enum
from typing import (
    Any,
    AsyncGenerator,
    Generator,
    Literal,
    Optional,
    Union,
)

from openai import AsyncOpenAI
from pydantic import BaseModel, Field

from tools.base import Tool, ToolRegistry

# ────────────────────────────────────────────────────────────────────────────
# Schema helper — make Pydantic JSON schemas OpenAI-strict-mode compatible
# ────────────────────────────────────────────────────────────────────────────


def _strict_schema(model_cls: type[BaseModel]) -> dict:
    """Return an OpenAI *strict-mode* JSON schema for *model_cls*.

    Strict mode requires:
    * Every ``object`` must have ``additionalProperties: false``
    * Every property must appear in ``required``
    * No ``default`` or ``title`` keys
    """
    raw = model_cls.model_json_schema()
    defs = raw.pop("$defs", {})
    resolved = _resolve_refs(raw, defs)
    return _clean(resolved)


def _resolve_refs(node: Any, defs: dict) -> Any:
    """Recursively inline ``$ref`` pointers."""
    if isinstance(node, dict):
        if "$ref" in node:
            ref_name = node["$ref"].rsplit("/", 1)[-1]
            if ref_name in defs:
                # Merge any sibling keys (like 'description') with the ref
                resolved = _resolve_refs(defs[ref_name], defs)
                extra = {k: v for k, v in node.items() if k != "$ref"}
                if extra:
                    resolved = {**resolved, **extra}
                return resolved
        # Handle allOf with single $ref (Pydantic pattern for enums with defaults)
        if "allOf" in node and len(node["allOf"]) == 1:
            merged = _resolve_refs(node["allOf"][0], defs)
            extra = {k: v for k, v in node.items() if k != "allOf"}
            return {**merged, **extra}
        return {k: _resolve_refs(v, defs) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve_refs(item, defs) for item in node]
    return node


def _clean(node: Any) -> Any:
    """Strip ``title`` / ``default`` and enforce strict-mode constraints."""
    if isinstance(node, dict):
        node.pop("title", None)
        node.pop("default", None)
        if node.get("type") == "object" and "properties" in node:
            node["additionalProperties"] = False
            node["required"] = sorted(node.get("properties", {}).keys())
            node["properties"] = {
                k: _clean(v) for k, v in node["properties"].items()
            }
        if "items" in node:
            node["items"] = _clean(node["items"])
        if "anyOf" in node:
            node["anyOf"] = [_clean(v) for v in node["anyOf"]]
        if "allOf" in node:
            node["allOf"] = [_clean(v) for v in node["allOf"]]
        return node
    if isinstance(node, list):
        return [_clean(item) for item in node]
    return node


# ────────────────────────────────────────────────────────────────────────────
# Enums
# ────────────────────────────────────────────────────────────────────────────


class Mode(str, Enum):
    FAST = "fast"
    ACCURATE = "accurate"
    SAFE = "safe"
    SANDBOX = "sandbox"


class Decision(str, Enum):
    FINISH = "FINISH"
    LOOP = "LOOP"


class LoopTarget(str, Enum):
    ROUTER = "router"
    SOLVE = "solve"
    NONE = "none"


class NodeName(str, Enum):
    ROUTER = "router"
    SOLVE = "solve"
    JUDGE = "judge"


# ────────────────────────────────────────────────────────────────────────────
# Pydantic Models — the shared state contract
# ────────────────────────────────────────────────────────────────────────────


class ToolPolicy(BaseModel):
    """Budget & allow-list for tool usage during a run."""

    allowed_tools: list[str] = Field(default_factory=lambda: ["*"])
    max_tool_calls: int = 10
    max_loops: int = 3
    max_runtime_s: int = 120


class RouterOutput(BaseModel):
    """Structured output returned by the Router / Planner node."""

    mode: Mode = Mode.ACCURATE
    tool_policy: ToolPolicy = Field(default_factory=ToolPolicy)
    plan_md: str = ""
    success_criteria: list[str] = Field(default_factory=list)


class JudgeVerdict(BaseModel):
    """Structured output returned by the Judge / Gatekeeper node."""

    decision: Decision
    loop_target: LoopTarget = LoopTarget.NONE
    issues: list[str] = Field(default_factory=list)
    fix_instructions: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)


class AgentState(BaseModel):
    """Full state shared across all three nodes."""

    goal: str = ""
    constraints: list[str] = Field(default_factory=list)
    mode: Mode = Mode.ACCURATE

    tool_policy: ToolPolicy = Field(default_factory=ToolPolicy)

    plan_md: str = ""
    success_criteria: list[str] = Field(default_factory=list)

    evidence: list[dict[str, Any]] = Field(default_factory=list)
    work_log: list[str] = Field(default_factory=list)

    draft: str = ""
    confidence: float = 0.0
    issues: list[str] = Field(default_factory=list)

    loop_count: int = 0
    tool_calls_used: int = 0
    last_node: Optional[NodeName] = None


class TraceEvent(BaseModel):
    """One snapshot in the execution trace."""

    node: NodeName
    timestamp: str
    state_snapshot: dict[str, Any] = Field(default_factory=dict)
    details: str = ""


class AgentResult(BaseModel):
    """Returned from ``agent.run()`` / ``agent.arun()``."""

    final_answer: str
    state: AgentState
    trace: list[TraceEvent] = Field(default_factory=list)


# ────────────────────────────────────────────────────────────────────────────
# Stream Events
# ────────────────────────────────────────────────────────────────────────────


class NodeStartEvent(BaseModel):
    type: Literal["node_start"] = "node_start"
    node: NodeName


class PlanGeneratedEvent(BaseModel):
    type: Literal["plan_generated"] = "plan_generated"
    plan_md: str


class ToolCallStartEvent(BaseModel):
    type: Literal["tool_call_start"] = "tool_call_start"
    name: str
    call_id: str


class ToolCallArgsDeltaEvent(BaseModel):
    type: Literal["tool_call_args_delta"] = "tool_call_args_delta"
    call_id: str
    delta: str


class ToolResultEvent(BaseModel):
    type: Literal["tool_result"] = "tool_result"
    name: str
    result: dict[str, Any]


class DraftDeltaEvent(BaseModel):
    type: Literal["draft_delta"] = "draft_delta"
    text: str


class JudgeVerdictEvent(BaseModel):
    type: Literal["judge_verdict"] = "judge_verdict"
    decision: Decision
    confidence: float
    issues: list[str]


class FinishedEvent(BaseModel):
    type: Literal["finished"] = "finished"
    result: AgentResult


StreamEvent = Union[
    NodeStartEvent,
    PlanGeneratedEvent,
    ToolCallStartEvent,
    ToolCallArgsDeltaEvent,
    ToolResultEvent,
    DraftDeltaEvent,
    JudgeVerdictEvent,
    FinishedEvent,
]


# ────────────────────────────────────────────────────────────────────────────
# Profile
# ────────────────────────────────────────────────────────────────────────────


class Profile(BaseModel):
    """Configuration profile that shapes agent behaviour."""

    name: str = "default"
    mode: Mode = Mode.ACCURATE

    max_loops: int = 3
    max_tool_calls: int = 10
    max_runtime_s: int = 120
    confidence_threshold: float = 0.7

    router_instructions: str = ""
    solve_instructions: str = ""
    judge_instructions: str = ""

    allowed_tools: list[str] = Field(default_factory=lambda: ["*"])
    use_native_web_search: bool = False
    formatting_style: Literal["bullets", "json", "prose"] = "bullets"


# ────────────────────────────────────────────────────────────────────────────
# Default node instructions
# ────────────────────────────────────────────────────────────────────────────

DEFAULT_ROUTER_INSTRUCTIONS = """\
You are the Router/Planner node of an AI agent.

Given a user goal (and optionally prior work-log / issues), you must:
1. Choose an operating **mode** — one of: fast, accurate, safe, sandbox.
2. Set a **tool_policy** with budgets (allowed_tools, max_tool_calls, max_loops, max_runtime_s).
3. Write a concise **plan_md** — a Markdown checklist of actionable steps.
4. Define **success_criteria** — explicit conditions that mean the task is done.

Keep plans short (3-6 steps).  Be pragmatic.  Output valid JSON matching the
schema exactly.
"""

DEFAULT_SOLVE_INSTRUCTIONS = """\
You are the Solver/Executor node of an AI agent.

Follow the plan step-by-step.  Use the available tools when they would help.
After gathering evidence, produce a clear, well-structured **draft answer**
that directly addresses the user's goal.

Rules:
- Cite evidence from tool outputs where relevant.
- If a tool call fails, note the error and continue with what you have.
- Do NOT invent information — say "unknown" if data is missing.
- Write the draft in the style requested (bullets / JSON / prose).
"""

DEFAULT_JUDGE_INSTRUCTIONS = """\
You are the Judge/Gatekeeper node of an AI agent.

Evaluate the draft answer against these criteria:
1. **Meets Goal** — does it answer what the user asked?
2. **Complete** — are there critical missing steps or information?
3. **Grounded** — does it match the evidence/tool outputs?  Are assumptions labelled?
4. **Clear & Actionable** — is it well-structured and usable?

Then output a JSON verdict:
- **decision**: FINISH if the answer is good enough, LOOP if it needs more work.
- **loop_target**: "router" if it needs re-planning or new tools; "solve" if it
  just needs refinement; "none" if FINISH.
- **issues**: list of problems found.
- **fix_instructions**: what should be fixed in the next iteration.
- **confidence**: 0.0 – 1.0 score for the draft's quality.

Be concise.  Output valid JSON matching the schema exactly.
"""


# ────────────────────────────────────────────────────────────────────────────
# Agent
# ────────────────────────────────────────────────────────────────────────────


class Agent:
    """Minimal agent with a 3-node loop: Router → Solve → Judge.

    Usage::

        agent = Agent(model="gpt-4o", api_key="sk-...")
        result = agent.run("Summarise the latest AI news")
        print(result.final_answer)
    """

    def __init__(
        self,
        *,
        profile: Profile | None = None,
        tools: list[Tool] | None = None,
        model: str = "gpt-4o",
        base_url: str | None = None,
        api_key: str | None = None,
    ) -> None:
        self.profile = profile or Profile()
        self.model = model
        self._registry = ToolRegistry()

        if tools:
            for tool in tools:
                self._registry.register(tool)

        client_kwargs: dict[str, Any] = {}
        if api_key:
            client_kwargs["api_key"] = api_key
        if base_url:
            client_kwargs["base_url"] = base_url
        self._client = AsyncOpenAI(**client_kwargs)

    # ── Builder helpers ───────────────────────────────────────────────

    def with_tools(self, tools: list[Tool]) -> "Agent":
        """Register additional tools (returns self for chaining)."""
        for tool in tools:
            self._registry.register(tool)
        return self

    def with_profile(self, profile: Profile) -> "Agent":
        """Replace the active profile (returns self for chaining)."""
        self.profile = profile
        return self

    # ── Sync wrappers ─────────────────────────────────────────────────

    def run(
        self, user_input: str, *, context: str | None = None
    ) -> AgentResult:
        """Synchronous wrapper around :meth:`arun`."""
        return asyncio.run(self.arun(user_input, context=context))

    def stream(
        self, user_input: str, *, context: str | None = None
    ) -> Generator[StreamEvent, None, None]:
        """Synchronous wrapper around :meth:`astream`."""
        loop = asyncio.new_event_loop()
        try:
            agen = self.astream(user_input, context=context)
            while True:
                try:
                    event = loop.run_until_complete(agen.__anext__())
                    yield event
                except StopAsyncIteration:
                    break
        finally:
            loop.close()

    # ── Async core ────────────────────────────────────────────────────

    async def arun(
        self, user_input: str, *, context: str | None = None
    ) -> AgentResult:
        """Run the full 3-node agent loop (async)."""
        state = self._init_state(user_input, context)
        trace: list[TraceEvent] = []
        start = time.monotonic()

        # ── Initial routing ──
        state = await self._route(state)
        trace.append(self._trace_event(NodeName.ROUTER, state, "Initial plan"))

        while True:
            # Budget: max loops
            if state.loop_count >= state.tool_policy.max_loops:
                state.work_log.append(
                    f"Hard stop — max loops ({state.tool_policy.max_loops}) reached"
                )
                break
            # Budget: runtime
            elapsed = time.monotonic() - start
            if elapsed > state.tool_policy.max_runtime_s:
                state.work_log.append(
                    f"Hard stop — runtime ({state.tool_policy.max_runtime_s}s) exceeded"
                )
                break

            # ── Solve ──
            state = await self._solve(state)
            trace.append(self._trace_event(NodeName.SOLVE, state, "Execution"))

            # ── Judge ──
            state, verdict = await self._judge(state)
            trace.append(
                self._trace_event(
                    NodeName.JUDGE, state, f"Verdict: {verdict.decision.value}"
                )
            )
            state.loop_count += 1

            if verdict.decision == Decision.FINISH:
                break

            # ── Loop back ──
            if verdict.loop_target == LoopTarget.ROUTER:
                state.work_log.append(
                    f"Loop → Router: {'; '.join(verdict.fix_instructions)}"
                )
                state = await self._route(state)
                trace.append(
                    self._trace_event(NodeName.ROUTER, state, "Re-plan")
                )
            else:
                state.work_log.append(
                    f"Loop → Solve: {'; '.join(verdict.fix_instructions)}"
                )
                state.issues = verdict.issues

        return AgentResult(
            final_answer=state.draft or "No answer generated.",
            state=state,
            trace=trace,
        )

    async def astream(
        self, user_input: str, *, context: str | None = None
    ) -> AsyncGenerator[StreamEvent, None]:
        """Stream events while running the 3-node loop (async generator)."""
        state = self._init_state(user_input, context)
        trace: list[TraceEvent] = []
        start = time.monotonic()

        # ── Router (non-streaming — structured JSON output) ──
        yield NodeStartEvent(node=NodeName.ROUTER)
        state = await self._route(state)
        trace.append(self._trace_event(NodeName.ROUTER, state, "Initial plan"))
        yield PlanGeneratedEvent(plan_md=state.plan_md)

        while True:
            if state.loop_count >= state.tool_policy.max_loops:
                state.work_log.append(
                    f"Hard stop — max loops ({state.tool_policy.max_loops}) reached"
                )
                break
            elapsed = time.monotonic() - start
            if elapsed > state.tool_policy.max_runtime_s:
                state.work_log.append(
                    f"Hard stop — runtime ({state.tool_policy.max_runtime_s}s) exceeded"
                )
                break

            # ── Solve (streaming) ──
            yield NodeStartEvent(node=NodeName.SOLVE)
            async for evt in self._solve_stream(state):
                yield evt
            trace.append(self._trace_event(NodeName.SOLVE, state, "Execution"))

            # ── Judge (non-streaming — structured JSON output) ──
            yield NodeStartEvent(node=NodeName.JUDGE)
            state, verdict = await self._judge(state)
            trace.append(
                self._trace_event(
                    NodeName.JUDGE, state, f"Verdict: {verdict.decision.value}"
                )
            )
            yield JudgeVerdictEvent(
                decision=verdict.decision,
                confidence=verdict.confidence,
                issues=verdict.issues,
            )
            state.loop_count += 1

            if verdict.decision == Decision.FINISH:
                break

            if verdict.loop_target == LoopTarget.ROUTER:
                state.work_log.append(
                    f"Loop → Router: {'; '.join(verdict.fix_instructions)}"
                )
                yield NodeStartEvent(node=NodeName.ROUTER)
                state = await self._route(state)
                trace.append(
                    self._trace_event(NodeName.ROUTER, state, "Re-plan")
                )
                yield PlanGeneratedEvent(plan_md=state.plan_md)
            else:
                state.work_log.append(
                    f"Loop → Solve: {'; '.join(verdict.fix_instructions)}"
                )
                state.issues = verdict.issues

        result = AgentResult(
            final_answer=state.draft or "No answer generated.",
            state=state,
            trace=trace,
        )
        yield FinishedEvent(result=result)

    # ── Private: node implementations ─────────────────────────────────

    async def _route(self, state: AgentState) -> AgentState:
        """Router / Planner — produces plan, mode, budgets."""
        instructions = (
            self.profile.router_instructions or DEFAULT_ROUTER_INSTRUCTIONS
        )

        input_items: list[Any] = [
            {"role": "user", "content": f"Goal: {state.goal}"},
        ]
        if state.constraints:
            input_items.append(
                {
                    "role": "user",
                    "content": f"Constraints: {json.dumps(state.constraints)}",
                }
            )
        if state.issues:
            input_items.append(
                {
                    "role": "user",
                    "content": (
                        "Previous issues to address: "
                        + json.dumps(state.issues)
                    ),
                }
            )
        if state.work_log:
            input_items.append(
                {
                    "role": "user",
                    "content": f"Work log so far: {json.dumps(state.work_log[-10:])}",
                }
            )

        available = [t.name for t in self._registry.list_tools()]
        if available:
            input_items.append(
                {
                    "role": "user",
                    "content": f"Available tools: {json.dumps(available)}",
                }
            )

        schema = _strict_schema(RouterOutput)

        response = await self._client.responses.create(
            model=self.model,
            instructions=instructions,
            input=input_items,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "router_output",
                    "strict": True,
                    "schema": schema,
                }
            },
            store=False,
        )

        router_out = RouterOutput.model_validate_json(response.output_text)

        # Apply profile overrides / limits
        tp = router_out.tool_policy
        tp.max_tool_calls = min(tp.max_tool_calls, self.profile.max_tool_calls)
        tp.max_loops = min(tp.max_loops, self.profile.max_loops)
        tp.max_runtime_s = min(tp.max_runtime_s, self.profile.max_runtime_s)

        state.mode = router_out.mode
        state.tool_policy = tp
        state.plan_md = router_out.plan_md
        state.success_criteria = router_out.success_criteria
        state.last_node = NodeName.ROUTER
        return state

    async def _solve(self, state: AgentState) -> AgentState:
        """Solver / Executor — follows plan, calls tools, writes draft."""
        input_items = self._build_solve_input(state)
        instructions = self._build_solve_instructions(state)
        tools = self._build_tools_list(state)
        remaining = max(
            0, state.tool_policy.max_tool_calls - state.tool_calls_used
        )

        for _round in range(6):  # safety cap on tool-calling rounds
            kwargs: dict[str, Any] = {
                "model": self.model,
                "instructions": instructions,
                "input": input_items,
                "store": False,
            }
            if tools and remaining > 0:
                kwargs["tools"] = tools
                kwargs["max_tool_calls"] = remaining

            response = await self._client.responses.create(**kwargs)

            # Collect function calls
            fn_calls = [
                item
                for item in response.output
                if getattr(item, "type", None) == "function_call"
            ]
            if not fn_calls:
                state.draft = response.output_text or ""
                break

            # Execute each function call
            input_items.extend(response.output)
            for fc in fn_calls:
                state.tool_calls_used += 1
                remaining = max(
                    0,
                    state.tool_policy.max_tool_calls - state.tool_calls_used,
                )
                result = await self._execute_tool(fc.name, fc.arguments)
                state.evidence.append(
                    {
                        "tool": fc.name,
                        "args": fc.arguments,
                        "result": result,
                    }
                )
                state.work_log.append(
                    f"Tool '{fc.name}' → {json.dumps(result)[:200]}"
                )
                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": fc.call_id,
                        "output": json.dumps(result),
                    }
                )

            if remaining <= 0:
                # Budget exhausted — ask for text with no tools
                tools = []
        else:
            # Fallback: extract whatever text we got
            state.draft = state.draft or response.output_text or ""

        state.last_node = NodeName.SOLVE
        return state

    async def _solve_stream(self, state: AgentState) -> AsyncGenerator[StreamEvent, None]:
        """Streaming variant of _solve — yields events for tool calls & text."""
        input_items = self._build_solve_input(state)
        instructions = self._build_solve_instructions(state)
        tools = self._build_tools_list(state)
        remaining = max(
            0, state.tool_policy.max_tool_calls - state.tool_calls_used
        )
        draft_parts: list[str] = []

        for _round in range(6):
            kwargs: dict[str, Any] = {
                "model": self.model,
                "instructions": instructions,
                "input": input_items,
                "stream": True,
                "store": False,
            }
            if tools and remaining > 0:
                kwargs["tools"] = tools
                kwargs["max_tool_calls"] = remaining

            stream = await self._client.responses.create(**kwargs)

            # Accumulate from stream events
            fn_calls: dict[int, dict[str, str]] = {}
            final_response = None

            async for event in stream:
                etype = getattr(event, "type", "")

                if etype == "response.output_item.added":
                    item = getattr(event, "item", None)
                    if item and getattr(item, "type", None) == "function_call":
                        idx = getattr(event, "output_index", 0)
                        fn_calls[idx] = {
                            "name": item.name,
                            "call_id": getattr(item, "call_id", ""),
                            "arguments": "",
                        }
                        yield ToolCallStartEvent(
                            name=item.name,
                            call_id=getattr(item, "call_id", ""),
                        )

                elif etype == "response.function_call_arguments.delta":
                    idx = getattr(event, "output_index", 0)
                    delta = getattr(event, "delta", "")
                    if idx in fn_calls:
                        fn_calls[idx]["arguments"] += delta
                        yield ToolCallArgsDeltaEvent(
                            call_id=fn_calls[idx]["call_id"], delta=delta
                        )

                elif etype == "response.output_text.delta":
                    delta = getattr(event, "delta", "")
                    draft_parts.append(delta)
                    yield DraftDeltaEvent(text=delta)

                elif etype == "response.completed":
                    final_response = getattr(event, "response", None)

            if not fn_calls:
                # No tool calls — text is done
                state.draft = "".join(draft_parts)
                break

            # Execute tool calls
            if final_response and hasattr(final_response, "output"):
                input_items.extend(final_response.output)

            for fc_data in fn_calls.values():
                state.tool_calls_used += 1
                remaining = max(
                    0,
                    state.tool_policy.max_tool_calls - state.tool_calls_used,
                )
                result = await self._execute_tool(
                    fc_data["name"], fc_data["arguments"]
                )
                state.evidence.append(
                    {
                        "tool": fc_data["name"],
                        "args": fc_data["arguments"],
                        "result": result,
                    }
                )
                state.work_log.append(
                    f"Tool '{fc_data['name']}' → {json.dumps(result)[:200]}"
                )
                yield ToolResultEvent(name=fc_data["name"], result=result)
                input_items.append(
                    {
                        "type": "function_call_output",
                        "call_id": fc_data["call_id"],
                        "output": json.dumps(result),
                    }
                )

            if remaining <= 0:
                tools = []
        else:
            state.draft = "".join(draft_parts) or state.draft

        state.last_node = NodeName.SOLVE

    async def _judge(
        self, state: AgentState
    ) -> tuple[AgentState, JudgeVerdict]:
        """Judge / Gatekeeper — evaluates draft, decides FINISH or LOOP."""
        instructions = (
            self.profile.judge_instructions or DEFAULT_JUDGE_INSTRUCTIONS
        )

        input_items: list[Any] = [
            {"role": "user", "content": f"Goal: {state.goal}"},
            {
                "role": "user",
                "content": (
                    "Success criteria: "
                    + json.dumps(state.success_criteria)
                ),
            },
            {
                "role": "user",
                "content": f"Draft answer:\n\n{state.draft}",
            },
        ]
        if state.evidence:
            input_items.append(
                {
                    "role": "user",
                    "content": (
                        "Evidence (tool outputs): "
                        + json.dumps(state.evidence[-10:])
                    ),
                }
            )
        input_items.append(
            {
                "role": "user",
                "content": f"Work log: {json.dumps(state.work_log[-10:])}",
            }
        )
        input_items.append(
            {
                "role": "user",
                "content": (
                    f"Loop {state.loop_count}/{state.tool_policy.max_loops}"
                ),
            }
        )

        schema = _strict_schema(JudgeVerdict)

        response = await self._client.responses.create(
            model=self.model,
            instructions=instructions,
            input=input_items,
            text={
                "format": {
                    "type": "json_schema",
                    "name": "judge_verdict",
                    "strict": True,
                    "schema": schema,
                }
            },
            store=False,
        )

        verdict = JudgeVerdict.model_validate_json(response.output_text)
        state.confidence = verdict.confidence
        state.issues = verdict.issues
        state.last_node = NodeName.JUDGE
        return state, verdict

    # ── Private helpers ───────────────────────────────────────────────

    def _init_state(
        self, user_input: str, context: str | None
    ) -> AgentState:
        state = AgentState(
            goal=user_input,
            mode=self.profile.mode,
            tool_policy=ToolPolicy(
                allowed_tools=self.profile.allowed_tools.copy(),
                max_tool_calls=self.profile.max_tool_calls,
                max_loops=self.profile.max_loops,
                max_runtime_s=self.profile.max_runtime_s,
            ),
        )
        if context:
            state.constraints.append(f"Context: {context}")
        return state

    def _build_solve_instructions(self, state: AgentState) -> str:
        instructions = (
            self.profile.solve_instructions or DEFAULT_SOLVE_INSTRUCTIONS
        )
        instructions += f"\n\n### Current Plan\n{state.plan_md}"
        if state.issues:
            instructions += "\n\n### Issues to Fix\n" + "\n".join(
                f"- {i}" for i in state.issues
            )
        if self.profile.formatting_style != "bullets":
            instructions += (
                f"\n\nFormat the answer as: {self.profile.formatting_style}"
            )
        return instructions

    def _build_solve_input(self, state: AgentState) -> list[Any]:
        input_items: list[Any] = [
            {"role": "user", "content": f"Goal: {state.goal}"},
        ]
        if state.evidence:
            input_items.append(
                {
                    "role": "user",
                    "content": (
                        "Evidence gathered: "
                        + json.dumps(state.evidence[-10:])
                    ),
                }
            )
        if state.draft:
            input_items.append(
                {
                    "role": "user",
                    "content": (
                        "Previous draft (needs improvement):\n" + state.draft
                    ),
                }
            )
        return input_items

    def _build_tools_list(self, state: AgentState) -> list[dict]:
        """Build the tools list for the Solve node."""
        tools = self._registry.to_responses_tools(
            allowed=state.tool_policy.allowed_tools
        )
        if self.profile.use_native_web_search:
            tools.append({"type": "web_search_preview"})
        return tools

    async def _execute_tool(
        self, name: str, arguments_json: str
    ) -> dict[str, Any]:
        """Execute a registered tool, returning the result dict."""
        tool = self._registry.get(name)
        if not tool:
            return {"error": f"Tool '{name}' not found in registry"}
        try:
            args = json.loads(arguments_json)
            return await tool.run(**args)
        except json.JSONDecodeError as exc:
            return {"error": f"Invalid JSON arguments: {exc}"}
        except Exception as exc:
            return {"error": f"Tool execution failed: {exc}"}

    def _trace_event(
        self, node: NodeName, state: AgentState, details: str
    ) -> TraceEvent:
        return TraceEvent(
            node=node,
            timestamp=datetime.now(timezone.utc).isoformat(),
            state_snapshot={
                "plan_md": state.plan_md[:200],
                "draft": state.draft[:200],
                "confidence": state.confidence,
                "loop_count": state.loop_count,
                "tool_calls_used": state.tool_calls_used,
                "issues": state.issues[:5],
            },
            details=details,
        )
