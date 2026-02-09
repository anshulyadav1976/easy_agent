from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field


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


class ToolPolicy(BaseModel):
    allowed_tools: list[str] = Field(default_factory=lambda: ["read_file", "edit_file", "run_shell"])
    max_tool_calls: int = 20
    max_loops: int = 4
    max_runtime_s: int = 300


class RouterOutput(BaseModel):
    mode: Mode = Mode.ACCURATE
    tool_policy: ToolPolicy = Field(default_factory=ToolPolicy)
    plan_md: str = ""
    success_criteria: list[str] = Field(default_factory=list)


class JudgeVerdict(BaseModel):
    decision: Decision
    loop_target: LoopTarget = LoopTarget.NONE
    issues: list[str] = Field(default_factory=list)
    fix_instructions: list[str] = Field(default_factory=list)
    replan_required: bool = False
    confidence: float = Field(ge=0.0, le=1.0)


class AgentState(BaseModel):
    goal: str = ""
    constraints: list[str] = Field(default_factory=list)
    mode: Mode = Mode.ACCURATE
    tool_policy: ToolPolicy = Field(default_factory=ToolPolicy)
    plan_md: str = ""
    success_criteria: list[str] = Field(default_factory=list)
    evidence: list[dict[str, Any]] = Field(default_factory=list)
    tool_stats: list[dict[str, Any]] = Field(default_factory=list)
    failed_attempts: list[dict[str, Any]] = Field(default_factory=list)
    work_log: list[str] = Field(default_factory=list)
    draft: str = ""
    confidence: float = 0.0
    issues: list[str] = Field(default_factory=list)
    loop_count: int = 0
    tool_calls_used: int = 0
    recovery_attempts_used: int = 0
    last_node: Optional[NodeName] = None
    llm_metrics: dict[str, Any] = Field(default_factory=dict)
    runtime_metrics: dict[str, Any] = Field(default_factory=dict)


class TraceEvent(BaseModel):
    node: NodeName
    timestamp: str
    state_snapshot: dict[str, Any] = Field(default_factory=dict)
    details: str = ""


class AgentResult(BaseModel):
    final_answer: str
    state: AgentState
    trace: list[TraceEvent] = Field(default_factory=list)


class NodeStartEvent(BaseModel):
    type: Literal["node_start"] = "node_start"
    node: NodeName


class PlanGeneratedEvent(BaseModel):
    type: Literal["plan_generated"] = "plan_generated"
    plan_md: str
    mode: Mode = Mode.ACCURATE
    success_criteria: list[str] = Field(default_factory=list)
    tool_policy: ToolPolicy = Field(default_factory=ToolPolicy)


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
    call_id: str
    result: dict[str, Any]


class DraftDeltaEvent(BaseModel):
    type: Literal["draft_delta"] = "draft_delta"
    text: str


class JudgeVerdictEvent(BaseModel):
    type: Literal["judge_verdict"] = "judge_verdict"
    decision: Decision
    loop_target: LoopTarget = LoopTarget.NONE
    confidence: float
    issues: list[str]
    fix_instructions: list[str] = Field(default_factory=list)
    replan_required: bool = False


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


def now_utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
