from __future__ import annotations

import logging
import posixpath
import time
from typing import Any

from easy_agent.environment.base import Environment


class E2BEnvironment(Environment):
    """E2B-backed environment.

    Requires either `e2b` or `e2b_code_interpreter` package at runtime.
    This adapter is intentionally small and returns dict errors instead of raising.
    """

    def __init__(
        self,
        *,
        workspace_root: str = "/workspace",
        timeout_s: int = 300,
        template: str | None = None,
        metadata: dict[str, str] | None = None,
        verbose: bool = False,
    ) -> None:
        self.workspace_root = workspace_root
        self.timeout_s = timeout_s
        self.template = template
        self.metadata = metadata or {}
        self.verbose = verbose
        self._sandbox: Any | None = None
        self._sandbox_id: str | None = None
        self._log = logging.getLogger("easy_agent.e2b")

    def _files_api(self) -> Any:
        assert self._sandbox is not None
        # e2b variants expose either `.files` or `.filesystem`
        files_api = getattr(self._sandbox, "files", None)
        if files_api is not None:
            return files_api
        files_api = getattr(self._sandbox, "filesystem", None)
        if files_api is not None:
            return files_api
        raise RuntimeError("E2B sandbox does not expose files/filesystem API")

    def _norm_path(self, path: str) -> str:
        if path.startswith("/"):
            target = posixpath.normpath(path)
        else:
            target = posixpath.normpath(posixpath.join(self.workspace_root, path))
        root = posixpath.normpath(self.workspace_root)
        if root != "/" and not (target == root or target.startswith(root + "/")):
            raise ValueError("path escapes configured workspace root")
        return target

    async def _ensure_sandbox(self) -> dict[str, Any] | None:
        if self._sandbox is not None:
            return None
        try:
            try:
                from e2b import Sandbox  # type: ignore
            except Exception:
                from e2b_code_interpreter import Sandbox  # type: ignore

            kwargs: dict[str, Any] = {"timeout": self.timeout_s}
            if self.template:
                kwargs["template"] = self.template
            if self.metadata:
                kwargs["metadata"] = self.metadata
            try:
                # E2B SDK v2 path.
                self._sandbox = Sandbox.create(**kwargs)
            except Exception:
                # Legacy/alternate SDK path.
                self._sandbox = Sandbox(**kwargs)
            self._sandbox_id = getattr(self._sandbox, "sandbox_id", None)
            if self.verbose:
                self._log.info(
                    "e2b sandbox ready sandbox_id=%s template=%s timeout_s=%s",
                    self._sandbox_id,
                    self.template,
                    self.timeout_s,
                )
            return None
        except Exception as exc:
            return {"error": f"Failed to initialize E2B sandbox: {exc}"}

    async def run(self, command: str, cwd: str | None, timeout_s: int) -> dict[str, Any]:
        started = time.monotonic()
        err = await self._ensure_sandbox()
        if err:
            return err
        assert self._sandbox is not None
        run_cwd = cwd or self.workspace_root
        if self.verbose:
            self._log.info(
                "e2b run:start sandbox_id=%s cwd=%s cmd=%s",
                self._sandbox_id,
                run_cwd,
                command,
            )
        stdout_chunks: list[str] = []
        stderr_chunks: list[str] = []

        def _on_stdout(msg: str) -> None:
            stdout_chunks.append(str(msg))
            if self.verbose:
                self._log.info("e2b run:stdout sandbox_id=%s %s", self._sandbox_id, str(msg).rstrip())

        def _on_stderr(msg: str) -> None:
            stderr_chunks.append(str(msg))
            if self.verbose:
                self._log.info("e2b run:stderr sandbox_id=%s %s", self._sandbox_id, str(msg).rstrip())

        try:
            try:
                result = self._sandbox.commands.run(
                    command,
                    cwd=run_cwd,
                    timeout=max(1, timeout_s),
                    on_stdout=_on_stdout,
                    on_stderr=_on_stderr,
                )
            except TypeError:
                # Older SDK signatures may not support callbacks.
                result = self._sandbox.commands.run(
                    command,
                    cwd=run_cwd,
                    timeout=max(1, timeout_s),
                )
            stdout = getattr(result, "stdout", "") or ""
            stderr = getattr(result, "stderr", "") or ""
            if not stdout and stdout_chunks:
                stdout = "".join(stdout_chunks)
            if not stderr and stderr_chunks:
                stderr = "".join(stderr_chunks)
            output = (stdout + ("\n" + stderr if stderr else "")).strip()
            if self.verbose:
                self._log.info(
                    "e2b run:done sandbox_id=%s exit_code=%s output_chars=%s",
                    self._sandbox_id,
                    getattr(result, "exit_code", 0),
                    len(output),
                )
            return {
                "command": command,
                "cwd": run_cwd,
                "exit_code": getattr(result, "exit_code", 0),
                "output": output,
                "truncated": False,
                "sandbox_id": self._sandbox_id,
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
        except Exception as exc:
            message = str(exc)
            # Some templates do not expose /workspace as a valid CWD. Retry once.
            if "does not exist" in message and run_cwd == self.workspace_root:
                try:
                    result = self._sandbox.commands.run(
                        command,
                        cwd="/",
                        timeout=max(1, timeout_s),
                    )
                    stdout = getattr(result, "stdout", "") or ""
                    stderr = getattr(result, "stderr", "") or ""
                    output = (stdout + ("\n" + stderr if stderr else "")).strip()
                    if self.verbose:
                        self._log.info(
                            "e2b run:retry-done sandbox_id=%s exit_code=%s output_chars=%s",
                            self._sandbox_id,
                            getattr(result, "exit_code", 0),
                            len(output),
                        )
                    return {
                        "command": command,
                        "cwd": "/",
                        "exit_code": getattr(result, "exit_code", 0),
                        "output": output,
                        "truncated": False,
                        "sandbox_id": self._sandbox_id,
                        "duration_ms": int((time.monotonic() - started) * 1000),
                    }
                except Exception as retry_exc:
                    return {
                        "error": f"E2B command failed after retry: {retry_exc}",
                        "command": command,
                        "cwd": run_cwd,
                        "sandbox_id": self._sandbox_id,
                    }
            return {"error": f"E2B command failed: {exc}", "command": command, "cwd": run_cwd, "sandbox_id": self._sandbox_id}

    async def read(self, path: str, max_lines: int) -> dict[str, Any]:
        started = time.monotonic()
        err = await self._ensure_sandbox()
        if err:
            return err
        assert self._sandbox is not None
        try:
            target_path = self._norm_path(path)
        except Exception as exc:
            return {"error": str(exc), "path": path, "sandbox_id": self._sandbox_id}
        try:
            content = self._files_api().read(target_path)
            lines = content.splitlines(keepends=True)
            sliced = lines[:max_lines]
            if self.verbose:
                self._log.info(
                    "e2b read sandbox_id=%s path=%s lines=%s truncated=%s",
                    self._sandbox_id,
                    target_path,
                    len(sliced),
                    len(lines) > max_lines,
                )
            return {
                "content": "".join(sliced),
                "lines_read": len(sliced),
                "truncated": len(lines) > max_lines,
                "path": target_path,
                "sandbox_id": self._sandbox_id,
                "duration_ms": int((time.monotonic() - started) * 1000),
            }
        except Exception as exc:
            return {"error": f"E2B read failed: {exc}", "path": target_path, "sandbox_id": self._sandbox_id}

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
        err = await self._ensure_sandbox()
        if err:
            return err
        assert self._sandbox is not None
        try:
            target_path = self._norm_path(path)
        except Exception as exc:
            return {"error": str(exc), "path": path, "sandbox_id": self._sandbox_id}
        try:
            files_api = self._files_api()
            if operation == "write":
                files_api.write(target_path, content or "")
                if self.verbose:
                    self._log.info("e2b edit:write sandbox_id=%s path=%s bytes=%s", self._sandbox_id, target_path, len((content or "").encode("utf-8")))
                return {"ok": True, "path": target_path, "operation": operation, "bytes_written": len((content or "").encode("utf-8")), "sandbox_id": self._sandbox_id, "duration_ms": int((time.monotonic() - started) * 1000)}

            if operation == "append":
                existing = ""
                try:
                    existing = files_api.read(target_path)
                except Exception:
                    existing = ""
                payload = existing + (content or "")
                files_api.write(target_path, payload)
                if self.verbose:
                    self._log.info("e2b edit:append sandbox_id=%s path=%s append_bytes=%s", self._sandbox_id, target_path, len((content or "").encode("utf-8")))
                return {"ok": True, "path": target_path, "operation": operation, "bytes_written": len((content or "").encode("utf-8")), "sandbox_id": self._sandbox_id, "duration_ms": int((time.monotonic() - started) * 1000)}

            if operation == "replace_text":
                original = files_api.read(target_path)
                if old_text is None or new_text is None:
                    return {"error": "old_text and new_text are required for replace_text", "path": target_path, "sandbox_id": self._sandbox_id}
                count = original.count(old_text)
                if count == 0:
                    return {"error": "old_text not found", "path": target_path, "sandbox_id": self._sandbox_id}
                files_api.write(target_path, original.replace(old_text, new_text))
                if self.verbose:
                    self._log.info("e2b edit:replace_text sandbox_id=%s path=%s replacements=%s", self._sandbox_id, target_path, count)
                return {"ok": True, "path": target_path, "operation": operation, "replacements": count, "sandbox_id": self._sandbox_id, "duration_ms": int((time.monotonic() - started) * 1000)}

            return {"error": f"Unsupported operation: {operation}", "path": target_path, "sandbox_id": self._sandbox_id}
        except Exception as exc:
            return {"error": f"E2B edit failed: {exc}", "path": target_path, "sandbox_id": self._sandbox_id}

    async def close(self) -> None:
        if self._sandbox is not None:
            try:
                if self.verbose:
                    self._log.info("e2b sandbox close sandbox_id=%s", self._sandbox_id)
                self._sandbox.kill()
            except Exception:
                pass
