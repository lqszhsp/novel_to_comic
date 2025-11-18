# -*- coding: utf-8 -*-
"""
RQ 任务函数（Worker进程执行）
"""
from backend.core.novel_analyzer import NovelAnalyzer as NovelAnalyzerV1
from backend.core.novel_analyzer_refactored import NovelAnalyzer as NovelAnalyzerV2Refactored
from backend.core.novel_analyzer_v2 import NovelAnalyzerV2
from backend.core.template_manager import template_manager
from backend.core.state_manager import StateManager
from backend.utils.progress_tracker_redis import get_redis_progress_manager
from backend.utils.prompt_debug import prompt_debug_log, prompt_debug_timer
import logging
from datetime import datetime
from rq import get_current_job
import asyncio
import traceback
from backend.utils.prompt_debug import prompt_debug_log, prompt_debug_timer, is_prompt_debug_enabled
import json
import os
import random
from pathlib import Path
from backend.llm.ollama_client_template import LLMClient
from typing import Optional, Dict, Any, List

# 导入新的prompt生成函数（包含original字段支持）
from backend.tasks_prompt_new import (
    generate_character_prompts,
    generate_item_prompts,
    generate_scene_prompts,
    generate_panel_prompts
)

logger = logging.getLogger(__name__)

# ========== 全局初始化 ==========
# 根据配置选择分析器版本
from backend.utils.config_loader import config
_analyzer_version = config.get('analysis.analyzer_version', 'v2_refactored')
if _analyzer_version == 'v1':
	analyzer = NovelAnalyzerV1()
	logger.info('使用分析器: V1')
elif _analyzer_version == 'v2':
	analyzer = NovelAnalyzerV2()
	logger.info('使用分析器: V2')
elif _analyzer_version == 'v2_refactored':
	analyzer = NovelAnalyzerV2Refactored()
	logger.info('使用分析器: V2 Refactored')
else:
	logger.warning(f'未知的分析器版本: {_analyzer_version}，使用默认V2 Refactored')
	analyzer = NovelAnalyzerV2Refactored()
# Redis进度管理器（延迟初始化）
_progress_manager = None


def get_progress_manager():
	"""获取进度管理器"""
	global _progress_manager
	if _progress_manager is None:
		redis_url = os.getenv('REDIS_URL', 'redis://localhost:6379/0')
		try:
			_progress_manager = get_redis_progress_manager(redis_url)
			logger.info(f"✅ Redis进度管理器初始化: {redis_url}")
		except Exception as e:
			logger.warning(f"⚠️ Redis初始化失败: {e}")
			_progress_manager = None
	return _progress_manager



def init_progress_tracker(task_prefix: str, project_id: str, job, start_message: str, total_steps: int = 100):
	"""初始化进度跟踪器"""
	progress_manager = get_progress_manager()
	if not progress_manager:
		return None
	try:
		task_id = f"{task_prefix}_{project_id}_{job.id if job else 'local'}"
		progress_tracker = progress_manager.create_tracker(task_id=task_id, total_steps=total_steps)
		progress_tracker.start(start_message)
		logger.info(f"✅ 进度跟踪器创建: {task_id}")
		return progress_tracker
	except Exception as e:
		logger.warning(f"⚠️ 进度跟踪器初始化失败: {e}")
		return None



def analyze_novel_task(project_id: str) -> dict:
	"""
	分析小说任务（Worker执行）
	"""
	job = get_current_job()
	logger.info(f"🎬 开始分析任务: project={project_id}, job={job.id if job else 'local'}")

	# ========== 初始化进度跟踪器 ==========
	progress_tracker = init_progress_tracker("analyze", project_id, job, "开始小说分析任务")

	state_manager = StateManager(project_id)

	try:
		state = state_manager.load_state()
		if not state:
			raise ValueError(f"项目不存在: {project_id}")

		state_manager.update_stage_status(
			"analysis",
			"running",
			started_at=datetime.now().isoformat()
		)

		logger.info("✅ 状态已更新为 running")

		async def on_progress(stage: str, progress: float):
			"""进度回调函数（映射到10-90%）"""
			try:
				mapped_progress = 10 + int(progress * 80)
				if progress_tracker:
					progress_tracker.update(step=mapped_progress, message=f"{stage} - {progress*100:.0f}%")
				if job:
					job.meta["stage"] = stage
					job.meta["progress"] = progress
					job.meta["overall_progress"] = mapped_progress / 100.0
					job.save_meta()
				logger.info(f"📊 进度更新: {stage} - {progress*100:.0f}%")
			except Exception as e:
				logger.warning(f"进度更新失败: {e}")

		# ========== 检查是否为队列模式 ==========
		from backend.utils.config_loader import config
		from backend.core.queue_manager import QueueManager
		# 如果配置为空或不存在，默认使用队列模式
		analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
		is_queue_mode = (analysis_mode == "queue")
		logger.info(f"📋 分析模式: {analysis_mode}, 队列模式: {is_queue_mode}")
		
		def on_panel_generated(panel: dict):
			"""分镜生成回调（队列模式：流式输出）"""
			if not is_queue_mode:
				return
			
			try:
				# 存储分镜数据到Redis
				QueueManager.store_panel_data(project_id, panel)
				
				# 立即推入队列生成prompt
				job_id = QueueManager.enqueue_panel_prompt_generation(project_id, panel)
				logger.info(f"✅ 分镜Prompt生成任务已入队: project={project_id}, panel={panel.get('panel_number')}, job={job_id}")
			except Exception as e:
				logger.error(f"❌ 分镜回调失败: panel={panel.get('panel_number')}, error={e}", exc_info=True)
		

		def on_character_generated(character: dict):
			"""角色生成回调（队列模式：流式输出）"""
			from backend.utils.config_loader import config
			streaming_mode = config.get("analysis.streaming_mode", False)
			if not is_queue_mode or not streaming_mode:
				return
			
			try:
				# 存储角色数据到Redis
				QueueManager.store_character_data(project_id, character)
				
				# 立即推入队列生成prompt
				job_id = QueueManager.enqueue_element_prompt_generation(project_id, "character", character)
				logger.info(f"✅ 角色Prompt生成任务已入队: project={project_id}, character={character.get('name')}, job={job_id}")
			except Exception as e:
				logger.error(f"❌ 角色回调失败: character={character.get('name')}, error={e}", exc_info=True)
		
		def on_item_generated(item: dict):
			"""物品生成回调（队列模式：流式输出）"""
			from backend.utils.config_loader import config
			streaming_mode = config.get("analysis.streaming_mode", False)
			if not is_queue_mode or not streaming_mode:
				return
			
			try:
				# 存储物品数据到Redis
				QueueManager.store_item_data(project_id, item)
				
				# 立即推入队列生成prompt
				job_id = QueueManager.enqueue_element_prompt_generation(project_id, "item", item)
				logger.info(f"✅ 物品Prompt生成任务已入队: project={project_id}, item={item.get('name')}, job={job_id}")
			except Exception as e:
				logger.error(f"❌ 物品回调失败: item={item.get('name')}, error={e}", exc_info=True)
		
		def on_scene_generated(scene: dict):
			"""场景生成回调（队列模式：流式输出）"""
			from backend.utils.config_loader import config
			streaming_mode = config.get("analysis.streaming_mode", False)
			if not is_queue_mode or not streaming_mode:
				return
			
			try:
				# 存储场景数据到Redis
				QueueManager.store_scene_data(project_id, scene)
				
				# 立即推入队列生成prompt
				job_id = QueueManager.enqueue_element_prompt_generation(project_id, "scene", scene)
				logger.info(f"✅ 场景Prompt生成任务已入队: project={project_id}, scene={scene.get('name')}, job={job_id}")
			except Exception as e:
				logger.error(f"❌ 场景回调失败: scene={scene.get('name')}, error={e}", exc_info=True)
		
		logger.info("🔍 开始执行分析...")
		# 根据分析器版本决定是否传递回调函数
		# V2 Refactored支持所有回调参数，V2不支持回调参数
		# 队列模式需要回调，所以优先使用v2_refactored的调用方式
		# 如果analyzer是NovelAnalyzerV2，它不支持回调，使用简化调用
		# 如果analyzer是NovelAnalyzerV2Refactored，它会使用回调
		if _analyzer_version == 'v2':
			# V2版本不支持回调参数，但队列模式需要回调
			# 如果配置了队列模式，应该使用v2_refactored
			if is_queue_mode:
				logger.warning(f"⚠️ analyzer_version='v2'但队列模式需要回调，建议使用'v2_refactored'")
			result = asyncio.run(analyzer.analyze_novel(project_id))
		else:
			# V2 Refactored版本支持回调参数
			result = asyncio.run(analyzer.analyze_novel(
				project_id,
				on_progress=on_progress,
				on_panel_generated=on_panel_generated if is_queue_mode else None,
				on_character_generated=on_character_generated if (is_queue_mode and config.get("analysis.streaming_mode", False)) else None,
				on_item_generated=on_item_generated if (is_queue_mode and config.get("analysis.streaming_mode", False)) else None,
				on_scene_generated=on_scene_generated if (is_queue_mode and config.get("analysis.streaming_mode", False)) else None
			))

		logger.info("✅ 分析逻辑执行完成")

		state_manager.update_stage_status(
			"analysis",
			"completed",
			completed_at=datetime.now().isoformat()
		)

		if progress_tracker:
			progress_tracker.complete("小说分析任务完成")

		logger.info(f"✅ 分析完成: project={project_id}")

		summary = {
			"project_id": project_id,
			"status": "success",
			"characters_count": len(result.get('characters', [])),
			"items_count": len(result.get('items', [])),
			"scenes_count": len(result.get('scenes', [])),
			"panels_count": len(result.get('panels', [])),
			"completed_at": datetime.now().isoformat()
		}

		logger.info(f"📊 分析摘要: {summary}")
		return summary

	except Exception as e:
		logger.error(
			f"❌ 分析失败: project={project_id}, error={e}",
			exc_info=True
		)
		if progress_tracker:
			try:
				progress_tracker.fail(str(e))
			except Exception as tracker_error:
				logger.error(f"更新进度跟踪器失败: {tracker_error}")
		try:
			state_manager.update_stage_status(
				"analysis",
				"failed"
			)
		except Exception as save_error:
			logger.error(f"保存失败状态时出错: {save_error}")

		raise
# ========== 新增：Prompt生成任务 ==========
def generate_prompts_task(project_id: str) -> dict:
    """
    新的Prompt生成任务（重写版本）
    
    根据analysis_result.json依次生成：
    1. characters: 使用character_template.json，每个角色3张（full_body、half_body、headshot）
    2. items: 使用item_template.json，每个物品3张
    3. scenes: 使用scene_template.json，每个场景3张
    4. panels: 使用panel_template.json，根据内容判断type
    """
    job = get_current_job()
    logger.info(f"📝 开始新的Prompt生成任务: project={project_id}, job={job.id if job else 'local'}")
    
    with prompt_debug_timer(logger, "generation", f"新Prompt生成任务: project={project_id}"):
        prompt_debug_log(logger, "generation", "任务启动", {
            "project_id": project_id,
            "job_id": job.id if job else "local"
        })
    
    try:
        project_dir = Path("data/projects") / project_id
        analysis_file = project_dir / "analysis_result.json"
        
        if not analysis_file.exists():
            raise FileNotFoundError(f"分析结果文件不存在: {analysis_file}")
        
        with open(analysis_file, 'r', encoding='utf-8') as f:
            analysis_data = json.load(f)
        
        characters = analysis_data.get("characters", [])
        items = analysis_data.get("items", [])
        scenes = analysis_data.get("scenes", [])
        panels = analysis_data.get("panels", [])
        
        logger.info(f"📊 读取到: {len(characters)}个角色, {len(items)}个物品, {len(scenes)}个场景, {len(panels)}个分镜")
        
        # 创建字典以便快速查找
        characters_dict = {char["name"]: char for char in characters}
        scenes_dict = {scene["name"]: scene for scene in scenes}
        items_dict = {item["name"]: item for item in items}
        
        # 初始化LLM客户端
        llm_client = LLMClient()
        
        prompts_data = {}
        
        # 创建事件循环
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        try:
            # 1. 生成characters的prompts
            logger.info("🎨 开始生成角色prompts...")
            for character in characters:
                char_prompts = loop.run_until_complete(
                    generate_character_prompts(character, llm_client, characters_dict)
                )
                if char_prompts:
                    character_name = character.get("name", "")
                    prompts_data[f"character_{character_name}"] = {
                        "prompts": char_prompts,
                        "selected_prompt_id": char_prompts[0]["id"] if char_prompts else None,
                        "status": "completed",
                        "character_name": character_name
                    }
            
            # 2. 生成items的prompts
            logger.info("🎨 开始生成物品prompts...")
            for item in items:
                item_prompts = loop.run_until_complete(
                    generate_item_prompts(item, llm_client)
                )
                if item_prompts:
                    item_name = item.get("name", "")
                    prompts_data[f"item_{item_name}"] = {
                        "prompts": item_prompts,
                        "selected_prompt_id": item_prompts[0]["id"] if item_prompts else None,
                        "status": "completed",
                        "item_name": item_name
                    }
            
            # 3. 生成scenes的prompts
            logger.info("🎨 开始生成场景prompts...")
            for scene in scenes:
                scene_prompts = loop.run_until_complete(
                    generate_scene_prompts(scene, llm_client)
                )
                if scene_prompts:
                    scene_name = scene.get("name", "")
                    prompts_data[f"scene_{scene_name}"] = {
                        "prompts": scene_prompts,
                        "selected_prompt_id": scene_prompts[0]["id"] if scene_prompts else None,
                        "status": "completed",
                        "scene_name": scene_name
                    }
            
            # 4. 生成panels的prompts
            logger.info("🎨 开始生成分镜prompts...")
            for panel in panels:
                panel_number = panel.get("panel_number", len(prompts_data) + 1)
                panel_prompts = loop.run_until_complete(
                    generate_panel_prompts(
                        panel, llm_client, characters_dict, scenes_dict, items_dict
                    )
                )
                if panel_prompts:
                    prompts_data[f"panel_{panel_number}"] = {
                        "prompts": panel_prompts,
                        "selected_prompt_id": panel_prompts[0]["id"] if panel_prompts else None,
                        "status": "completed",
                        "panel_description": panel.get("description", ""),
                        "panel_number": panel_number
                    }
        finally:
            loop.close()
        
        # 检查是否为队列模式
        from backend.utils.config_loader import config
        # 如果配置为空或不存在，默认使用队列模式
        analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
        is_queue_mode = (analysis_mode == "queue")
        
        # 保存prompts.json（队列模式下跳过，数据已通过回调函数传递到Redis）
        if not is_queue_mode:
            prompts_file = project_dir / "prompts.json"
            with open(prompts_file, 'w', encoding='utf-8') as f:
                json.dump(prompts_data, f, ensure_ascii=False, indent=2)
            logger.info(f"✅ Prompt生成完成: {prompts_file}")
        else:
            logger.info(f"✅ 队列模式：跳过保存prompts.json，数据已通过回调函数传递到Redis")
        
        return {
            "project_id": project_id,
            "status": "success",
            "characters_count": len(characters),
            "items_count": len(items),
            "scenes_count": len(scenes),
            "panels_count": len(panels),
            "prompts_generated": len(prompts_data),
            "completed_at": datetime.now().isoformat()
        }
    
    except Exception as e:
        logger.error(f"❌ Prompt生成失败: {e}", exc_info=True)
        raise



def _generate_prompt_with_llm(
		template: str,
		panel: dict,
		char_details: list,
		scene_detail: str,
		item_details: list
	) -> str:
	"""
	使用LLM根据模板生成详细的Prompt描述
	"""
	try:
		from backend.llm.client import LLMClient
		import asyncio
		
		# 准备变量替换
		char_text = ", ".join(panel.get('characters', []))
		scene_text = panel.get('scene', '')
		item_text = ", ".join(panel.get('items', []))
		composition = panel.get('composition', '中景')
		action = panel.get('description', '')[:100]
		
		# 替换基本变量
		template_filled = template
		template_filled = template_filled.replace('{{char}}', char_text)
		template_filled = template_filled.replace('{{scene}}', scene_text)
		template_filled = template_filled.replace('{{item}}', item_text)
		template_filled = template_filled.replace('{{composition}}', composition)
		template_filled = template_filled.replace('{{action}}', action)
		template_filled = template_filled.replace('{{expression}}', 'focused, determined')
		template_filled = template_filled.replace('{{cloth}}', 'traditional Chinese attire')
		template_filled = template_filled.replace('{{time}}', '').replace('{{weather}}', '')
	
		# 调用LLM生成详细描述
		llm = LLMClient()
		loop = asyncio.new_event_loop()
		asyncio.set_event_loop(loop)
		try:
			detailed_prompt = loop.run_until_complete(
				llm.generate(prompt=template_filled, temperature=0.7)
			)
			logger.info(f"✅ LLM生成详细Prompt: {len(detailed_prompt)} 字符")
			return detailed_prompt.strip()
		finally:
			loop.close()
	except Exception as e:
		logger.warning(f"⚠️ LLM生成失败: {e}，降级到简单替换")
		return template

def _combine_prompt(
	style_template: str,
	template_prompt: str,
	panel: dict,
	char_details: list,
	scene_detail: str,
	item_details: list,
	variant_id: int,
	seed: int
) -> str:
	"""
	组合最终Prompt

	根据变体ID添加不同的描述细节
	"""
	# 替换模板变量
	template_filled = template_prompt

	# {{char}}
	char_text = ", ".join(panel.get('characters', []))
	if variant_id == 1:
		# 变体1：简单名称
		template_filled = template_filled.replace('{{char}}', char_text)
	elif variant_id == 2:
		# 变体2：添加简短描述
		if char_details:
			char_text_detailed = char_details[0][:50] + "..."
			template_filled = template_filled.replace('{{char}}', char_text_detailed)
		else:
			template_filled = template_filled.replace('{{char}}', char_text)
	else:
		# 变体3：完整描述
		if char_details:
			template_filled = template_filled.replace('{{char}}', char_details[0][:100])
		else:
			template_filled = template_filled.replace('{{char}}', char_text)

	# {{scene}}
	scene_text = panel.get('scene', '')
	if variant_id >= 2 and scene_detail:
		template_filled = template_filled.replace('{{scene}}', scene_detail[:100])
	else:
		template_filled = template_filled.replace('{{scene}}', scene_text)

	# {{item}}
	item_text = ", ".join(panel.get('items', []))
	template_filled = template_filled.replace('{{item}}', item_text)

	# {{composition}}
	composition = panel.get('composition', '中景')
	template_filled = template_filled.replace('{{composition}}', composition)

	# {{action}}
	action = panel.get('description', '')[:50]
	template_filled = template_filled.replace('{{action}}', action)

	# {{expression}}
	expression = "focused, determined"
	template_filled = template_filled.replace('{{expression}}', expression)

	# {{cloth}}
	cloth = "traditional Chinese attire"
	template_filled = template_filled.replace('{{cloth}}', cloth)

	# {{time}}, {{weather}}
	template_filled = template_filled.replace('{{time}}', '').replace('{{weather}}', '')

	# 检查template是否需要LLM处理
	if "在下一个回复中" in template_prompt or "将使用你的回复" in template_prompt:
		# 需要调用LLM生成详细描述
		logger.info(f"🤖 检测到LLM模板，调用LLM生成详细Prompt (变体 {variant_id})")
		try:
			detailed_template = _generate_prompt_with_llm(
				template=template_prompt,
				panel=panel,
				char_details=char_details,
				scene_detail=scene_detail,
				item_details=item_details
			)
			# 组合最终Prompt: fixed + LLM生成的详细描述
			final = f"{style_template}, {detailed_template}"
		except Exception as e:
			logger.warning(f"⚠️ LLM生成失败: {e}，降级到简单替换")
			# 降级：使用简单替换
			final = f"{style_template}, {template_filled}"
	else:
		# 不需要LLM，直接使用替换后的模板
		final = f"{style_template}, {template_filled}"

	# 清理多余的逗号和空格
	final = final.replace('  ', ' ').replace(', ,', ',').strip()

	return final

# ==================== P1新增：AI Prompt重新生成 ====================
def regenerate_prompt_task(
	project_id: str,
	panel_id: int,
	prompt_id: str,
	mode: str = "optimize"
) -> dict:
	"""
	AI重新生成单个Prompt（P1核心功能）

	Args:
		project_id: 项目ID
		panel_id: 分镜编号（1-based）
		prompt_id: 要替换的Prompt ID（如"prompt_1_v1")
		mode: 重新生成模式
			- optimize: 优化现有Prompt，提升质量（默认）
			- creative: 创意变体，增加随机性
			- detailed: 增加细节描述，更具象化

	Returns:
		{
			"project_id": project_id,
			"panel_id": panel_id,
			"prompt_id": prompt_id,
			"old_prompt": str,
			"new_prompt": str,
			"status": "success"
		}
	"""
	job = get_current_job()
	# Prompt Debug: 重新生成任务启动
	with prompt_debug_timer(logger, "generation", f"Prompt重新生成: project={project_id}, panel={panel_id}, mode={mode}"):
		prompt_debug_log(logger, "generation", "regenerate_prompt_task开始", {"project_id": project_id, "panel_id": panel_id, "prompt_id": prompt_id, "mode": mode, "job_id": job.id if job else "local"})
	logger.info(f"🎨 开始Prompt重新生成: project={project_id}, panel={panel_id}, mode={mode}, job={job.id if job else 'local'}")

	progress_tracker = init_progress_tracker("regenerate_prompt", project_id, job, "开始Prompt重新生成")

	try:
		# 检查是否为队列模式
		from backend.utils.config_loader import config
		# 如果配置为空或不存在，默认使用队列模式
		analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
		is_queue_mode = (analysis_mode == "queue")
		
		if progress_tracker:
			progress_tracker.update(10, "加载Prompt数据")

		project_dir = Path("data/projects") / project_id
		prompts_file = project_dir / "prompts.json"
		analysis_file = project_dir / "analysis_result.json"

		# 队列模式下从Redis读取，V2模式下从文件读取
		if is_queue_mode:
			# 队列模式：从Redis读取prompt数据
			from backend.core.queue_manager import QueueManager
			panel_prompts_data = QueueManager.get_panel_prompts(project_id, panel_id)
			if not panel_prompts_data:
				raise ValueError(f"分镜Prompt数据不存在: project={project_id}, panel={panel_id}")
			prompts = panel_prompts_data.get("prompts", [])
			panel_description = panel_prompts_data.get("panel_description", "")
			analysis_data = {}  # 队列模式下可能不需要analysis_data
			prompt_debug_log(logger, "file_op", "Prompt数据加载完成（队列模式）", {"project_id": project_id, "panel_id": panel_id})
		else:
			# V2模式：从文件读取
			if not prompts_file.exists():
				raise FileNotFoundError(f"Prompt文件不存在: {prompts_file}")

			with open(prompts_file, 'r', encoding='utf-8') as f:
				prompts_data = json.load(f)

			with open(analysis_file, 'r', encoding='utf-8') as f:
				analysis_data = json.load(f)

			prompt_debug_log(logger, "file_op", "Prompt数据加载完成", {"prompts_file": str(prompts_file), "analysis_file": str(analysis_file)})

			panel_key = f"panel_{panel_id}"
			if panel_key not in prompts_data:
				raise ValueError(f"分镜不存在: {panel_key}")

			panel_prompts = prompts_data[panel_key]
			prompts = panel_prompts["prompts"]
			panel_description = panel_prompts.get("panel_description", "")

		if progress_tracker:
			progress_tracker.update(20, "Prompt数据加载完成")
		target_prompt = None
		target_index = None
		for i, p in enumerate(prompts):
			if p["id"] == prompt_id:
				target_prompt = p
				target_index = i
				break

		if not target_prompt:
			raise ValueError(f"Prompt不存在: {prompt_id}")

		old_prompt = target_prompt["final"]
		prompt_debug_log(logger, "generation", "找到目标Prompt", {"prompt_id": prompt_id, "old_prompt_length": len(old_prompt), "old_prompt_preview": old_prompt[:100]})
		logger.info(f"📄 当前Prompt: {old_prompt[:100]}...")

		# panel_description 已在上面根据模式获取
		variables = target_prompt.get("variables", {})

		if progress_tracker:
			progress_tracker.update(35, "上下文解析完成")

		if job:
			job.meta['stage'] = f"重新生成 {prompt_id}"
			job.meta['progress'] = 0.4
			job.save_meta()

		prompt_debug_log(logger, "generation", "开始调用LLM重新生成", {"mode": mode, "panel_description_length": len(panel_description), "variables_count": len(variables)})
		try:
			loop = asyncio.new_event_loop()
			asyncio.set_event_loop(loop)
			try:
				new_prompt = loop.run_until_complete(_call_llm_regenerate(
					current_prompt=old_prompt,
					panel_description=panel_description,
					variables=variables,
					mode=mode
				))
			finally:
				loop.close()
		except Exception as llm_error:
			logger.error(f"LLM调用失败: {llm_error}")
			logger.warning("降级到简单优化模式")
			new_prompt = _fallback_optimize(old_prompt)

		prompt_debug_log(logger, "generation", "LLM重新生成完成", {"new_prompt_length": len(new_prompt), "new_prompt_preview": new_prompt[:100]})
		logger.info(f"✨ 新Prompt: {new_prompt[:100]}...")

		if progress_tracker:
			progress_tracker.update(70, "LLM重新生成完成")

		if job:
			job.meta['progress'] = 0.8
			job.meta['stage'] = f"写入 {prompt_id} 新结果"
			job.save_meta()

		target_prompt["final"] = new_prompt
		target_prompt["modified"] = True
		target_prompt["modified_at"] = datetime.now().isoformat()
		target_prompt["regeneration_mode"] = mode

		# 更新prompt数据
		if is_queue_mode:
			# 队列模式：更新Redis中的数据
			# 更新target_prompt
			prompts[target_index] = target_prompt
			
			# 更新history
			if "history" not in panel_prompts_data:
				panel_prompts_data["history"] = []
			panel_prompts_data["history"].append({
				"timestamp": datetime.now().isoformat(),
				"action": "ai_regenerate",
				"mode": mode,
				"prompt_id": prompt_id,
				"old_prompt": old_prompt,
				"new_prompt": new_prompt
			})
			
			# 更新prompts列表
			panel_prompts_data["prompts"] = prompts
			
			# 保存到Redis
			from backend.core.queue_manager import QueueManager
			QueueManager.store_panel_prompts(project_id, panel_id, prompts)
			logger.info(f"✅ 队列模式：Prompt已更新到Redis: project={project_id}, panel={panel_id}")
		else:
			# V2模式：保存到文件
			if "history" not in panel_prompts:
				panel_prompts["history"] = []
			panel_prompts["history"].append({
				"timestamp": datetime.now().isoformat(),
				"action": "ai_regenerate",
				"mode": mode,
				"prompt_id": prompt_id,
				"old_prompt": old_prompt,
				"new_prompt": new_prompt
			})

			prompts_data[panel_key] = panel_prompts
			with open(prompts_file, 'w', encoding='utf-8') as f:
				json.dump(prompts_data, f, ensure_ascii=False, indent=2)

			prompt_debug_log(logger, "file_op", "regenerate prompts.json保存完成", {"file": str(prompts_file), "prompt_id": prompt_id})
			logger.info(f"✅ Prompt重新生成完成: {prompts_file}")

		if progress_tracker:
			progress_tracker.update(90, "Prompt文件更新完成")
			progress_tracker.complete("Prompt重新生成完成")

		if job:
			job.meta['progress'] = 1.0
			job.save_meta()

		return {
			"project_id": project_id,
			"panel_id": panel_id,
			"prompt_id": prompt_id,
			"old_prompt": old_prompt,
			"new_prompt": new_prompt,
			"mode": mode,
			"status": "success",
			"completed_at": datetime.now().isoformat()
		}

	except Exception as e:
		logger.error(f"❌ Prompt重新生成失败: {e}", exc_info=True)
		if progress_tracker:
			try:
				progress_tracker.fail(str(e))
			except Exception as tracker_error:
				logger.error(f"更新Prompt重新生成进度跟踪器失败: {tracker_error}")
		raise
async def _call_llm_regenerate(
	current_prompt: str,
	panel_description: str,
	variables: dict,
	mode: str
) -> str:
	"""
	调用LLM重新生成Prompt

	Args:
		current_prompt: 当前Prompt
		panel_description: 分镜描述
		variables: 变量字典（角色、场景等）
		mode: 生成模式

	Returns:
		新生成的Prompt字符串
	"""
	# ========== 构建LLM提示词 ==========
	if mode == "optimize":
		mode_instruction = """
优化模式：
- 提升语言质量，使用更精准的形容词
- 优化语法结构，确保流畅性
- 保持核心内容不变，只优化表达
- 移除重复词汇，避免冗余
"""
	elif mode == "creative":
		mode_instruction = """
创意模式：
- 在保持主题的基础上，增加创意元素
- 可以添加新的视觉元素（如光影、氛围）
- 可以调整视角或构图建议
- 保持角色和场景的核心设定
"""
	else: # detailed
		mode_instruction = """
详细模式：
- 大幅增加细节描述
- 具象化角色的外貌、表情、动作
- 详细描述场景的光线、氛围、细节
- 使Prompt更具可视化
"""

	system_prompt = """
你是一位专业的AI绘画Prompt工程师，精通Stable Diffusion、Midjourney等模型的Prompt编写。

你的任务是根据现有Prompt和场景信息，重新生成更优质的Prompt。

重要规则：
1. 输出语言：以英文为主，角色名可保留中文（如"李明"）
2. 格式要求：逗号分隔的关键词组合，不要使用完整句子
3. 长度控制：150-250字符之间
4. 质量标签：保留"masterpiece, best quality"等质量标签
5. 漫画风格：符合漫画分镜的视觉风格
6. 避免NSFW：不要生成不当内容

请直接输出重新生成的Prompt，不要添加任何解释或额外文字。
"""

	user_prompt = f"""
当前Prompt:
{current_prompt}

场景描述:
{panel_description[:300]}

角色: {variables.get('char', '')}
场景: {variables.get('scene', '')}
物品: {variables.get('item', '')}
构图: {variables.get('composition', '中景')}

{mode_instruction}

请重新生成Prompt：
"""

	# ========== 调用OpenAI API ==========
	try:
		# 导入LLM客户端
		from backend.llm.client import LLMClient

		llm = LLMClient()
		response = await llm.chat_completion(
			messages=[
				{"role": "system", "content": system_prompt},
				{"role": "user", "content": user_prompt}
			],
			temperature=0.7 if mode == "creative" else 0.5,
			max_tokens=300
		)

		new_prompt = response.strip()

		# ========== 后处理 ==========
		# 清理格式
		new_prompt = new_prompt.replace('\n', ', ').replace(' ', ' ')
		new_prompt = new_prompt.replace(', ,', ',').strip()

		# 确保不超过最大长度
		if len(new_prompt) > 300:
			new_prompt = new_prompt[:297] + "..."

		return new_prompt

	except Exception as e:
		logger.error(f"❌ LLM调用失败: {e}")
		# 降级：返回优化后的原Prompt
		logger.warning("⚠️ 降级到简单优化模式")
		return _fallback_optimize(current_prompt)


def _fallback_optimize(prompt: str) -> str:
	"""
	降级优化：在LLM不可用时使用的简单优化

	策略：
	- 移除重复词汇
	- 清理多余空格和逗号
	- 添加随机质量标签变体
	"""
	# 分割为词组
	parts = [p.strip() for p in prompt.split(',')]

	# 去重（保持顺序）
	seen = set()
	unique_parts = []
	for p in parts:
		if p.lower() not in seen:
			seen.add(p.lower())
			unique_parts.append(p)

	# 随机调整部分词汇（创造变化）
	quality_variants = [
		"masterpiece, best quality, ultra detailed",
		"high quality, detailed, professional",
		"masterpiece, highly detailed, sharp focus"
	]

	# 替换质量标签（如果存在）
	for i, part in enumerate(unique_parts[:3]):
		if 'masterpiece' in part.lower() or 'best quality' in part.lower():
			unique_parts[i] = random.choice(quality_variants)
			break

	return ', '.join(unique_parts)


def generate_single_panel_prompts_task(project_id: str, panel_data: dict) -> dict:
	"""
	生成单个分镜的prompts（队列模式：流式输出）
	
	Args:
		project_id: 项目ID
		panel_data: 分镜数据（包含panel_number, description等）
	
	Returns:
		生成结果
	"""
	job = get_current_job()
	panel_number = panel_data.get("panel_number", 0)
	logger.info(f"📝 开始生成单个分镜Prompt: project={project_id}, panel={panel_number}, job={job.id if job else 'local'}")
	
	try:
		from backend.core.queue_manager import QueueManager
		from backend.utils.config_loader import config
		
		# 检查模式
		# 如果配置为空或不存在，默认使用队列模式
		analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
		is_queue_mode = (analysis_mode == "queue")
		
		# 初始化LLM客户端
		llm_client = LLMClient()
		
		# 创建事件循环
		loop = asyncio.new_event_loop()
		asyncio.set_event_loop(loop)
		
		try:
			# 生成分镜prompts（3个变体）
			# 需要从analysis_result.json获取characters, scenes, items信息
			project_dir = Path("data/projects") / project_id
			analysis_file = project_dir / "analysis_result.json"
			
			characters_dict = {}
			scenes_dict = {}
			items_dict = {}
			
			# 如果analysis_result.json存在，读取用于生成prompt
			if analysis_file.exists():
				with open(analysis_file, 'r', encoding='utf-8') as f:
					analysis_data = json.load(f)
					characters = analysis_data.get("characters", [])
					scenes = analysis_data.get("scenes", [])
					items = analysis_data.get("items", [])
					characters_dict = {char["name"]: char for char in characters}
					scenes_dict = {scene["name"]: scene for scene in scenes}
					items_dict = {item["name"]: item for item in items}
			
			# 生成prompts
			panel_prompts = loop.run_until_complete(
				generate_panel_prompts(panel_data, llm_client, characters_dict, scenes_dict, items_dict)
			)
			
			if not panel_prompts:
				raise ValueError(f"分镜 {panel_number} 的prompt生成失败")
			
			# 根据模式存储
			if is_queue_mode:
				# 队列模式：存储到Redis
				QueueManager.store_panel_prompts(project_id, panel_number, panel_prompts)
				logger.info(f"✅ Prompt已存储到Redis: project={project_id}, panel={panel_number}")
				
				# 队列模式：立即生成final_prompt并发送给comfyui（不等待analysis_result.json）
				# 使用第一个prompt的final字段作为final_prompt
				if panel_prompts and len(panel_prompts) > 0:
					first_prompt = panel_prompts[0]
					final_prompt = first_prompt.get("final", "")
					
					if final_prompt:
						# 存储final_prompt到Redis
						QueueManager.store_final_prompt(project_id, panel_number, final_prompt)
						
						# 立即推入队列生成图片（不等待analysis_result.json完成）
						try:
							image_job_id = QueueManager.enqueue_image_generation(
								project_id=project_id,
								panel_number=panel_number,
								final_prompt=final_prompt
							)
							logger.info(f"✅ 图片生成任务已入队: project={project_id}, panel={panel_number}, job={image_job_id}")
						except Exception as e:
							logger.error(f"❌ 图片生成任务入队失败: project={project_id}, panel={panel_number}, error={e}", exc_info=True)
			else:
				# V2/降级模式：写入prompts.json文件
				prompts_file = project_dir / "prompts.json"
				prompts_data = {}
				
				# 读取现有数据
				if prompts_file.exists():
					with open(prompts_file, 'r', encoding='utf-8') as f:
						prompts_data = json.load(f)
				
				# 更新当前分镜的prompts
				prompts_data[f"panel_{panel_number}"] = {
					"prompts": panel_prompts,
					"selected_prompt_id": panel_prompts[0]["id"] if panel_prompts else None,
					"status": "completed",
					"panel_description": panel_data.get("description", ""),
					"panel_number": panel_number
				}
				
				# 保存文件
				with open(prompts_file, 'w', encoding='utf-8') as f:
					json.dump(prompts_data, f, ensure_ascii=False, indent=2)
				
				logger.info(f"✅ Prompt已写入文件: project={project_id}, panel={panel_number}")
			
			return {
				"project_id": project_id,
				"panel_number": panel_number,
				"status": "success",
				"prompts_count": len(panel_prompts),
				"mode": "queue" if is_queue_mode else "file"
			}
			
		finally:
			loop.close()
			
	except Exception as e:
		logger.error(f"❌ 单个分镜Prompt生成失败: project={project_id}, panel={panel_number}, error={e}", exc_info=True)
		raise


def generate_single_element_prompts_task(project_id: str, element_type: str, element_data: dict) -> dict:
	"""
	生成单个元素的prompts（队列模式：流式输出）
	
	Args:
		project_id: 项目ID
		element_type: 元素类型（character/item/scene）
		element_data: 元素数据（包含name, description等）
	
	Returns:
		生成结果
	"""
	job = get_current_job()
	element_name = element_data.get("name", "")
	logger.info(f"📝 开始生成单个元素Prompt: project={project_id}, type={element_type}, name={element_name}, job={job.id if job else 'local'}")
	
	try:
		from backend.core.queue_manager import QueueManager
		from backend.utils.config_loader import config
		from backend.llm.ollama_client_template import LLMClient
		from backend.core.template_manager import template_manager
		import asyncio
		import json
		from pathlib import Path
		
		# 检查模式
		# 如果配置为空或不存在，默认使用队列模式
		analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
		is_queue_mode = (analysis_mode == "queue")
		
		if not is_queue_mode:
			logger.warning(f"⚠️ 非队列模式，跳过元素prompt生成")
			return {"status": "skipped", "reason": "not_queue_mode"}
		
		# 初始化LLM客户端
		llm_client = LLMClient()
		
		# 创建事件循环
		loop = asyncio.new_event_loop()
		asyncio.set_event_loop(loop)
		
		try:
			# 根据元素类型选择模板
			template_map = {
				"character": "character_template.json",
				"item": "item_template.json",
				"scene": "scene_template.json"
			}
			
			template_name = template_map.get(element_type)
			if not template_name:
				raise ValueError(f"未知的元素类型: {element_type}")
			
			# 直接从文件加载模板（与 tasks_prompt_new.py 中的逻辑一致）
			template_file = Path("config/prompts") / template_name
			if not template_file.exists():
				raise ValueError(f"模板文件不存在: {template_file}")
			
			with open(template_file, 'r', encoding='utf-8') as f:
				template_data = json.load(f)
			
			# 生成prompts（3个变体）
			prompts = []
			description = element_data.get("description", "")
			
			# 使用 tasks_prompt_new 中的 generate_prompt_with_ai 函数
			from backend.tasks_prompt_new import generate_prompt_with_ai
			
			# 根据元素类型处理模板结构
			if element_type == "character":
				# 角色：从 variants 中获取不同变体的模板
				variants_data = template_data.get("variants", {})
				if not variants_data:
					raise ValueError(f"character_template.json 缺少 variants 字段")
				
				variant_types = ["full_body", "half_body", "headshot"]
				for variant_type in variant_types:
					variant_info = variants_data.get(variant_type, {})
					template_text = variant_info.get("template", "")
					
					if not template_text:
						logger.warning(f"variant {variant_type} 的template为空，跳过")
						continue
					
					# 生成prompt
					prompt = loop.run_until_complete(
						generate_prompt_with_ai(description, template_text, llm_client)
					)
					
					prompt_id = f"character_{element_name}_{variant_type}"
					prompts.append({
						"id": prompt_id,
						"original": description,  # 原始描述
						"template": template_text,  # 模板
						"final": prompt,  # 最终prompt
						"variant_type": variant_type,
						"element_type": element_type,
						"element_name": element_name,
						"created_at": datetime.now().isoformat(),
						"modified": False
					})
			else:
				# 物品和场景：直接从根级别获取 template
				template_text = template_data.get("template", "")
				if not template_text:
					raise ValueError(f"模板内容为空: {template_name}")
				
				# 生成3个变体（与 tasks_prompt_new.py 中的逻辑一致）
				for i in range(1, 4):
					# 生成prompt
					prompt = loop.run_until_complete(
						generate_prompt_with_ai(description, template_text, llm_client)
					)
					
					prompt_id = f"{element_type}_{element_name}_v{i}"
					prompts.append({
						"id": prompt_id,
						"variant": f"variant_{i}",
						"original": description,  # 原始描述
						"template": template_text,  # 模板
						"final": prompt,  # 最终prompt
						"element_type": element_type,
						"element_name": element_name,
						"seed": random.randint(1000, 9999),
						"created_at": datetime.now().isoformat(),
						"modified": False
					})
			
			# 存储prompts到Redis
			key = f"project:{project_id}:prompts:{element_type}:{element_name}"
			from backend.core.queue_manager import redis_data_conn
			import json
			redis_data_conn.setex(
				key,
				3600,  # 1小时过期
				json.dumps(prompts, ensure_ascii=False)
			)
			
			logger.info(f"✅ 元素Prompt生成完成: project={project_id}, type={element_type}, name={element_name}, prompts={len(prompts)}")
			
			# 检查素材是否充足
			from backend.core.queue_manager import QueueManager
			asset_status = QueueManager.check_asset_sufficiency(
				project_id=project_id,
				element_type=element_type,
				element_name=element_name
			)
			
			if not asset_status["sufficient"]:
				# 素材不足，推入队列生成素材
				missing_variants = asset_status["missing_variants"]
				
				if element_type == "character":
					# 人物：为每个缺失的变体生成任务
					for variant in missing_variants:
						# 找到对应的prompt
						variant_prompt = None
						for p in prompts:
							if p.get("variant_type") == variant:
								variant_prompt = p
								break
						
						if variant_prompt:
							QueueManager.enqueue_asset_generation(
								project_id=project_id,
								element_type=element_type,
								element_name=element_name,
								selected_prompt_id=variant_prompt["id"],
								variant_type=variant
							)
				else:
					# 物品/场景：为每个缺失的变体生成任务
					for variant in missing_variants:
						# 找到对应的prompt（v1, v2, v3）
						variant_prompt = None
						for p in prompts:
							if p.get("variant") == variant or p.get("id", "").endswith(f"_{variant}"):
								variant_prompt = p
								break
						
						if variant_prompt:
							QueueManager.enqueue_asset_generation(
								project_id=project_id,
								element_type=element_type,
								element_name=element_name,
								selected_prompt_id=variant_prompt["id"],
								variant_type=variant
							)
			else:
				logger.info(f"✅ 素材已充足: {element_type}/{element_name} ({asset_status['existing_count']}/3)")
			
			return {
				"status": "success",
				"element_type": element_type,
				"element_name": element_name,
				"prompts_count": len(prompts),
				"prompts": prompts
			}
			
		finally:
			loop.close()
			
	except Exception as e:
		logger.error(f"❌ 元素Prompt生成失败: project={project_id}, type={element_type}, name={element_name}, error={e}", exc_info=True)
		raise


def generate_asset_image_task(
	project_id: str,
	element_type: str,
	element_name: str,
	selected_prompt_id: Optional[str] = None,
	variant_type: Optional[str] = None
) -> dict:
	"""
	生成素材图片任务（Worker执行，支持变体，检查GPU锁）
	
	Args:
		project_id: 项目ID
		element_type: 元素类型
		element_name: 元素名称
		selected_prompt_id: 选中的prompt ID
		variant_type: 变体类型（可选）
	
	Returns:
		生成结果（包含图片路径）
	"""
	job = get_current_job()
	logger.info(f"🎨 开始素材图片生成: project={project_id}, type={element_type}, name={element_name}, variant={variant_type}, job={job.id if job else 'local'}")
	
	try:
		from backend.core.queue_manager import QueueManager
		
		# 检查GPU锁：如果合成worker在工作，则等待
		gpu_lock_owner = QueueManager.check_gpu_lock()
		if gpu_lock_owner == "composition":
			# 合成worker正在工作，重新入队（延迟30秒）
			logger.info(f"⏳ 合成worker正在工作，素材生成任务延迟: {element_type}/{element_name}")
			
			from rq import Queue
			from redis import Redis
			from datetime import timedelta
			
			redis_conn = Redis(host='localhost', port=6379, db=0, decode_responses=False)
			asset_queue = Queue("asset-generation", connection=redis_conn)
			
			asset_queue.enqueue_in(
				timedelta(seconds=30),
				"backend.tasks.generate_asset_image_task",
				project_id,
				element_type,
				element_name,
				selected_prompt_id,
				variant_type
			)
			
			return {
				"status": "deferred",
				"reason": "composition_worker_active"
			}
		
		# 尝试获取GPU锁
		if not QueueManager.acquire_gpu_lock("asset-generation"):
			# 获取锁失败，延迟重试
			logger.info(f"⏳ GPU锁被占用，素材生成任务延迟: {element_type}/{element_name}")
			
			from rq import Queue
			from redis import Redis
			from datetime import timedelta
			
			redis_conn = Redis(host='localhost', port=6379, db=0, decode_responses=False)
			asset_queue = Queue("asset-generation", connection=redis_conn)
			
			asset_queue.enqueue_in(
				timedelta(seconds=30),
				"backend.tasks.generate_asset_image_task",
				project_id,
				element_type,
				element_name,
				selected_prompt_id,
				variant_type
			)
			
			return {
				"status": "deferred",
				"reason": "gpu_lock_busy"
			}
		
		try:
			from backend.core.asset_generator_v2 import AssetGeneratorV2
			from backend.utils.config_loader import config
			import asyncio
			
			# 从Redis获取prompt数据
			prompt_key = f"project:{project_id}:prompts:{element_type}:{element_name}"
			from backend.core.queue_manager import redis_data_conn
			import json
			
			prompts_data = redis_data_conn.get(prompt_key)
			if not prompts_data:
				raise ValueError(f"Prompt数据不存在: {prompt_key}")
			
			prompts = json.loads(prompts_data)
			if not prompts:
				raise ValueError(f"Prompt列表为空: {element_name}")
			
			# 选择prompt（优先使用selected_prompt_id，否则使用第一个）
			selected_prompt = None
			if selected_prompt_id:
				for p in prompts:
					if p.get("id") == selected_prompt_id:
						selected_prompt = p
						break
			
			if not selected_prompt:
				selected_prompt = prompts[0]
			
			final_prompt = selected_prompt.get("final", "")
			if not final_prompt:
				raise ValueError(f"Prompt的final字段为空: {element_name}")
			
			# 从Redis获取元素数据（用于description）
			element_key = f"project:{project_id}:{element_type}:{element_name}"
			element_data_str = redis_data_conn.get(element_key)
			if element_data_str:
				element_data = json.loads(element_data_str)
				description = element_data.get("description", "")
			else:
				description = selected_prompt.get("original", "")
			
			# 初始化AssetGenerator
			comfyui_url = config.get("comfyui.url", "http://192.168.1.101:8188")
			asset_generator = AssetGeneratorV2(comfyui_url=comfyui_url)
			
			# 根据元素类型生成图片
			loop = asyncio.new_event_loop()
			asyncio.set_event_loop(loop)
			try:
				if element_type == "character":
					task_id, asset = loop.run_until_complete(
						asset_generator.generate_character(
							project_id=project_id,
							name=element_name,
							description=description,
							prompt=final_prompt  # 通过kwargs传递
						)
					)
				elif element_type == "item":
					task_id, asset = loop.run_until_complete(
						asset_generator.generate_item(
							project_id=project_id,
							name=element_name,
							description=description,
							prompt=final_prompt  # 通过kwargs传递
						)
					)
				elif element_type == "scene":
					task_id, asset = loop.run_until_complete(
						asset_generator.generate_scene(
							project_id=project_id,
							name=element_name,
							description=description,
							prompt=final_prompt  # 通过kwargs传递
						)
					)
				else:
					raise ValueError(f"未知的元素类型: {element_type}")
			finally:
				loop.close()
			
			# 获取图片相对路径
			image_path = asset.file_path
			if image_path.startswith("data/projects/"):
				image_path = image_path.replace(f"data/projects/{project_id}/", "")
			
			# 存储素材路径到Redis（与prompt数据关联）
			QueueManager.store_asset_image_path(
				project_id=project_id,
				element_type=element_type,
				element_name=element_name,
				image_path=image_path,
				prompt_id=selected_prompt.get("id"),
				asset_id=asset.asset_id,
				variant_type=variant_type
			)
			
			logger.info(f"✅ 素材图片生成完成: project={project_id}, type={element_type}, name={element_name}, path={image_path}")
			
			return {
				"project_id": project_id,
				"element_type": element_type,
				"element_name": element_name,
				"status": "success",
				"image_path": image_path,
				"asset_id": asset.asset_id
			}
			
		except Exception as e:
			logger.error(
				f"❌ 素材图片生成失败: project={project_id}, type={element_type}, name={element_name}, error={e}",
				exc_info=True
			)
			raise
		finally:
			# 生成完成后释放锁
			QueueManager.release_gpu_lock("asset-generation")
		
	except Exception as e:
		logger.error(
			f"❌ 素材图片生成任务失败: project={project_id}, type={element_type}, name={element_name}, error={e}",
			exc_info=True
		)
		# 确保释放锁
		from backend.core.queue_manager import QueueManager
		QueueManager.release_gpu_lock("asset-generation")
		raise


def select_characters_by_priority(
	project_id: str,
	character_names: List[str],
	max_count: int = 2
) -> List[str]:
	"""
	按重要性选择角色（2人模式）
	
	优先级：主角 > 配角 > 其他
	数据来源：从Redis获取角色数据（不是文件）
	
	Args:
		project_id: 项目ID
		character_names: 角色名称列表
		max_count: 最大选择数量（默认2）
	
	Returns:
		排序后的角色列表（最多max_count个）
	"""
	from backend.core.queue_manager import redis_data_conn
	import json
	
	# 从Redis获取所有角色的数据
	character_data_list = []
	for char_name in character_names:
		char_key = f"project:{project_id}:character:{char_name}"
		char_data_str = redis_data_conn.get(char_key)
		if char_data_str:
			char_data = json.loads(char_data_str)
			character_data_list.append({
				"name": char_name,
				"role": char_data.get("role", "其他"),  # 从Redis获取role字段
				"data": char_data
			})
	
	# 按重要性排序
	role_priority = {
		"主角": 1,
		"配角": 2,
		"其他": 3
	}
	
	# 排序：优先级高的在前
	character_data_list.sort(
		key=lambda x: role_priority.get(x["role"], 99)
	)
	
	# 返回前max_count个角色的名称
	selected = [char["name"] for char in character_data_list[:max_count]]
	
	logger.info(f"✅ 按重要性选择角色: {character_names} → {selected} (优先级: {[char['role'] for char in character_data_list[:max_count]]})")
	
	return selected


def check_and_compose_panels_task() -> dict:
	"""
	检查并合成分镜任务（轮询执行）
	
	这个任务应该由合成worker定期调用（例如每30秒）
	检查panel队列中哪些任务的素材已充足，然后执行合成
	
	注意：从Redis获取角色数据（不是文件），按重要性排序
	"""
	from backend.core.queue_manager import QueueManager
	from rq import Queue
	from redis import Redis
	
	redis_conn = Redis(host='localhost', port=6379, db=0, decode_responses=False)
	# 注意：这里使用 "panel-composition" 队列来存储等待合成的panel任务
	# 实际合成任务会推入 "panel-composition" 队列执行
	panel_queue = Queue("panel-composition", connection=redis_conn)
	
	logger.info("🔍 开始检查panel队列，查找素材充足的任务...")
	
	# 获取所有等待中的panel任务
	waiting_jobs = list(panel_queue.job_ids)
	
	if not waiting_jobs:
		logger.info("✅ 没有等待中的panel任务")
		return {"checked": 0, "ready": 0, "waiting": 0}
	
	ready_count = 0
	waiting_count = 0
	
	for job_id in waiting_jobs:
		try:
			from rq.job import Job
			job = Job.fetch(job_id, connection=redis_conn)
			
			# 解析任务参数
			if len(job.args) >= 2:
				project_id = job.args[0]
				panel_number = job.args[1]
				
				# 检查该panel的素材是否充足
				panel_data = QueueManager.get_panel_data(project_id, panel_number)
				if not panel_data:
					continue
				
				# 提取需要的素材（从Redis获取，不是文件）
				character_names = panel_data.get("characters", [])
				item_ids = panel_data.get("items", [])
				scene_id = panel_data.get("scene", None)
				
				# 按重要性选择角色（2人模式，从Redis获取role数据）
				characters_to_check = select_characters_by_priority(
					project_id=project_id,
					character_names=character_names,
					max_count=2
				)
				
				scene_to_check = scene_id
				
				all_ready = True
				
				# 检查角色素材（从Redis检查，不是文件系统）
				for char_name in characters_to_check:
					char_status = QueueManager.check_asset_sufficiency(
						project_id, "character", char_name
					)
					if not char_status["sufficient"]:
						all_ready = False
						logger.debug(f"⏳ Panel {panel_number} 等待角色素材: {char_name}")
						break
				
				# 检查场景素材
				if all_ready and scene_to_check:
					scene_status = QueueManager.check_asset_sufficiency(
						project_id, "scene", scene_to_check
					)
					if not scene_status["sufficient"]:
						all_ready = False
						logger.debug(f"⏳ Panel {panel_number} 等待场景素材: {scene_to_check}")
				
				# 如果素材充足，启动合成任务
				if all_ready:
					# 从panel队列移除，推入合成队列
					panel_queue.remove(job_id)
					
					# 推入合成队列
					QueueManager.enqueue_panel_composition(
						project_id=project_id,
						panel_number=panel_number
					)
					
					ready_count += 1
					logger.info(f"✅ Panel {panel_number} 素材充足，已推入合成队列 (角色: {characters_to_check})")
				else:
					waiting_count += 1
					
		except Exception as e:
			logger.error(f"❌ 检查panel任务失败: job_id={job_id}, error={e}")
			continue
	
	logger.info(f"📊 检查完成: 总计={len(waiting_jobs)}, 就绪={ready_count}, 等待={waiting_count}")
	
	return {
		"checked": len(waiting_jobs),
		"ready": ready_count,
		"waiting": waiting_count
	}


def compose_panel_task(project_id: str, panel_number: int) -> dict:
	"""
	合成分镜任务（优先获取GPU锁）
	"""
	from backend.core.queue_manager import QueueManager
	
	# 优先获取GPU锁（合成worker优先级高）
	if not QueueManager.acquire_gpu_lock("composition"):
		# 如果获取失败，等待后重试
		logger.warning(f"⏳ GPU锁被占用，合成任务延迟: panel={panel_number}")
		
		from rq import Queue
		from redis import Redis
		from datetime import timedelta
		
		redis_conn = Redis(host='localhost', port=6379, db=0, decode_responses=False)
		composition_queue = Queue("panel-composition", connection=redis_conn)
		
		# 延迟10秒后重新入队（合成worker优先级高，等待时间短）
		composition_queue.enqueue_in(
			timedelta(seconds=10),
			"backend.tasks.compose_panel_task",
			project_id,
			panel_number
		)
		
		return {
			"status": "deferred",
			"reason": "gpu_lock_busy"
		}
	
	try:
		# 从Redis获取panel数据
		panel_data = QueueManager.get_panel_data(project_id, panel_number)
		if not panel_data:
			raise ValueError(f"Panel数据不存在: project={project_id}, panel={panel_number}")
		
		# 按重要性选择角色（2人模式）
		character_names = panel_data.get("characters", [])
		characters_to_use = select_characters_by_priority(
			project_id=project_id,
			character_names=character_names,
			max_count=2
		)
		
		scene_id = panel_data.get("scene", None)
		final_prompt = panel_data.get("description", "")
		
		# 使用GenerationPipeline生成图片
		from backend.core.generation_pipeline import GenerationPipeline
		from backend.core.asset_library import AssetLibrary
		from backend.utils.config_loader import config
		from backend.comfyui.workflow_manager import WorkflowManager
		from backend.comfyui.template_parser import TemplateParser
		from backend.comfyui.workflow_executor import WorkflowExecutor
		from backend.core.composition_engine import CompositionEngine
		import asyncio
		
		# 初始化生成管道的各个组件
		workflow_dir = config.get("comfyui.workflow_dir", "data/workflow")
		comfyui_url = config.get("comfyui.url", "http://192.168.1.101:8188")
		
		workflow_manager = WorkflowManager(workflow_dir)
		template_parser = TemplateParser()
		workflow_executor = WorkflowExecutor(comfyui_url)
		composition_engine = CompositionEngine(
			workflow_manager=workflow_manager,
			template_parser=template_parser,
			workflow_executor=workflow_executor
		)
		
		generation_pipeline = GenerationPipeline(
			workflow_manager=workflow_manager,
			template_parser=template_parser,
			workflow_executor=workflow_executor,
			composition_engine=composition_engine
		)
		
		library = AssetLibrary(project_id)
		
		# 调用generate_panel方法
		loop = asyncio.new_event_loop()
		asyncio.set_event_loop(loop)
		try:
			task_id, asset = loop.run_until_complete(
				generation_pipeline.generate_panel(
					project_id=project_id,
					library=library,
					panel_id=f"panel_{panel_number}",
					scene_description=final_prompt,
					character_ids=characters_to_use,
					item_ids=[],  # 物品被忽略，不使用参考图
					scene_id=scene_id,
					panel_number=panel_number
				)
			)
			# 从asset获取图片路径
			image_path = asset.generation_params.get("assets_final_path") or asset.file_path
			# 转换为相对路径
			if image_path.startswith("data/projects/"):
				image_path = image_path.replace("data/projects/", "")
		finally:
			loop.close()
		
		if not image_path:
			raise ValueError(f"图片生成失败: project={project_id}, panel={panel_number}")
		
		# 更新Redis中的图片路径
		QueueManager.update_panel_image_path(project_id, panel_number, image_path)
		logger.info(f"✅ 图片路径已更新到Redis: project={project_id}, panel={panel_number}, path={image_path}")
		
		return {
			"project_id": project_id,
			"panel_number": panel_number,
			"status": "success",
			"image_path": image_path
		}
		
	except Exception as e:
		logger.error(
			f"❌ 分镜合成失败: project={project_id}, panel={panel_number}, error={e}",
			exc_info=True
		)
		raise
	finally:
		# 合成完成后释放锁
		QueueManager.release_gpu_lock("composition")


def generate_panel_image_task(project_id: str, panel_number: int, final_prompt: str) -> dict:
	"""
	生成单个分镜的图片（队列模式：流式输出）
	
	Args:
		project_id: 项目ID
		panel_number: 分镜编号
		final_prompt: 最终prompt（用于生成图片）
	
	Returns:
		生成结果
	"""
	job = get_current_job()
	logger.info(f"📸 开始生成分镜图片: project={project_id}, panel={panel_number}, job={job.id if job else 'local'}")
	
	try:
		from backend.core.queue_manager import QueueManager
		from backend.utils.config_loader import config
		from backend.core.generation_pipeline import GenerationPipeline
		from pathlib import Path
		
		# 检查模式：如果配置为空或不存在，默认使用队列模式
		analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
		is_queue_mode = (analysis_mode == "queue")
		
		# 初始化生成管道的各个组件
		from backend.comfyui.workflow_manager import WorkflowManager
		from backend.comfyui.template_parser import TemplateParser
		from backend.comfyui.workflow_executor import WorkflowExecutor
		from backend.core.composition_engine import CompositionEngine
		
		workflow_dir = config.get("comfyui.workflow_dir", "data/workflow")
		comfyui_url = config.get("comfyui.url", "http://192.168.1.101:8188")
		
		workflow_manager = WorkflowManager(workflow_dir)
		template_parser = TemplateParser()
		workflow_executor = WorkflowExecutor(comfyui_url)
		composition_engine = CompositionEngine(
			workflow_manager=workflow_manager,
			template_parser=template_parser,
			workflow_executor=workflow_executor
		)
		
		generation_pipeline = GenerationPipeline(
			workflow_manager=workflow_manager,
			template_parser=template_parser,
			workflow_executor=workflow_executor,
			composition_engine=composition_engine
		)
		
		# 从Redis获取分镜数据
		if is_queue_mode:
			panel_data = QueueManager.get_panel_data(project_id, panel_number)
			if not panel_data:
				raise ValueError(f"分镜数据不存在: project={project_id}, panel={panel_number}")
		else:
			# V2模式：从文件读取
			project_dir = Path("data/projects") / project_id
			analysis_file = project_dir / "analysis_result.json"
			if not analysis_file.exists():
				raise FileNotFoundError(f"分析结果文件不存在: {analysis_file}")
			
			import json
			with open(analysis_file, 'r', encoding='utf-8') as f:
				analysis_data = json.load(f)
			
			panels = analysis_data.get("panels", [])
			panel_data = None
			for panel in panels:
				if panel.get("panel_number") == panel_number:
					panel_data = panel
					break
			
			if not panel_data:
				raise ValueError(f"分镜不存在: panel_number={panel_number}")
		
		# 生成图片
		logger.info(f"🎨 开始生成图片: project={project_id}, panel={panel_number}")
		
		# 使用GenerationPipeline生成图片
		# 需要准备AssetLibrary和调用generate_panel方法
		from backend.core.asset_library import AssetLibrary
		library = AssetLibrary(project_id)
		
		# 从panel_data提取信息
		panel_id = f"panel_{panel_number}"
		scene_description = final_prompt  # 使用final_prompt作为场景描述
		character_ids = panel_data.get("characters", [])
		item_ids = panel_data.get("items", [])
		scene_id = panel_data.get("scene", None)
		
		# 调用generate_panel方法
		loop = asyncio.new_event_loop()
		asyncio.set_event_loop(loop)
		try:
			task_id, asset = loop.run_until_complete(
				generation_pipeline.generate_panel(
					project_id=project_id,
					library=library,
					panel_id=panel_id,
					scene_description=scene_description,
					character_ids=character_ids,
					item_ids=item_ids,
					scene_id=scene_id,
					panel_number=panel_number
				)
			)
			# 从asset获取图片路径
			image_path = asset.generation_params.get("assets_final_path") or asset.file_path
			# 转换为相对路径
			if image_path.startswith("data/projects/"):
				image_path = image_path.replace("data/projects/", "")
		finally:
			loop.close()
		
		if not image_path:
			raise ValueError(f"图片生成失败: project={project_id}, panel={panel_number}")
		
		# 更新Redis中的图片路径
		if is_queue_mode:
			QueueManager.update_panel_image_path(project_id, panel_number, image_path)
			logger.info(f"✅ 图片路径已更新到Redis: project={project_id}, panel={panel_number}, path={image_path}")
		
		return {
			"project_id": project_id,
			"panel_number": panel_number,
			"status": "success",
			"image_path": image_path,
			"completed_at": datetime.now().isoformat()
		}
		
	except Exception as e:
		logger.error(f"❌ 分镜图片生成失败: project={project_id}, panel={panel_number}, error={e}", exc_info=True)
		raise
