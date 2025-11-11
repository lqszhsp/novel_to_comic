# -*- coding: utf-8 -*-
"""
工作流执行器
负责执行工作流、管理任务状态和结果
"""

import asyncio
import uuid
import time
from pathlib import Path
from typing import Dict, Optional, Any
from datetime import datetime

from .client import ComfyUIClient
from ..models.generation_models import GenerationTask, TaskStatus, ImageResult
from ..models.workflow_models import WorkflowType
from ..utils import get_logger

logger = get_logger(__name__)


class WorkflowExecutor:
	"""工作流执行器"""
	
	def __init__(
		self,
		comfyui_client: ComfyUIClient,
		poll_interval: float = 2.0,
		default_timeout: int = 900
	):
		"""
		初始化工作流执行器
		
		Args:
			comfyui_client: ComfyUI客户端
			poll_interval: 状态轮询间隔（秒）
			default_timeout: 默认超时时间（秒）
		"""
		self.client = comfyui_client
		self.poll_interval = poll_interval
		self.default_timeout = default_timeout
		self.tasks: Dict[str, GenerationTask] = {}
		
		logger.info("工作流执行器初始化完成")
	
	async def submit(
		self,
		workflow: Dict[str, Any],
		params: Dict[str, Any],
		project_id: str,
		workflow_name: str = "unknown",
		workflow_type: str = "base"
	) -> str:
		"""
		提交工作流到ComfyUI
		
		Args:
			workflow: 解析后的工作流JSON
			params: 输入参数
			project_id: 项目ID
			workflow_name: 工作流名称
			workflow_type: 工作流类型
			
		Returns:
			任务ID
			
		Raises:
			Exception: 提交失败
		"""
		# 生成任务ID
		task_id = f"gen_{uuid.uuid4().hex[:12]}"
		
		# 创建任务记录
		task = GenerationTask(
			task_id=task_id,
			project_id=project_id,
			workflow_name=workflow_name,
			workflow_type=workflow_type,
			params=params,
			workflow_json=workflow,
			status=TaskStatus.PENDING,
			created_at=datetime.now()
		)
		
		logger.info(f"📝 创建任务: {task_id} ({workflow_name})")
		
		try:
			# 提交到ComfyUI
			prompt_id = await self.client.queue_prompt(workflow)
			
			# 更新任务状态
			task.comfyui_prompt_id = prompt_id
			task.status = TaskStatus.SUBMITTED
			task.started_at = datetime.now()
			
			# 保存任务
			self.tasks[task_id] = task
			
			logger.info(f"✅ 任务已提交: {task_id} -> ComfyUI:{prompt_id}")
			return task_id
			
		except Exception as e:
			task.status = TaskStatus.FAILED
			task.error_message = str(e)
			self.tasks[task_id] = task
			
			logger.error(f"❌ 任务提交失败: {task_id} - {e}")
			raise
	
	async def get_status(self, task_id: str) -> TaskStatus:
		"""
		查询任务状态
		
		Args:
			task_id: 任务ID
			
		Returns:
			任务状态
		"""
		task = self.tasks.get(task_id)
		if not task:
			raise ValueError(f"任务不存在: {task_id}")
		
		# 如果已经是终态，直接返回
		if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
			return task.status
		
		# 查询ComfyUI状态
		if task.comfyui_prompt_id:
			try:
				history = await self.client.get_history(task.comfyui_prompt_id)
				
				if history:
					status_info = history.get("status", {})
					
					if status_info.get("completed", False):
						task.status = TaskStatus.RUNNING # 先标记为运行中
						self.tasks[task_id] = task
						return TaskStatus.RUNNING
					
					if "error" in status_info:
						task.status = TaskStatus.FAILED
						task.error_message = status_info["error"]
						self.tasks[task_id] = task
						return TaskStatus.FAILED
				except Exception as e:
					logger.warning(f"查询状态失败: {task_id} - {e}")
		
		return task.status
	
	async def get_result(self, task_id: str) -> Optional[ImageResult]:
		"""
		获取生成结果
		
		Args:
			task_id: 任务ID
			
		Returns:
			生成结果，如果未完成则返回None
		"""
		task = self.tasks.get(task_id)
		if not task:
			raise ValueError(f"任务不存在: {task_id}")
		
		# 如果已有结果，直接返回
		if task.result:
			return task.result
		
		# 如果未完成，返回None
		if task.status != TaskStatus.COMPLETED:
			return None
		
		# 尝试获取结果
		if task.comfyui_prompt_id:
			try:
				result = await self._fetch_result(task)
				if result:
					task.result = result
					task.completed_at = datetime.now()
					self.tasks[task_id] = task
					return result
			except Exception as e:
				logger.error(f"获取结果失败: {task_id} - {e}")
				task.status = TaskStatus.FAILED
				task.error_message = str(e)
				self.tasks[task_id] = task
		
		return None
	
	async def wait_for_completion(
		self,
		task_id: str,
		timeout: Optional[int] = None
	) -> ImageResult:
		"""
		等待任务完成（带超时）
		
		Args:
			task_id: 任务ID
			timeout: 超时时间（秒），None使用默认值
			
		Returns:
			生成结果
			
		Raises:
			TimeoutError: 任务超时
			RuntimeError: 任务失败
		"""
		timeout = timeout or self.default_timeout
		start_time = time.time()
		
		logger.info(f"⏳ 等待任务完成: {task_id} (超时: {timeout}秒)")
		
		while True:
			# 检查超时
			elapsed = time.time() - start_time
			if elapsed > timeout:
				logger.error(f"⏱️ 任务超时: {task_id} ({elapsed:.1f}秒)")
				
				# 标记为失败
				task = self.tasks.get(task_id)
				if task:
					task.status = TaskStatus.FAILED
					task.error_message = f"任务超时（{elapsed:.1f}秒）"
					self.tasks[task_id] = task
				
				raise TimeoutError(f"任务超时: {task_id}")
			
			# 查询状态
			status = await self.get_status(task_id)
			
			# 检查是否完成
			if status == TaskStatus.RUNNING:
				# 尝试获取结果
				result = await self._try_get_result(task_id)
				if result:
					task = self.tasks[task_id]
					task.status = TaskStatus.COMPLETED
					task.result = result
					task.completed_at = datetime.now()
					self.tasks[task_id] = task
					
					logger.info(f"✅ 任务完成: {task_id} (耗时: {task.duration:.1f}秒)")
					return result
			
			elif status == TaskStatus.FAILED:
				task = self.tasks[task_id]
				error_msg = task.error_message or "未知错误"
				logger.error(f"❌ 任务失败: {task_id} - {error_msg}")
				raise RuntimeError(f"任务失败: {error_msg}")
			
			elif status == TaskStatus.CANCELLED:
				logger.warning(f"⏹️ 任务已取消: {task_id}")
				raise RuntimeError("任务已取消")
			
			# 等待下一次轮询
			await asyncio.sleep(self.poll_interval)
	
	async def cancel(self, task_id: str):
		"""
		取消任务
		
		Args:
			task_id: 任务ID
		"""
		task = self.tasks.get(task_id)
		if not task:
			raise ValueError(f"任务不存在: {task_id}")
		
		# 只能取消未完成的任务
		if task.status in [TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.CANCELLED]:
			logger.warning(f"任务已处于终态，无法取消: {task_id} ({task.status})")
			return
		
		task.status = TaskStatus.CANCELLED
		self.tasks[task_id] = task
		
		logger.info(f"⏹️ 任务已取消: {task_id}")
	
	async def retry(self, task_id: str) -> str:
		"""
		重试失败的任务
		
		Args:
			task_id: 任务ID
			
		Returns:
			新任务ID
		"""
		old_task = self.tasks.get(task_id)
		if not old_task:
			raise ValueError(f"任务不存在: {task_id}")
		
		# 检查是否可重试
		if old_task.status not in [TaskStatus.FAILED, TaskStatus.CANCELLED]:
			raise ValueError(f"任务状态不允许重试: {old_task.status}")
		
		# 增加重试计数
		old_task.retry_count += 1
		
		logger.info(f"🔄 重试任务: {task_id} (第{old_task.retry_count}次)")
		
		# 重新提交（使用原始参数）
		new_task_id = await self.submit(
			old_task.workflow_json,
			old_task.params,
			old_task.project_id,
			old_task.workflow_name,
			old_task.workflow_type
		)
		
		# 同步重试计数
		new_task = self.tasks[new_task_id]
		new_task.retry_count = old_task.retry_count
		self.tasks[new_task_id] = new_task
		
		return new_task_id
	
	async def _try_get_result(self, task_id: str) -> Optional[ImageResult]:
		"""尝试获取任务结果"""
		task = self.tasks.get(task_id)
		if not task or not task.comfyui_prompt_id:
			return None
		
		try:
			return await self._fetch_result(task)
		except Exception as e:
			logger.debug(f"获取结果失败（可能还未完成）: {task_id} - {e}")
			return None
	
	async def _fetch_result(self, task: GenerationTask) -> ImageResult:
		"""
		从ComfyUI获取结果
		
		Args:
			task: 任务对象
			
		Returns:
			图像结果
		"""
		# 获取历史记录
		history = await self.client.get_history(task.comfyui_prompt_id)
		if not history:
			raise RuntimeError("未找到任务历史")
		
		# 获取输出
		outputs = history.get("outputs", {})
		if not outputs:
			raise RuntimeError("未找到输出文件")
		
		# 查找图片输出
		for node_id, node_output in outputs.items():
			if "images" in node_output and len(node_output["images"]) > 0:
				image_info = node_output["images"][0]
				filename = image_info["filename"]
				subfolder = image_info.get("subfolder", "")
				
				# 下载图片
				image_data = await self.client.download_image(filename, subfolder)
				
				# 生成保存路径
				output_dir = Path(f"data/projects/{task.project_id}/generated")
				output_dir.mkdir(parents=True, exist_ok=True)
				
				output_path = output_dir / f"{task.task_id}.png"
				
				# 保存图片
				with open(output_path, "wb") as f:
					f.write(image_data)
				
				# 获取图片尺寸
				from PIL import Image
				with Image.open(output_path) as img:
					width, height = img.size
				
				# 创建结果对象
				result = ImageResult(
					task_id=task.task_id,
					image_path=str(output_path),
					width=width,
					height=height,
					file_size=len(image_data),
					image_format="png",
					metadata=task.params
				)
				
				logger.info(f"💾 图片已保存: {output_path}")
				return result
		
		raise RuntimeError("工作流未生成图片")
	
	def get_task(self, task_id: str) -> Optional[GenerationTask]:
		"""获取任务对象"""
		return self.tasks.get(task_id)
	
	def list_tasks(
		self,
		project_id: Optional[str] = None,
		status: Optional[TaskStatus] = None
	) -> list[GenerationTask]:
		"""列出任务"""
		tasks = list(self.tasks.values())
		
		if project_id:
			tasks = [t for t in tasks if t.project_id == project_id]
		
		if status:
			tasks = [t for t in tasks if t.status == status]
		
		return tasks
