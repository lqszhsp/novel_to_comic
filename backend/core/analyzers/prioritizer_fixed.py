# -*- coding: utf-8 -*-
"""
优先级计算器模块（修复版）

修复：降低min_mentions阈值，避免过滤掉低频实体

作者：Rocky
修改时间：2025-11-11
"""

from typing import List, Dict, Any
from ...utils import get_logger

logger = get_logger(__name__)


class PriorityCalculator:
	"""优先级计算器"""
	
	def __init__(self):
		self.strategy = "hybrid" # frequency | position | hybrid
		self.position_weight = 1.5 # 前30%位置权重
		self.min_mentions = 1 # 最少出现次数（修复：从2降到1）
	
	def calculate_priority(
		self,
		names: List[str],
		full_text: str,
		strategy: str = None
	) -> List[Dict[str, Any]]:
		"""
		计算优先级并排序
		
		参数:
			names: 实体名称列表
			full_text: 完整文本
			strategy: 评分策略（覆盖默认值）
		
		返回:
			排序后的实体列表，包含优先级分数
		"""
		strategy = strategy or self.strategy
		
		scored = []
		for name in names:
			# 基础统计
			count = full_text.count(name)
			
			# 过滤低频实体（修复：允许出现1次的实体）
			if count < self.min_mentions:
				continue
			
			first_pos = full_text.find(name)
			pos_ratio = first_pos / len(full_text) if len(full_text) > 0 else 1.0
			
			# 根据策略计算分数
			if strategy == "frequency":
				score = self._frequency_strategy(count)
			elif strategy == "position":
				score = self._position_strategy(pos_ratio)
			else: # hybrid
				score = self._hybrid_strategy(count, pos_ratio)
			
			scored.append({
				"name": name,
				"priority_score": round(score, 2),
				"mention_count": count,
				"first_position": first_pos,
				"position_ratio": round(pos_ratio, 3)
			})
		
		# 按分数降序排序
		scored.sort(key=lambda x: x["priority_score"], reverse=True)
		
		return scored
	
	def _frequency_strategy(self, mention_count: int) -> float:
		"""
		频率策略：纯粹按出现次数排序
		
		公式: score = mention_count
		"""
		return float(mention_count)
	
	def _position_strategy(self, position_ratio: float) -> float:
		"""
		位置策略：越早出现越重要
		
		公式: score = 100 / (1 + position_ratio * 10)
		"""
		return 100.0 / (1.0 + position_ratio * 10)
	
	def _hybrid_strategy(self, mention_count: int, position_ratio: float) -> float:
		"""
		混合策略：频率 × 位置权重
		
		公式:
			base_score = mention_count
			if position_ratio < 0.3: # 前30%
				position_weight = 1.5
			elif position_ratio < 0.6: # 中部
				position_weight = 1.2
			else: # 后部
				position_weight = 1.0
			
			score = base_score * position_weight
		"""
		base_score = float(mention_count)
		
		# 位置权重
		if position_ratio < 0.3:
			pos_weight = self.position_weight # 默认1.5
		elif position_ratio < 0.6:
			pos_weight = 1.2
		else:
			pos_weight = 1.0
		
		return base_score * pos_weight
