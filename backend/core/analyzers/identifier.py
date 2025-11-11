# -*- coding: utf-8 -*-
"""
实体识别器模块

职责：
- 使用Ollama快速识别角色/场景/物品名称
- 高召回率、低成本（本地LLM）
- 支持并行识别

作者：Rocky
创建时间：2025-11-11
"""

from abc import ABC, abstractmethod
from typing import List
from ...utils import get_logger

logger = get_logger(__name__)


class EntityIdentifier(ABC):
	"""实体识别器基类"""
	
	def __init__(self):
		self.max_entities_per_chunk = 20
		self.max_name_length = 15
		self.temperature = 0.3
	
	@abstractmethod
	async def quick_identify(self, ollama, chunks: List[str]) -> List[str]:
		"""快速识别实体名称（子类必须实现）"""
		pass
	
	def _filter_names(self, names: List[str]) -> List[str]:
		"""过滤异常名称"""
		filtered = []
		for name in names:
			name = name.strip()
			# 过滤条件
			if (len(name) > 0 and 
				len(name) <= self.max_name_length and
				not name.isdigit()):
				filtered.append(name)
		return filtered


class CharacterIdentifier(EntityIdentifier):
	"""角色识别器"""
	
	PROMPT_TEMPLATE = """从以下小说片段中提取所有角色名称。

要求：
1. 只提取人名，不要提取地名或物品
2. 提取时保留完整姓名（如"李逍遥"而非"李"）
3. 忽略称呼（如"师父"、"掌柜"）
4. 包含次要角色

返回JSON格式：
{{
	"characters": [
		{{"name": "角色名1"}},
		{{"name": "角色名2"}}
	]
}}

文本内容：
{text}
"""
	
	async def quick_identify(self, ollama, chunks: List[str]) -> List[str]:
		"""识别所有角色名称"""
		all_names = set()
		
		# 只处理前5个块（避免过长）
		for i, chunk in enumerate(chunks[:5]):
			try:
				prompt = self.PROMPT_TEMPLATE.replace("{text}", chunk)
				
				result = await ollama.extract_json(
					prompt=prompt,
					text="",
					system_prompt="你是角色识别专家",
					temperature=self.temperature
				)
				
				# 提取名称
				for char in result.get("characters", []):
					name = char.get("name", "").strip()
					if name:
						all_names.add(name)
				
			except Exception as e:
				logger.debug(f"角色识别失败（块{i+1}）: {e}")
				continue
		
		# 过滤并返回
		return self._filter_names(list(all_names))


class SceneIdentifier(EntityIdentifier):
	"""场景识别器"""
	
	PROMPT_TEMPLATE = """从以下小说片段中提取所有场景地点名称。

要求：
1. 提取具体地点（如"客栈大厅"、"蜀山派"、"密室"）
2. 可以是室内或室外场景
3. 忽略模糊描述（如"某处"、"这里"）
4. 包含次要场景

返回JSON格式：
{{
	"scenes": [
		{{"name": "场景名1"}},
		{{"name": "场景名2"}}
	]
}}

文本内容：
{text}
"""
	
	async def quick_identify(self, ollama, chunks: List[str]) -> List[str]:
		"""识别所有场景名称"""
		all_scenes = set()
		
		for i, chunk in enumerate(chunks[:5]):
			try:
				prompt = self.PROMPT_TEMPLATE.replace("{text}", chunk)
				
				result = await ollama.extract_json(
					prompt=prompt,
					text="",
					system_prompt="你是场景识别专家",
					temperature=self.temperature
				)
				
				for scene in result.get("scenes", []):
					name = scene.get("name", "").strip()
					if name:
						all_scenes.add(name)
				
			except Exception as e:
				logger.debug(f"场景识别失败（块{i+1}）: {e}")
				continue
		
		return self._filter_names(list(all_scenes))


class ItemIdentifier(EntityIdentifier):
	"""物品识别器"""
	
	PROMPT_TEMPLATE = """从以下小说片段中提取所有重要物品名称。

要求：
1. 提取武器、道具、宝物等（如"青锋剑"、"灵珠"、"秘籍"）
2. 忽略日常用品（如"桌子"、"椅子"、"碗"）
3. 包含独特物品（有专有名称）
4. 关注情节关键物品

返回JSON格式：
{{
	"items": [
		{{"name": "物品名1"}},
		{{"name": "物品名2"}}
	]
}}

文本内容：
{text}
"""
	
	async def quick_identify(self, ollama, chunks: List[str]) -> List[str]:
		"""识别所有物品名称"""
		all_items = set()
		
		for i, chunk in enumerate(chunks[:5]):
			try:
				prompt = self.PROMPT_TEMPLATE.replace("{text}", chunk)
				
				result = await ollama.extract_json(
					prompt=prompt,
					text="",
					system_prompt="你是物品识别专家",
					temperature=self.temperature
				)
				
				for item in result.get("items", []):
					name = item.get("name", "").strip()
					if name:
						all_items.add(name)
				
			except Exception as e:
				logger.debug(f"物品识别失败（块{i+1}）: {e}")
				continue
		
		return self._filter_names(list(all_items))
