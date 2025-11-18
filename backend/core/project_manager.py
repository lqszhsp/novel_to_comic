"""
项目管理器
负责项目的创建、上传、分析等操作
"""

import uuid
import json
from pathlib import Path
from typing import Optional, Dict, Any
from datetime import datetime

from .state_manager import StateManager
from .template_manager import template_manager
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

        # 初始化空的prompts.json模板（使用模板管理器）
        self._init_prompts_template(project_id)

        logger.info(f"项目已创建: {project_id} ({project_name})")
        return project_id

    def _init_prompts_template(self, project_id: str):
        """初始化空的prompts.json模板（使用模板管理器）"""
        project_dir = self.projects_dir / project_id
        prompts_file = project_dir / "prompts.json"
        
        # 如果文件已存在，不覆盖
        if prompts_file.exists():
            logger.debug(f"prompts.json已存在，跳过初始化: {prompts_file}")
            return
        
        # 创建空的prompts.json结构
        empty_prompts = {}
        
        # 保存文件
        with open(prompts_file, "w", encoding="utf-8") as f:
            json.dump(empty_prompts, f, ensure_ascii=False, indent=2)
        
        logger.info(f"已初始化prompts.json模板: {prompts_file}")

    def get_project_state(self, project_id: str) -> Optional[ProjectState]:
        """获取项目状态"""
        state_manager = StateManager(project_id)
        return state_manager.load_state()

    def get_project_dir(self, project_id: str) -> Path:
        """获取项目目录"""
        import traceback
        
        # 调试信息：记录函数调用（使用INFO级别）
        logger.info(f"[get_project_dir] 开始获取项目目录: project_id={project_id!r}")
        
        # 防御性检查：确保project_id不为空
        if not project_id or not project_id.strip():
            logger.error(f"[get_project_dir] ❌ project_id不能为空: {project_id!r}")
            logger.error(f"[get_project_dir] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            raise ValueError(f"project_id不能为空: {project_id!r}")
        
        # 防御性检查：确保project_id不是绝对路径（防止路径注入）
        if project_id.startswith('/') or '..' in project_id:
            logger.error(f"[get_project_dir] ❌ project_id不能是绝对路径或包含'..': {project_id!r}")
            logger.error(f"[get_project_dir] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            raise ValueError(f"project_id格式错误: {project_id!r}")
        
        project_dir = self.projects_dir / project_id
        logger.info(f"[get_project_dir] projects_dir: {self.projects_dir}")
        logger.info(f"[get_project_dir] project_dir: {project_dir}")
        
        # 防御性检查：确保project_dir不是项目根目录
        from pathlib import Path
        try:
            # 获取项目根目录（从当前文件位置推断）
            current_file = Path(__file__).resolve()
            project_root = current_file.parent.parent.parent  # 从backend/core/project_manager.py向上到项目根目录
            
            resolved_project_dir = project_dir.resolve()
            resolved_project_root = project_root.resolve()
            
            if resolved_project_dir == resolved_project_root:
                logger.error(f"[get_project_dir] ❌ [Errno 21] project_dir是项目根目录: {project_dir}")
                logger.error(f"[get_project_dir] project_id: {project_id!r}")
                logger.error(f"[get_project_dir] project_dir: {resolved_project_dir}")
                logger.error(f"[get_project_dir] project_root: {resolved_project_root}")
                logger.error(f"[get_project_dir] 完整调用堆栈:\n{''.join(traceback.format_stack())}")
                raise ValueError(f"project_dir不能是项目根目录: {project_dir} (project_id: {project_id!r})")
        except (NameError, AttributeError) as e:
            # 如果__file__不存在，跳过检查
            logger.debug(f"[get_project_dir] 跳过项目根目录检查（__file__不存在）: {e}")
        except Exception as e:
            logger.error(f"[get_project_dir] ❌ 检查项目根目录时出错: {e}")
            logger.error(f"[get_project_dir] project_id: {project_id!r}, project_dir: {project_dir}")
            logger.error(f"[get_project_dir] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            raise
        
        logger.info(f"[get_project_dir] ✅ 返回项目目录: {project_dir}")
        return project_dir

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
        import traceback
        
        # 调试信息：记录函数调用（使用INFO级别）
        logger.info(f"[get_novel_text] 开始获取小说文本: project_id={project_id!r}")
        
        # 防御性检查：确保project_id不为空且不是绝对路径
        if not project_id or not project_id.strip():
            logger.error(f"[get_novel_text] ❌ project_id不能为空: {project_id!r}")
            logger.error(f"[get_novel_text] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            raise ValueError(f"project_id不能为空: {project_id!r}")
        
        # 防御性检查：确保project_id不是绝对路径（防止路径注入）
        if project_id.startswith('/') or '..' in project_id:
            logger.error(f"[get_novel_text] ❌ project_id不能是绝对路径或包含'..': {project_id!r}")
            logger.error(f"[get_novel_text] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            raise ValueError(f"project_id格式错误: {project_id!r}")
        
        project_dir = self.get_project_dir(project_id)
        novel_file = project_dir / "novel.txt"
        
        logger.info(f"[get_novel_text] project_dir: {project_dir}")
        logger.info(f"[get_novel_text] novel_file: {novel_file}")

        if not novel_file.exists():
            logger.error(f"[get_novel_text] ❌ 小说文件不存在: {novel_file}")
            logger.error(f"[get_novel_text] project_id: {project_id!r}")
            logger.error(f"[get_novel_text] project_dir存在: {project_dir.exists()}, 是目录: {project_dir.is_dir() if project_dir.exists() else 'N/A'}")
            return None
        
        # 防御性检查：确保novel_file是文件而不是目录
        if novel_file.is_dir():
            logger.error(f"[get_novel_text] ❌ [Errno 21] novel_file是目录而不是文件: {novel_file}")
            logger.error(f"[get_novel_text] project_id: {project_id!r}")
            logger.error(f"[get_novel_text] project_dir: {project_dir}")
            logger.error(f"[get_novel_text] novel_file详情: exists={novel_file.exists()}, is_dir={novel_file.is_dir()}, is_file={novel_file.is_file()}")
            logger.error(f"[get_novel_text] 完整调用堆栈:\n{''.join(traceback.format_stack())}")
            raise ValueError(f"novel_file是目录而不是文件: {novel_file}")

        try:
            with open(novel_file, "r", encoding="utf-8") as f:
                content = f.read()
                logger.info(f"[get_novel_text] ✅ 成功读取小说文本: {len(content)} 字符")
                return content
        except IsADirectoryError as e:
            logger.error(f"[get_novel_text] ❌ [Errno 21] Is a directory 错误: {novel_file}")
            logger.error(f"[get_novel_text] 错误详情: {e}")
            logger.error(f"[get_novel_text] project_id: {project_id!r}")
            logger.error(f"[get_novel_text] novel_file: {novel_file}")
            logger.error(f"[get_novel_text] novel_file详情: exists={novel_file.exists()}, is_dir={novel_file.is_dir()}, is_file={novel_file.is_file()}")
            logger.error(f"[get_novel_text] 完整调用堆栈:\n{''.join(traceback.format_stack())}")
            raise
        except Exception as e:
            logger.error(f"[get_novel_text] ❌ 读取小说文件失败: {e}")
            logger.error(f"[get_novel_text] project_id: {project_id!r}, novel_file: {novel_file}")
            logger.error(f"[get_novel_text] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            raise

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

