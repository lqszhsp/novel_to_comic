"""
小说分析器
负责使用LLM分析小说文本，提取角色、场景、物品等信息
"""

import json
import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

from .state_manager import StateManager
from .project_manager import ProjectManager
from ..llm.client import LLMClient
from ..models.state_models import Character, Item, Scene
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class NovelAnalyzerV2:
    """小说分析器"""

    def __init__(self):
        self.project_manager = ProjectManager()
        self.chunk_size = config.get("analysis.chunk_size", 2000)
        self.max_characters = config.get("analysis.max_characters", 20)
        self.max_items = config.get("analysis.max_items", 15)
        self.max_scenes = config.get("analysis.max_scenes", 30)

        # 加载提示词模板
        self._load_prompts()

    def _load_prompts(self):
        """加载提示词模板"""
        prompt_file = Path("config/prompts/analysis_prompts.yaml")

        if not prompt_file.exists():
            logger.warning(f"提示词文件不存在: {prompt_file}")
            self.prompts = {}
            return

        with open(prompt_file, "r", encoding="utf-8") as f:
            self.prompts = yaml.safe_load(f)

        logger.info("提示词模板已加载")

    async def analyze_novel(
        self, project_id: str, novel_text: Optional[str] = None
    ) -> Dict[str, Any]:
        """分析整部小说"""
        logger.info(f"开始分析小说: {project_id}")

        # 更新阶段状态
        state_manager = StateManager(project_id)
        state_manager.update_stage_status(
            "analysis", "running", started_at=datetime.now().isoformat()
        )

        try:
            # 获取小说文本
            if novel_text is None:
                novel_text = self.project_manager.get_novel_text(project_id)

            if not novel_text:
                raise ValueError("小说文本为空")

            logger.info(f"小说文本长度: {len(novel_text)} 字符")

            # 分块处理长文本
            chunks = self._split_text(novel_text)
            logger.info(f"文本分为 {len(chunks)} 个块")

            # 分析各个元素
            async with LLMClient() as llm:
                # 提取角色
                characters = await self._extract_characters(llm, chunks)
                logger.info(f"提取到 {len(characters)} 个角色")

                # 提取场景
                scenes = await self._extract_scenes(llm, chunks)
                logger.info(f"提取到 {len(scenes)} 个场景")

                # 提取物品
                items = await self._extract_items(llm, chunks)
                logger.info(f"提取到 {len(items)} 个物品")

                # 规划分镜（可选）
                panels = await self._plan_panels(
                    llm, novel_text, characters, scenes, items
                )
                logger.info(f"规划了 {len(panels)} 个分镜")

            # 保存分析结果
            analysis_result = {
                "characters": characters,
                "scenes": scenes,
                "items": items,
                "panels": panels,
                "analyzed_at": datetime.now().isoformat(),
                "text_length": len(novel_text),
            }

            self._save_analysis_result(project_id, analysis_result)

            # 更新阶段状态
            state_manager.update_stage_status(
                "analysis",
                "completed",
                result_file="analysis_result.json",
                summary={
                    "characters": len(characters),
                    "scenes": len(scenes),
                    "items": len(items),
                    "panels": len(panels),
                },
            )

            logger.info(f"小说分析完成: {project_id}")
            return analysis_result

        except Exception as e:
            logger.error(f"小说分析失败: {e}")
            state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
            raise

    def _split_text(self, text: str) -> List[str]:
        """分割长文本"""
        chunks = []
        start = 0

        while start < len(text):
            end = start + self.chunk_size

            # 尝试在句号、问号、感叹号处分割
            if end < len(text):
                for delimiter in ["。", "！", "？", ".", "!", "?"]:
                    last_pos = text.rfind(delimiter, start, end)
                    if last_pos != -1:
                        end = last_pos + 1
                        break

            chunks.append(text[start:end])
            start = end

        return chunks

    async def _extract_characters(
        self, llm: LLMClient, chunks: List[str]
    ) -> List[Dict[str, Any]]:
        """提取角色信息"""
        all_characters = {}

        for i, chunk in enumerate(chunks):
            logger.info(f"提取角色 - 处理第 {i + 1}/{len(chunks)} 块")

            try:
                result = await llm.extract_json(
                    prompt=self.prompts.get("extract_characters", ""),
                    text=chunk,
                    system_prompt=self.prompts.get("system_prompt", ""),
                )

                for char in result.get("characters", []):
                    name = char.get("name")
                    if name and name not in all_characters:
                        all_characters[name] = char
                        if len(all_characters) >= self.max_characters:
                            break

                if len(all_characters) >= self.max_characters:
                    break

            except Exception as e:
                logger.error(f"提取角色失败（块{i + 1}）: {e}")
                continue

        return list(all_characters.values())

    async def _extract_scenes(
        self, llm: LLMClient, chunks: List[str]
    ) -> List[Dict[str, Any]]:
        """提取场景信息"""
        all_scenes = {}

        for i, chunk in enumerate(chunks):
            logger.info(f"提取场景 - 处理第 {i + 1}/{len(chunks)} 块")

            try:
                result = await llm.extract_json(
                    prompt=self.prompts.get("extract_scenes", ""),
                    text=chunk,
                    system_prompt=self.prompts.get("system_prompt", ""),
                )

                for scene in result.get("scenes", []):
                    name = scene.get("name")
                    if name and name not in all_scenes:
                        all_scenes[name] = scene
                        if len(all_scenes) >= self.max_scenes:
                            break

                if len(all_scenes) >= self.max_scenes:
                    break

            except Exception as e:
                logger.error(f"提取场景失败（块{i + 1}）: {e}")
                continue

        return list(all_scenes.values())

    async def _extract_items(
        self, llm: LLMClient, chunks: List[str]
    ) -> List[Dict[str, Any]]:
        """提取物品信息"""
        all_items = {}

        for i, chunk in enumerate(chunks):
            logger.info(f"提取物品 - 处理第 {i + 1}/{len(chunks)} 块")

            try:
                result = await llm.extract_json(
                    prompt=self.prompts.get("extract_items", ""),
                    text=chunk,
                    system_prompt=self.prompts.get("system_prompt", ""),
                )

                for item in result.get("items", []):
                    name = item.get("name")
                    if name and name not in all_items:
                        all_items[name] = item
                        if len(all_items) >= self.max_items:
                            break

                if len(all_items) >= self.max_items:
                    break

            except Exception as e:
                logger.error(f"提取物品失败（块{i + 1}）: {e}")
                continue

        return list(all_items.values())

    async def _plan_panels(
        self,
        llm: LLMClient,
        novel_text: str,
        characters: List[Dict],
        scenes: List[Dict],
        items: List[Dict],
    ) -> List[Dict[str, Any]]:
        """规划分镜（使用摘要）"""
        # 如果文本太长，只使用前部分
        text_for_planning = novel_text[: self.chunk_size * 2]

        try:
            # 构建上下文信息
            context = f"""
可用角色: {', '.join([c['name'] for c in characters[:10]])}
可用场景: {', '.join([s['name'] for s in scenes[:10]])}
可用物品: {', '.join([i['name'] for i in items[:10]])}
"""

            result = await llm.extract_json(
                prompt=self.prompts.get("plan_panels", "") + "\n\n" + context,
                text=text_for_planning,
                system_prompt=self.prompts.get("system_prompt", ""),
            )

            return result.get("panels", [])

        except Exception as e:
            logger.error(f"分镜规划失败: {e}")
            return []

    def _save_analysis_result(self, project_id: str, result: Dict[str, Any]):
        """保存分析结果"""
        project_dir = self.project_manager.get_project_dir(project_id)
        result_file = project_dir / "analysis_result.json"

        with open(result_file, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        logger.info(f"分析结果已保存: {result_file}")

    def load_analysis_result(self, project_id: str) -> Optional[Dict[str, Any]]:
        """加载分析结果"""
        project_dir = self.project_manager.get_project_dir(project_id)
        result_file = project_dir / "analysis_result.json"

        if not result_file.exists():
            return None

        with open(result_file, "r", encoding="utf-8") as f:
            return json.load(f)
