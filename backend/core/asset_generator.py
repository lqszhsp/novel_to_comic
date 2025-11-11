"""
资源生成管理器
负责调用ComfyUI生成角色、物品、场景图片
"""

import uuid
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any, Literal
from datetime import datetime

from .state_manager import StateManager
from .project_manager import ProjectManager
from ..models.state_models import TaskStatus
from ..comfyui.client import ComfyUIClient
from ..comfyui.workflow_builder import WorkflowBuilder
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class AssetGenerator:
    """资源生成管理器"""

    def __init__(self):
        self.workflow_builder = WorkflowBuilder()
        self.project_manager = ProjectManager()

    async def generate_character(
        self,
        project_id: str,
        character_name: str,
        description: str,
        view_type: Literal["full_body", "half_body", "side_view"] = "full_body",
        **kwargs,
    ) -> str:
        """生成角色图片"""
        return await self._generate_asset(
            project_id=project_id,
            asset_type="character",
            asset_name=character_name,
            description=description,
            view_type=view_type,
            **kwargs,
        )

    async def generate_item(
        self, project_id: str, item_name: str, description: str, **kwargs
    ) -> str:
        """生成物品图片"""
        return await self._generate_asset(
            project_id=project_id,
            asset_type="item",
            asset_name=item_name,
            description=description,
            **kwargs,
        )

    async def generate_scene(
        self, project_id: str, scene_name: str, description: str, **kwargs
    ) -> str:
        """生成场景图片"""
        return await self._generate_asset(
            project_id=project_id,
            asset_type="scene",
            asset_name=scene_name,
            description=description,
            **kwargs,
        )

    async def _generate_asset(
        self,
        project_id: str,
        asset_type: str,
        asset_name: str,
        description: str,
        **kwargs,
    ) -> str:
        """通用资源生成方法"""
        # 生成任务ID
        task_id = str(uuid.uuid4())

        # 创建任务
        task = TaskStatus(
            task_id=task_id,
            type=asset_type,
            filename=f"{asset_name}.png",
            status="pending",
            prompt=description,
            method="generated",
            created_at=datetime.now().isoformat(),
            generation_params=kwargs,
        )

        # 添加到状态
        state_manager = StateManager(project_id)
        state_manager.add_task("asset_generation", task)

        # 异步执行生成（不阻塞）
        asyncio.create_task(
            self._execute_generation(
                project_id, task_id, asset_type, asset_name, description, kwargs
            )
        )

        logger.info(f"资源生成任务已创建: {task_id} ({asset_type}/{asset_name})")
        return task_id

    async def _execute_generation(
        self,
        project_id: str,
        task_id: str,
        asset_type: str,
        asset_name: str,
        description: str,
        generation_params: Dict[str, Any],
    ):
        """执行实际的生成任务"""
        state_manager = StateManager(project_id)

        try:
            # 更新状态为运行中
            state_manager.update_task(
                "asset_generation",
                task_id,
                status="running",
                started_at=datetime.now().isoformat(),
            )

            # 构建工作流
            workflow = self._build_workflow(asset_type, description, generation_params)

            # 确定输出路径
            asset_dir = self.project_manager.get_asset_dir(project_id, asset_type)
            output_path = asset_dir / f"{asset_name}.png"

            # 调用ComfyUI生成
            async with ComfyUIClient() as client:
                # 检查连接
                if not await client.check_connection():
                    raise Exception("ComfyUI服务器连接失败")

                # 生成图片
                result_path = await client.generate_image(workflow, output_path)

            # 更新状态为完成
            state_manager.update_task(
                "asset_generation",
                task_id,
                status="completed",
                result_path=result_path,
                completed_at=datetime.now().isoformat(),
            )

            logger.info(f"资源生成完成: {task_id}")

        except Exception as e:
            logger.error(f"资源生成失败: {task_id}, 错误: {e}")

            # 获取当前任务状态
            task = state_manager.get_task_status("asset_generation", task_id)

            if task and task.retry_count < task.max_retries:
                # 重试
                state_manager.update_task(
                    "asset_generation",
                    task_id,
                    status="failed",
                    error=str(e),
                    retry_count=task.retry_count + 1,
                    last_error_at=datetime.now().isoformat(),
                )

                # 延迟后重试
                retry_delay = config.get("comfyui.retry_delay", 30)
                logger.info(f"将在 {retry_delay} 秒后重试任务 {task_id}")
                await asyncio.sleep(retry_delay)

                # 递归重试
                await self._execute_generation(
                    project_id,
                    task_id,
                    asset_type,
                    asset_name,
                    description,
                    generation_params,
                )
            else:
                # 永久失败
                state_manager.update_task(
                    "asset_generation",
                    task_id,
                    status="failed_permanent",
                    error=str(e),
                    last_error_at=datetime.now().isoformat(),
                )

    def _build_workflow(
        self, asset_type: str, description: str, generation_params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """根据资源类型构建工作流"""
        if asset_type == "character":
            view_type = generation_params.pop("view_type", "full_body")
            return self.workflow_builder.build_character_workflow(
                prompt=description, view_type=view_type, **generation_params
            )
        elif asset_type == "item":
            return self.workflow_builder.build_item_workflow(
                prompt=description, **generation_params
            )
        elif asset_type == "scene":
            return self.workflow_builder.build_scene_workflow(
                prompt=description, **generation_params
            )
        else:
            raise ValueError(f"未知的资源类型: {asset_type}")
