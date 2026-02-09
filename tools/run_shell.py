from easy_agent.environment.local import LocalEnvironment
from easy_agent.tools import RunShellTool as _RunShellTool


class RunShellTool(_RunShellTool):
    def __init__(self, workspace_root: str | None = None) -> None:
        super().__init__(LocalEnvironment(workspace_root=workspace_root))
