# -*- coding: utf-8 -*-
"""
分析器模块包

模块化分析器集合：
- identifier: 实体识别器（Ollama快速识别）
- prioritizer: 优先级计算器（无LLM依赖）
- describer: 详细描述器（OpenAI详细分析）
- panel_planner: 分镜规划器（两阶段规划）
- relationship: 关系分析器（可选）

作者：Rocky
创建时间：2025-11-11
版本：v2.0 (模块化重构)
"""

from .identifier import (
	EntityIdentifier,
	CharacterIdentifier,
	SceneIdentifier,
	ItemIdentifier
)
from .prioritizer import PriorityCalculator
from .describer import DetailedDescriber
from .panel_planner import PanelPlanner
from .relationship import RelationshipAnalyzer

__all__ = [
	# 识别器
	"EntityIdentifier",
	"CharacterIdentifier",
	"SceneIdentifier",
	"ItemIdentifier",
	# 计算器
	"PriorityCalculator",
	# 描述器
	"DetailedDescriber",
	# 规划器
	"PanelPlanner",
	# 分析器
	"RelationshipAnalyzer",
]
