"""
模板管理器
负责加载和管理不同类型的Prompt模板（风格化模板、AI模板等）
支持从多个JSON文件加载模板，同时保持向后兼容

更新: 2025-11-16 - 移除对 fixed_styles.json 的依赖（已废弃）
"""

import json
from pathlib import Path
from typing import Dict, Optional, Any
from datetime import datetime

from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class TemplateManager:
    """模板管理器 - 单例模式"""
    
    _instance = None
    _templates = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(TemplateManager, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._templates is None:
            self._load_templates()
    
    def _load_templates(self):
        """加载模板文件（支持多文件和单文件）"""
        templates_dir = Path("config/prompts")
        
        # 确保目录存在
        if not templates_dir.exists():
            logger.warning(f"⚠️ 模板目录不存在: {templates_dir}，使用默认模板")
            self._templates = self._get_default_templates()
            return
        
        # 优先尝试从多个文件加载（新方式）
        if self._load_from_multiple_files(templates_dir):
            logger.info("✅ 从多个模板文件加载成功")
            return
        
        # 如果多文件加载失败，尝试从单个文件加载（向后兼容）
        default_templates_file = templates_dir / "default_templates.json"
        if default_templates_file.exists():
            try:
                with open(default_templates_file, 'r', encoding='utf-8') as f:
                    self._templates = json.load(f)
                logger.info(f"✅ 从单个模板文件加载成功: {default_templates_file}")
                return
            except Exception as e:
                logger.warning(f"⚠️ 加载单个模板文件失败: {e}，使用默认模板")
        
        # 如果都失败，使用硬编码的默认模板
        logger.warning("⚠️ 模板文件加载失败，使用默认模板")
        self._templates = self._get_default_templates()
    
    def _load_from_multiple_files(self, templates_dir: Path) -> bool:
        """
        从多个文件加载模板（已移除 fixed_styles.json 依赖）
        
        Returns:
            bool: 是否成功加载
        """
        try:
            templates = {
                "templates": {}
            }
            
            # 注意：fixed_styles.json 已废弃，不再加载
            # 每个分镜现在有自己独立的 style_template（在 prompts.json 中）
            
            # 加载各个模板文件
            template_files = {
                "character": templates_dir / "character_template.json",
                "scene": templates_dir / "scene_template.json",
                "item": templates_dir / "item_template.json",
                "panel": templates_dir / "panel_template.json",
                "character_sillytavern": templates_dir / "character_sillytavern_template.json",
                "scene_sillytavern": templates_dir / "scene_sillytavern_template.json"
            }
            
            loaded_count = 0
            for template_type, template_file in template_files.items():
                if template_file.exists():
                    try:
                        with open(template_file, 'r', encoding='utf-8') as f:
                            template_data = json.load(f)
                        templates["templates"][template_type] = template_data
                        loaded_count += 1
                        logger.debug(f"已加载模板: {template_type} from {template_file}")
                    except Exception as e:
                        logger.warning(f"⚠️ 加载模板文件失败 {template_file}: {e}")
                else:
                    logger.debug(f"模板文件不存在（跳过）: {template_file}")
            
            # 至少需要加载panel模板，如果没有则使用默认值
            if "panel" not in templates["templates"]:
                logger.warning("⚠️ panel模板未加载，使用默认panel模板")
                templates["templates"]["panel"] = self._get_default_templates()["templates"]["panel"]
            
            # 如果至少加载了一个模板，认为成功
            if loaded_count > 0:
                self._templates = templates
                logger.info(f"✅ 成功加载 {loaded_count} 个模板文件（已移除 fixed_styles.json 依赖）")
                return True
            else:
                logger.warning("⚠️ 没有加载任何模板文件")
                return False
            
        except Exception as e:
            logger.error(f"❌ 从多个文件加载模板失败: {e}")
            import traceback
            logger.debug(traceback.format_exc())
            return False
    
    def _get_default_templates(self) -> Dict[str, Any]:
        """获取默认模板（硬编码）"""
        return {
            "templates": {
                "character": {
                    "description": "角色全身照模板 - 用于生成角色图像",
                    "template": "{{char}} wearing {{cloth}} holding {{item}} standing in {{scene}}, {{action}}, {{expression}}, {{composition}} shot",
                    "variables": ["char", "scene", "item", "composition", "action", "expression", "cloth"]
                },
                "item": {
                    "description": "物品特写模板 - 用于生成物品图像",
                    "template": "{{item}}的详细特写，{{scene}}环境中的{{item}}，product photography风格，ultra detailed, sharp focus, professional studio lighting, 8k uhd, {{composition}} shot",
                    "variables": ["item", "scene", "composition"]
                },
                "scene": {
                    "description": "场景全景模板 - 用于生成场景图像",
                    "template": "{{scene}}的完整场景，atmospheric perspective, cinematic landscape, ultra-wide angle, {{composition}} shot, volumetric lighting, professional color grading, 8k uhd",
                    "variables": ["scene", "composition", "time", "weather"]
                },
                "panel": {
                    "description": "分镜组合模板 - 用于生成分镜图像（默认）",
                    "template": "{{char}} wearing {{cloth}} holding {{item}} standing in {{scene}}, {{action}}, {{expression}}, {{composition}} shot",
                    "variables": ["char", "cloth", "item", "scene", "action", "expression", "composition"]
                }
            }
        }
    
    def get_global_style_template(self, template_type: str = "default") -> str:
        """
        获取全局风格化模板（已废弃 - 保留用于向后兼容）
        
        注意：fixed_styles.json 已废弃，每个分镜现在有自己独立的 style_template
        此方法保留用于向后兼容，返回默认值
        
        Args:
            template_type: 模板类型 (default, character, item, scene)
        
        Returns:
            风格化模板字符串（默认值）
        """
        # 返回默认风格模板（不再从文件加载）
        default_styles = {
            "default": "masterpiece, best quality, ultra detailed, cinematic lighting, sharp focus, 8k uhd, professional photography",
            "character": "masterpiece, best quality, ultra detailed, cinematic lighting, sharp focus, 8k uhd, professional photography",
            "item": "masterpiece, best quality, ultra detailed, product photography, sharp focus, 8k uhd, professional studio lighting",
            "scene": "masterpiece, best quality, ultra detailed, cinematic landscape, sharp focus, 8k uhd, professional photography, atmospheric perspective"
        }
        return default_styles.get(template_type, default_styles["default"])
    
    def get_ai_template(self, template_type: str = "panel") -> Dict[str, Any]:
        """
        获取AI模板（ai_template，如SillyTavern风格）
        
        Args:
            template_type: 模板类型 (character, item, scene, panel, character_sillytavern, scene_sillytavern)
        
        Returns:
            包含template和variables的字典
        """
        templates = self._templates.get("templates", {})
        
        # 如果请求的模板类型不存在，尝试使用基础类型
        if template_type not in templates:
            # 例如：character_sillytavern不存在时，使用character
            base_type = template_type.replace("_sillytavern", "")
            if base_type in templates:
                template_type = base_type
            else:
                # 如果基础类型也不存在，使用panel作为默认
                template_type = "panel"
        
        template_info = templates.get(template_type, templates.get("panel", {}))
        
        # 处理新的模板结构（可能包含 variants 或 templates 数组）
        if isinstance(template_info, dict):
            # 如果是新结构，尝试提取第一个模板
            if "variants" in template_info:
                # 新结构：包含 variants
                first_variant = next(iter(template_info["variants"].values()), {})
                return {
                    "template": first_variant.get("template", ""),
                    "description": first_variant.get("description", template_info.get("description", "")),
                    "variables": first_variant.get("variables", [])
                }
            elif "templates" in template_info and isinstance(template_info["templates"], list):
                # 新结构：包含 templates 数组
                first_template = template_info["templates"][0] if template_info["templates"] else {}
                return {
                    "template": first_template.get("template", ""),
                    "description": first_template.get("description", template_info.get("description", "")),
                    "variables": first_template.get("variables", [])
                }
            else:
                # 旧结构：直接包含 template
                return {
                    "template": template_info.get("template", ""),
                    "description": template_info.get("description", ""),
                    "variables": template_info.get("variables", [])
                }
        
        return {
            "template": "",
            "description": "",
            "variables": []
        }
    
    def create_prompt_structure(
        self,
        prompt_id: str,
        template_type: str = "panel",
        variables: Optional[Dict[str, Any]] = None,
        panel_description: str = ""
    ) -> Dict[str, Any]:
        """
        创建完整的Prompt结构（已更新：移除 style_template，使用 original）
        
        Args:
            prompt_id: Prompt ID (如 "prompt_1_v1")
            template_type: 模板类型 (character, item, scene, panel)
            variables: 变量字典
            panel_description: 分镜描述（最终生成的prompt）
        
        Returns:
            完整的Prompt结构（新格式：original, template, final）
        """
        if variables is None:
            variables = {}
        
        # 获取AI模板
        ai_template_info = self.get_ai_template(template_type)
        ai_template = ai_template_info["template"]
        
        # 替换模板变量
        final_prompt = self._replace_variables(ai_template, variables)
        
        # 新结构：original, template, final
        # original: 来自 analysis_result 的 description（由调用者提供）
        # template: AI模板（含变量的模板字符串）
        # final: 最终生成的prompt（由AI生成或手动编辑）
        
        return {
            "id": prompt_id,
            "original": panel_description or "",  # 原始描述（来自analysis_result）
            "template": ai_template,  # AI模板
            "final": final_prompt if not panel_description else panel_description,  # 最终prompt
            "seed": -1,
            "created_at": datetime.now().isoformat(),
            "modified": False,
            "variables": variables
        }
    
    def _replace_variables(self, template: str, variables: Dict[str, Any]) -> str:
        """
        替换模板中的变量
        
        Args:
            template: 模板字符串
            variables: 变量字典
        
        Returns:
            替换后的字符串
        """
        result = template
        for key, value in variables.items():
            placeholder = f"{{{{{key}}}}}"
            result = result.replace(placeholder, str(value))
        return result
    
    def create_panel_structure(
        self,
        panel_id: int,
        template_type: str = "panel",
        variables: Optional[Dict[str, Any]] = None,
        panel_description: str = "",
        num_variants: int = 3
    ) -> Dict[str, Any]:
        """
        创建分镜的完整结构（包含多个Prompt变体）
        
        Args:
            panel_id: 分镜ID
            template_type: 模板类型
            variables: 变量字典
            panel_description: 分镜描述
            num_variants: Prompt变体数量（默认3个）
        
        Returns:
            分镜结构
        """
        if variables is None:
            variables = {}
        
        prompts = []
        for i in range(1, num_variants + 1):
            prompt_id = f"prompt_{panel_id}_v{i}"
            prompt = self.create_prompt_structure(
                prompt_id=prompt_id,
                template_type=template_type,
                variables=variables,
                panel_description=panel_description
            )
            prompts.append(prompt)
        
        return {
            "prompts": prompts,
            "selected_prompt_id": f"prompt_{panel_id}_v1",
            "status": "pending" if not panel_description else "completed",
            "panel_description": panel_description
        }
    
    def reload_templates(self):
        """重新加载模板文件"""
        self._templates = None
        self._load_templates()
        logger.info("模板已重新加载")


# 全局单例实例
template_manager = TemplateManager()

