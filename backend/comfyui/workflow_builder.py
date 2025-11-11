"""
ComfyUI工作流构建器
根据不同的生成需求构建ComfyUI工作流
"""

from typing import Dict, Any, Optional, Literal
from ..utils.config_loader import config
from ..utils import get_logger

logger = get_logger(__name__)


class WorkflowBuilder:
    """工作流构建器"""

    def __init__(self):
        self.model = config.get("generation.model", "flux1-kontext-dev-fp16")
        self.default_steps = config.get("generation.default_steps", 20)
        self.default_cfg = config.get("generation.default_cfg_scale", 3.5)
        self.default_sampler = config.get("generation.default_sampler", "euler")
        self.default_scheduler = config.get("generation.default_scheduler", "simple")
        self.quality_prefix = config.get("prompts.quality_prefix", "")
        self.negative_prompt = config.get("prompts.negative_prompt", "")

    def build_character_workflow(
        self,
        prompt: str,
        view_type: Literal["full_body", "half_body", "side_view"] = "full_body",
        width: Optional[int] = None,
        height: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """构建角色生成工作流"""
        # 获取尺寸
        if width is None or height is None:
            sizes = config.get(f"generation.character_sizes.{view_type}", [1024, 1024])
            width = width or sizes[0]
            height = height or sizes[1]

        # 获取视角模板
        view_template = config.get(f"prompts.character.{view_type}", "")

        # 组合最终prompt
        full_prompt = f"{self.quality_prefix}, {view_template}, {prompt}"

        workflow = self._build_base_workflow(
            prompt=full_prompt, width=width, height=height, **kwargs
        )

        logger.debug(f"角色工作流已构建: {view_type}, {width}x{height}")
        return workflow

    def build_item_workflow(
        self,
        prompt: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """构建物品生成工作流"""
        # 获取尺寸
        if width is None or height is None:
            sizes = config.get("generation.item_size", [512, 512])
            width = width or sizes[0]
            height = height or sizes[1]

        # 获取物品模板
        item_template = config.get("prompts.item", "")

        # 组合最终prompt
        full_prompt = f"{self.quality_prefix}, {item_template}, {prompt}"

        workflow = self._build_base_workflow(
            prompt=full_prompt, width=width, height=height, **kwargs
        )

        logger.debug(f"物品工作流已构建: {width}x{height}")
        return workflow

    def build_scene_workflow(
        self,
        prompt: str,
        width: Optional[int] = None,
        height: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """构建场景生成工作流"""
        # 获取尺寸
        if width is None or height is None:
            sizes = config.get("generation.scene_size", [1536, 1024])
            width = width or sizes[0]
            height = height or sizes[1]

        # 获取场景模板
        scene_template = config.get("prompts.scene", "")

        # 组合最终prompt
        full_prompt = f"{self.quality_prefix}, {scene_template}, {prompt}"

        workflow = self._build_base_workflow(
            prompt=full_prompt, width=width, height=height, **kwargs
        )

        logger.debug(f"场景工作流已构建: {width}x{height}")
        return workflow

    def _build_base_workflow(
        self,
        prompt: str,
        width: int,
        height: int,
        steps: Optional[int] = None,
        cfg_scale: Optional[float] = None,
        sampler: Optional[str] = None,
        scheduler: Optional[str] = None,
        seed: Optional[int] = None,
        **kwargs,
    ) -> Dict[str, Any]:
        """构建基础工作流（简化版Flux工作流）"""

        # 使用默认值或覆盖
        steps = steps or self.default_steps
        cfg_scale = cfg_scale or self.default_cfg
        sampler = sampler or self.default_sampler
        scheduler = scheduler or self.default_scheduler
        seed = seed or -1  # -1表示随机

        # 简化的Flux工作流结构
        # 注意：这是一个示例结构，实际需要根据您的ComfyUI工作流调整
        workflow = {
            "1": {  # Load Checkpoint
                "class_type": "CheckpointLoaderSimple",
                "inputs": {"ckpt_name": self.model},
            },
            "2": {  # CLIP Text Encode (Positive)
                "class_type": "CLIPTextEncode",
                "inputs": {"text": prompt, "clip": ["1", 1]},
            },
            "3": {  # CLIP Text Encode (Negative)
                "class_type": "CLIPTextEncode",
                "inputs": {"text": self.negative_prompt, "clip": ["1", 1]},
            },
            "4": {  # Empty Latent Image
                "class_type": "EmptyLatentImage",
                "inputs": {"width": width, "height": height, "batch_size": 1},
            },
            "5": {  # KSampler
                "class_type": "KSampler",
                "inputs": {
                    "seed": seed,
                    "steps": steps,
                    "cfg": cfg_scale,
                    "sampler_name": sampler,
                    "scheduler": scheduler,
                    "denoise": 1.0,
                    "model": ["1", 0],
                    "positive": ["2", 0],
                    "negative": ["3", 0],
                    "latent_image": ["4", 0],
                },
            },
            "6": {  # VAE Decode
                "class_type": "VAEDecode",
                "inputs": {"samples": ["5", 0], "vae": ["1", 2]},
            },
            "7": {  # Save Image
                "class_type": "SaveImage",
                "inputs": {"images": ["6", 0], "filename_prefix": "novel_to_comic"},
            },
        }

        return workflow
