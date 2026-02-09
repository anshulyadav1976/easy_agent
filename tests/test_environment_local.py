import asyncio
from pathlib import Path

from easy_agent.environment.local import LocalEnvironment


def test_local_environment_edit_read_run(tmp_path: Path):
    env = LocalEnvironment(workspace_root=str(tmp_path))

    out1 = asyncio.run(env.edit("notes.txt", "write", "hello", None, None, True))
    out2 = asyncio.run(env.edit("notes.txt", "append", "\nworld", None, None, True))
    out3 = asyncio.run(env.read("notes.txt", max_lines=10))
    out4 = asyncio.run(env.run("echo hello", cwd=".", timeout_s=10))

    assert out1["ok"] is True
    assert out2["ok"] is True
    assert out3["content"] == "hello\nworld"
    assert out4["exit_code"] == 0
