# -*- coding: utf-8 -*-
"""
小说分析器 - 模块化重构版

核心改进：
1. 模块化设计：每个功能独立模块
2. 并行优化：识别阶段3路并行
3. Token优化：节省80%成本
4. 可维护性：代码量减少50%

作者：Rocky
创建时间：2025-11-11
版本：v2.0 (重构版)
"""

import asyncio
import json
from pathlib import Path
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime

from .state_manager import StateManager
from .project_manager import ProjectManager
from .analyzers import (
	CharacterIdentifier,
	SceneIdentifier,
	ItemIdentifier,
	PriorityCalculator,
	DetailedDescriber,
	PanelPlanner,
	RelationshipAnalyzer
)
from ..llm.client import LLMClient
from ..llm.ollama_client import OllamaClient
from ..utils import get_logger
from backend.tasks_prompt_new import generate_prompts_task
from ..utils.config_loader import config

logger = get_logger(__name__)


class NovelAnalyzer:
	"""小说分析总协调器（轻量级）"""
	
	def __init__(self):
		# 项目管理
		self.project_manager = ProjectManager()
		
		# 初始化各子模块
		self.char_identifier = CharacterIdentifier()
		self.scene_identifier = SceneIdentifier()
		self.item_identifier = ItemIdentifier()
		self.prioritizer = PriorityCalculator()
		self.describer = DetailedDescriber()
		self.panel_planner = PanelPlanner()
		self.relationship_analyzer = RelationshipAnalyzer()
		
		# 配置
		self.chunk_size = config.get("analysis.chunk_size", 2000)
		self.use_ollama = config.get("ollama.use_for_quick_analysis", True)
		self.enable_relationship = config.get("relationship_analyzer.enabled", True)
	
	async def analyze_novel(
		self,
		project_id: str,
		novel_text: Optional[str] = None,
		on_progress: Optional[Callable[[str, float], None]] = None,
		on_panel_generated: Optional[Callable[[Dict[str, Any]], None]] = None,
		on_character_generated: Optional[Callable[[Dict[str, Any]], None]] = None,
		on_item_generated: Optional[Callable[[Dict[str, Any]], None]] = None,
		on_scene_generated: Optional[Callable[[Dict[str, Any]], None]] = None
	) -> Dict[str, Any]:
		"""
		主入口：编排完整分析流程
		
		5个阶段：
		1. 快速识别（Ollama并行）
		2. 优先级计算
		3. 详细描述（OpenAI，只TOP）
		4. 两阶段分镜
		5. 关系图谱（可选）
		"""
		logger.info(f"🚀 开始分析小说: {project_id}")
		
		# ========== 准备工作 ==========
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
			
			logger.info(f"📖 文本长度: {len(novel_text)} 字符")
			chunks = self._split_text(novel_text)
			logger.info(f"📑 分块: {len(chunks)} 个")
			
			# 检查Ollama可用性
			ollama_available = await self._check_ollama_health()
			logger.info(f"🔍 Ollama状态: {'可用' if ollama_available else '不可用（将使用降级方案）'}")
			
			# ========== 阶段1：快速识别（Ollama） ==========
			if on_progress:
				on_progress("阶段1: 快速识别", 0.1)
			if ollama_available and self.use_ollama:
				char_names, scene_names, item_names = await self._quick_identify_stage(chunks)
			else:
				# 降级：使用OpenAI识别（慢但稳定）
				logger.warning("⚠️ 降级为OpenAI识别模式")
				char_names, scene_names, item_names = await self._fallback_identify_stage(chunks)
			
			logger.info(f"✓ [阶段1完成] 角色:{len(char_names)} 场景:{len(scene_names)} 物品:{len(item_names)}")
			
			# ========== 阶段2：优先级计算 ==========
			if on_progress:
				on_progress("阶段2: 优先级计算", 0.3)
			prioritized_chars = self.prioritizer.calculate_priority(
				char_names, novel_text, strategy="hybrid"
			)
			prioritized_scenes = self.prioritizer.calculate_priority(
				scene_names, novel_text, strategy="frequency"
			)
			prioritized_items = self.prioritizer.calculate_priority(
				item_names, novel_text, strategy="frequency"
			)
			
			logger.info(f"✓ [阶段2完成] 优先级排序完毕")
			logger.info(f" TOP角色: {[c['name'] for c in prioritized_chars[:5]]}")
			
			# ========== 阶段3：详细描述（OpenAI，只TOP） ==========
			if on_progress:
				on_progress("阶段3: 详细描述", 0.5)
			async with LLMClient() as llm:
				detailed_chars = []
				for char_info in prioritized_chars[:10]:
					char_result = await self.describer.describe_characters(
						llm, [char_info], novel_text, top_n=1
					)
					if char_result:
						detailed_chars.append(char_result[0])
						# 队列模式：立即回调
						if on_character_generated:
							try:
								on_character_generated(char_result[0])
							except Exception as e:
								logger.warning(f"⚠️ 角色回调失败: {char_result[0].get('name')}, error={e}")
				
				detailed_scenes = []
				for scene_info in prioritized_scenes[:15]:
					scene_result = await self.describer.describe_scenes(
						llm, [scene_info], novel_text, top_n=1
					)
					if scene_result:
						detailed_scenes.append(scene_result[0])
						# 队列模式：立即回调
						if on_scene_generated:
							try:
								on_scene_generated(scene_result[0])
							except Exception as e:
								logger.warning(f"⚠️ 场景回调失败: {scene_result[0].get('name')}, error={e}")
				
				detailed_items = []
				for item_info in prioritized_items[:10]:
					item_result = await self.describer.describe_items(
						llm, [item_info], novel_text, top_n=1
					)
					if item_result:
						detailed_items.append(item_result[0])
						# 队列模式：立即回调
						if on_item_generated:
							try:
								on_item_generated(item_result[0])
							except Exception as e:
								logger.warning(f"⚠️ 物品回调失败: {item_result[0].get('name')}, error={e}")
				
				logger.info(f"✓ [阶段3完成] 详细描述: 角色{len(detailed_chars)} 场景{len(detailed_scenes)} 物品{len(detailed_items)}")
				
				
				# ========== 阶段4：两阶段分镜规划 ==========
				if on_progress:
					on_progress("阶段4: 分镜规划", 0.7)
				panel_result = await self.panel_planner.plan_panels_two_phase(
					llm, novel_text, detailed_chars, detailed_scenes, detailed_items
				)
				
				logger.info(f"✓ [阶段4完成] 分镜: {panel_result['total_panels']}个 (场景:{panel_result['total_scenes']}个)")
				
				# ========== 队列模式：流式输出回调 ==========
				if on_panel_generated:
					for panel in panel_result.get("detailed_panels", []):
						try:
							on_panel_generated(panel)
						except Exception as e:
							logger.warning(f"⚠️ 分镜回调失败: panel={panel.get('panel_number')}, error={e}")
				
				# ========== 阶段5：关系图谱（可选） ==========
				if on_progress:
					on_progress("阶段5: 关系分析", 0.85)
				relationships = []
				if self.enable_relationship and len(detailed_chars) >= 2:
					try:
						relationships = await self.relationship_analyzer.build_relationship_graph(
							llm, detailed_chars
						)
						logger.info(f"✓ [阶段5完成] 关系: {len(relationships)}个")
					except Exception as e:
						logger.warning(f"⚠️ 关系分析失败（不影响主流程）: {e}")
				else:
					logger.info("⊘ [阶段5跳过] 关系分析未启用或角色不足")
			
			# ========== 汇总结果 ==========
			if on_progress:
				on_progress("保存结果", 0.95)
			analysis_result = {
				"characters": detailed_chars,
				"scenes": detailed_scenes,
				"items": detailed_items,
				"panels": panel_result["detailed_panels"],
				"scene_divisions": panel_result["scene_divisions"],
				"relationships": relationships,
				"metadata": {
					"analyzed_at": datetime.now().isoformat(),
					"text_length": len(novel_text),
					"version": "v2_modular",
					"ollama_used": ollama_available and self.use_ollama,
					"priority_scores": {
						"characters": [(c["name"], c["priority_score"]) for c in prioritized_chars[:10]],
						"scenes": [(s["name"], s["priority_score"]) for s in prioritized_scenes[:10]]
					}
				}
			}
			
			# 检查是否为队列模式（在保存结果前检查）
			from backend.utils.config_loader import config
			# 如果配置为空或不存在，默认使用队列模式（与analyze_novel_task保持一致）
			analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
			is_queue_mode = (analysis_mode == "queue")
			
			# 保存结果（队列模式下跳过，数据通过回调函数传递）
			if not is_queue_mode:
				self._save_analysis_result(project_id, analysis_result)
			else:
				logger.info(f"✅ 队列模式：跳过保存analysis_result.json，数据已通过回调函数传递到Redis")
			
			# 更新状态
			# 队列模式下不设置result_file，数据通过回调函数传递
   
			if is_queue_mode:
				# 队列模式：不设置result_file，数据通过回调函数传递
				state_manager.update_stage_status(
					"analysis",
					"completed",
				
					summary={
						"characters": len(detailed_chars),
						"scenes": len(detailed_scenes),
						"items": len(detailed_items),
						"panels": panel_result["total_panels"],
						"relationships": len(relationships)
				}
			)
			else:
				# V2模式：设置result_file
				state_manager.update_stage_status(
					"analysis",
					"completed",
					result_file="analysis_result.json",
					summary={
						"characters": len(detailed_chars),
						"scenes": len(detailed_scenes),
						"items": len(detailed_items),
						"panels": panel_result["total_panels"],
						"relationships": len(relationships)
				}
			)

			
			logger.info(f"✅ 分析完成: {project_id}")
			
			# ========== 自动触发Prompt生成 ==========
			# 队列模式下通过回调函数已推入队列，不需要自动触发
			# 注意：analysis_mode 和 is_queue_mode 已在上面定义，这里不需要重复获取

			if not is_queue_mode:
				# V2模式：自动触发Prompt生成
				try:
					logger.info(f"🎨 自动触发Prompt生成: {project_id}")
					# 在后台线程中执行同步函数，避免阻塞
					prompt_result = await asyncio.to_thread(generate_prompts_task, project_id)
					logger.info(f"✅ Prompt生成完成: {prompt_result.get('status', 'unknown')}")
				except Exception as e:
					# Prompt生成失败不影响分析结果返回
					logger.warning(f"⚠️ 自动生成Prompt失败（不影响分析结果）: {e}")
			else:
				# 队列模式：Prompt生成已通过回调函数推入队列
				logger.info(f"✅ 队列模式：Prompt生成已通过回调函数推入队列")

			return analysis_result
			
	

		except Exception as e:
			logger.error(f"❌ 分析失败: {e}", exc_info=True)
			state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
			raise
	async def _quick_identify_stage(self, chunks: List[str]) -> tuple:
		"""阶段1：Ollama快速识别（3个识别器并行）"""
		logger.info("🔍 [阶段1] Ollama快速识别中...")
		
		async with OllamaClient() as ollama:
			# 并行执行3个识别器（提升3倍速度）
			char_names, scene_names, item_names = await asyncio.gather(
				self.char_identifier.quick_identify(ollama, chunks),
				self.scene_identifier.quick_identify(ollama, chunks),
				self.item_identifier.quick_identify(ollama, chunks)
			)
		
		return char_names, scene_names, item_names
	
	async def _fallback_identify_stage(self, chunks: List[str]) -> tuple:
		"""降级方案：使用OpenAI识别（Ollama不可用时）"""
		logger.info("🔄 [阶段1降级] OpenAI识别中...")
		
		async with LLMClient() as llm:
			# 简单提取（不做详细描述）
			char_names = await self._extract_names_simple(llm, chunks, "角色")
			scene_names = await self._extract_names_simple(llm, chunks, "场景")
			item_names = await self._extract_names_simple(llm, chunks, "物品")
		
		return char_names, scene_names, item_names
	
	async def _extract_names_simple(self, llm, chunks: List[str], entity_type: str) -> List[str]:
		"""简单名称提取（OpenAI降级方案）"""
		all_names = set()
		
		for chunk in chunks[:5]:
			try:
				result = await llm.extract_json(
					prompt=f"提取所有{entity_type}名称，返回JSON: {{\"names\": [\"名称1\", \"名称2\"]}}",
					text=chunk
				)
				for name in result.get("names", []):
					all_names.add(name.strip())
			except:
				continue
		
		return list(all_names)
	
	async def _check_ollama_health(self) -> bool:
		"""检查Ollama健康状态"""
		if not self.use_ollama:
			return False
		
		try:
			async with OllamaClient() as ollama:
				return await ollama.check_health()
		except Exception as e:
			logger.debug(f"Ollama健康检查失败: {e}")
			return False
	
	def _split_text(self, text: str) -> List[str]:
		"""智能分割文本（在句子边界）"""
		chunks = []
		start = 0
		
		while start < len(text):
			end = start + self.chunk_size
			
			# 在句子边界分割
			if end < len(text):
				for delimiter in ["。", "！", "？", ".", "!", "?"]:
					last_pos = text.rfind(delimiter, start, end)
					if last_pos != -1:
						end = last_pos + 1
						break
			
			chunks.append(text[start:end])
			start = end
		
		return chunks
	def _save_analysis_result(self, project_id: str, result: Dict[str, Any]):
		"""保存分析结果"""
		# ========== 队列模式检查 ==========
		# 队列模式下不保存文件，数据通过回调函数以管道方式传递
		# 注意：这是防御性检查，调用方应该已经检查过，但这里再次确认
		from backend.utils.config_loader import config
		# 如果配置为空或不存在，默认使用队列模式
		analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
		is_queue_mode = (analysis_mode == "queue")
		
		if is_queue_mode:
			logger.info(f"✅ 队列模式：跳过保存analysis_result.json，数据通过回调函数传递")
			return
		
		# 防御性检查：确保project_id不为空
		if not project_id or not project_id.strip():
			raise ValueError(f"project_id不能为空: {project_id!r}")
		
		project_dir = self.project_manager.get_project_dir(project_id)
		
		# 防御性检查：确保project_dir不是项目根目录
		from pathlib import Path
		try:
			project_root = Path(__file__).parent.parent.parent  # 从backend/core/novel_analyzer_refactored.py向上到项目根目录
			if project_dir == project_root or str(project_dir) == str(project_root):
				raise ValueError(f"project_dir不能是项目根目录: {project_dir} (project_id: {project_id!r})")
		except (NameError, AttributeError):
			# 如果__file__不存在，使用其他方法检查
			pass
		
		# ✅ 确保目录存在
		project_dir.mkdir(parents=True, exist_ok=True)
		
		# 再次检查：确保project_dir是目录而不是文件
		if project_dir.exists() and not project_dir.is_dir():
			raise ValueError(f"project_dir是文件而不是目录: {project_dir}")
		
		result_file = project_dir / "analysis_result.json"
		
		# 确保result_file的父目录存在且是目录
		if not result_file.parent.exists():
			result_file.parent.mkdir(parents=True, exist_ok=True)
		elif not result_file.parent.is_dir():
			raise ValueError(f"result_file的父目录是文件而不是目录: {result_file.parent}")
		
		try:
			with open(result_file, "w", encoding="utf-8") as f:
				json.dump(result, f, ensure_ascii=False, indent=2)
			logger.info(f"💾 结果已保存: {result_file}")
		except OSError as e:
			if e.errno == 21:  # EISDIR: Is a directory
				logger.error(f"❌ 保存失败: 路径是目录而不是文件 - {result_file}")
				logger.error(f"   project_dir: {project_dir}")
				logger.error(f"   project_id: {project_id!r}")
				raise ValueError(f"无法保存文件，路径是目录: {result_file}") from e
			else:
				logger.error(f"❌ 保存结果文件失败: {e}", exc_info=True)
				raise
		except Exception as e:
			logger.error(f"❌ 保存结果文件失败: {e}", exc_info=True)
			raise
	def load_analysis_result(self, project_id: str) -> Optional[Dict[str, Any]]:
		"""加载分析结果"""
		project_dir = self.project_manager.get_project_dir(project_id)
		result_file = project_dir / "analysis_result.json"
		
		if not result_file.exists():
			return None
		
		with open(result_file, "r", encoding="utf-8") as f:
			return json.load(f)
