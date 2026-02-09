from __future__ import annotations

from copy import deepcopy
from typing import Literal

from pydantic import BaseModel, Field

from easy_agent.prompts import (
    DEFAULT_JUDGE_PROMPT,
    DEFAULT_ROUTER_PROMPT,
    DEFAULT_SOLVE_PROMPT,
    DEFAULT_SYSTEM_PROMPT,
)
from easy_agent.types import Mode


class Profile(BaseModel):
    name: str = "default"
    mode: Mode = Mode.ACCURATE

    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    router_prompt: str = DEFAULT_ROUTER_PROMPT
    solve_prompt: str = DEFAULT_SOLVE_PROMPT
    judge_prompt: str = DEFAULT_JUDGE_PROMPT

    max_loops: int = 4
    max_tool_calls: int = 20
    max_runtime_s: int = 300
    max_recovery_attempts_per_tool: int = 3
    failed_strategy_memory: int = 40

    enable_router: bool = True
    enable_judge: bool = True
    router_every_loop: bool = False
    judge_every_loop: bool = True

    formatting_style: Literal["prose", "bullets", "json"] = "prose"
    allowed_tools: list[str] = Field(
        default_factory=lambda: ["read_file", "edit_file", "run_shell"]
    )


def default_profile() -> Profile:
    return Profile(name="default")


def coding_profile() -> Profile:
    return Profile(
        name="coding",
        max_loops=5,
        max_tool_calls=30,
        max_runtime_s=480,
        solve_prompt=(
            "You are the Solver for coding tasks. Inspect before editing, make"
            " targeted changes, and validate with tests or checks. Prefer"
            " conservative shell timeouts and verify generated files by reading them."
        ),
    )


def resolve_profile(profile: Profile | str) -> Profile:
    if isinstance(profile, Profile):
        return deepcopy(profile)
    if profile == "coding":
        return coding_profile()
    return default_profile()
