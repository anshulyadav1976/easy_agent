from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class Environment(ABC):
    @abstractmethod
    async def run(self, command: str, cwd: str | None, timeout_s: int) -> dict[str, Any]:
        ...

    @abstractmethod
    async def read(self, path: str, max_lines: int) -> dict[str, Any]:
        ...

    @abstractmethod
    async def edit(
        self,
        path: str,
        operation: str,
        content: str | None,
        old_text: str | None,
        new_text: str | None,
        create_dirs: bool,
    ) -> dict[str, Any]:
        ...

    @abstractmethod
    async def close(self) -> None:
        ...
