#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
素材生成协调器（V2重构版 - 模块化）
轻量级协调器，委托给专业模块处理
"""
from typing import List, Optional, Dict, Any, Tuple
from pathlib import Path
from datetime import datetime
import shutil
import uuid

from .asset_library import AssetLibrary
from .composition_engine import CompositionEngine
from .generation_pipeline import GenerationPipeline
from ..comfyui.workflow_manager import WorkflowManager
from ..comfyui.template_parser import TemplateParser
from ..comfyui.workflow_executor import WorkflowExecutor
from ..comfyui.client import ComfyUIClient
from ..models.generation_models import Asset, AssetType, ImageResult
from ..utils.lora_processor import LoRAProcessor
from ..utils.distributed_adapter import get_cache, get_progress_manager as get_pm
from ..utils.retry_policy import RetryPolicies
# 已在distributed_adapter中导入
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class AssetGeneratorV2:
	"""素材生成协调器（模块化重构版）"""

	def __init__(
		self,
		workflow_dir: str = "data/workflow",
		comfyui_url: str = "http://192.168.1.101:8188"
	):
		"""
		初始化素材生成器

		Args:
			workflow_dir: 工作流目录
			comfyui_url: ComfyUI服务地址
		"""
		# 初始化核心组件
		self.workflow_manager = WorkflowManager(workflow_dir)
		self.template_parser = TemplateParser()
		self.comfyui_client = ComfyUIClient()
		self.workflow_executor = WorkflowExecutor(self.comfyui_client)
		self.lora_processor = LoRAProcessor()

		# 初始化新模块
		self.composition_engine = CompositionEngine(
			self.workflow_manager,
			self.template_parser,
			self.workflow_executor
		)
		self.generation_pipeline = GenerationPipeline(
			self.workflow_manager,
			self.template_parser,
			self.workflow_executor,
			self.composition_engine
		)

		# 工具类
		self.cache = get_cache()
		self.retry_policy = RetryPolicies.standard()
		self.progress_manager = get_pm()

		# 项目素材库缓存
		self._libraries: Dict[str, AssetLibrary] = {}

		logger.info("素材生成器初始化完成（模块化版本）")

	def _get_library(self, project_id: str) -> AssetLibrary:
		"""获取项目素材库"""
		if project_id not in self._libraries:
			self._libraries[project_id] = AssetLibrary(project_id)
		return self._libraries[project_id]

	def get_library(self, project_id: str) -> AssetLibrary:
		"""
		获取项目素材库（公共接口）

		Args:
			project_id: 项目ID

		Returns:
			项目素材库
		"""
		return self._get_library(project_id)

	async def generate_character(
		self,
		project_id: str,
		name: str,
		description: str,
		lora_tags: Optional[str] = None,
		width: int = 768,
		height: int = 1024,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		生成角色基础素材

		Args:
			project_id: 项目ID
			name: 角色名称
			description: 详细描述
			lora_tags: LoRA标签
			width: 图片宽度
			height: 图片高度

		Returns:
			(task_id, 生成的角色素材)
		"""
		logger.info(f"开始生成角色: {name}")

		# 检查缓存
		library = self._get_library(project_id)
		existing = library.find_character(name)
		if existing:
			logger.info(f"复用已有角色素材: {name}")
			return ("", existing)

		# 使用重试策略执行
		try:
			return await self.retry_policy.execute_with_retry(
				self._generate_base_asset,
				project_id=project_id,
				asset_type=AssetType.CHARACTER,
				name=name,
				description=description,
				lora_tags=lora_tags,
				width=width,
				height=height,
				**kwargs
			)
		except Exception as e:
			error_info = ErrorHandler.handle_error(e, {"operation": "generate_character", "name": name})
			logger.error(f"角色生成失败: {error_info}")
			raise

	async def generate_item(
		self,
		project_id: str,
		name: str,
		description: str,
		lora_tags: Optional[str] = None,
		width: int = 512,
		height: int = 768,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		生成物品素材

		Returns:
			(task_id, 生成的物品素材)
		"""
		logger.info(f"开始生成物品: {name}")

		# 检查缓存
		library = self._get_library(project_id)
		existing = library.find_item(name)
		if existing:
			logger.info(f"复用已有物品素材: {name}")
			return ("", existing)

		try:
			return await self.retry_policy.execute_with_retry(
				self._generate_base_asset,
				project_id=project_id,
				asset_type=AssetType.ITEM,
				name=name,
				description=description,
				lora_tags=lora_tags,
				width=width,
				height=height,
				**kwargs
			)
		except Exception as e:
			error_info = ErrorHandler.handle_error(e, {"operation": "generate_item", "name": name})
			logger.error(f"物品生成失败: {error_info}")
			raise

	async def generate_scene(
		self,
		project_id: str,
		name: str,
		description: str,
		lora_tags: Optional[str] = None,
		width: int = 1024,
		height: int = 768,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		生成场景素材

		Returns:
			(task_id, 生成的场景素材)
		"""
		logger.info(f"开始生成场景: {name}")

		# 检查缓存
		library = self._get_library(project_id)
		existing = library.find_scene(name)
		if existing:
			logger.info(f"复用已有场景素材: {name}")
			return ("", existing)

		try:
			return await self.retry_policy.execute_with_retry(
				self._generate_base_asset,
				project_id=project_id,
				asset_type=AssetType.SCENE,
				name=name,
				description=description,
				lora_tags=lora_tags,
				width=width,
				height=height,
				**kwargs
			)
		except Exception as e:
			error_info = ErrorHandler.handle_error(e, {"operation": "generate_scene", "name": name})
			logger.error(f"场景生成失败: {error_info}")
			raise

	async def _generate_base_asset(
		self,
		project_id: str,
		asset_type: AssetType,
		name: str,
		description: str,
		lora_tags: Optional[str],
		width: int,
		height: int,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		通用基础素材生成逻辑

		Returns:
			(task_id, Asset)
		"""
		# 准备参数
		# 如果kwargs中有prompt，优先使用；否则使用description
		prompt_text = kwargs.get("prompt", description)
		params = {
			"prompt": prompt_text,
			"width": width,
			"height": height,
			**kwargs
		}

		if lora_tags:
			params["lora_tags"] = lora_tags

		# 使用基础生成工作流
		template = self.workflow_manager.get_workflow("flux1+auto_lora_api")
		if not template:
			raise ExternalServiceError("WorkflowManager", "基础生成工作流不存在")

		# 解析工作流
		parsed_workflow = self.template_parser.parse(template, params)

		# 提交执行
		task_id = await self.workflow_executor.submit(
			workflow=parsed_workflow,
			params=params,
			project_id=project_id,
			workflow_name=template.name,
			workflow_type=template.workflow_type.value
		)

		logger.info(f"等待生成完成: {task_id}")

		# 等待完成
		result = await self.workflow_executor.wait_for_completion(task_id)

		# 创建素材对象
		asset = self._create_asset(
			project_id=project_id,
			asset_type=asset_type,
			name=name,
			description=description,
			result=result,
			params=params,
			lora_tags=lora_tags
		)

		# 添加到素材库
		library = self._get_library(project_id)
		library.add_asset(asset)

		# 添加到缓存
		self.cache.put(asset.asset_id, asset)

		logger.info(f"{asset_type.value}生成完成: {name} -> {asset.file_path}")
		return (task_id, asset)

	def _create_asset(
		self,
		project_id: str,
		asset_type: AssetType,
		name: str,
		description: str,
		result: ImageResult,
		params: Dict[str, Any],
		lora_tags: Optional[str] = None
	) -> Asset:
		"""
		创建素材对象
		"""
		# 生成素材ID
		asset_id = f"{asset_type.value}_{uuid.uuid4().hex[:12]}"

		# 移动文件到素材目录
		type_dir = {
			AssetType.CHARACTER: "characters",
			AssetType.ITEM: "items",
			AssetType.SCENE: "scenes",
			AssetType.COMPOSITION: "compositions"
		}.get(asset_type, "other")

		final_path = Path(f"data/projects/{project_id}/assets/{type_dir}/{asset_id}.png")
		final_path.parent.mkdir(parents=True, exist_ok=True)

		# 复制文件
		shutil.copy2(result.image_path, final_path)

		# 创建Asset对象
		asset = Asset(
			asset_id=asset_id,
			project_id=project_id,
			asset_type=asset_type,
			name=name,
			description=description,
			file_path=str(final_path),
			width=result.width,
			height=result.height,
			file_size=result.file_size,
			generation_params=params,
			lora_tags=lora_tags,
			source_task_id=result.task_id,
			created_at=datetime.now()
		)

		return asset

	async def generate_with_reference(
		self,
		project_id: str,
		prompt: str,
		reference_asset_id: str,
		strength: float = 0.8,
		width: int = 768,
		height: int = 1024,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		基于参考图生成新图（保持一致性）

		Returns:
			(task_id, 生成的素材)
		"""
		logger.info(f"开始单图引导生成: {prompt[:50]}...")
		logger.info(f"参考素材: {reference_asset_id}, 强度: {strength}")

		try:
			return await self.retry_policy.execute_with_retry(
				self._generate_with_reference_internal,
				project_id=project_id,
				prompt=prompt,
				reference_asset_id=reference_asset_id,
				strength=strength,
				width=width,
				height=height,
				**kwargs
			)
		except Exception as e:
			error_info = ErrorHandler.handle_error(e, {"operation": "generate_with_reference"})
			logger.error(f"参考图生成失败: {error_info}")
			raise

	async def _generate_with_reference_internal(
		self,
		project_id: str,
		prompt: str,
		reference_asset_id: str,
		strength: float,
		width: int,
		height: int,
		**kwargs
	) -> Tuple[str, Asset]:
		"""参考图生成内部逻辑"""
		# 查找参考素材
		library = self._get_library(project_id)
		ref_asset = library.get_asset(reference_asset_id)

		if not ref_asset:
			raise ResourceNotFoundError("素材", reference_asset_id)

		logger.info(f"找到参考素材: {ref_asset.name} ({ref_asset.asset_type})")

		# 处理参考图
		from ..comfyui.image_handler import ImageHandler
		comfyui_input_dir = config.get("comfyui.input_dir", None)
		image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)
		reference_image = await image_handler.prepare_image(ref_asset.file_path)

		logger.info(f"参考图已准备: {reference_image}")

		# 构建参数
		params = {
			"prompt": prompt,
			"reference_image": reference_image,
			"image": reference_image,
			"strength": strength,
			"width": width,
			"height": height
		}
		params.update(kwargs)

		# 使用单图引导工作流
		template = self.workflow_manager.get_workflow("flux_kontext_dev_basic")
		if not template:
			raise ExternalServiceError("WorkflowManager", "工作流不存在: flux_kontext_dev_basic")

		# 解析模板
		parsed_workflow = self.template_parser.parse(template, params)

		# 提交执行
		task_id = await self.workflow_executor.submit(
			workflow=parsed_workflow,
			params=params,
			project_id=project_id,
			workflow_name="flux_kontext_dev_basic"
		)

		logger.info(f"任务已提交: {task_id}")

		# 等待完成
		result = await self.workflow_executor.wait_for_completion(
			task_id,
			timeout=900
		)

		logger.info(f"生成完成: {result.image_path}")

		# 生成素材ID
		asset_id = f"{ref_asset.asset_type}_{uuid.uuid4().hex[:8]}"

		# 确定保存路径
		project_dir = Path(f"data/projects/{project_id}")
		assets_dir = project_dir / "assets" / f"{ref_asset.asset_type}s"
		assets_dir.mkdir(parents=True, exist_ok=True)

		final_path = assets_dir / f"{asset_id}.png"

		# 复制文件
		shutil.copy2(result.image_path, final_path)

		# 创建Asset对象
		asset = Asset(
			asset_id=asset_id,
			project_id=project_id,
			asset_type=ref_asset.asset_type,
			name=f"{ref_asset.name}_variant",
			description=prompt,
			file_path=str(final_path),
			width=result.width,
			height=result.height,
			file_size=result.file_size,
			generation_params=params,
			source_task_id=result.task_id,
			source_assets=[reference_asset_id],
			created_at=datetime.now()
		)

		# 添加到素材库
		library.add_asset(asset)

		# 添加到缓存
		self.cache.put(asset.asset_id, asset)

		logger.info(f"素材已保存: {asset_id}")

		return (task_id, asset)

	async def compose_images(
		self,
		project_id: str,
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
		合成两张图片（委托给CompositionEngine）

		Returns:
			(task_id, 合成后的素材)
		"""
		try:
			library = self._get_library(project_id)
			return await self.retry_policy.execute_with_retry(
				self.composition_engine.compose_two_images,
				project_id=project_id,
				library=library,
				prompt=prompt,
				asset_id1=asset_id1,
				asset_id2=asset_id2,
				composition=composition,
				image1_weight=image1_weight,
				image2_weight=image2_weight,
				width=width,
				height=height,
				**kwargs
			)
		except Exception as e:
			error_info = ErrorHandler.handle_error(e, {"operation": "compose_images"})
			logger.error(f"图像合成失败: {error_info}")
			raise

	async def generate_panel(
		self,
		project_id: str,
		panel_id: str,
		scene_description: str,
		character_ids: List[str],
		item_ids: List[str],
		scene_id: Optional[str] = None,
		width: int = 1024,
		height: int = 768,
		seed: int = -1,
		**kwargs
	) -> Tuple[str, Asset]:
		"""
		生成分镜图（委托给GenerationPipeline）

		Args:
			project_id: 项目ID
			panel_id: 分镜ID
			scene_description: 场景描述
			character_ids: 角色ID列表
			item_ids: 物品ID列表
			scene_id: 场景ID（可选）
			width: 图片宽度
			height: 图片高度
			seed: 随机种子

		Returns:
			(task_id, 生成的分镜素材)
		"""
		try:
			library = self._get_library(project_id)
			return await self.retry_policy.execute_with_retry(
				self.generation_pipeline.generate_panel,
				project_id=project_id,
				library=library,
				panel_id=panel_id,
				scene_description=scene_description,
				character_ids=character_ids,
				item_ids=item_ids,
				scene_id=scene_id,
				width=width,
				height=height,
				seed=seed,
				**kwargs
			)
		except Exception as e:
			error_info = ErrorHandler.handle_error(e, {"operation": "generate_panel", "panel_id": panel_id})
			logger.error(f"分镜生成失败: {error_info}")
			raise

