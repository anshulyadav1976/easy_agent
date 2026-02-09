from easy_agent.environment.local import LocalEnvironment
from easy_agent.tools import EditFileTool as _EditFileTool


class EditFileTool(_EditFileTool):
    def __init__(self, workspace_root: str | None = None) -> None:
        super().__init__(LocalEnvironment(workspace_root=workspace_root))
