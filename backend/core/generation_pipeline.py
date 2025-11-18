#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分镜生成管线
协调三阶段生成流程：基础素材 → 角色+物品 → 最终合成
"""
from typing import List, Optional, Tuple
from pathlib import Path
from datetime import datetime
import shutil
import uuid
import json

from .asset_library import AssetLibrary
from .composition_engine import CompositionEngine
from ..comfyui.workflow_manager import WorkflowManager
from ..comfyui.template_parser import TemplateParser
from ..comfyui.workflow_executor import WorkflowExecutor
from ..comfyui.image_handler import ImageHandler
from ..utils.config_loader import config
from ..models.generation_models import Asset, AssetType
from ..utils import get_logger
from ..utils.distributed_adapter import get_cache, get_progress_manager

logger = get_logger(__name__)


class GenerationPipeline:
	"""分镜生成管线"""

	def __init__(
		self,
		workflow_manager: WorkflowManager,
		template_parser: TemplateParser,
		workflow_executor: WorkflowExecutor,
		composition_engine: CompositionEngine
	):
		"""
		初始化生成管线

		Args:
			workflow_manager: 工作流管理器
			template_parser: 模板解析器
			workflow_executor: 工作流执行器
			composition_engine: 合成引擎
		"""
		self.workflow_manager = workflow_manager
		self.template_parser = template_parser
		self.workflow_executor = workflow_executor
		self.composition_engine = composition_engine
		comfyui_input_dir = config.get("comfyui.input_dir", None)
		self.image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)
		# Redis缓存和进度跟踪支持（自动降级）
		self.cache = get_cache()
		self.progress_manager = get_progress_manager()
		logger.info("分镜生成管线初始化完成（已启用缓存和进度跟踪）")

	def _load_final_prompt(self, project_id: str, panel_number: Optional[int] = None) -> Optional[str]:
		"""
		从prompts.json加载最终prompt
		
		Args:
			project_id: 项目ID
			panel_number: 分镜编号（从panel_id提取或直接传入）
		
		Returns:
			最终prompt字符串，如果不存在则返回None
		"""
		try:
			prompts_file = Path("data/projects") / project_id / "prompts.json"
			if not prompts_file.exists():
				logger.warning(f"Prompt文件不存在: {prompts_file}")
				return None
			
			with open(prompts_file, 'r', encoding='utf-8') as f:
				prompts_data = json.load(f)
			
			# 如果没有传入panel_number，尝试从panel_id提取
			if panel_number is None:
				# 尝试从prompts_data中找到第一个分镜
				for key in sorted(prompts_data.keys()):
					if key.startswith("panel_"):
						panel_number = int(key.split("_")[1])
						break
			
			if panel_number is None:
				logger.warning("无法确定分镜编号")
				return None
			
			panel_key = f"panel_{panel_number}"
			if panel_key not in prompts_data:
				logger.warning(f"分镜 {panel_key} 在prompts.json中不存在")
				return None
			
			panel_prompts = prompts_data[panel_key]
			selected_id = panel_prompts.get("selected_prompt_id")
			
			# 找到选中的prompt
			prompts = panel_prompts.get("prompts", [])
			selected_prompt = next(
				(p for p in prompts if p.get("id") == selected_id),
				prompts[0] if prompts else None
			)
			
			if selected_prompt:
				final_prompt = selected_prompt.get("final", "")
				logger.info(f"✅ 从prompts.json加载最终prompt（分镜 #{panel_number}）: {final_prompt[:100]}...")
				return final_prompt
			else:
				logger.warning(f"分镜 {panel_key} 没有可用的prompt")
				return None
				
		except Exception as e:
			logger.error(f"加载最终prompt失败: {e}", exc_info=True)
			return None

	async def generate_panel(
		self,
		project_id: str,
		library: AssetLibrary,
		panel_id: str,
		scene_description: str,
		character_ids: List[str],
		item_ids: List[str],
		scene_id: Optional[str] = None,
		width: int = 1024,
		height: int = 768,
		seed: int = -1,
		panel_number: Optional[int] = None,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		生成分镜图（三阶段流程）

		Args:
			project_id: 项目ID
			library: 素材库
			panel_id: 分镜ID
			scene_description: 场景描述（备用，优先使用最终prompt）
			character_ids: 角色ID列表
			item_ids: 物品ID列表
			scene_id: 场景ID（可选）
			width: 图片宽度
			height: 图片高度
			seed: 随机种子
			panel_number: 分镜编号（用于从prompts.json读取最终prompt）

		Returns:
			(task_id, 生成的分镜素材)
		"""
		
		# 尝试从prompts.json加载最终prompt
		final_prompt = self._load_final_prompt(project_id, panel_number)
		if not final_prompt:
			logger.warning("无法加载最终prompt，使用scene_description作为备用")
			final_prompt = scene_description
		else:
			logger.info(f"✅ 使用最终prompt生成分镜: {final_prompt[:100]}...")

		# 检查缓存（基于分镜参数生成缓存键）
		cache_key = f"panel:{project_id}:{panel_id}:{hash(str(sorted(character_ids) + sorted(item_ids) + ([scene_id] if scene_id else [])))}\\"
		cached_asset = self.cache.get(cache_key)
		if cached_asset:
			logger.info(f"✅ 从缓存获取分镜: {cache_key}")
			return (cached_asset.source_task_id or f"cached_{cache_key}", cached_asset)
		
		# 初始化进度跟踪器
		progress_tracker = None
		if self.progress_manager:
			try:
				task_id_for_progress = f"panel_{project_id}_{panel_id}"
				progress_tracker = self.progress_manager.create_tracker(
					task_id=task_id_for_progress,
					total_steps=100
				)
				progress_tracker.start("开始生成分镜")
				logger.info(f"✅ 进度跟踪器已创建: {task_id_for_progress}")
			except Exception as e:
				logger.warning(f"⚠️ 进度跟踪器初始化失败: {e}")
		logger.info(f"开始生成分镜: {panel_id}")
		logger.info(f"角色: {character_ids}, 物品: {item_ids}, 场景: {scene_id}")

		# ===== 阶段1: 收集基础素材 =====
		character_assets, item_assets, scene_asset = await self._collect_assets(
			library,
			character_ids,
			item_ids,
			scene_id
		)

		# ===== 阶段2: 角色+物品组合 =====
		composed_character = await self._compose_character_with_items(
			project_id,
			character_assets,
			item_assets,
			final_prompt,  # 使用最终prompt
			width,
			height,
			seed
		)

		# ===== 阶段3: 合成最终分镜 =====
		task_id, result = await self._compose_final_panel(
			project_id,
			composed_character,
			scene_asset,
			final_prompt,  # 使用最终prompt
			width,
			height,
			seed
		)

		# ===== 保存最终分镜 =====
		asset = self._save_panel(
			project_id,
			library,
			panel_id,
			final_prompt,  # 使用最终prompt
			character_ids,
			item_ids,
			scene_id,
			result,
			task_id,
			seed,
			panel_number=panel_number  # 传递panel_number参数
		)

		logger.info(f"分镜生成完成: {panel_id} -> {asset.file_path}")

		return (task_id, asset)

	async def _collect_assets(
		self,
		library: AssetLibrary,
		character_ids: List[str],
		item_ids: List[str],
		scene_id: Optional[str]
	) -> Tuple[List[Asset], List[Asset], Optional[Asset]]:
		"""
		阶段1: 收集基础素材

		Returns:
			(角色素材列表, 物品素材列表, 场景素材)
		"""
		logger.info("[阶段1] 收集基础素材...")

		# 收集角色素材
		character_assets = []
		for char_id in character_ids:
			asset = library.get_asset(char_id)
			if not asset:
				raise ValueError(f"角色素材不存在: {char_id}")
			character_assets.append(asset)

		# 收集物品素材
		item_assets = []
		for item_id in item_ids:
			asset = library.get_asset(item_id)
			if not asset:
				raise ValueError(f"物品素材不存在: {item_id}")
			item_assets.append(asset)

		# 收集场景素材
		scene_asset = None
		if scene_id:
			scene_asset = library.get_asset(scene_id)
			if not scene_asset:
				raise ValueError(f"场景素材不存在: {scene_id}")

		logger.info(f"收集完成: {len(character_assets)}角色, {len(item_assets)}物品, {'有' if scene_asset else '无'}场景")

		return character_assets, item_assets, scene_asset

	async def _compose_character_with_items(
		self,
		project_id: str,
		character_assets: List[Asset],
		item_assets: List[Asset],
		final_prompt: str,  # 使用最终prompt
		width: int,
		height: int,
		seed: int
	) -> Path:
		"""
		阶段2: 角色+物品组合

		Returns:
			合成后的角色图像路径
		"""
		if not character_assets:
			raise ValueError("至少需要一个角色素材")

		if character_assets and item_assets:
			logger.info("[阶段2] 角色与物品组合...")

			# 简化逻辑：第一个角色 + 第一个物品
			character = character_assets[0]
			item = item_assets[0]

			# 使用合成引擎（传递最终prompt）
			_, temp_path = await self.composition_engine.compose_character_with_item(
				project_id=project_id,
				character_asset=character,
				item_asset=item,
				final_prompt=final_prompt,  # 使用最终prompt
				width=width,
				height=height,
				seed=seed
			)

			return temp_path
		else:
			# 没有物品，直接使用角色
			logger.info("[阶段2] 跳过（无物品），直接使用角色")
			return Path(character_assets[0].file_path)

	async def _compose_final_panel(
		self,
		project_id: str,
		composed_character: Path,
		scene_asset: Optional[Asset],
		final_prompt: str,  # 使用最终prompt
		width: int,
		height: int,
		seed: int
	):
		"""
		阶段3: 合成最终分镜

		Returns:
			(task_id, ImageResult)
		"""
		logger.info("[阶段3] 合成最终分镜...")

		if scene_asset:
			# 有场景：角色+场景合成（使用多图合成工作流）
			return await self.composition_engine.compose_character_with_scene(
				project_id=project_id,
				character_path=composed_character,
				scene_asset=scene_asset,
				final_prompt=final_prompt,  # 使用最终prompt
				width=width,
				height=height,
				seed=seed
			)
		else:
			# 无场景：使用单图引导生成背景（使用单图引导工作流）
			return await self._generate_with_background(
				project_id,
				composed_character,
				final_prompt,  # 使用最终prompt
				width,
				height,
				seed
			)

	async def _generate_with_background(
		self,
		project_id: str,
		character_path: Path,
		final_prompt: str,  # 使用最终prompt
		width: int,
		height: int,
		seed: int
	):
		"""
		无场景时：使用单图引导生成背景（单图引导工作流）

		Returns:
			(task_id, ImageResult)
		"""
		logger.info("使用单图引导生成背景...")

		char_image = await self.image_handler.prepare_image(str(character_path))

		final_params = {
			"prompt": final_prompt,  # 使用最终prompt
			"reference_image": char_image,
			"image": char_image,
			"strength": 0.8,
			"width": width,
			"height": height
		}
		if seed != -1:
			final_params["seed"] = seed

		# 使用单图引导工作流
		template = self.workflow_manager.get_workflow("flux_kontext_dev_basic")
		if not template:
			raise ValueError("工作流不存在: flux_kontext_dev_basic")

		parsed_workflow = self.template_parser.parse(template, final_params)

		task_id = await self.workflow_executor.submit(
			workflow=parsed_workflow,
			params=final_params,
			project_id=project_id,
			workflow_name="flux_kontext_dev_basic"
		)

		logger.info(f"背景生成任务已提交: {task_id}")

		result = await self.workflow_executor.wait_for_completion(
			task_id,
			timeout=900
		)

		return (task_id, result)

	def _save_panel(
		self,
		project_id: str,
		library: AssetLibrary,
		panel_id: str,
		final_prompt: str,  # 使用最终prompt
		character_ids: List[str],
		item_ids: List[str],
		scene_id: Optional[str],
		result,
		task_id: str,
		seed: int,
		panel_number: Optional[int] = None  # 新增：分镜编号
	) -> Asset:
		"""
		保存最终分镜（同时保存到panels/和assets/final/目录）

		Args:
			panel_number: 分镜编号（用于assets/final/目录的文件名）

		Returns:
			Asset对象
		"""
		logger.info("保存最终分镜...")

		asset_id = f"panel_{panel_id}"

		project_dir = Path(f"data/projects/{project_id}")
		
		# ===== 保存到panels/目录（保留原有逻辑） =====
		panels_dir = project_dir / "panels"
		panels_dir.mkdir(parents=True, exist_ok=True)
		final_path = panels_dir / f"{asset_id}.png"
		shutil.copy2(result.image_path, final_path)
		logger.info(f"已保存到panels目录: {final_path}")

		# ===== 同时保存到assets/final/目录（新增） =====
		assets_final_dir = project_dir / "assets" / "final"
		assets_final_dir.mkdir(parents=True, exist_ok=True)
		
		# 使用panel_number作为文件名，如果没有则从panel_id提取
		if panel_number is not None:
			final_path_assets = assets_final_dir / f"panel_{panel_number}.png"
		else:
			# 尝试从panel_id提取数字
			# panel_id可能是"panel_1"或"1"或其他格式
			if "_" in panel_id:
				try:
					panel_num = int(panel_id.split("_")[-1])
					final_path_assets = assets_final_dir / f"panel_{panel_num}.png"
				except ValueError:
					# 如果无法提取数字，使用panel_id
					final_path_assets = assets_final_dir / f"{asset_id}.png"
			else:
				# panel_id中没有下划线，直接使用asset_id
				final_path_assets = assets_final_dir / f"{asset_id}.png"
		
		shutil.copy2(result.image_path, final_path_assets)
		logger.info(f"已保存到assets/final目录: {final_path_assets}")

		# 创建Panel Asset对象（使用panels/路径作为主路径）
		asset = Asset(
			asset_id=asset_id,
			project_id=project_id,
			asset_type=AssetType.COMPOSITION, # 分镜也是一种组合
			name=f"Panel_{panel_id}",
			description=final_prompt,  # 使用最终prompt
			file_path=str(final_path),  # 主路径仍然是panels/
			width=result.width,
			height=result.height,
			file_size=result.file_size,
			generation_params={
				"panel_id": panel_id,
				"panel_number": panel_number,  # 新增：保存panel_number
				"characters": character_ids,
			"items": item_ids,
			"scene": scene_id,
			"final_prompt": final_prompt,  # 保存最终prompt
			"seed": seed,
			"assets_final_path": str(final_path_assets)  # 新增：保存assets/final路径
			},
			source_task_id=result.task_id,
			source_assets=character_ids + item_ids + ([scene_id] if scene_id else []),
			created_at=datetime.now()
		)

		# 添加到素材库
		library.add_asset(asset)

		return asset

