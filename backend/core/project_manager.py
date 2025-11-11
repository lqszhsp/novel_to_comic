"""
项目管理器
负责项目的创建、上传、分析等操作
"""

import uuid
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from .state_manager import StateManager
from ..models.state_models import ProjectState
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class ProjectManager:
    """项目管理器"""

    def __init__(self):
        self.projects_dir = Path(config.get("paths.projects_dir", "data/projects"))
        self.upload_dir = Path(config.get("paths.upload_dir", "data/uploads"))

        # 确保目录存在
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.upload_dir.mkdir(parents=True, exist_ok=True)

    def create_project(self, project_name: str, novel_text: str) -> str:
        """创建新项目"""
        # 生成项目ID
        project_id = self._generate_project_id(project_name)

        # 创建项目目录
        project_dir = self.projects_dir / project_id
        project_dir.mkdir(parents=True, exist_ok=True)

        # 保存小说文本
        novel_file = project_dir / "novel.txt"
        with open(novel_file, "w", encoding="utf-8") as f:
            f.write(novel_text)

        # 创建子目录
        (project_dir / "assets" / "characters").mkdir(parents=True, exist_ok=True)
        (project_dir / "assets" / "items").mkdir(parents=True, exist_ok=True)
        (project_dir / "assets" / "scenes").mkdir(parents=True, exist_ok=True)
        (project_dir / "compositions").mkdir(parents=True, exist_ok=True)

        # 创建初始状态
        state_manager = StateManager(project_id)
        state = state_manager.create_initial_state()

        logger.info(f"项目已创建: {project_id} ({project_name})")
        return project_id

    def get_project_state(self, project_id: str) -> Optional[ProjectState]:
        """获取项目状态"""
        state_manager = StateManager(project_id)
        return state_manager.load_state()

    def get_project_dir(self, project_id: str) -> Path:
        """获取项目目录"""
        return self.projects_dir / project_id

    def get_asset_dir(self, project_id: str, asset_type: str) -> Path:
        """获取资源目录"""
        project_dir = self.get_project_dir(project_id)
        return project_dir / "assets" / f"{asset_type}s"  # characters, items, scenes

    def save_uploaded_asset(
        self,
        project_id: str,
        asset_type: str,
        asset_name: str,
        file_data: bytes,
        file_extension: str = ".png",
    ) -> str:
        """保存上传的资源文件"""
        asset_dir = self.get_asset_dir(project_id, asset_type)

        # 生成文件名
        filename = f"{asset_name}{file_extension}"
        file_path = asset_dir / filename

        # 保存文件
        with open(file_path, "wb") as f:
            f.write(file_data)

        logger.info(f"资源已保存: {file_path}")
        return str(file_path)

    def get_novel_text(self, project_id: str) -> Optional[str]:
        """获取小说文本"""
        novel_file = self.get_project_dir(project_id) / "novel.txt"

        if not novel_file.exists():
            logger.error(f"小说文件不存在: {novel_file}")
            return None

        with open(novel_file, "r", encoding="utf-8") as f:
            return f.read()

    def list_projects(self) -> list:
        """列出所有项目"""
        projects = []

        for project_dir in self.projects_dir.iterdir():
            if project_dir.is_dir():
                state_manager = StateManager(project_dir.name)
                state = state_manager.load_state()

                if state:
                    projects.append(
                        {
                            "project_id": state.project_id,
                            "created_at": state.created_at,
                            "current_stage": state.current_stage,
                            "last_updated": state.last_updated,
                        }
                    )

        return projects

    def _generate_project_id(self, project_name: str) -> str:
        """生成项目ID"""
        # 使用时间戳 + 随机UUID
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_uuid = str(uuid.uuid4())[:8]

        # 清理项目名（移除特殊字符）
        safe_name = "".join(
            c if c.isalnum() or c in "-_" else "_" for c in project_name
        )
        safe_name = safe_name[:20]  # 限制长度

        return f"{safe_name}_{timestamp}_{short_uuid}"
