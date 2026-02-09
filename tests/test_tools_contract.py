import asyncio
from pathlib import Path

from easy_agent.environment.local import LocalEnvironment
from easy_agent.tools import RunShellTool


def test_run_shell_timeout_clamp(tmp_path: Path):
    env = LocalEnvironment(workspace_root=str(tmp_path))
    tool = RunShellTool(env)

    out = asyncio.run(
        tool.run(
            command="echo hello",
            working_directory=".",
            timeout_s=999999,
        )
    )

    assert out["exit_code"] == 0
    assert "hello" in out["output"].lower()
