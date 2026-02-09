from __future__ import annotations

import json
import time
from typing import Any, AsyncGenerator

from easy_agent.model import ResponsesModel
from easy_agent.profile import Profile
from easy_agent.tools import ToolRegistry
from easy_agent.types import (
    AgentResult,
    AgentState,
    Decision,
    DraftDeltaEvent,
    FinishedEvent,
    JudgeVerdict,
    JudgeVerdictEvent,
    LoopTarget,
    NodeName,
    NodeStartEvent,
    PlanGeneratedEvent,
    RouterOutput,
    ToolCallArgsDeltaEvent,
    ToolCallStartEvent,
    ToolPolicy,
    ToolResultEvent,
    TraceEvent,
    now_utc_iso,
)


class AgentLoop:
    def __init__(self, *, profile: Profile, model: ResponsesModel, registry: ToolRegistry) -> None:
        self.profile = profile
        self.model = model
        self.registry = registry

    async def run(self, user_input: str, *, context: str | None = None) -> AgentResult:
        state = self._init_state(user_input, context)
        trace: list[TraceEvent] = []
        start = time.monotonic()

        if self.profile.enable_router:
            state = await self._route(state)
            trace.append(self._trace_event(NodeName.ROUTER, state, "Initial plan"))

        while True:
            if state.loop_count >= state.tool_policy.max_loops:
                state.work_log.append(f"Hard stop: max loops ({state.tool_policy.max_loops}) reached")
                break
            if time.monotonic() - start > state.tool_policy.max_runtime_s:
                state.work_log.append(f"Hard stop: runtime ({state.tool_policy.max_runtime_s}s) exceeded")
                break

            state = await self._solve(state)
            trace.append(self._trace_event(NodeName.SOLVE, state, "Execution"))

            if not self.profile.enable_judge:
                break

            if self.profile.judge_every_loop:
                state, verdict = await self._judge(state)
                trace.append(self._trace_event(NodeName.JUDGE, state, f"Verdict: {verdict.decision.value}"))
                if verdict.decision == Decision.FINISH:
                    state.loop_count += 1
                    break
                state.loop_count += 1
                if verdict.replan_required or verdict.loop_target == LoopTarget.ROUTER or self.profile.router_every_loop:
                    if self.profile.enable_router:
                        state = await self._route(state)
                        trace.append(self._trace_event(NodeName.ROUTER, state, "Re-plan"))
                else:
                    state.issues = verdict.issues
            else:
                state.loop_count += 1
                if state.loop_count >= state.tool_policy.max_loops:
                    break

        state.runtime_metrics = {
            "wall_time_ms": int((time.monotonic() - start) * 1000),
            "tool_failures": sum(1 for s in state.tool_stats if s.get("error")),
            "recovery_attempts_used": state.recovery_attempts_used,
        }
        if hasattr(self.model, "metrics"):
            state.llm_metrics = self.model.metrics()
        return AgentResult(final_answer=state.draft or "No answer generated.", state=state, trace=trace)

    async def stream(self, user_input: str, *, context: str | None = None) -> AsyncGenerator[Any, None]:
        state = self._init_state(user_input, context)
        trace: list[TraceEvent] = []
        start = time.monotonic()

        if self.profile.enable_router:
            yield NodeStartEvent(node=NodeName.ROUTER)
            state = await self._route(state)
            trace.append(self._trace_event(NodeName.ROUTER, state, "Initial plan"))
            yield PlanGeneratedEvent(plan_md=state.plan_md, mode=state.mode, success_criteria=state.success_criteria, tool_policy=state.tool_policy)

        while True:
            if state.loop_count >= state.tool_policy.max_loops:
                state.work_log.append(f"Hard stop: max loops ({state.tool_policy.max_loops}) reached")
                break
            if time.monotonic() - start > state.tool_policy.max_runtime_s:
                state.work_log.append(f"Hard stop: runtime ({state.tool_policy.max_runtime_s}s) exceeded")
                break

            yield NodeStartEvent(node=NodeName.SOLVE)
            async for evt in self._solve_stream(state):
                yield evt
            trace.append(self._trace_event(NodeName.SOLVE, state, "Execution"))

            if not self.profile.enable_judge:
                break

            if self.profile.judge_every_loop:
                yield NodeStartEvent(node=NodeName.JUDGE)
                state, verdict = await self._judge(state)
                trace.append(self._trace_event(NodeName.JUDGE, state, f"Verdict: {verdict.decision.value}"))
                yield JudgeVerdictEvent(
                    decision=verdict.decision,
                    loop_target=verdict.loop_target,
                    confidence=verdict.confidence,
                    issues=verdict.issues,
                    fix_instructions=verdict.fix_instructions,
                    replan_required=verdict.replan_required,
                )
                state.loop_count += 1
                if verdict.decision == Decision.FINISH:
                    break
                if verdict.replan_required or verdict.loop_target == LoopTarget.ROUTER or self.profile.router_every_loop:
                    if self.profile.enable_router:
                        yield NodeStartEvent(node=NodeName.ROUTER)
                        state = await self._route(state)
                        trace.append(self._trace_event(NodeName.ROUTER, state, "Re-plan"))
                        yield PlanGeneratedEvent(plan_md=state.plan_md, mode=state.mode, success_criteria=state.success_criteria, tool_policy=state.tool_policy)
                else:
                    state.issues = verdict.issues
            else:
                state.loop_count += 1
                if state.loop_count >= state.tool_policy.max_loops:
                    break

        state.runtime_metrics = {
            "wall_time_ms": int((time.monotonic() - start) * 1000),
            "tool_failures": sum(1 for s in state.tool_stats if s.get("error")),
            "recovery_attempts_used": state.recovery_attempts_used,
        }
        if hasattr(self.model, "metrics"):
            state.llm_metrics = self.model.metrics()
        yield FinishedEvent(result=AgentResult(final_answer=state.draft or "No answer generated.", state=state, trace=trace))

    def _init_state(self, user_input: str, context: str | None) -> AgentState:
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

    async def _route(self, state: AgentState) -> AgentState:
        input_items: list[Any] = [{"role": "user", "content": f"Goal: {state.goal}"}]
        if state.constraints:
            input_items.append({"role": "user", "content": f"Constraints: {json.dumps(state.constraints)}"})
        if state.issues:
            input_items.append({"role": "user", "content": f"Previous issues: {json.dumps(state.issues)}"})
        input_items.append({"role": "user", "content": f"Available tools: {json.dumps([t.name for t in self.registry.list_tools()])}"})

        raw = await self.model.create_json(
            instructions=f"{self.profile.system_prompt}\n\n{self.profile.router_prompt}",
            input_items=input_items,
            schema_name="router_output",
            schema_model=RouterOutput,
        )
        router_out = RouterOutput.model_validate_json(raw)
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

    def _build_tools_list(self, state: AgentState) -> list[dict[str, Any]]:
        return self.registry.to_responses_tools(allowed=state.tool_policy.allowed_tools)

    def _build_solve_input(self, state: AgentState) -> list[Any]:
        items: list[Any] = [{"role": "user", "content": f"Goal: {state.goal}"}]
        if state.plan_md:
            items.append({"role": "user", "content": f"Plan:\n{state.plan_md}"})
        if state.issues:
            items.append({"role": "user", "content": f"Issues to fix: {json.dumps(state.issues)}"})
        if state.failed_attempts:
            items.append(
                {
                    "role": "user",
                    "content": "Recent failed strategies (avoid repeating unchanged): "
                    + json.dumps(state.failed_attempts[-8:]),
                }
            )
        if state.evidence:
            items.append({"role": "user", "content": f"Evidence: {json.dumps(state.evidence[-10:])}"})
        if state.draft:
            items.append({"role": "user", "content": f"Previous draft:\n{state.draft}"})
        return items

    async def _solve(self, state: AgentState) -> AgentState:
        input_items = self._build_solve_input(state)
        instructions = (
            f"{self.profile.system_prompt}\n\n{self.profile.solve_prompt}\n\n"
            "Operational guardrails:\n"
            "- Keep timeout_s <= 120 unless user explicitly needs longer.\n"
            "- Avoid chmod unless execution requires it.\n"
            "- After generating files, verify outputs using read_file.\n"
            "- Prefer stable relative paths in the workspace.\n\n"
            f"Format: {self.profile.formatting_style}"
        )
        tools = self._build_tools_list(state)
        remaining = max(0, state.tool_policy.max_tool_calls - state.tool_calls_used)

        for _ in range(6):
            kwargs: dict[str, Any] = {"instructions": instructions, "input": input_items}
            if tools and remaining > 0:
                kwargs["tools"] = tools
                kwargs["max_tool_calls"] = remaining
            response = await self.model.create(**kwargs)

            fn_calls = [item for item in response.output if getattr(item, "type", None) == "function_call"]
            if not fn_calls:
                state.draft = response.output_text or ""
                break

            input_items.extend(response.output)
            for fc in fn_calls:
                tool_started = time.monotonic()
                state.tool_calls_used += 1
                remaining = max(0, state.tool_policy.max_tool_calls - state.tool_calls_used)
                result = await self._execute_tool(state, fc.name, fc.arguments)
                state.evidence.append({"tool": fc.name, "args": fc.arguments, "result": result})
                state.tool_stats.append(
                    {
                        "tool": fc.name,
                        "call_id": fc.call_id,
                        "duration_ms": int((time.monotonic() - tool_started) * 1000),
                        "error": "error" in result,
                    }
                )
                state.work_log.append(f"Tool '{fc.name}' -> {json.dumps(result)[:200]}")
                if "error" in result:
                    state.recovery_attempts_used += int(result.get("_recovery_attempts", 0))
                    input_items.append(
                        {
                            "role": "user",
                            "content": (
                                f"Tool '{fc.name}' failed with error: {result.get('error')}. "
                                "Propose a materially different strategy and try again."
                            ),
                        }
                    )
                input_items.append({"type": "function_call_output", "call_id": fc.call_id, "output": json.dumps(result)})
            if remaining <= 0:
                tools = []

        state.last_node = NodeName.SOLVE
        return state

    async def _solve_stream(self, state: AgentState) -> AsyncGenerator[Any, None]:
        input_items = self._build_solve_input(state)
        instructions = (
            f"{self.profile.system_prompt}\n\n{self.profile.solve_prompt}\n\n"
            "Operational guardrails:\n"
            "- Keep timeout_s <= 120 unless user explicitly needs longer.\n"
            "- Avoid chmod unless execution requires it.\n"
            "- After generating files, verify outputs using read_file.\n"
            "- Prefer stable relative paths in the workspace.\n\n"
            f"Format: {self.profile.formatting_style}"
        )
        tools = self._build_tools_list(state)
        remaining = max(0, state.tool_policy.max_tool_calls - state.tool_calls_used)
        draft_parts: list[str] = []

        for _ in range(6):
            kwargs: dict[str, Any] = {"instructions": instructions, "input": input_items, "stream": True}
            if tools and remaining > 0:
                kwargs["tools"] = tools
                kwargs["max_tool_calls"] = remaining

            stream = await self.model.create(**kwargs)
            fn_calls: dict[int, dict[str, str]] = {}
            final_response = None

            async for event in stream:
                etype = getattr(event, "type", "")
                if etype == "response.output_item.added":
                    item = getattr(event, "item", None)
                    if item and getattr(item, "type", None) == "function_call":
                        idx = getattr(event, "output_index", 0)
                        fn_calls[idx] = {"name": item.name, "call_id": getattr(item, "call_id", ""), "arguments": ""}
                        yield ToolCallStartEvent(name=item.name, call_id=getattr(item, "call_id", ""))
                elif etype == "response.function_call_arguments.delta":
                    idx = getattr(event, "output_index", 0)
                    delta = getattr(event, "delta", "")
                    if idx in fn_calls:
                        fn_calls[idx]["arguments"] += delta
                        yield ToolCallArgsDeltaEvent(call_id=fn_calls[idx]["call_id"], delta=delta)
                elif etype == "response.output_text.delta":
                    delta = getattr(event, "delta", "")
                    draft_parts.append(delta)
                    yield DraftDeltaEvent(text=delta)
                elif etype == "response.completed":
                    final_response = getattr(event, "response", None)

            if not fn_calls:
                state.draft = "".join(draft_parts)
                break

            if final_response and hasattr(final_response, "output"):
                input_items.extend(final_response.output)

            for fc in fn_calls.values():
                tool_started = time.monotonic()
                state.tool_calls_used += 1
                remaining = max(0, state.tool_policy.max_tool_calls - state.tool_calls_used)
                result = await self._execute_tool(state, fc["name"], fc["arguments"])
                state.evidence.append({"tool": fc["name"], "args": fc["arguments"], "result": result})
                state.tool_stats.append(
                    {
                        "tool": fc["name"],
                        "call_id": fc["call_id"],
                        "duration_ms": int((time.monotonic() - tool_started) * 1000),
                        "error": "error" in result,
                    }
                )
                state.work_log.append(f"Tool '{fc['name']}' -> {json.dumps(result)[:200]}")
                if "error" in result:
                    state.recovery_attempts_used += int(result.get("_recovery_attempts", 0))
                    input_items.append(
                        {
                            "role": "user",
                            "content": (
                                f"Tool '{fc['name']}' failed with error: {result.get('error')}. "
                                "Do not repeat the same strategy; adjust command/path/approach."
                            ),
                        }
                    )
                yield ToolResultEvent(name=fc["name"], call_id=fc["call_id"], result=result)
                input_items.append({"type": "function_call_output", "call_id": fc["call_id"], "output": json.dumps(result)})

            if remaining <= 0:
                tools = []

        state.last_node = NodeName.SOLVE

    async def _judge(self, state: AgentState) -> tuple[AgentState, JudgeVerdict]:
        input_items: list[Any] = [
            {"role": "user", "content": f"Goal: {state.goal}"},
            {"role": "user", "content": f"Success criteria: {json.dumps(state.success_criteria)}"},
            {"role": "user", "content": f"Draft answer:\n\n{state.draft}"},
            {"role": "user", "content": f"Evidence: {json.dumps(state.evidence[-10:])}"},
            {"role": "user", "content": f"Work log: {json.dumps(state.work_log[-10:])}"},
        ]
        raw = await self.model.create_json(
            instructions=f"{self.profile.system_prompt}\n\n{self.profile.judge_prompt}",
            input_items=input_items,
            schema_name="judge_verdict",
            schema_model=JudgeVerdict,
        )
        verdict = JudgeVerdict.model_validate_json(raw)
        state.confidence = verdict.confidence
        state.issues = verdict.issues
        state.last_node = NodeName.JUDGE
        return state, verdict

    async def _execute_tool(self, state: AgentState, name: str, arguments_json: str) -> dict[str, Any]:
        tool = self.registry.get(name)
        if not tool:
            return {"error": f"Tool '{name}' not found"}
        try:
            args = json.loads(arguments_json)
            attempts = max(1, int(self.profile.max_recovery_attempts_per_tool))
            recovery_attempts = 0
            current_args = args
            last_result: dict[str, Any] = {"error": "unknown"}

            for attempt_index in range(attempts):
                signature = self._strategy_signature(name, current_args)
                if self._signature_failed_recently(state, signature):
                    last_result = {
                        "error": "Repeated failed strategy blocked; choose a different approach.",
                        "_blocked_signature": signature,
                    }
                    break

                result = await tool.run(**current_args)
                if "error" not in result:
                    result["_recovery_attempts"] = recovery_attempts
                    return result

                self._record_failed_strategy(
                    state=state,
                    tool=name,
                    args=current_args,
                    error=str(result.get("error", "unknown")),
                    signature=signature,
                )
                last_result = result
                if attempt_index >= attempts - 1:
                    break

                retry_args = self._retry_args(name, current_args, str(result.get("error", "")), attempt_index)
                if retry_args is None or retry_args == current_args:
                    break
                current_args = retry_args
                recovery_attempts += 1

            last_result["_recovery_attempts"] = recovery_attempts
            return last_result
        except json.JSONDecodeError as exc:
            return {"error": f"Invalid JSON arguments: {exc}"}
        except Exception as exc:
            return {"error": f"Tool execution failed: {exc}"}

    def _retry_args(
        self, name: str, args: dict[str, Any], error: str, attempt_index: int
    ) -> dict[str, Any] | None:
        msg = str(error).lower()
        if name == "run_shell":
            retry = dict(args)
            cmd = str(retry.get("command", ""))
            if attempt_index == 0 and " && " in cmd and cmd.strip().startswith("cd "):
                retry["command"] = cmd.split("&&", 1)[1].strip()
            elif attempt_index == 1 and ("cwd" in msg or "working_directory" in msg or "does not exist" in msg):
                retry["working_directory"] = None
            elif attempt_index == 2:
                retry["command"] = f"pwd && ls -la && {cmd}"
            if retry != args:
                return retry
            return None
        if name in {"read_file", "edit_file"}:
            retry = dict(args)
            path = str(retry.get("path", ""))
            if attempt_index == 0 and path.startswith("/workspace/"):
                retry["path"] = path[len("/workspace/") :]
                return retry
            if attempt_index == 1 and path and not path.startswith("/workspace/"):
                retry["path"] = f"/workspace/{path.lstrip('/')}"
                return retry
        return None

    def _strategy_signature(self, tool_name: str, args: dict[str, Any]) -> str:
        return f"{tool_name}:{json.dumps(args, sort_keys=True, ensure_ascii=False)}"

    def _signature_failed_recently(self, state: AgentState, signature: str) -> bool:
        recent = state.failed_attempts[-self.profile.failed_strategy_memory :]
        return any(item.get("signature") == signature for item in recent)

    def _record_failed_strategy(
        self,
        *,
        state: AgentState,
        tool: str,
        args: dict[str, Any],
        error: str,
        signature: str,
    ) -> None:
        state.failed_attempts.append(
            {
                "tool": tool,
                "args": args,
                "error": error,
                "signature": signature,
            }
        )
        if len(state.failed_attempts) > self.profile.failed_strategy_memory:
            state.failed_attempts = state.failed_attempts[-self.profile.failed_strategy_memory :]

    def _trace_event(self, node: NodeName, state: AgentState, details: str) -> TraceEvent:
        return TraceEvent(
            node=node,
            timestamp=now_utc_iso(),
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
