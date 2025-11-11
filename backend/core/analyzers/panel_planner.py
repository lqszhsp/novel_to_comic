# -*- coding: utf-8 -*-
"""
分镜规划器模块

职责：
- 两阶段分镜规划（场景划分 → 详细分镜）
- 密度控制（每场景2-5个分镜）
- 资源关联（角色、场景、物品）

作者：Rocky
创建时间：2025-11-11
"""

from typing import List, Dict, Any
from ...utils import get_logger

logger = get_logger(__name__)


class PanelPlanner:
	"""分镜规划器（两阶段）"""
	
	def __init__(self):
		self.max_scenes = 10 # 最多划分场景数
		self.panels_per_scene_min = 2
		self.panels_per_scene_max = 5
		self.max_text_for_planning = 6000 # 只用前6000字规划
	
	async def plan_panels_two_phase(
		self,
		llm,
		novel_text: str,
		characters: List[Dict],
		scenes: List[Dict],
		items: List[Dict]
	) -> Dict[str, Any]:
		"""两阶段分镜规划"""
		logger.info("🎬 开始两阶段分镜规划...")
		
		# ====== 阶段1：场景划分 ======
		logger.info("[阶段1] 场景划分中...")
		scene_divisions = await self._divide_scenes(llm, novel_text)
		
		if not scene_divisions:
			logger.warning("场景划分失败，使用降级方案")
			return {
				"scene_divisions": [],
				"detailed_panels": [],
				"total_panels": 0
			}
		
		# ====== 阶段2：详细分镜 ======
		logger.info(f"[阶段2] 为{len(scene_divisions)}个场景规划详细分镜...")
		
		all_panels = []
		panel_number = 1
		
		for i, scene_div in enumerate(scene_divisions, 1):
			logger.info(f" 规划场景 {i}/{len(scene_divisions)}: {scene_div['scene_name']}")
			
			# 为当前场景规划分镜
			scene_panels = await self._plan_scene_panels(
				llm, scene_div, characters, scenes, items
			)
			
			# 添加全局分镜编号
			for panel in scene_panels:
				panel["panel_number"] = panel_number
				panel["scene_number"] = scene_div["scene_number"]
				all_panels.append(panel)
				panel_number += 1
			
			logger.info(f" ✓ 生成 {len(scene_panels)} 个分镜")
		
		# ====== 统计信息 ======
		total_panels = len(all_panels)
		avg_panels_per_scene = total_panels / len(scene_divisions) if scene_divisions else 0
		
		logger.info(f"✅ 分镜规划完成: {total_panels}个分镜 (平均{avg_panels_per_scene:.1f}个/场景)")
		
		return {
			"scene_divisions": scene_divisions,
			"detailed_panels": all_panels,
			"total_panels": total_panels,
			"avg_panels_per_scene": round(avg_panels_per_scene, 1),
			"total_scenes": len(scene_divisions)
		}
	
	async def _divide_scenes(self, llm, text: str) -> List[Dict[str, Any]]:
		"""阶段1：场景划分"""
		# 只使用前部分文本（避免过长）
		text_for_planning = text[:self.max_text_for_planning]
		
		SCENE_DIVISION_PROMPT = """请将以下小说片段划分为主要场景段落。

要求：
1. 识别情节转折点（地点变化、时间跳跃、事件转换）
2. 每个场景用1-2句话概括
3. 预估每个场景需要多少分镜（2-5个）
4. 总共划分5-10个场景

返回JSON格式：
{{
	"scenes": [
		{{
			"scene_name": "客栈相遇",
			"summary": "李明在客栈遇见王芳，两人初次交谈",
			"estimated_panels": 3
		}},
		{{
			"scene_name": "深夜追杀",
			"summary": "黑衣人突袭，李明保护王芳逃脱",
			"estimated_panels": 5
		}}
	]
}}

小说片段：
{text}
"""
		
		try:
			prompt = SCENE_DIVISION_PROMPT.format(text=text_for_planning)
			
			result = await llm.extract_json(
				prompt=prompt,
				text="",
				system_prompt="你是剧本编辑专家，擅长场景划分"
			)
			
			divisions = result.get("scenes", [])
			
			# 添加场景编号
			for i, scene in enumerate(divisions, 1):
				scene["scene_number"] = i
			
			# 限制数量
			divisions = divisions[:self.max_scenes]
			
			logger.info(f"✓ 场景划分完成: {len(divisions)}个场景")
			
			return divisions
			
		except Exception as e:
			logger.error(f"场景划分失败: {e}")
			# 降级：返回单场景
			return [{
				"scene_name": "完整故事",
				"summary": "整个故事作为一个场景",
				"estimated_panels": 10,
				"scene_number": 1
			}]
	
	async def _plan_scene_panels(
		self,
		llm,
		scene_div: Dict,
		characters: List[Dict],
		scenes: List[Dict],
		items: List[Dict]
	) -> List[Dict[str, Any]]:
		"""阶段2：为单个场景规划详细分镜"""
		# 构建上下文
		char_names = ", ".join([c["name"] for c in characters[:5]])
		scene_names = ", ".join([s["name"] for s in scenes[:5]])
		item_names = ", ".join([i["name"] for i in items[:3]])
		
		PANEL_DETAIL_PROMPT = """为以下场景规划详细分镜。

场景信息：
- 场景名称：{scene_name}
- 场景概括：{summary}
- 预估分镜数：{estimated_panels}个

可用资源：
- 角色：{characters}
- 场景：{scenes}
- 物品：{items}

要求：
1. 每个分镜包含：
	- 画面描述（详细，100字以上）
	- 出现的角色列表
	- 场景名称
	- 相关物品
	- 对话内容（如有）
	- 构图建议（特写/中景/远景/全景）

2. 分镜数量：{estimated_panels}个

3. 确保画面连贯性

返回JSON格式：
{{
	"panels": [
		{{
			"description": "李明推开客栈木门，阳光从背后照入...",
			"characters": ["李明"],
			"scene": "客栈大厅",
			"items": [],
			"dialogue": "小二，来壶好酒！",
			"composition": "中景"
		}}
	]
}}
"""
		
		prompt = PANEL_DETAIL_PROMPT.format(
			scene_name=scene_div["scene_name"],
			summary=scene_div["summary"],
			estimated_panels=scene_div["estimated_panels"],
			characters=char_names,
			scenes=scene_names,
			items=item_names
		)
		
		try:
			result = await llm.extract_json(
				prompt=prompt,
				text="",
				system_prompt="你是漫画分镜师，擅长构图和叙事节奏"
			)
			
			panels = result.get("panels", [])
			
			# 验证每个分镜
			validated_panels = []
			for panel in panels:
				if self._validate_panel(panel):
					validated_panels.append(panel)
			
			return validated_panels
			
		except Exception as e:
			logger.error(f"分镜规划失败 {scene_div['scene_name']}: {e}")
			return []
	
	def _validate_panel(self, panel: Dict) -> bool:
		"""验证分镜数据完整性"""
		required_fields = ["description", "characters", "scene", "composition"]
		for field in required_fields:
			if field not in panel:
				return False
		
		# 描述不能太短
		if len(panel.get("description", "")) < 20:
			return False
		
		return True
