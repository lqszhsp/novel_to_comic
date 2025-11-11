"""
状态数据模型
定义项目状态、任务状态等数据结构
"""

from typing import Dict, List, Optional, Literal
from datetime import datetime
from pydantic import BaseModel, Field


class TaskStatus(BaseModel):
    """任务状态"""

    task_id: str
    type: Literal["character", "item", "scene", "composition"]
    filename: str
    status: Literal["pending", "running", "completed", "failed", "failed_permanent"]

    prompt: Optional[str] = None
    method: Optional[Literal["uploaded", "generated"]] = None
    waiting_for: Optional[str] = None
    error: Optional[str] = None
    retry_count: int = 0
    max_retries: int = 3

    created_at: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    last_error_at: Optional[str] = None
    next_retry_at: Optional[str] = None

    generation_params: Optional[Dict] = None
    result_path: Optional[str] = None


class StageProgress(BaseModel):
    """阶段进度"""

    total: int = 0
    completed: int = 0
    pending: int = 0
    failed: int = 0
    running: int = 0


class StageStatus(BaseModel):
    """阶段状态"""

    status: Literal["pending", "running", "paused", "completed", "failed"]
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    paused_at: Optional[str] = None
    pause_reason: Optional[str] = None
    progress: Optional[StageProgress] = None
    tasks: List[TaskStatus] = Field(default_factory=list)
    result_file: Optional[str] = None
    summary: Optional[Dict] = None


class ProjectState(BaseModel):
    """项目完整状态"""

    project_id: str
    created_at: str
    last_updated: str
    current_stage: Literal["analysis", "asset_generation", "composition", "completed"]
    stages: Dict[str, StageStatus] = Field(default_factory=dict)
    resumable: bool = True
    last_checkpoint: Optional[str] = None
    last_error: Optional[str] = None
    manual_interventions: List[Dict] = Field(default_factory=list)
    statistics: Optional[Dict] = None

    def __init__(self, **data):
        super().__init__(**data)
        if not self.stages:
            self.stages = {
                "analysis": StageStatus(status="pending"),
                "asset_generation": StageStatus(
                    status="pending", progress=StageProgress()
                ),
                "composition": StageStatus(status="pending", progress=StageProgress()),
            }


class Character(BaseModel):
    """角色信息"""

    name: str
    description: str
    role: Optional[str] = None
    gender: Optional[str] = None
    first_appearance: Optional[str] = None
    key_items: List[str] = Field(default_factory=list)
    required_assets: List[Dict] = Field(default_factory=list)


class Item(BaseModel):
    """物品信息"""

    name: str
    description: str
    type: Optional[str] = None
    owner: Optional[str] = None
    importance: Literal["high", "medium", "low"] = "medium"
    required_assets: List[Dict] = Field(default_factory=list)


class Scene(BaseModel):
    """场景信息"""

    name: str
    description: str
    type: Literal["indoor", "outdoor", "abstract"] = "outdoor"
    used_in_panels: List[str] = Field(default_factory=list)
    required_assets: List[Dict] = Field(default_factory=list)
