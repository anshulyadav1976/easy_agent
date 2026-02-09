import asyncio
import os

import pytest

from easy_agent.environment.e2b import E2BEnvironment


class _FakeFiles:
    def __init__(self):
        self.store = {}

    def read(self, path):
        return self.store[path]

    def write(self, path, content):
        self.store[path] = content


class _FakeCommands:
    def run(self, command, cwd=None, timeout=None, on_stdout=None, on_stderr=None):
        if on_stdout:
            on_stdout("ok")

        class R:
            exit_code = 0
            stdout = "ok"
            stderr = ""

        return R()


class _FakeSandbox:
    sandbox_id = "sb_test"

    def __init__(self):
        self.files = _FakeFiles()
        self.commands = _FakeCommands()

    def kill(self):
        return None


def test_e2b_adapter_path_guard_and_files_api():
    env = E2BEnvironment(workspace_root="/workspace")
    env._sandbox = _FakeSandbox()
    env._sandbox_id = "sb_test"

    out1 = asyncio.run(env.edit("a.txt", "write", "hello", None, None, True))
    out2 = asyncio.run(env.read("a.txt", 10))
    out3 = asyncio.run(env.run("echo ok", None, 5))

    assert out1["ok"] is True
    assert out2["content"] == "hello"
    assert out3["exit_code"] == 0

    escaped = asyncio.run(env.read("/tmp/escape.txt", 10))
    assert "error" in escaped


@pytest.mark.skipif(not os.getenv("E2B_API_KEY"), reason="E2B_API_KEY not set")
def test_e2b_live_smoke():
    env = E2BEnvironment(workspace_root="/workspace", timeout_s=120)

    async def _run():
        out1 = await env.edit("smoke.txt", "write", "hello\n", None, None, True)
        out2 = await env.run("cat /workspace/smoke.txt", "/workspace", 30)
        out3 = await env.read("smoke.txt", 20)
        await env.close()
        return out1, out2, out3

    out1, out2, out3 = asyncio.run(_run())
    assert out1.get("ok") is True
    assert out2.get("exit_code") == 0
    assert "hello" in out3.get("content", "")
