"""
状态管理器
负责项目状态的加载、保存和更新
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any

from ..models.state_models import ProjectState, TaskStatus, StageStatus, StageProgress
from ..utils import get_logger
from ..utils.file_lock import file_lock
from ..utils.config_loader import config

logger = get_logger(__name__)


class StateManager:
    """状态管理器"""

    def __init__(self, project_id: str):
        self.project_id = project_id
        self.projects_dir = Path(config.get("paths.projects_dir", "data/projects"))
        self.project_dir = self.projects_dir / project_id
        self.state_file = self.project_dir / "state.json"
        self.lock_file = self.project_dir / ".state.lock"

        # 确保目录存在
        self.project_dir.mkdir(parents=True, exist_ok=True)

    def load_state(self) -> Optional[ProjectState]:
        """加载项目状态"""
        if not self.state_file.exists():
            logger.warning(f"状态文件不存在: {self.state_file}")
            return None

        try:
            with file_lock(str(self.lock_file), timeout=5):
                with open(self.state_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    state = ProjectState(**data)
                    logger.info(f"状态已加载: {self.project_id}")
                    return state
        except Exception as e:
            logger.error(f"加载状态失败: {e}")
            return None

    def save_state(self, state: ProjectState) -> bool:
        """保存项目状态"""
        try:
            # 更新时间戳
            state.last_updated = datetime.now().isoformat()

            with file_lock(str(self.lock_file), timeout=10):
                with open(self.state_file, "w", encoding="utf-8") as f:
                    json.dump(state.model_dump(), f, indent=2, ensure_ascii=False)
                logger.info(f"状态已保存: {self.project_id}")
                return True
        except Exception as e:
            logger.error(f"保存状态失败: {e}")
            return False

    def create_initial_state(self) -> ProjectState:
        """创建初始状态"""
        now = datetime.now().isoformat()
        state = ProjectState(
            project_id=self.project_id,
            created_at=now,
            last_updated=now,
            current_stage="project_creation",
        )
        self.save_state(state)
        logger.info(f"初始状态已创建: {self.project_id}")
        return state

    def update_stage_status(self, stage_name: str, status: str, **kwargs) -> bool:
        """更新阶段状态"""
        state = self.load_state()
        if not state:
            return False

        if stage_name not in state.stages:
            state.stages[stage_name] = StageStatus(status=status)
        else:
            state.stages[stage_name].status = status

        # 更新其他字段
        for key, value in kwargs.items():
            if hasattr(state.stages[stage_name], key):
                setattr(state.stages[stage_name], key, value)

        # 更新时间戳
        if status == "running" and not state.stages[stage_name].started_at:
            state.stages[stage_name].started_at = datetime.now().isoformat()
        elif status == "completed":
            state.stages[stage_name].completed_at = datetime.now().isoformat()

        return self.save_state(state)

    def add_task(self, stage_name: str, task: TaskStatus) -> bool:
        """添加任务到阶段"""
        state = self.load_state()
        if not state:
            return False

        if stage_name not in state.stages:
            logger.error(f"阶段不存在: {stage_name}")
            return False

        state.stages[stage_name].tasks.append(task)

        # 更新进度
        self._update_stage_progress(state, stage_name)

        return self.save_state(state)

    def update_task(self, stage_name: str, task_id: str, **kwargs) -> bool:
        """更新任务状态"""
        state = self.load_state()
        if not state:
            return False

        if stage_name not in state.stages:
            return False

        # 查找任务
        for task in state.stages[stage_name].tasks:
            if task.task_id == task_id:
                # 更新字段
                for key, value in kwargs.items():
                    if hasattr(task, key):
                        setattr(task, key, value)

                # 更新时间戳
                if "status" in kwargs:
                    if kwargs["status"] == "running" and not task.started_at:
                        task.started_at = datetime.now().isoformat()
                    elif kwargs["status"] in [
                        "completed",
                        "failed",
                        "failed_permanent",
                    ]:
                        task.completed_at = datetime.now().isoformat()

                # 更新进度
                self._update_stage_progress(state, stage_name)

                return self.save_state(state)

        logger.warning(f"任务未找到: {task_id}")
        return False

    def _update_stage_progress(self, state: ProjectState, stage_name: str):
        """更新阶段进度统计"""
        stage = state.stages[stage_name]

        if not stage.progress:
            stage.progress = StageProgress()

        tasks = stage.tasks
        stage.progress.total = len(tasks)
        stage.progress.completed = sum(1 for t in tasks if t.status == "completed")
        stage.progress.pending = sum(1 for t in tasks if t.status == "pending")
        stage.progress.failed = sum(
            1 for t in tasks if t.status in ["failed", "failed_permanent"]
        )
        stage.progress.running = sum(1 for t in tasks if t.status == "running")

    def get_task_status(self, stage_name: str, task_id: str) -> Optional[TaskStatus]:
        """获取任务状态"""
        state = self.load_state()
        if not state or stage_name not in state.stages:
            return None

        for task in state.stages[stage_name].tasks:
            if task.task_id == task_id:
                return task

        return None
