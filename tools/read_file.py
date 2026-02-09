from easy_agent.environment.local import LocalEnvironment
from easy_agent.tools import ReadFileTool as _ReadFileTool


class ReadFileTool(_ReadFileTool):
    def __init__(self, workspace_root: str | None = None) -> None:
        super().__init__(LocalEnvironment(workspace_root=workspace_root))
