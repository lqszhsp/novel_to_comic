"""
批量资源生成器
负责批量生成分析结果中的所有资源
"""

import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime

from .asset_generator import AssetGenerator
from .novel_analyzer import NovelAnalyzer
from .state_manager import StateManager
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class BatchGenerator:
    """批量生成器"""

    def __init__(self):
        self.asset_generator = AssetGenerator()
        self.novel_analyzer = NovelAnalyzer()
        self.max_concurrent = config.get("generation.max_concurrent_tasks", 3)
        self.batch_size = config.get("generation.max_batch_size", 5)

    async def generate_all_assets(
        self,
        project_id: str,
        generate_characters: bool = True,
        generate_scenes: bool = True,
        generate_items: bool = True,
        character_view_types: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """批量生成所有资源"""
        logger.info(f"开始批量生成资源: {project_id}")

        # 加载分析结果
        analysis_result = self.novel_analyzer.load_analysis_result(project_id)
        if not analysis_result:
            raise ValueError("未找到分析结果，请先分析小说")

        state_manager = StateManager(project_id)
        state_manager.update_stage_status(
            "asset_generation", "running", started_at=datetime.now().isoformat()
        )

        results = {"characters": [], "scenes": [], "items": [], "errors": []}

        try:
            # 默认视角类型
            if character_view_types is None:
                character_view_types = ["full_body"]

            # 生成角色
            if generate_characters:
                characters = analysis_result.get("characters", [])
                logger.info(f"开始生成 {len(characters)} 个角色")

                for character in characters:
                    for view_type in character_view_types:
                        try:
                            task_id = await self.asset_generator.generate_character(
                                project_id=project_id,
                                character_name=f"{character['name']}_{view_type}",
                                description=character["description"],
                                view_type=view_type,
                            )
                            results["characters"].append(
                                {
                                    "name": character["name"],
                                    "view_type": view_type,
                                    "task_id": task_id,
                                }
                            )
                        except Exception as e:
                            logger.error(
                                f"生成角色失败 {
                                    character['name']}/{view_type}: {e}"
                            )
                            results["errors"].append(
                                {
                                    "type": "character",
                                    "name": character["name"],
                                    "error": str(e),
                                }
                            )

            # 生成场景
            if generate_scenes:
                scenes = analysis_result.get("scenes", [])
                logger.info(f"开始生成 {len(scenes)} 个场景")

                for scene in scenes:
                    try:
                        task_id = await self.asset_generator.generate_scene(
                            project_id=project_id,
                            scene_name=scene["name"],
                            description=scene["description"],
                        )
                        results["scenes"].append(
                            {"name": scene["name"], "task_id": task_id}
                        )
                    except Exception as e:
                        logger.error(f"生成场景失败 {scene['name']}: {e}")
                        results["errors"].append(
                            {"type": "scene", "name": scene["name"], "error": str(e)}
                        )

            # 生成物品
            if generate_items:
                items = analysis_result.get("items", [])
                logger.info(f"开始生成 {len(items)} 个物品")

                for item in items:
                    try:
                        task_id = await self.asset_generator.generate_item(
                            project_id=project_id,
                            item_name=item["name"],
                            description=item["description"],
                        )
                        results["items"].append(
                            {"name": item["name"], "task_id": task_id}
                        )
                    except Exception as e:
                        logger.error(f"生成物品失败 {item['name']}: {e}")
                        results["errors"].append(
                            {"type": "item", "name": item["name"], "error": str(e)}
                        )

            logger.info(
                f"批量生成任务创建完成 - "
                f"角色: {len(results['characters'])}, "
                f"场景: {len(results['scenes'])}, "
                f"物品: {len(results['items'])}, "
                f"错误: {len(results['errors'])}"
            )

            return results

        except Exception as e:
            logger.error(f"批量生成失败: {e}")
            state_manager.update_stage_status(
                "asset_generation", "failed", pause_reason=str(e)
            )
            raise

    async def get_generation_progress(self, project_id: str) -> Dict[str, Any]:
        """获取生成进度"""
        state_manager = StateManager(project_id)
        state = state_manager.load_state()

        if not state:
            return {"error": "项目不存在"}

        if "asset_generation" not in state.stages:
            return {"status": "not_started", "progress": 0}

        stage = state.stages["asset_generation"]
        progress = stage.progress

        if not progress:
            return {"status": stage.status, "progress": 0}

        total = progress.total
        completed = progress.completed
        failed = progress.failed
        running = progress.running
        pending = progress.pending

        # 计算进度百分比
        if total > 0:
            progress_percent = int((completed / total) * 100)
        else:
            progress_percent = 0

        return {
            "status": stage.status,
            "progress": progress_percent,
            "total": total,
            "completed": completed,
            "failed": failed,
            "running": running,
            "pending": pending,
            "tasks": [
                {
                    "task_id": t.task_id,
                    "type": t.type,
                    "filename": t.filename,
                    "status": t.status,
                }
                for t in stage.tasks
            ],
        }

    async def wait_for_completion(
        self, project_id: str, check_interval: int = 5, max_wait: int = 3600
    ) -> Dict[str, Any]:
        """等待所有生成任务完成"""
        logger.info(f"等待生成完成: {project_id}")
        elapsed = 0

        while elapsed < max_wait:
            progress = await self.get_generation_progress(project_id)

            if progress.get("status") == "completed":
                logger.info("所有任务已完成")
                return progress

            if progress.get("status") == "failed":
                logger.error("生成任务失败")
                return progress

            # 等待
            await asyncio.sleep(check_interval)
            elapsed += check_interval

            # 每30秒输出一次进度
            if elapsed % 30 == 0:
                logger.info(
                    f"生成进度: {progress.get('progress', 0)}% "
                    f"({progress.get('completed', 0)}/{progress.get('total', 0)})"
                )

        logger.warning(f"等待超时 ({max_wait}秒)")
        return await self.get_generation_progress(project_id)
