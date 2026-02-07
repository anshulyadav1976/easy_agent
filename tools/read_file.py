"""Read-file tool — read the contents of a local file."""

from __future__ import annotations

import os
from typing import Any

from tools.base import Tool

_DEFAULT_MAX_LINES = 200


class ReadFileTool(Tool):
    """Read a local file and return its contents."""

    name = "read_file"
    description = (
        "Read the contents of a file on disk.  Returns the text content, "
        "the number of lines read, and whether the output was truncated.  "
        "Use this for inspecting local files, code, or data."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Absolute or relative path to the file.",
            },
            "max_lines": {
                "type": "integer",
                "description": "Maximum number of lines to read (default 200).",
            },
        },
        "required": ["path", "max_lines"],
        "additionalProperties": False,
    }

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        path: str = kwargs["path"]
        max_lines: int = kwargs.get("max_lines", _DEFAULT_MAX_LINES)

        if not os.path.isfile(path):
            return {"error": f"File not found: {path}"}

        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                lines = []
                for i, line in enumerate(fh):
                    if i >= max_lines:
                        break
                    lines.append(line)

                content = "".join(lines)

                return {
                    "content": content,
                    "lines_read": len(lines),
                    "truncated": len(lines) >= max_lines,
                    "path": path,
                }
        except Exception as exc:
            return {"error": f"Failed to read file: {exc}", "path": path}
