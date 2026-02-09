from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class TurnMessage(BaseModel):
    role: str
    text: str


class SessionMemory(BaseModel):
    updated_at: str
    turns: list[TurnMessage] = Field(default_factory=list)


class ChatExport(BaseModel):
    metadata: dict[str, Any]
    turns: list[TurnMessage] = Field(default_factory=list)


class TurnState(BaseModel):
    goal: str
    mode: str
    tool_policy: dict[str, Any]
    plan_md: str
    draft: str
    loop_count: int
    tool_calls_used: int


class SessionStore:
    def __init__(self, root: str, profile: str) -> None:
        now = datetime.now()
        self.session_dir = Path(root) / now.strftime("%Y-%m-%d") / f"run-{now.strftime('%H%M%S')}-{profile}"
        self.session_dir.mkdir(parents=True, exist_ok=True)

    def path(self, name: str) -> Path:
        return self.session_dir / name

    def append_jsonl(self, path: Path, row: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")

    def write_json(self, path: Path, payload: Any) -> None:
        self._validate_json_payload(path, payload)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    def write_text(self, path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_chat_exports(self, history: list[dict[str, str]], metadata: dict[str, Any]) -> None:
        self.write_json(self.path("chat-export.json"), {"metadata": metadata, "turns": history})
        lines = ["# Chat Export", "", "## Metadata", ""]
        for key in sorted(metadata):
            lines.append(f"- {key}: {metadata[key]}")
        lines.extend(["", "## Conversation", ""])
        for msg in history:
            lines.append(f"### {msg['role'].capitalize()}")
            lines.append("")
            lines.append(msg["text"])
            lines.append("")
        self.write_text(self.path("chat-export.md"), "\n".join(lines))

    def _validate_json_payload(self, path: Path, payload: Any) -> None:
        name = path.name
        if name == "session-memory.json":
            SessionMemory.model_validate(payload)
            return
        if name == "chat-export.json":
            ChatExport.model_validate(payload)
            return
        if re.match(r"^turn-\d{2}-state\.json$", name):
            TurnState.model_validate(payload)
            return
        if re.match(r"^turn-\d{2}-evidence\.json$", name):
            if not isinstance(payload, list):
                raise ValueError("turn evidence payload must be a list")
