"""DuckDuckGo web search tool — free, no API key required.

Alternative approaches (no custom tool needed):
  - **OpenAI native**: add ``{"type": "web_search_preview"}`` to your profile
    or pass ``use_native_web_search=True`` in the Profile.
  - **OpenRouter native**: use the ``:online`` model suffix, e.g.
    ``model="openai/gpt-4o:online"`` — the provider handles search for you.
"""

from __future__ import annotations

from typing import Any

from tools.base import Tool


class WebSearchTool(Tool):
    """Search the web using DuckDuckGo (free, zero configuration)."""

    name = "web_search"
    description = (
        "Search the web for current information. Returns a list of results "
        "with title, snippet, and URL.  Use this when you need up-to-date "
        "facts or need to verify information."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search query string.",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return (1-10).",
            },
        },
        "required": ["query", "max_results"],
        "additionalProperties": False,
    }

    async def run(self, **kwargs: Any) -> dict[str, Any]:
        query: str = kwargs["query"]
        max_results: int = min(kwargs.get("max_results", 5), 10)

        try:
            from duckduckgo_search import AsyncDDGS
        except ImportError:
            return {
                "error": (
                    "duckduckgo-search is not installed.  "
                    "Run: pip install duckduckgo-search"
                )
            }

        try:
            async with AsyncDDGS() as ddgs:
                raw = await ddgs.atext(query, max_results=max_results)
                results = [
                    {
                        "title": r.get("title", ""),
                        "snippet": r.get("body", ""),
                        "url": r.get("href", ""),
                    }
                    for r in raw
                ]
                return {"results": results, "query": query}
        except Exception as exc:
            return {"error": f"Search failed: {exc}", "query": query}
