from __future__ import annotations

import time
from typing import Any

from openai import AsyncOpenAI
from pydantic import BaseModel


def strict_schema(model_cls: type[BaseModel]) -> dict[str, Any]:
    raw = model_cls.model_json_schema()
    defs = raw.pop("$defs", {})
    return _clean(_resolve_refs(raw, defs))


def _resolve_refs(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            ref_name = node["$ref"].rsplit("/", 1)[-1]
            if ref_name in defs:
                resolved = _resolve_refs(defs[ref_name], defs)
                extra = {k: v for k, v in node.items() if k != "$ref"}
                return {**resolved, **extra}
        if "allOf" in node and len(node["allOf"]) == 1:
            merged = _resolve_refs(node["allOf"][0], defs)
            extra = {k: v for k, v in node.items() if k != "allOf"}
            return {**merged, **extra}
        return {k: _resolve_refs(v, defs) for k, v in node.items()}
    if isinstance(node, list):
        return [_resolve_refs(item, defs) for item in node]
    return node


def _clean(node: Any) -> Any:
    if isinstance(node, dict):
        node.pop("title", None)
        node.pop("default", None)
        if node.get("type") == "object" and "properties" in node:
            node["additionalProperties"] = False
            node["required"] = sorted(node.get("properties", {}).keys())
            node["properties"] = {k: _clean(v) for k, v in node["properties"].items()}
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


class ResponsesModel:
    def __init__(self, *, model: str, api_key: str | None = None, base_url: str | None = None) -> None:
        kwargs: dict[str, Any] = {}
        if api_key:
            kwargs["api_key"] = api_key
        if base_url:
            kwargs["base_url"] = base_url
        self.model = model
        self.client = AsyncOpenAI(**kwargs)
        self.calls = 0
        self.total_latency_ms = 0
        self.total_input_tokens = 0
        self.total_output_tokens = 0

    async def create(self, **kwargs: Any) -> Any:
        started = time.monotonic()
        response = await self.client.responses.create(model=self.model, store=False, **kwargs)
        self.calls += 1
        self.total_latency_ms += int((time.monotonic() - started) * 1000)
        usage = getattr(response, "usage", None)
        if usage is not None:
            self.total_input_tokens += int(
                getattr(usage, "input_tokens", 0) or getattr(usage, "prompt_tokens", 0) or 0
            )
            self.total_output_tokens += int(
                getattr(usage, "output_tokens", 0) or getattr(usage, "completion_tokens", 0) or 0
            )
        return response

    async def create_json(self, *, instructions: str, input_items: list[Any], schema_name: str, schema_model: type[BaseModel]) -> str:
        schema = strict_schema(schema_model)
        response = await self.create(
            instructions=instructions,
            input=input_items,
            text={
                "format": {
                    "type": "json_schema",
                    "name": schema_name,
                    "strict": True,
                    "schema": schema,
                }
            },
        )
        return response.output_text

    def metrics(self) -> dict[str, int]:
        return {
            "model_calls": self.calls,
            "total_model_latency_ms": self.total_latency_ms,
            "input_tokens": self.total_input_tokens,
            "output_tokens": self.total_output_tokens,
        }
