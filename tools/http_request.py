"""HTTP request tool — make GET/POST requests to external APIs."""

from __future__ import annotations

import json
from typing import Any

from tools.base import Tool

_MAX_BODY_CHARS = 4000


class HttpRequestTool(Tool):
    """Send an HTTP request and return the response."""

    name = "http_request"
    description = (
        "Make an HTTP GET or POST request to a URL.  Returns the status code "
        "and a truncated response body.  Useful for calling APIs or fetching "
        "web pages."
    )
    parameters = {
        "type": "object",
        "properties": {
            "method": {
                "type": "string",
                "enum": ["GET", "POST"],
                "description": "HTTP method — GET or POST.",
            },
            "url": {
                "type": "string",
                "description": "The full URL to request.",
            },
            "headers": {
                "type": ["object", "null"],
                "description": "Optional HTTP headers as key-value pairs.",
            },
            "body": {
                "type": ["string", "null"],
                "description": "Optional request body (for POST requests).",
            },
        },
        "required": ["method", "url", "headers", "body"],
        "additionalProperties": False,
    }

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        method: str = kwargs["method"].upper()
        url: str = kwargs["url"]
        headers: dict | None = kwargs.get("headers")
        body: str | None = kwargs.get("body")

        try:
            import httpx
        except ImportError:
            return {
                "error": "httpx is not installed.  Run: pip install httpx"
            }

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                if method == "POST":
                    resp = await client.post(
                        url, headers=headers, content=body
                    )
                else:
                    resp = await client.get(url, headers=headers)

                text = resp.text[:_MAX_BODY_CHARS]
                truncated = len(resp.text) > _MAX_BODY_CHARS

                return {
                    "status_code": resp.status_code,
                    "body": text,
                    "truncated": truncated,
                    "url": url,
                }
        except Exception as exc:
            return {"error": f"HTTP request failed: {exc}", "url": url}
