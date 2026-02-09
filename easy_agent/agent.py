from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, AsyncGenerator, Generator

from easy_agent.environment import E2BEnvironment, LocalEnvironment
from easy_agent.loop import AgentLoop
from easy_agent.model import ResponsesModel
from easy_agent.profile import Profile, resolve_profile
from easy_agent.session import SessionStore
from easy_agent.tools import Tool, ToolRegistry, default_tools
from easy_agent.types import AgentResult, StreamEvent


def _parse_env_file(path: Path) -> None:
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().lstrip("\ufeff")
        value = value.strip().strip('"').strip("'")
        if key and (key not in os.environ or not os.environ.get(key)):
            os.environ[key] = value


def _load_env_candidates() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    for candidate in [Path(".env"), repo_root / ".env"]:
        _parse_env_file(candidate)
    # Compatibility fallback for local env naming.
    if not os.getenv("E2B_API_KEY") and os.getenv("e2b_key"):
        os.environ["E2B_API_KEY"] = str(os.getenv("e2b_key"))


class EasyAgent:
    def __init__(
        self,
        *,
        profile: Profile | str = "default",
        model: str = "gpt-5-nano",
        api_key: str | None = None,
        base_url: str | None = None,
        environment_backend: str = "e2b",
        workspace_root: str | None = None,
        e2b_template: str | None = None,
        e2b_timeout_s: int = 300,
        e2b_verbose: bool = False,
        tools: list[Tool] | None = None,
    ) -> None:
        self.profile = resolve_profile(profile)
        self.model_name = model
        self.model = ResponsesModel(model=model, api_key=api_key, base_url=base_url)

        if environment_backend == "local":
            self.environment = LocalEnvironment(workspace_root=workspace_root)
        else:
            self.environment = E2BEnvironment(
                workspace_root=workspace_root or "/workspace",
                timeout_s=e2b_timeout_s,
                template=e2b_template,
                metadata={"framework": "easy_agent", "profile": self.profile.name},
                verbose=e2b_verbose,
            )

        self.registry = ToolRegistry()
        for tool in tools or default_tools(self.environment):
            self.registry.register(tool)
        self.loop = AgentLoop(profile=self.profile, model=self.model, registry=self.registry)

    def run(self, user_input: str, *, context: str | None = None) -> AgentResult:
        return asyncio.run(self.arun(user_input, context=context))

    async def arun(self, user_input: str, *, context: str | None = None) -> AgentResult:
        result = await self.loop.run(user_input, context=context)
        await self.environment.close()
        return result

    def stream(self, user_input: str, *, context: str | None = None) -> Generator[StreamEvent, None, None]:
        event_loop = asyncio.new_event_loop()
        try:
            agen = self.astream(user_input, context=context)
            while True:
                try:
                    event = event_loop.run_until_complete(agen.__anext__())
                    yield event
                except StopAsyncIteration:
                    break
        finally:
            event_loop.close()

    async def astream(self, user_input: str, *, context: str | None = None) -> AsyncGenerator[StreamEvent, None]:
        async for evt in self.loop.stream(user_input, context=context):
            yield evt
        await self.environment.close()


def create(
    *,
    profile: Profile | str = "default",
    model: str = "gpt-5-nano",
    api_key: str | None = None,
    base_url: str | None = None,
    environment_backend: str = "e2b",
    workspace_root: str | None = None,
    e2b_template: str | None = None,
    e2b_timeout_s: int = 300,
    e2b_verbose: bool = False,
) -> EasyAgent:
    return EasyAgent(
        profile=profile,
        model=model,
        api_key=api_key,
        base_url=base_url,
        environment_backend=environment_backend,
        workspace_root=workspace_root,
        e2b_template=e2b_template,
        e2b_timeout_s=e2b_timeout_s,
        e2b_verbose=e2b_verbose,
    )


def ask(
    prompt: str,
    *,
    profile: Profile | str = "default",
    model: str = "gpt-5-nano",
    api_key: str | None = None,
    base_url: str | None = None,
    environment_backend: str = "e2b",
    workspace_root: str | None = None,
) -> AgentResult:
    agent = create(
        profile=profile,
        model=model,
        api_key=api_key,
        base_url=base_url,
        environment_backend=environment_backend,
        workspace_root=workspace_root,
    )
    return agent.run(prompt)


def _cli_console_text(text: str) -> str:
    enc = sys.stdout.encoding or "utf-8"
    return text.encode(enc, errors="replace").decode(enc, errors="replace")


def _cli_env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _resolve_runtime(args: argparse.Namespace) -> dict[str, Any]:
    provider = (args.provider or os.getenv("AGENT_PROVIDER", "openai")).lower()
    model = args.model or os.getenv("AGENT_MODEL", "gpt-5-nano")
    base_url = args.base_url or os.getenv("AGENT_BASE_URL")
    api_key = args.api_key

    if provider == "openrouter":
        api_key = api_key or os.getenv("OPENROUTER_API_KEY") or os.getenv("openrouter_api_key")
        base_url = base_url or os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")
    else:
        api_key = api_key or os.getenv("OPENAI_API_KEY")

    if not api_key:
        raise ValueError("No API key found. Set OPENAI_API_KEY or OPENROUTER_API_KEY in .env or pass --api-key.")

    return {"provider": provider, "model": model, "base_url": base_url, "api_key": api_key}


def _safe_json_loads(raw: str) -> dict[str, Any] | None:
    try:
        val = json.loads(raw)
        if isinstance(val, dict):
            return val
    except Exception:
        return None
    return None


def _tool_args_summary(tool: str, args: dict[str, Any] | None) -> str:
    if not args:
        return ""
    if tool == "run_shell":
        return f"command={args.get('command','')} | cwd={args.get('working_directory') or '.'}"
    if tool in {"read_file", "edit_file"}:
        keys = [k for k in ["path", "operation", "max_lines"] if k in args]
        return ", ".join(f"{k}={args[k]}" for k in keys)
    return ", ".join(f"{k}={v}" for k, v in list(args.items())[:4])


def _tool_result_summary(result: dict[str, Any]) -> str:
    if "error" in result:
        return f"error={result['error']}"
    if "exit_code" in result:
        return f"exit_code={result['exit_code']} truncated={result.get('truncated')}"
    if "lines_read" in result:
        return f"lines_read={result['lines_read']} truncated={result.get('truncated')}"
    if "replacements" in result:
        return f"replacements={result['replacements']}"
    if "bytes_written" in result:
        return f"bytes_written={result['bytes_written']}"
    if "duration_ms" in result:
        return f"duration_ms={result['duration_ms']}"
    return "ok"


def _run_turn(agent: EasyAgent, store: SessionStore, turn_index: int, prompt: str, context: str | None, root_plan_path: Path) -> AgentResult:
    turn_prefix = f"turn-{turn_index:02d}"
    turn_events = store.path(f"{turn_prefix}-events.jsonl")
    turn_plan = store.path(f"{turn_prefix}-plan.md")
    turn_state = store.path(f"{turn_prefix}-state.json")
    turn_evidence = store.path(f"{turn_prefix}-evidence.json")

    args_by_call_id: dict[str, str] = {}
    tool_name_by_call_id: dict[str, str] = {}
    started_by_call_id: dict[str, float] = {}
    draft_started = False
    final_result: AgentResult | None = None
    turn_started = time.monotonic()

    print("=" * 80)
    print(_cli_console_text(f"Turn {turn_index}"))
    print("=" * 80)
    print(_cli_console_text(f"User: {prompt}"))
    print("-" * 80)

    for event in agent.stream(prompt, context=context):
        row: dict[str, Any] = {"type": event.type}
        if event.type == "node_start":
            if draft_started:
                print()
                draft_started = False
            print(_cli_console_text(f"\n[{event.node.value.upper()}]"))
            row["node"] = event.node.value
        elif event.type == "plan_generated":
            root_plan_path.parent.mkdir(parents=True, exist_ok=True)
            root_plan_path.write_text(event.plan_md, encoding="utf-8")
            store.write_text(turn_plan, event.plan_md)
            store.write_text(store.path("plan.md"), event.plan_md)
            print(_cli_console_text(f"  mode={event.mode.value} budgets(tool_calls={event.tool_policy.max_tool_calls}, loops={event.tool_policy.max_loops}, runtime_s={event.tool_policy.max_runtime_s})"))
            row["plan_md"] = event.plan_md
        elif event.type == "tool_call_start":
            tool_name_by_call_id[event.call_id] = event.name
            args_by_call_id[event.call_id] = ""
            started_by_call_id[event.call_id] = time.monotonic()
            print(_cli_console_text(f"  tool:start {event.name} call_id={event.call_id}"))
            row["tool"] = event.name
            row["call_id"] = event.call_id
        elif event.type == "tool_call_args_delta":
            args_by_call_id[event.call_id] = args_by_call_id.get(event.call_id, "") + event.delta
            # Keep argument deltas in memory only to avoid massive event logs.
            continue
        elif event.type == "tool_result":
            parsed_args = _safe_json_loads(args_by_call_id.get(event.call_id, ""))
            elapsed_ms = int((time.monotonic() - started_by_call_id.get(event.call_id, time.monotonic())) * 1000)
            print(_cli_console_text(f"  tool:args  {event.name} {_tool_args_summary(event.name, parsed_args)}"))
            print(_cli_console_text(f"  tool:done  {event.name} {_tool_result_summary(event.result)} elapsed_ms={elapsed_ms}"))
            row["tool"] = event.name
            row["call_id"] = event.call_id
            row["args"] = parsed_args
            row["elapsed_ms"] = elapsed_ms
            row["result"] = event.result
        elif event.type == "draft_delta":
            if not draft_started:
                print("\n[DRAFT]")
                draft_started = True
            print(_cli_console_text(event.text), end="", flush=True)
            row["text"] = event.text
        elif event.type == "judge_verdict":
            if draft_started:
                print()
                draft_started = False
            print(_cli_console_text(f"  verdict={event.decision.value} confidence={event.confidence:.2f} loop_target={event.loop_target.value} replan={event.replan_required}"))
            row["decision"] = event.decision.value
            row["loop_target"] = event.loop_target.value
            row["confidence"] = event.confidence
            row["issues"] = event.issues
            row["fix_instructions"] = event.fix_instructions
            row["replan_required"] = event.replan_required
        elif event.type == "finished":
            final_result = event.result
            sandbox_id = None
            for ev in final_result.state.evidence:
                res = ev.get("result", {})
                if isinstance(res, dict) and res.get("sandbox_id"):
                    sandbox_id = res.get("sandbox_id")
                    break
            print("\n[FINISHED]")
            print(_cli_console_text(f"  loops={final_result.state.loop_count} tool_calls={final_result.state.tool_calls_used} confidence={final_result.state.confidence:.2f}"))
            print(
                _cli_console_text(
                    "  summary="
                    f"runtime_ms={final_result.state.runtime_metrics.get('wall_time_ms', int((time.monotonic()-turn_started)*1000))} "
                    f"tool_failures={final_result.state.runtime_metrics.get('tool_failures', 0)} "
                    f"recovery_attempts={final_result.state.runtime_metrics.get('recovery_attempts_used', 0)} "
                    f"model_calls={final_result.state.llm_metrics.get('model_calls', 0)} "
                    f"model_latency_ms={final_result.state.llm_metrics.get('total_model_latency_ms', 0)} "
                    f"tokens_in={final_result.state.llm_metrics.get('input_tokens', 0)} "
                    f"tokens_out={final_result.state.llm_metrics.get('output_tokens', 0)} "
                    f"sandbox_id={sandbox_id or 'n/a'}"
                )
            )

        store.append_jsonl(turn_events, row)

    if final_result is None:
        raise RuntimeError("Agent stream ended without finished event")

    store.write_json(turn_state, final_result.state.model_dump())
    store.write_json(turn_evidence, final_result.state.evidence)
    return final_result


def run_cli(argv: list[str] | None = None) -> int:
    _load_env_candidates()

    parser = argparse.ArgumentParser(description="easy_agent CLI")
    parser.add_argument("--model", default=None)
    parser.add_argument("--provider", choices=["openai", "openrouter"], default=None)
    parser.add_argument("--profile", choices=["default", "coding"], default="default")
    parser.add_argument("--api-key", default=None)
    parser.add_argument("--base-url", default=None)
    parser.add_argument("--environment", choices=["e2b", "local"], default=os.getenv("AGENT_ENVIRONMENT", "e2b"))
    parser.add_argument("--e2b-template", default=os.getenv("E2B_TEMPLATE"))
    parser.add_argument("--e2b-timeout-s", type=int, default=int(os.getenv("E2B_TIMEOUT_S", "300")))
    parser.add_argument("--e2b-verbose", action="store_true", default=_cli_env_bool("E2B_VERBOSE", False))
    parser.add_argument("--max-loops", type=int, default=None)
    parser.add_argument("--max-tool-calls", type=int, default=None)
    parser.add_argument("--max-runtime-s", type=int, default=None)
    parser.add_argument("--session-root", default=".agent-sessions")
    parser.add_argument("--plan-path", default="plan.md")
    parser.add_argument("prompt", nargs="?", default=None)
    args = parser.parse_args(argv)

    try:
        runtime = _resolve_runtime(args)
    except ValueError as exc:
        print(_cli_console_text(f"[config-error] {exc}"))
        return 1

    if args.e2b_verbose:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )

    profile = resolve_profile(args.profile)
    if args.max_loops is not None:
        profile.max_loops = args.max_loops
    if args.max_tool_calls is not None:
        profile.max_tool_calls = args.max_tool_calls
    if args.max_runtime_s is not None:
        profile.max_runtime_s = args.max_runtime_s

    store = SessionStore(args.session_root, profile.name)
    print(_cli_console_text(f"[session] {store.session_dir}"))
    print(_cli_console_text(f"[runtime] provider={runtime['provider']} model={runtime['model']} environment={args.environment}"))
    print(_cli_console_text("[help] Type 'exit' or 'quit' to stop."))

    history: list[dict[str, str]] = []
    pending_prompt = args.prompt
    turn = 1

    while True:
        if pending_prompt is None:
            user_prompt = input("\nYou> ").strip()
        else:
            user_prompt = pending_prompt.strip()
            pending_prompt = None

        if not user_prompt:
            continue
        if user_prompt.lower() in {"exit", "quit"}:
            store.write_chat_exports(
                history,
                {
                    "profile": profile.name,
                    "provider": runtime["provider"],
                    "model": runtime["model"],
                    "environment": args.environment,
                    "workspace_root": str(Path.cwd()),
                    "plan_path": args.plan_path,
                },
            )
            break

        agent = create(
            profile=profile,
            model=runtime["model"],
            api_key=runtime["api_key"],
            base_url=runtime["base_url"],
            environment_backend=args.environment,
            workspace_root=str(Path.cwd()) if args.environment == "local" else "/workspace",
            e2b_template=args.e2b_template,
            e2b_timeout_s=args.e2b_timeout_s,
            e2b_verbose=args.e2b_verbose,
        )

        context = f"Session artifacts directory: {store.session_dir}. Keep outputs concise and grounded."
        if history:
            context += "\nRecent conversation:\n" + json.dumps(history[-6:], ensure_ascii=False)

        result = _run_turn(agent=agent, store=store, turn_index=turn, prompt=user_prompt, context=context, root_plan_path=Path(args.plan_path))

        history.append({"role": "user", "text": user_prompt})
        history.append({"role": "assistant", "text": result.final_answer})
        store.append_jsonl(store.path("chat-log.jsonl"), {"turn": turn, "role": "user", "text": user_prompt})
        store.append_jsonl(store.path("chat-log.jsonl"), {"turn": turn, "role": "assistant", "text": result.final_answer})
        store.write_json(store.path("session-memory.json"), {"updated_at": datetime.now().isoformat(), "turns": history[-20:]})
        turn += 1

    return 0
