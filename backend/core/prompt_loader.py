# -*- coding: utf-8 -*-
"""
Prompt加载器模块

职责：
- 统一从config/prompts文件夹加载所有prompt
- 提供统一的prompt访问接口
- 支持prompt模板格式化

作者：Rocky
创建时间：2025-11-16
"""
import yaml
from pathlib import Path
from typing import Dict, Optional
from ..utils import get_logger

logger = get_logger(__name__)


class PromptLoader:
    """Prompt加载器（单例模式）"""
    
    _instance = None
    _prompts: Dict[str, str] = {}
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._load_prompts()
        return cls._instance
    
    def _load_prompts(self):
        """加载所有prompt配置"""
        try:
            # 统一使用analysis_prompts.yaml（已合并所有prompt）
            analysis_prompts_file = Path("config/prompts/analysis_prompts.yaml")
            if analysis_prompts_file.exists():
                with open(analysis_prompts_file, 'r', encoding='utf-8') as f:
                    self._prompts = yaml.safe_load(f) or {}
                logger.info(f"✅ 已加载prompt配置: {len(self._prompts)} 个prompt")
            else:
                logger.warning("⚠️ 未找到prompt配置文件: config/prompts/analysis_prompts.yaml")
        except Exception as e:
            logger.error(f"❌ 加载prompt配置失败: {e}", exc_info=True)
            self._prompts = {}
    
    def get(self, key: str, default: str = "") -> str:
        """获取prompt"""
        return self._prompts.get(key, default)
    
    def format(self, key: str, **kwargs) -> str:
        """获取并格式化prompt（支持模板变量）"""
        template = self.get(key)
        if not template:
            logger.warning(f"⚠️ Prompt不存在: {key}")
            return ""
        try:
            return template.format(**kwargs)
        except KeyError as e:
            logger.error(f"❌ Prompt格式化失败 {key}: 缺少变量 {e}")
            return template
        except Exception as e:
            logger.error(f"❌ Prompt格式化失败 {key}: {e}")
            return template
    
    def reload(self):
        """重新加载prompt配置"""
        self._load_prompts()
        logger.info("✅ Prompt配置已重新加载")


# 全局单例实例
prompt_loader = PromptLoader()

