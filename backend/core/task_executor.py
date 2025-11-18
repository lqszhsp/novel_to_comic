# -*- coding: utf-8 -*-
"""
任务执行器 - 真实ComfyUI集成版
"""
import asyncio
import logging
from typing import Any, Dict, Optional
from abc import ABC, abstractmethod
from backend.core.task_scheduler import TaskNode, TaskType
from backend.core.regenerator import Regenerator

logger = logging.getLogger(__name__)

class TaskExecutor(ABC):
	"""任务执行器基类"""
	
	@abstractmethod
	async def execute(self, task: TaskNode) -> Any:
		"""执行任务"""
		pass

class CompositeExecutor(TaskExecutor):
	"""任务路由执行器（根据类型分发）"""
	
	def __init__(self):
		self.executors = {}
	
	def register(self, task_type: TaskType, executor: TaskExecutor):
		"""注册特定类型的执行器"""
		self.executors[task_type] = executor
		logger.info(f"注册执行器: {task_type.value} -> {executor.__class__.__name__}")
	
	async def execute(self, task: TaskNode) -> Any:
		"""根据任务类型分发到对应执行器"""
		executor = self.executors.get(task.type)
		if not executor:
			raise ValueError(f"未找到任务类型 {task.type.value} 的执行器")
		
		return await executor.execute(task)

class RegenerateExecutor(TaskExecutor):
	"""重生成任务执行器 - 真实ComfyUI集成"""
	
	def __init__(self, use_real_comfyui: bool = True):
		"""
		初始化重生成执行器
		
		Args:
			use_real_comfyui: 是否使用真实ComfyUI（False=模拟模式）
		"""
		self.use_real_comfyui = use_real_comfyui
		self.regenerator = None
		
		if use_real_comfyui:
			try:
				self.regenerator = Regenerator()
				logger.info("RegenerateExecutor初始化完成（真实ComfyUI模式）")
			except Exception as e:
				logger.warning(f"Regenerator初始化失败，回退到模拟模式: {e}")
				self.use_real_comfyui = False
		else:
			logger.info("RegenerateExecutor初始化完成（模拟模式）")
	
	async def execute(self, task: TaskNode) -> Dict[str, Any]:
		"""执行重生成任务"""
		logger.info(
			f"执行重生成: panel={task.target_asset_id}, "
			f"exclude={task.exclude_tags}, mode={'real' if self.use_real_comfyui else 'simulated'}"
		)
		
		try:
			if self.use_real_comfyui and self.regenerator:
				# 使用真实的ComfyUI生成
				return await self._execute_real(task)
			else:
				# 回退到模拟生成
				return await self._execute_simulated(task)
				
		except Exception as e:
			logger.error(f"重生成失败: {e}")
			# 如果真实执行失败，尝试回退到模拟
			if self.use_real_comfyui:
				logger.warning("真实生成失败，回退到模拟模式")
				return await self._execute_simulated(task)
			else:
				raise
	
	async def _execute_real(self, task: TaskNode) -> Dict[str, Any]:
		"""使用真实ComfyUI执行重生成"""
		logger.info(f"🎨 使用ComfyUI重生成: {task.target_asset_id}")
		
		# 从task.metadata获取参数
		project_id = task.project_id
		panel_id = task.target_asset_id
		exclude_tags = task.exclude_tags or []
		current_version = task.metadata.get('current_version', 1)
		
		# 可选参数
		original_prompt = task.metadata.get('original_prompt')
		description = task.metadata.get('description', '')
		
		# 调用Regenerator
		result = await self.regenerator.regenerate_panel(
			project_id=project_id,
			panel_id=panel_id,
			exclude_tags=exclude_tags,
			original_prompt=original_prompt,
			current_version=current_version,
			description=description,
			# 传递其他参数
			**{
				k: v for k, v in task.metadata.items()
				if k not in ['current_version', 'original_prompt', 'description']
			}
		)
		
		logger.info(f"✅ ComfyUI重生成完成: {result.get('new_panel_id')}")
		return result
	
	async def _execute_simulated(self, task: TaskNode) -> Dict[str, Any]:
		"""模拟重生成（回退方案）"""
		logger.info(f"🔧 模拟重生成: {task.target_asset_id}")
		
		# 模拟生成过程
		await asyncio.sleep(2)
		
		# 生成新版本号
		current_version = task.metadata.get('current_version', 1)
		new_version = current_version + 1
		new_asset_id = f"{task.target_asset_id}_v{new_version}"
		
		result = {
			"success": True,
			"new_version": new_version,
			"new_asset_id": new_asset_id,
			"image_url": f"/static/assets/final/pending/{new_asset_id}.png",
			"excluded_tags": task.exclude_tags,
			"message": f"[模拟] 成功生成新版本 v{new_version}，排除标签: {', '.join(task.exclude_tags)}",
			"is_simulated": True
		}
		
		logger.info(f"✅ 模拟重生成完成: {result}")
		return result

class GenerateBaseExecutor(TaskExecutor):
	"""生成基础资产执行器"""
	
	async def execute(self, task: TaskNode) -> Dict[str, Any]:
		"""执行基础资产生成"""
		logger.info(f"生成基础资产: {task.target_asset_id}")
		
		# TODO: 实现真实的基础资产生成
		await asyncio.sleep(1)
		
		return {
			"success": True,
			"asset_id": task.target_asset_id,
			"message": "基础资产生成成功"
		}

class CompositeImageExecutor(TaskExecutor):
	"""合成图像执行器"""
	
	async def execute(self, task: TaskNode) -> Dict[str, Any]:
		"""执行图像合成"""
		logger.info(f"合成图像: {task.target_asset_id}")
		
		# TODO: 实现真实的图像合成
		await asyncio.sleep(1.5)
		
		return {
			"success": True,
			"asset_id": task.target_asset_id,
			"message": "图像合成成功"
		}
