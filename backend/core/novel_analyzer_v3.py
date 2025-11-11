"""
小说分析器 V3 - 双路由增强版

核心优化:
1. 双路由模式: Ollama快速识别 -> OpenAI详细分析
2. 智能优先级: 只对重要角色/场景做详细描述
3. 两阶段分镜: 场景划分 -> 分镜细化
4. 关系图谱: 角色关系分析
"""

import json
import yaml
import re
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime
from collections import Counter

from .state_manager import StateManager
from .project_manager import ProjectManager
from ..llm.client import LLMClient
from ..llm.ollama_client import OllamaClient
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class NovelAnalyzerV3:
 """增强版小说分析器（双路由+两阶段）"""

 def __init__(self):
 self.project_manager = ProjectManager()
 self.chunk_size = config.get("analysis.chunk_size", 2000)
 self.max_characters = config.get("analysis.max_characters", 20)
 self.max_items = config.get("analysis.max_items", 15)
 self.max_scenes = config.get("analysis.max_scenes", 30)
 self.top_n_detailed = 10 # 只对前N个做详细分析
 
 # 加载提示词
 self._load_prompts()

 def _load_prompts(self):
 """加载提示词模板"""
 prompt_file = Path("config/prompts/analysis_prompts.yaml")
 if not prompt_file.exists():
 logger.warning(f"提示词文件不存在: {prompt_file}")
 self.prompts = {}
 return
 with open(prompt_file, "r", encoding="utf-8") as f:
 self.prompts = yaml.safe_load(f)
 logger.info("提示词模板已加载")

 async def analyze_novel_enhanced(
 self, project_id: str, novel_text: Optional[str] = None
 ) -> Dict[str, Any]:
 """增强版小说分析（双路由+两阶段）"""
 logger.info(f"🚀 启动增强版分析: {project_id}")
 
 state_manager = StateManager(project_id)
 state_manager.update_stage_status(
 "analysis", "running", started_at=datetime.now().isoformat()
 )

 try:
 # 获取小说文本
 if novel_text is None:
 novel_text = self.project_manager.get_novel_text(project_id)
 if not novel_text:
 raise ValueError("小说文本为空")
 
 logger.info(f"📖 小说文本长度: {len(novel_text)} 字符")
 chunks = self._split_text(novel_text)
 logger.info(f"📑 分为 {len(chunks)} 个块")

 # ==== 阶段1: Ollama快速识别 ====
 logger.info("🔍 [阶段1] Ollama快速识别中...")
 async with OllamaClient() as ollama:
 # 检查Ollama健康状态
 if not await ollama.check_health():
 logger.warning("⚠️ Ollama不可用，跳过快速识别阶段")
 character_names = []
 scene_names = []
 item_names = []
 else:
 character_names = await self._quick_identify_characters(ollama, chunks)
 scene_names = await self._quick_identify_scenes(ollama, chunks)
 item_names = await self._quick_identify_items(ollama, chunks)
 
 logger.info(f" ✓ 识别到 {len(character_names)} 个角色名")
 logger.info(f" ✓ 识别到 {len(scene_names)} 个场景名")
 logger.info(f" ✓ 识别到 {len(item_names)} 个物品名")

 # ==== 阶段2: 优先级排序 ====
 logger.info("🎯 [阶段2] 计算优先级...")
 prioritized_chars = self._prioritize_characters(character_names, novel_text)
 prioritized_scenes = self._prioritize_scenes(scene_names, novel_text)
 prioritized_items = self._prioritize_items(item_names, novel_text)
 
 logger.info(f" ✓ TOP角色: {[c['name'] for c in prioritized_chars[:5]]}")

 # ==== 阶段3: OpenAI详细分析（只处理TOP） ====
 logger.info("💎 [阶段3] OpenAI详细分析中...")
 async with LLMClient() as llm:
 # 只对TOP角色做详细描述
 detailed_characters = await self._extract_characters_detailed(
 llm, prioritized_chars[:self.top_n_detailed], novel_text
 )
 logger.info(f" ✓ 详细描述 {len(detailed_characters)} 个重要角色")
 
 # 场景详细描述
 detailed_scenes = await self._extract_scenes_detailed(
 llm, prioritized_scenes[:self.max_scenes], novel_text
 )
 logger.info(f" ✓ 详细描述 {len(detailed_scenes)} 个场景")
 
 # 物品详细描述
 detailed_items = await self._extract_items_detailed(
 llm, prioritized_items[:self.max_items], novel_text
 )
 logger.info(f" ✓ 详细描述 {len(detailed_items)} 个物品")

 # ==== 阶段4: 两阶段分镜规划 ====
 logger.info("🎬 [阶段4] 两阶段分镜规划...")
 
 # 4.1 粗略场景划分
 scene_division = await self._divide_scenes(llm, novel_text[:self.chunk_size * 3])
 logger.info(f" ✓ 划分为 {len(scene_division)} 个场景段落")
 
 # 4.2 详细分镜规划
 panels = await self._plan_panels_detailed(
 llm, scene_division, detailed_characters, detailed_scenes, detailed_items
 )
 logger.info(f" ✓ 规划 {len(panels)} 个分镜")

 # ==== 阶段5: 关系图谱（可选）====
 logger.info("🕸️ [阶段5] 构建关系图谱...")
 relationships = await self._build_relationship_graph(
 llm, detailed_characters[:10] # 只分析TOP10
 )
 logger.info(f" ✓ 识别 {len(relationships)} 个关系")

 # 保存结果
 analysis_result = {
 "characters": detailed_characters,
 "scenes": detailed_scenes,
 "items": detailed_items,
 "panels": panels,
 "scene_division": scene_division,
 "relationships": relationships,
 "metadata": {
 "analyzed_at": datetime.now().isoformat(),
 "text_length": len(novel_text),
 "version": "v3_enhanced",
 "priority_scores": {
 "characters": [(c["name"], c["priority_score"]) for c in prioritized_chars[:10]],
 "scenes": [(s["name"], s["priority_score"]) for s in prioritized_scenes[:10]]
 }
 }
 }

 self._save_analysis_result(project_id, analysis_result)

 state_manager.update_stage_status(
 "analysis",
 "completed",
 result_file="analysis_result.json",
 summary={
 "characters": len(detailed_characters),
 "scenes": len(detailed_scenes),
 "items": len(detailed_items),
 "panels": len(panels),
 "relationships": len(relationships),
 },
 )

 logger.info(f"✅ 增强版分析完成: {project_id}")
 return analysis_result

 except Exception as e:
 logger.error(f"❌ 增强版分析失败: {e}", exc_info=True)
 state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
 raise

 # ============ Ollama快速识别 ============

 async def _quick_identify_characters(self, ollama: OllamaClient, chunks: List[str]) -> List[str]:
 """快速识别角色名称（Ollama）"""
 all_names = set()
 for i, chunk in enumerate(chunks[:5]): # 只处理前5块
 try:
 result = await ollama.extract_json(
 prompt="从文本中提取所有角色名称，返回JSON: {\"characters\": [{\"name\": \"角色名\"}]}",
 text=chunk,
 system_prompt="你是角色识别专家，只需要提取名字，不需要描述",
 temperature=0.3
 )
 for char in result.get("characters", []):
 name = char.get("name", "").strip()
 if name and len(name) <= 10: # 过滤异常长度
 all_names.add(name)
 except Exception as e:
 logger.debug(f"Ollama识别角色失败（块{i+1}）: {e}")
 continue
 return list(all_names)

 async def _quick_identify_scenes(self, ollama: OllamaClient, chunks: List[str]) -> List[str]:
 """快速识别场景名称（Ollama）"""
 all_scenes = set()
 for i, chunk in enumerate(chunks[:5]):
 try:
 result = await ollama.extract_json(
 prompt="提取场景地点名称，返回JSON: {\"scenes\": [{\"name\": \"场景名\"}]}",
 text=chunk,
 system_prompt="你是场景识别专家",
 temperature=0.3
 )
 for scene in result.get("scenes", []):
 name = scene.get("name", "").strip()
 if name and len(name) <= 15:
 all_scenes.add(name)
 except Exception as e:
 logger.debug(f"Ollama识别场景失败（块{i+1}）: {e}")
 continue
 return list(all_scenes)

 async def _quick_identify_items(self, ollama: OllamaClient, chunks: List[str]) -> List[str]:
 """快速识别物品名称（Ollama）"""
 all_items = set()
 for i, chunk in enumerate(chunks[:5]):
 try:
 result = await ollama.extract_json(
 prompt="提取重要物品名称，返回JSON: {\"items\": [{\"name\": \"物品名\"}]}",
 text=chunk,
 system_prompt="你是物品识别专家",
 temperature=0.3
 )
 for item in result.get("items", []):
 name = item.get("name", "").strip()
 if name and len(name) <= 15:
 all_items.add(name)
 except Exception as e:
 logger.debug(f"Ollama识别物品失败（块{i+1}）: {e}")
 continue
 return list(all_items)

 # ============ 优先级计算 ============

 def _prioritize_characters(self, names: List[str], text: str) -> List[Dict[str, Any]]:
 """计算角色优先级（出现频率+位置权重）"""
 scored = []
 for name in names:
 # 统计出现次数
 count = text.count(name)
 
 # 计算位置权重（前30%位置出现 +分）
 first_pos = text.find(name)
 position_weight = 1.5 if first_pos < len(text) * 0.3 else 1.0
 
 # 综合得分
 score = count * position_weight
 
 scored.append({
 "name": name,
 "priority_score": score,
 "mention_count": count,
 "first_position": first_pos
 })
 
 # 按分数排序
 scored.sort(key=lambda x: x["priority_score"], reverse=True)
 return scored

 def _prioritize_scenes(self, names: List[str], text: str) -> List[Dict[str, Any]]:
 """计算场景优先级"""
 scored = []
 for name in names:
 count = text.count(name)
 first_pos = text.find(name)
 score = count * (1.2 if first_pos < len(text) * 0.5 else 1.0)
 scored.append({
 "name": name,
 "priority_score": score,
 "mention_count": count
 })
 scored.sort(key=lambda x: x["priority_score"], reverse=True)
 return scored

 def _prioritize_items(self, names: List[str], text: str) -> List[Dict[str, Any]]:
 """计算物品优先级"""
 scored = []
 for name in names:
 count = text.count(name)
 score = count
 scored.append({
 "name": name,
 "priority_score": score,
 "mention_count": count
 })
 scored.sort(key=lambda x: x["priority_score"], reverse=True)
 return scored

 # ============ OpenAI详细描述 ============

 async def _extract_characters_detailed(
 self, llm: LLMClient, prioritized: List[Dict], full_text: str
 ) -> List[Dict[str, Any]]:
 """详细描述角色（OpenAI）"""
 detailed = []
 for char_info in prioritized:
 name = char_info["name"]
 
 # 提取角色相关文本
 context = self._extract_context(full_text, name, context_size=500)
 
 try:
 result = await llm.extract_json(
 prompt=f"请详细描述角色『{name}』的外貌、性格、特征。\n\n上下文片段：\n{context}",
 text="",
 system_prompt=self.prompts.get("system_prompt", "")
 )
 
 detailed.append({
 "name": name,
 "description": result.get("description", f"一个名叫{name}的角色"),
 "role": result.get("role", "未知"),
 "gender": result.get("gender", "unknown"),
 "priority_score": char_info["priority_score"],
 "mention_count": char_info["mention_count"]
 })
 except Exception as e:
 logger.error(f"详细描述角色失败 {name}: {e}")
 # 降级为简单描述
 detailed.append({
 "name": name,
 "description": f"一个名叫{name}的角色（自动生成）",
 "role": "配角",
 "gender": "unknown",
 "priority_score": char_info["priority_score"]
 })
 
 return detailed

 async def _extract_scenes_detailed(
 self, llm: LLMClient, prioritized: List[Dict], full_text: str
 ) -> List[Dict[str, Any]]:
 """详细描述场景"""
 detailed = []
 for scene_info in prioritized:
 name = scene_info["name"]
 context = self._extract_context(full_text, name, context_size=400)
 
 try:
 result = await llm.extract_json(
 prompt=f"描述场景『{name}』的视觉特征（环境、光线、氛围）。\n\n上下文：\n{context}",
 text="",
 system_prompt="你是场景描述专家"
 )
 
 detailed.append({
 "name": name,
 "description": result.get("description", f"名为{name}的场景"),
 "type": result.get("type", "unknown"),
 "mood": result.get("mood", "neutral"),
 "priority_score": scene_info["priority_score"]
 })
 except Exception as e:
 logger.error(f"详细描述场景失败 {name}: {e}")
 detailed.append({
 "name": name,
 "description": f"{name}（自动生成）",
 "type": "unknown",
 "mood": "neutral"
 })
 
 return detailed

 async def _extract_items_detailed(
 self, llm: LLMClient, prioritized: List[Dict], full_text: str
 ) -> List[Dict[str, Any]]:
 """详细描述物品"""
 detailed = []
 for item_info in prioritized:
 name = item_info["name"]
 context = self._extract_context(full_text, name, context_size=300)
 
 try:
 result = await llm.extract_json(
 prompt=f"描述物品『{name}』的外观、材质、特征。\n\n上下文：\n{context}",
 text="",
 system_prompt="你是物品描述专家"
 )
 
 detailed.append({
 "name": name,
 "description": result.get("description", f"名为{name}的物品"),
 "type": result.get("type", "unknown"),
 "importance": result.get("importance", "medium"),
 "priority_score": item_info["priority_score"]
 })
 except Exception as e:
 logger.error(f"详细描述物品失败 {name}: {e}")
 detailed.append({
 "name": name,
 "description": f"{name}（自动生成）",
 "type": "unknown",
 "importance": "medium"
 })
 
 return detailed

 # ============ 两阶段分镜 ============

 async def _divide_scenes(self, llm: LLMClient, text: str) -> List[Dict[str, Any]]:
 """阶段1：粗略场景划分"""
 try:
 result = await llm.extract_json(
 prompt="""将小说划分为主要场景段落，每个场景包含：
 - scene_name: 场景名称
 - summary: 场景摘要（1-2句话）
 - estimated_panels: 预估需要多少分镜
 
 返回JSON: {"scenes": [{"scene_name": "", "summary": "", "estimated_panels": 3}]}""",
 text=text,
 system_prompt="你是剧本编辑专家"
 )
 return result.get("scenes", [])
 except Exception as e:
 logger.error(f"场景划分失败: {e}")
 return []

 async def _plan_panels_detailed(
 self, llm: LLMClient, scene_division: List[Dict], 
 characters: List[Dict], scenes: List[Dict], items: List[Dict]
 ) -> List[Dict[str, Any]]:
 """阶段2：详细分镜规划"""
 all_panels = []
 panel_number = 1
 
 for scene in scene_division[:10]: # 只规划前10个场景
 try:
 context = f"""
场景: {scene['scene_name']}
摘要: {scene['summary']}
可用角色: {', '.join([c['name'] for c in characters[:5]])}
可用场景: {', '.join([s['name'] for s in scenes[:5]])}
 """
 
 result = await llm.extract_json(
 prompt=f"""为以下场景规划详细分镜：
{context}

返回JSON: {{"panels": [{{"panel_number": 1, "description": "画面描述", "characters": [], "dialogue": ""}}]}}""",
 text="",
 system_prompt="你是漫画分镜师"
 )
 
 for panel in result.get("panels", []):
 panel["panel_number"] = panel_number
 panel["scene"] = scene["scene_name"]
 all_panels.append(panel)
 panel_number += 1
 
 except Exception as e:
 logger.error(f"分镜规划失败 {scene['scene_name']}: {e}")
 continue
 
 return all_panels

 # ============ 关系图谱 ============

 async def _build_relationship_graph(
 self, llm: LLMClient, characters: List[Dict]
 ) -> List[Dict[str, Any]]:
 """构建角色关系图谱"""
 if len(characters) < 2:
 return []
 
 try:
 char_names = [c["name"] for c in characters]
 result = await llm.extract_json(
 prompt=f"""分析以下角色之间的关系：
{', '.join(char_names)}

返回JSON: {{"relationships": [{{"from": "角色A", "to": "角色B", "type": "朋友/敌人/亲人", "description": "简短描述"}}]}}""",
 text="",
 system_prompt="你是关系分析专家"
 )
 return result.get("relationships", [])
 except Exception as e:
 logger.error(f"关系图谱构建失败: {e}")
 return []

 # ============ 辅助方法 ============

 def _split_text(self, text: str) -> List[str]:
 """智能分割文本"""
 chunks = []
 start = 0
 while start < len(text):
 end = start + self.chunk_size
 if end < len(text):
 for delimiter in ["。", "！", "？", ".", "!", "?"]:
 last_pos = text.rfind(delimiter, start, end)
 if last_pos != -1:
 end = last_pos + 1
 break
 chunks.append(text[start:end])
 start = end
 return chunks

 def _extract_context(self, text: str, keyword: str, context_size: int = 300) -> str:
 """提取关键词上下文"""
 pos = text.find(keyword)
 if pos == -1:
 return ""
 
 start = max(0, pos - context_size)
 end = min(len(text), pos + len(keyword) + context_size)
 return text[start:end]

 def _save_analysis_result(self, project_id: str, result: Dict[str, Any]):
 """保存分析结果"""
 project_dir = self.project_manager.get_project_dir(project_id)
 result_file = project_dir / "analysis_result.json"
 with open(result_file, "w", encoding="utf-8") as f:
 json.dump(result, f, ensure_ascii=False, indent=2)
 logger.info(f"💾 分析结果已保存: {result_file}")

 def load_analysis_result(self, project_id: str) -> Optional[Dict[str, Any]]:
 """加载分析结果"""
 project_dir = self.project_manager.get_project_dir(project_id)
 result_file = project_dir / "analysis_result.json"
 if not result_file.exists():
 return None
 with open(result_file, "r", encoding="utf-8") as f:
 return json.load(f)
