# -*- coding: utf-8 -*-
"""
详细描述器模块

职责：
- 为TOP实体生成详细的视觉化描述
- 使用OpenAI API进行高质量描述
- 自动提取相关上下文

作者：Rocky
创建时间：2025-11-11
"""

from typing import List, Dict, Any
from ...utils import get_logger

logger = get_logger(__name__)


class DetailedDescriber:
	"""详细描述生成器"""
	
	def __init__(self):
		self.context_size = 300 # 上下文字符数
		self.max_retries = 2 # 失败重试次数
	
	async def describe_characters(
		self,
		llm,
		prioritized: List[Dict],
		full_text: str,
		top_n: int = 10
	) -> List[Dict[str, Any]]:
		"""详细描述角色（只处理TOP N）"""
		detailed = []
		
		CHARACTER_PROMPT_TEMPLATE = """请详细描述角色『{name}』，用于AI绘画生成。

要求：
1. **外貌特征**（必需）：
	- 发型、发色（如"黑色长发扎成马尾"）
	- 眼睛颜色和形状
	- 身材特征（身高、体型）
	- 穿着打扮（颜色、款式、配饰）
	- 独特标志（疤痕、纹身等）

2. **角色定位**（必需）：
	- role: 主角 | 配角 | 反派 | 路人

3. **性别**（必需）：
	- gender: male | female | unknown

4. **关键特征**（可选）：
	- key_features: ["剑术高强", "性格豪爽"]

参考上下文（原文片段）：
{context}

返回JSON格式：
{{
	"description": "详细外貌描述（至少50字）",
	"role": "角色定位",
	"gender": "性别",
	"key_features": ["特征1", "特征2"]
}}
"""
		
		for char_info in prioritized[:top_n]:
			name = char_info["name"]
			
			# 提取相关上下文
			context = self._extract_context(full_text, name, self.context_size)
			
			# 构建提示词
			prompt = CHARACTER_PROMPT_TEMPLATE.format(
				name=name,
				context=context
			)
			
			# 调用LLM生成描述（带重试）
			for attempt in range(self.max_retries + 1):
				try:
					result = await llm.extract_json(
						prompt=prompt,
						text="",
						system_prompt="你是角色设定专家，擅长创作详细的视觉化描述"
					)
					
					# 验证返回结果
					if not result.get("description") or len(result.get("description", "")) < 20:
						raise ValueError("描述过于简短")
					
					detailed.append({
						"name": name,
						"description": result.get("description", f"一个名叫{name}的角色"),
						"role": result.get("role", "配角"),
						"gender": result.get("gender", "unknown"),
						"key_features": result.get("key_features", []),
						"priority_score": char_info["priority_score"],
						"mention_count": char_info.get("mention_count", 0)
					})
					
					logger.info(f"✓ 角色描述成功: {name}")
					break
					
				except Exception as e:
					logger.warning(f"角色描述失败 {name} (尝试{attempt+1}/{self.max_retries+1}): {e}")
					
					if attempt == self.max_retries:
						# 降级：使用简单描述
						detailed.append({
							"name": name,
							"description": f"一个名叫{name}的角色（自动生成）",
							"role": "配角",
							"gender": "unknown",
							"key_features": [],
							"priority_score": char_info["priority_score"],
							"mention_count": char_info.get("mention_count", 0),
							"fallback": True
						})
		
		return detailed
	
	async def describe_scenes(
		self,
		llm,
		prioritized: List[Dict],
		full_text: str,
		top_n: int = 15
	) -> List[Dict[str, Any]]:
		"""详细描述场景"""
		detailed = []
		
		SCENE_PROMPT_TEMPLATE = """请详细描述场景『{name}』，用于AI绘画生成背景。

要求：
1. **环境描述**（必需）：
	- 场景类型（室内/室外）
	- 建筑或地形特征
	- 光线和色调
	- 氛围感（明亮、阴暗、神秘等）

2. **视觉元素**（必需）：
	- 主要物体和装饰
	- 颜色搭配
	- 空间布局

3. **时间设定**（可选）：
	- time: 白天 | 夜晚 | 黄昏 | 清晨

参考上下文：
{context}

返回JSON格式：
{{
	"description": "详细场景描述（至少50字）",
	"type": "indoor | outdoor | abstract",
	"mood": "氛围描述",
	"time": "时间"
}}
"""
		
		for scene_info in prioritized[:top_n]:
			name = scene_info["name"]
			context = self._extract_context(full_text, name, self.context_size)
			
			for attempt in range(self.max_retries + 1):
				try:
					prompt = SCENE_PROMPT_TEMPLATE.format(name=name, context=context)
					
					result = await llm.extract_json(
						prompt=prompt,
						text="",
						system_prompt="你是场景设计专家"
					)
					
					detailed.append({
						"name": name,
						"description": result.get("description", f"一个名为{name}的场景"),
						"type": result.get("type", "unknown"),
						"mood": result.get("mood", "neutral"),
						"time": result.get("time", "白天"),
						"priority_score": scene_info["priority_score"]
					})
					
					logger.info(f"✓ 场景描述成功: {name}")
					break
					
				except Exception as e:
					if attempt == self.max_retries:
						logger.warning(f"场景描述失败: {name}")
		
		return detailed
	
	async def describe_items(
		self,
		llm,
		prioritized: List[Dict],
		full_text: str,
		top_n: int = 10
	) -> List[Dict[str, Any]]:
		"""详细描述物品"""
		detailed = []
		
		ITEM_PROMPT_TEMPLATE = """请详细描述物品『{name}』，用于AI绘画生成道具。

要求：
1. **外观特征**（必需）：
	- 形状、大小
	- 颜色、材质
	- 纹饰和细节

2. **类型分类**（必需）：
	- type: 武器 | 装饰品 | 工具 | 其他

3. **重要性**（必需）：
	- importance: high | medium | low

参考上下文：
{context}

返回JSON格式：
{{
	"description": "详细物品描述（至少30字）",
	"type": "物品类型",
	"importance": "重要性"
}}
"""
		
		for item_info in prioritized[:top_n]:
			name = item_info["name"]
			context = self._extract_context(full_text, name, self.context_size)
			
			try:
				prompt = ITEM_PROMPT_TEMPLATE.format(name=name, context=context)
				
				result = await llm.extract_json(
					prompt=prompt,
					text="",
					system_prompt="你是道具设计专家"
				)
				
				detailed.append({
					"name": name,
					"description": result.get("description", f"一个名为{name}的物品"),
					"type": result.get("type", "其他"),
					"importance": result.get("importance", "medium"),
					"priority_score": item_info["priority_score"]
				})
				
				logger.info(f"✓ 物品描述成功: {name}")
				
			except Exception as e:
				logger.warning(f"物品描述失败: {name} - {e}")
		
		return detailed
	
	def _extract_context(self, full_text: str, keyword: str, size: int = 300) -> str:
		"""提取关键词周围的上下文"""
		# 找到第一次出现
		pos = full_text.find(keyword)
		if pos == -1:
			return ""
		
		# 计算范围
		start = max(0, pos - size)
		end = min(len(full_text), pos + len(keyword) + size)
		
		context = full_text[start:end]
		
		# 在句子边界截断（优化）
		context = self._trim_to_sentence(context)
		
		return context
	
	def _trim_to_sentence(self, text: str) -> str:
		"""截断到完整句子"""
		# 查找最后一个句号/问号/感叹号
		for delimiter in ["。", "！", "？", ".", "!", "?"]:
			last_pos = text.rfind(delimiter)
			if last_pos != -1:
				return text[:last_pos + 1]
		
		return text
