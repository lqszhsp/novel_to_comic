# -*- coding: utf-8 -*-
"""
关系分析器模块

职责：
- 构建角色关系图谱（可选功能）
- 识别角色间的关系类型
- 提供社交网络数据

作者：Rocky
创建时间：2025-11-11
"""

from typing import List, Dict, Any
from ...utils import get_logger

logger = get_logger(__name__)


class RelationshipAnalyzer:
	"""角色关系分析器"""
	
	def __init__(self):
		self.max_characters = 10 # 只分析TOP10角色
		self.relationship_types = [
			"朋友", "敌人", "亲人", "师徒", 
			"情侣", "同事", "陌生人"
		]
	
	async def build_relationship_graph(
		self,
		llm,
		characters: List[Dict]
	) -> List[Dict[str, Any]]:
		"""构建角色关系图谱"""
		# 至少需要2个角色才能分析关系
		if len(characters) < 2:
			logger.info("角色数量不足2个，跳过关系分析")
			return []
		
		# 只分析TOP角色（避免Token浪费）
		top_chars = characters[:self.max_characters]
		char_names = [c["name"] for c in top_chars]
		
		logger.info(f"🕸️ 分析 {len(top_chars)} 个角色的关系...")
		
		RELATIONSHIP_PROMPT = """请分析以下角色之间的关系。

角色列表：
{characters}

要求：
1. 识别每对角色的关系类型（朋友/敌人/亲人/师徒/情侣/同事/陌生人）
2. 用1句话描述关系
3. 评估关系强度（0-1，1表示关系最紧密）
4. 只列出有明确关系的角色对（忽略陌生人）

注意：
- 关系是有方向的（A→B 和 B→A 可能不同）
- 如"李明爱慕王芳"（单向）vs"李明和王芳是朋友"（双向）

返回JSON格式：
{{
	"relationships": [
		{{
			"from": "李明",
			"to": "王芳",
			"type": "爱慕",
			"description": "李明暗恋王芳，但王芳不知情",
			"strength": 0.8,
			"bidirectional": false
		}},
		{{
			"from": "李明",
			"to": "张三",
			"type": "师徒",
			"description": "张三是李明的师父",
			"strength": 0.9,
			"bidirectional": true
		}}
	]
}}
"""
		
		try:
			# 构建角色信息字符串
			char_info = "\n".join([
				f"- {c['name']}: {c.get('role', '未知角色')}"
				for c in top_chars
			])
			
			prompt = RELATIONSHIP_PROMPT.format(characters=char_info)
			
			result = await llm.extract_json(
				prompt=prompt,
				text="",
				system_prompt="你是角色关系分析专家"
			)
			
			relationships = result.get("relationships", [])
			
			# 验证和规范化
			validated = self._validate_relationships(relationships, char_names)
			
			logger.info(f"✓ 识别到 {len(validated)} 个关系")
			
			return validated
			
		except Exception as e:
			logger.error(f"关系分析失败（不影响主流程）: {e}")
			return []
	
	def _validate_relationships(
		self,
		relationships: List[Dict],
		valid_names: List[str]
	) -> List[Dict[str, Any]]:
		"""验证和规范化关系数据"""
		validated = []
		
		for rel in relationships:
			# 检查必需字段
			if not all(k in rel for k in ["from", "to", "type"]):
				continue
			
			# 检查角色名称有效性
			if rel["from"] not in valid_names or rel["to"] not in valid_names:
				continue
			
			# 不允许自己和自己的关系
			if rel["from"] == rel["to"]:
				continue
			
			# 规范化关系强度
			strength = rel.get("strength", 0.5)
			if not (0 <= strength <= 1):
				strength = 0.5
			
			validated.append({
				"from": rel["from"],
				"to": rel["to"],
				"type": rel["type"],
				"description": rel.get("description", ""),
				"strength": strength,
				"bidirectional": rel.get("bidirectional", False)
			})
		
		return validated
