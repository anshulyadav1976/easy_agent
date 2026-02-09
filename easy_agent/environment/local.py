from __future__ import annotations

import asyncio
import os
import re
import time
from pathlib import Path
from typing import Any

from easy_agent.environment.base import Environment

_MAX_FILE_BYTES = 2_000_000
_MAX_OUTPUT_CHARS = 12_000
_DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/\b",
    r"\bshutdown\b",
    r"\breboot\b",
    r"\bpoweroff\b",
    r"\bformat\s+[a-zA-Z]:\b",
    r"\bmkfs\b",
]


class LocalEnvironment(Environment):
    def __init__(self, workspace_root: str | None = None) -> None:
        self.workspace_root = Path(workspace_root or os.getcwd()).resolve()

    def _resolve_path(self, path: str) -> Path:
        target = (self.workspace_root / path).resolve()
        if target != self.workspace_root and self.workspace_root not in target.parents:
            raise ValueError("path escapes workspace root")
        return target

    def _is_dangerous(self, command: str) -> bool:
        lower = command.lower()
        return any(re.search(pattern, lower) for pattern in _DANGEROUS_PATTERNS)

    async def run(self, command: str, cwd: str | None, timeout_s: int) -> dict[str, Any]:
        started = time.monotonic()
        timeout_s = max(1, min(int(timeout_s), 600))
        if self._is_dangerous(command):
            return {"error": "Blocked potentially destructive command.", "command": command}

        try:
            run_cwd = self._resolve_path(cwd or ".")
            if not run_cwd.is_dir():
                raise ValueError(f"Directory not found: {run_cwd}")
        except Exception as exc:
            return {"error": str(exc), "command": command}

        try:
            proc = await asyncio.create_subprocess_shell(
                command,
                cwd=str(run_cwd),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout_s)
        except asyncio.TimeoutError:
            return {"error": f"Command timed out after {timeout_s}s", "command": command, "cwd": str(run_cwd)}
        except Exception as exc:
            return {"error": f"Command failed to start: {exc}", "command": command, "cwd": str(run_cwd)}

        out = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")
        combined = (out + ("\n" + err if err else "")).strip()
        truncated = len(combined) > _MAX_OUTPUT_CHARS
        if truncated:
            combined = combined[:_MAX_OUTPUT_CHARS]

        return {
            "command": command,
            "cwd": str(run_cwd),
            "exit_code": proc.returncode,
            "output": combined,
            "truncated": truncated,
            "duration_ms": int((time.monotonic() - started) * 1000),
        }

    async def read(self, path: str, max_lines: int) -> dict[str, Any]:
        started = time.monotonic()
        try:
            target = self._resolve_path(path)
        except Exception as exc:
            return {"error": str(exc), "path": path}

        if not target.is_file():
            return {"error": f"File not found: {target}"}
        if target.stat().st_size > _MAX_FILE_BYTES:
            return {"error": f"File too large (> {_MAX_FILE_BYTES} bytes)", "path": str(target)}

        try:
            lines = []
            with target.open("r", encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if i >= max_lines:
                        break
                    lines.append(line)
            return {
                "content": "".join(lines),
                "lines_read": len(lines),
                "truncated": len(lines) >= max_lines,
                "path": str(target),
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
        except Exception as exc:
            return {"error": f"Failed to read file: {exc}", "path": str(target)}

    async def edit(
        self,
        path: str,
        operation: str,
        content: str | None,
        old_text: str | None,
        new_text: str | None,
        create_dirs: bool,
    ) -> dict[str, Any]:
        started = time.monotonic()
        try:
            target = self._resolve_path(path)
        except Exception as exc:
            return {"error": str(exc), "path": path}

        try:
            if create_dirs:
                target.parent.mkdir(parents=True, exist_ok=True)

            if operation in {"write", "append"}:
                payload = content or ""
                mode = "a" if operation == "append" else "w"
                with target.open(mode, encoding="utf-8", errors="replace") as fh:
                    fh.write(payload)
                return {
                    "ok": True,
                    "path": str(target),
                    "operation": operation,
                    "bytes_written": len(payload.encode("utf-8")),
                    "duration_ms": int((time.monotonic() - started) * 1000),
                }

            if operation == "replace_text":
                if not target.is_file():
                    return {"error": f"File not found: {target}"}
                if old_text is None or new_text is None:
                    return {"error": "old_text and new_text are required for replace_text", "path": path}
                text = target.read_text(encoding="utf-8", errors="replace")
                count = text.count(old_text)
                if count == 0:
                    return {"error": "old_text not found", "path": str(target)}
                target.write_text(text.replace(old_text, new_text), encoding="utf-8")
                return {"ok": True, "path": str(target), "operation": operation, "replacements": count, "duration_ms": int((time.monotonic() - started) * 1000)}

            return {"error": f"Unsupported operation: {operation}", "path": path}
        except Exception as exc:
            return {"error": f"Edit failed: {exc}", "path": path}

    async def close(self) -> None:
        return None
