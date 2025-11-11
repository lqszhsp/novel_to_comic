"""
数据模型模块
"""

from .state_models import (
    TaskStatus,
    StageProgress,
    StageStatus,
    ProjectState,
    Character,
    Item,
    Scene,
)
from .api_models import (
    UploadNovelRequest,
    UploadNovelResponse,
    GenerateAssetRequest,
    GenerateAssetResponse,
    ProjectStatusResponse,
    TaskStatusResponse,
    ErrorResponse,
)

__all__ = [
    # State models
    "TaskStatus",
    "StageProgress",
    "StageStatus",
    "ProjectState",
    "Character",
    "Item",
    "Scene",
    # API models
    "UploadNovelRequest",
    "UploadNovelResponse",
    "GenerateAssetRequest",
    "GenerateAssetResponse",
    "ProjectStatusResponse",
    "TaskStatusResponse",
    "ErrorResponse",
]
