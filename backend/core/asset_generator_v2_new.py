# -*- coding: utf-8 -*-
"""
素材生成协调器（V2版本）
使用新的工作流引擎
"""
from typing import List, Optional, Dict, Any, Tuple  # 添加 Tuple
from pathlib import Path
from datetime import datetime
import shutil
import uuid

from .asset_library import AssetLibrary
from ..comfyui.workflow_manager import WorkflowManager
from ..comfyui.template_parser import TemplateParser
from ..comfyui.workflow_executor import WorkflowExecutor
from ..comfyui.client import ComfyUIClient
from ..models.generation_models import Asset, AssetType, ImageResult
from ..utils.lora_processor import LoRAProcessor
from ..utils import get_logger

logger = get_logger(__name__)


class AssetGeneratorV2:
    """素材生成协调器（使用新工作流引擎）"""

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
        # 初始化组件
        self.workflow_manager = WorkflowManager(workflow_dir)
        self.template_parser = TemplateParser()
        self.comfyui_client = ComfyUIClient()
        self.workflow_executor = WorkflowExecutor(self.comfyui_client)
        self.lora_processor = LoRAProcessor()

        # 项目素材库缓存
        self._libraries: Dict[str, AssetLibrary] = {}

        logger.info("素材生成器初始化完成")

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

        # 检查是否已存在
        library = self._get_library(project_id)
        existing = library.find_character(name)
        if existing:
            logger.info(f"复用已有角色素材: {name}")
            # 对于复用情况，task_id 为空字符串
            return ("", existing)

        # 准备参数
        params = {
            "prompt": description,
            "width": width,
            "height": height,
            **kwargs
        }

        if lora_tags:
            params["lora_tags"] = lora_tags

        # 使用基础生成工作流
        template = self.workflow_manager.get_workflow("flux1+auto_lora_api")
        if not template:
            raise ValueError("基础生成工作流不存在")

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
            asset_type=AssetType.CHARACTER,
            name=name,
            description=description,
            result=result,
            params=params,
            lora_tags=lora_tags
        )

        # 添加到素材库
        library.add_asset(asset)

        logger.info(f"角色生成完成: {name} -> {asset.file_path}")
        return (task_id, asset)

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

        # 检查是否已存在
        library = self._get_library(project_id)
        existing = library.find_item(name)
        if existing:
            logger.info(f"复用已有物品素材: {name}")
            return ("", existing)

        # 准备参数
        params = {
            "prompt": description,
            "width": width,
            "height": height,
            **kwargs
        }

        if lora_tags:
            params["lora_tags"] = lora_tags

        # 使用基础生成工作流
        template = self.workflow_manager.get_workflow("flux1+auto_lora_api")
        parsed_workflow = self.template_parser.parse(template, params)

        # 提交执行
        task_id = await self.workflow_executor.submit(
            workflow=parsed_workflow,
            params=params,
            project_id=project_id,
            workflow_name=template.name,
            workflow_type=template.workflow_type.value
        )

        # 等待完成
        result = await self.workflow_executor.wait_for_completion(task_id)

        # 创建素材对象
        asset = self._create_asset(
            project_id=project_id,
            asset_type=AssetType.ITEM,
            name=name,
            description=description,
            result=result,
            params=params,
            lora_tags=lora_tags
        )

        # 添加到素材库
        library.add_asset(asset)

        logger.info(f"物品生成完成: {name} -> {asset.file_path}")
        return (task_id, asset)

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

        # 检查是否已存在
        library = self._get_library(project_id)
        existing = library.find_scene(name)
        if existing:
            logger.info(f"复用已有场景素材: {name}")
            return ("", existing)

        # 准备参数
        params = {
            "prompt": description,
            "width": width,
            "height": height,
            **kwargs
        }

        if lora_tags:
            params["lora_tags"] = lora_tags

        # 使用基础生成工作流
        template = self.workflow_manager.get_workflow("flux1+auto_lora_api")
        parsed_workflow = self.template_parser.parse(template, params)

        # 提交执行
        task_id = await self.workflow_executor.submit(
            workflow=parsed_workflow,
            params=params,
            project_id=project_id,
            workflow_name=template.name,
            workflow_type=template.workflow_type.value
        )

        # 等待完成
        result = await self.workflow_executor.wait_for_completion(task_id)

        # 创建素材对象
        asset = self._create_asset(
            project_id=project_id,
            asset_type=AssetType.SCENE,
            name=name,
            description=description,
            result=result,
            params=params,
            lora_tags=lora_tags
        )

        # 添加到素材库
        library.add_asset(asset)

        logger.info(f"场景生成完成: {name} -> {asset.file_path}")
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

        # 查找参考素材
        library = self._get_library(project_id)
        ref_asset = library.get_asset(reference_asset_id)

        if not ref_asset:
            raise ValueError(f"参考素材不存在: {reference_asset_id}")

        logger.info(f"找到参考素材: {ref_asset.name} ({ref_asset.asset_type})")

        # 处理参考图
        from ..comfyui.image_handler import ImageHandler
from ..utils.config_loader import config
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

        # 添加额外参数
        params.update(kwargs)

        # 使用单图引导工作流
        template = self.workflow_manager.get_workflow("flux_kontext_dev_basic")
        if not template:
            raise ValueError("工作流不存在: flux_kontext_dev_basic")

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
        合成两张图片

        Returns:
            (task_id, 合成后的素材)
        """
        logger.info(f"开始图像合成: {prompt[:50]}...")
        logger.info(f"图像1: {asset_id1}, 图像2: {asset_id2}")
        logger.info(f"权重: {image1_weight}:{image2_weight}, 模式: {composition}")

        # 查找两个素材
        library = self._get_library(project_id)
        asset1 = library.get_asset(asset_id1)
        asset2 = library.get_asset(asset_id2)

        if not asset1:
            raise ValueError(f"素材1不存在: {asset_id1}")
        if not asset2:
            raise ValueError(f"素材2不存在: {asset_id2}")

        logger.info(f"素材1: {asset1.name} ({asset1.asset_type})")
        logger.info(f"素材2: {asset2.name} ({asset2.asset_type})")

        # 处理两张图
        from ..comfyui.image_handler import ImageHandler
        comfyui_input_dir = config.get("comfyui.input_dir", None)
        image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)

        image1 = await image_handler.prepare_image(asset1.file_path)
        image2 = await image_handler.prepare_image(asset2.file_path)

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

        logger.info(f"合成素材已保存: {asset_id}")

        return (task_id, asset)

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
        生成分镜图（三阶段流程）
        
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
        logger.info(f"开始生成分镜: {panel_id}")
        logger.info(f"角色: {character_ids}, 物品: {item_ids}, 场景: {scene_id}")
        
        # 获取素材库
        library = self._get_library(project_id)
        
        # ===== 阶段1: 收集基础素材 =====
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
        
        # ===== 阶段2: 角色+物品组合（如果有物品）=====
        composed_character = None
        
        if character_assets and item_ids:
            logger.info("[阶段2] 角色与物品组合...")
            
            # 简化逻辑：第一个角色 + 第一个物品
            character = character_assets[0]
            item = item_assets[0]
            
            # 处理图像
            from ..comfyui.image_handler import ImageHandler
            comfyui_input_dir = config.get("comfyui.input_dir", None)
            image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)
            char_image = await image_handler.prepare_image(character.file_path)
            item_image = await image_handler.prepare_image(item.file_path)
            
            # 构建组合参数
            compose_params = {
                "prompt": f"{scene_description}, {character.name} holding {item.name}",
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
            
            # 使用多图合成工作流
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
            
            composed_character = temp_path
            
        elif character_assets:
            # 没有物品，直接使用角色
            composed_character = character_assets[0].file_path
        else:
            raise ValueError("至少需要一个角色素材")
        
        # ===== 阶段3: 合成最终分镜 =====
        logger.info("[阶段3] 合成最终分镜...")
        
        if scene_asset:
            # 有场景：角色+场景合成
            from ..comfyui.image_handler import ImageHandler
            comfyui_input_dir = config.get("comfyui.input_dir", None)
            image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)
            char_image = await image_handler.prepare_image(str(composed_character))
            scene_image = await image_handler.prepare_image(scene_asset.file_path)
            
            final_params = {
                "prompt": scene_description,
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
            
            template = self.workflow_manager.get_workflow("Flux-Kontext-Multi-Image-Chaining")
            parsed_workflow = self.template_parser.parse(template, final_params)
            
            task_id = await self.workflow_executor.submit(
                workflow=parsed_workflow,
                params=final_params,
                project_id=project_id,
                workflow_name="Flux-Kontext-Multi-Image-Chaining"
            )
            
            logger.info(f"最终分镜任务已提交: {task_id}")
            
            result = await self.workflow_executor.wait_for_completion(
                task_id,
                timeout=900
            )
            
        else:
            # 无场景：使用单图引导生成背景
            from ..comfyui.image_handler import ImageHandler
            comfyui_input_dir = config.get("comfyui.input_dir", None)
            image_handler = ImageHandler(comfyui_input_dir=comfyui_input_dir)
            char_image = await image_handler.prepare_image(str(composed_character))
            
            final_params = {
                "prompt": scene_description,
                "reference_image": char_image,
                "strength": 0.8,
                "width": width,
                "height": height
            }
            if seed != -1:
                final_params["seed"] = seed
            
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
            
            logger.info(f"最终分镜任务已提交: {task_id}")
            
            result = await self.workflow_executor.wait_for_completion(
                task_id,
                timeout=900
            )
        
        # ===== 保存最终分镜 =====
        logger.info("保存最终分镜...")
        
        asset_id = f"panel_{panel_id}"
        
        project_dir = Path(f"data/projects/{project_id}")
        panels_dir = project_dir / "panels"
        panels_dir.mkdir(parents=True, exist_ok=True)
        
        final_path = panels_dir / f"{asset_id}.png"
        shutil.copy2(result.image_path, final_path)
        
        # 创建Panel Asset对象
        asset = Asset(
            asset_id=asset_id,
            project_id=project_id,
            asset_type=AssetType.COMPOSITION,  # 分镜也是一种组合
            name=f"Panel_{panel_id}",
            description=scene_description,
            file_path=str(final_path),
            width=result.width,
            height=result.height,
            file_size=result.file_size,
            generation_params={
                "panel_id": panel_id,
                "characters": character_ids,
                "items": item_ids,
                "scene": scene_id,
                "description": scene_description,
                "seed": seed
            },
            source_task_id=result.task_id,
            source_assets=character_ids + item_ids + ([scene_id] if scene_id else []),
            created_at=datetime.now()
        )
        
        # 添加到素材库
        library.add_asset(asset)
        
        logger.info(f"分镜生成完成: {panel_id} -> {final_path}")
        
        return (task_id, asset)