#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
图像合成引擎
负责将多个素材合成为新图像
"""
from typing import Optional, Dict, Any, Tuple
from pathlib import Path
from datetime import datetime
import shutil
import uuid

from .asset_library import AssetLibrary
from ..comfyui.workflow_manager import WorkflowManager
from ..comfyui.template_parser import TemplateParser
from ..comfyui.workflow_executor import WorkflowExecutor
from ..comfyui.image_handler import ImageHandler
from ..utils.config_loader import config
from ..models.generation_models import Asset, AssetType, ImageResult
from ..utils import get_logger
from ..utils.distributed_adapter import get_cache

logger = get_logger(__name__)


class CompositionEngine:
	"""图像合成引擎"""

	def __init__(
		self,
		workflow_manager: WorkflowManager,
		template_parser: TemplateParser,
		workflow_executor: WorkflowExecutor
	):
		"""
		初始化合成引擎

		Args:
			workflow_manager: 工作流管理器
			template_parser: 模板解析器
			workflow_executor: 工作流执行器
		"""
		self.workflow_manager = workflow_manager
		self.template_parser = template_parser
		self.workflow_executor = workflow_executor
		comfyui_input_dir = config.get("comfyui.input_dir", None)
		self.image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)
		# Redis缓存支持（自动降级到内存缓存）
		self.cache = get_cache()
		logger.info("图像合成引擎初始化完成（已启用缓存）")

	async def compose_two_images(
		self,
		project_id: str,
		library: AssetLibrary,
		prompt: str,
		asset_id1: str,
		asset_id2: str,
		composition: str = "blend",
		image1_weight: float = 0.6,
		image2_weight: float = 0.4,
		width: int = 1024,
		height: int = 768,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		合成两张图片

		Args:
			project_id: 项目ID
			library: 素材库
			prompt: 合成描述
			asset_id1: 素材1 ID
			asset_id2: 素材2 ID
			composition: 合成模式（blend/item-hand/character-foreground等）
			image1_weight: 图像1权重
			image2_weight: 图像2权重
			width: 输出宽度
			height: 输出高度

		Returns:
			(task_id, 合成后的素材)
		"""
		logger.info(f"开始图像合成: {prompt[:50]}...")
		logger.info(f"图像1: {asset_id1}, 图像2: {asset_id2}")
		logger.info(f"权重: {image1_weight}:{image2_weight}, 模式: {composition}")

		# 检查缓存（基于参数生成缓存键）
		cache_key = f"composition:{project_id}:{asset_id1}:{asset_id2}:{composition}:{image1_weight}:{image2_weight}"
		cached_asset = self.cache.get(cache_key)
		if cached_asset:
			logger.info(f"✅ 从缓存获取合成结果: {cache_key}")
			return (cached_asset.source_task_id or f"cached_{cache_key}", cached_asset)

		# 查找两个素材
		asset1 = library.get_asset(asset_id1)
		asset2 = library.get_asset(asset_id2)

		if not asset1:
			raise ValueError(f"素材1不存在: {asset_id1}")
		if not asset2:
			raise ValueError(f"素材2不存在: {asset_id2}")

		logger.info(f"素材1: {asset1.name} ({asset1.asset_type})")
		logger.info(f"素材2: {asset2.name} ({asset2.asset_type})")

		# 处理两张图
		image1 = await self.image_handler.prepare_image(asset1.file_path)
		image2 = await self.image_handler.prepare_image(asset2.file_path)

		logger.info(f"图像已准备: {image1}, {image2}")

		# 构建参数
		params = {
			"prompt": prompt,
			"image1": image1,
			"image2": image2,
			"composition": composition,
			"image1_weight": image1_weight,
			"image2_weight": image2_weight,
			"width": width,
			"height": height
		}

		# 添加额外参数
		params.update(kwargs)

		# 使用多图合成工作流
		template = self.workflow_manager.get_workflow("Flux-Kontext-Multi-Image-Chaining")
		if not template:
			raise ValueError("工作流不存在: Flux-Kontext-Multi-Image-Chaining")

		# 解析模板
		parsed_workflow = self.template_parser.parse(template, params)

		# 提交执行
		task_id = await self.workflow_executor.submit(
			workflow=parsed_workflow,
			params=params,
			project_id=project_id,
			workflow_name="Flux-Kontext-Multi-Image-Chaining"
		)

		logger.info(f"任务已提交: {task_id}")

		# 等待完成
		result = await self.workflow_executor.wait_for_completion(
			task_id,
			timeout=900
		)

		logger.info(f"合成完成: {result.image_path}")

		# 生成素材ID
		asset_id = f"comp_{uuid.uuid4().hex[:8]}"

		# 确定保存路径
		project_dir = Path(f"data/projects/{project_id}")
		compositions_dir = project_dir / "assets" / "compositions"
		compositions_dir.mkdir(parents=True, exist_ok=True)

		final_path = compositions_dir / f"{asset_id}.png"

		# 复制文件
		shutil.copy2(result.image_path, final_path)

		# 创建Asset对象
		asset = Asset(
			asset_id=asset_id,
			project_id=project_id,
			asset_type=AssetType.COMPOSITION,
			name=f"composition_{asset1.name}_{asset2.name}",
			description=prompt,
			file_path=str(final_path),
			width=result.width,
			height=result.height,
			file_size=result.file_size,
			generation_params=params,
			source_task_id=result.task_id,
			source_assets=[asset_id1, asset_id2],
			created_at=datetime.now()
		)

		# 添加到素材库
		library.add_asset(asset)

		# 保存到缓存
		self.cache.put(cache_key, asset)
		logger.info(f"✅ 合成结果已缓存: {cache_key}")

		logger.info(f"合成素材已保存: {asset_id}")

		return (task_id, asset)

	async def compose_character_with_item(
		self,
		project_id: str,
		character_asset: Asset,
		item_asset: Asset,
		final_prompt: str,  # 使用最终prompt
		width: int = 1024,
		height: int = 768,
		seed: int = -1
	) -> Tuple[str, Path]:
		"""
		角色+物品合成（临时）

		Args:
			project_id: 项目ID
			character_asset: 角色素材
			item_asset: 物品素材
			final_prompt: 最终prompt（从prompts.json读取）
			width: 宽度
			height: 高度
			seed: 随机种子

		Returns:
			(task_id, 临时文件路径)
		"""
		logger.info(f"合成角色+物品: {character_asset.name} + {item_asset.name}")
		logger.info(f"使用最终prompt: {final_prompt[:100]}...")

		# 处理图像
		char_image = await self.image_handler.prepare_image(character_asset.file_path)
		item_image = await self.image_handler.prepare_image(item_asset.file_path)

		# 构建组合参数（使用最终prompt）
		compose_params = {
			"prompt": final_prompt,  # 直接使用最终prompt
			"image1": char_image,
			"image2": item_image,
			"composition": "item-hand",
			"image1_weight": 0.7,
			"image2_weight": 0.3,
			"width": width,
			"height": height
		}
		if seed != -1:
			compose_params["seed"] = seed

		# 使用多图合成工作流（Flux-Kontext-Multi-Image-Chaining）
		template = self.workflow_manager.get_workflow("Flux-Kontext-Multi-Image-Chaining")
		if not template:
			raise ValueError("工作流不存在: Flux-Kontext-Multi-Image-Chaining")

		parsed_workflow = self.template_parser.parse(template, compose_params)

		comp_task_id = await self.workflow_executor.submit(
			workflow=parsed_workflow,
			params=compose_params,
			project_id=project_id,
			workflow_name="Flux-Kontext-Multi-Image-Chaining"
		)

		logger.info(f"角色+物品组合任务已提交: {comp_task_id}")

		comp_result = await self.workflow_executor.wait_for_completion(
			comp_task_id,
			timeout=900
		)

		# 保存中间结果
		comp_asset_id = f"temp_{uuid.uuid4().hex[:8]}"
		project_dir = Path(f"data/projects/{project_id}")
		temp_dir = project_dir / "assets" / "temp"
		temp_dir.mkdir(parents=True, exist_ok=True)
		temp_path = temp_dir / f"{comp_asset_id}.png"
		shutil.copy2(comp_result.image_path, temp_path)

		logger.info(f"角色+物品合成完成: {temp_path}")

		return (comp_task_id, temp_path)

	async def compose_character_with_scene(
		self,
		project_id: str,
		character_path: Path,
		scene_asset: Asset,
		final_prompt: str,  # 使用最终prompt
		width: int = 1024,
		height: int = 768,
		seed: int = -1
	) -> Tuple[str, ImageResult]:
		"""
		角色+场景合成（多图合成工作流）

		Args:
			project_id: 项目ID
			character_path: 角色图像路径
			scene_asset: 场景素材
			final_prompt: 最终prompt（从prompts.json读取）
			width: 宽度
			height: 高度
			seed: 随机种子

		Returns:
			(task_id, ImageResult)
		"""
		logger.info(f"合成角色+场景: {scene_asset.name}")
		logger.info(f"使用最终prompt: {final_prompt[:100]}...")

		# 处理图像
		char_image = await self.image_handler.prepare_image(str(character_path))
		scene_image = await self.image_handler.prepare_image(scene_asset.file_path)

		# 构建参数（使用最终prompt）
		final_params = {
			"prompt": final_prompt,  # 直接使用最终prompt
			"image1": char_image,
			"image2": scene_image,
			"composition": "character-foreground",
			"image1_weight": 0.65,
			"image2_weight": 0.35,
			"width": width,
			"height": height
		}
		if seed != -1:
			final_params["seed"] = seed

		# 使用多图合成工作流（Flux-Kontext-Multi-Image-Chaining）
		template = self.workflow_manager.get_workflow("Flux-Kontext-Multi-Image-Chaining")
		if not template:
			raise ValueError("工作流不存在: Flux-Kontext-Multi-Image-Chaining")
		
		parsed_workflow = self.template_parser.parse(template, final_params)

		task_id = await self.workflow_executor.submit(
			workflow=parsed_workflow,
			params=final_params,
			project_id=project_id,
			workflow_name="Flux-Kontext-Multi-Image-Chaining"
		)

		logger.info(f"角色+场景任务已提交: {task_id}")

		result = await self.workflow_executor.wait_for_completion(
			task_id,
			timeout=900
		)

		logger.info(f"角色+场景合成完成: {result.image_path}")

		return (task_id, result)

