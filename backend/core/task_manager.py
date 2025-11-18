# -*- coding: utf-8 -*-
"""
任务管理器（单例）- 支持真实/模拟模式
"""
import asyncio
import uuid
import logging
import os
from typing import List, Optional, Dict, Any
from backend.core.task_scheduler import SimpleDAG, TaskNode, TaskType, TaskStatus
from backend.core.task_executor import (
	CompositeExecutor,
	RegenerateExecutor,
	GenerateBaseExecutor,
	CompositeImageExecutor
)

logger = logging.getLogger(__name__)

class TaskManager:
	"""任务管理器（单例）"""
	
	_instance = None
	_lock = None
	
	def __new__(cls):
		if cls._instance is None:
			cls._instance = super().__new__(cls)
			cls._instance._initialized = False
		return cls._instance
	
	def __init__(self):
		if not self._initialized:
			# 从环境变量确定模式
			use_real_comfyui = os.getenv('USE_REAL_COMFYUI', 'true').lower() == 'true'
			
			self.use_real_comfyui = use_real_comfyui
			self.dag = SimpleDAG(max_concurrent=3)
			self.executor = CompositeExecutor()
			self._scheduler_task: Optional[asyncio.Task] = None
			self._running = False
			self._initialized = True
			
			# 注册执行器
			self.executor.register(
				TaskType.REGENERATE,
				RegenerateExecutor(use_real_comfyui=use_real_comfyui)
			)
			self.executor.register(TaskType.GENERATE_BASE, GenerateBaseExecutor())
			self.executor.register(TaskType.COMPOSITE, CompositeImageExecutor())
			
			mode = "真实ComfyUI" if use_real_comfyui else "模拟"
			logger.info(f"TaskManager 初始化完成（模式: {mode}）")
	
	def create_regenerate_task(
		self,
		project_id: str,
		panel_id: str,
		exclude_tags: List[str],
		current_version: int = 1,
		triggered_by: str = "audit",
		depends_on: Optional[List[str]] = None,
		**kwargs
	) -> TaskNode:
		"""创建重生成任务（审核触发）"""
		task_id = f"task_{uuid.uuid4().hex[:8]}"
		
		# 合并所有参数到metadata
		metadata = {
			"triggered_by": triggered_by,
			"panel_id": panel_id,
			"current_version": current_version,
			**kwargs # 包含description, original_prompt等
		}
		
		task = TaskNode(
			task_id=task_id,
			project_id=project_id,
			task_type=TaskType.REGENERATE,
			target_asset_id=panel_id,
			exclude_tags=exclude_tags,
			depends_on=depends_on or [],
			priority=10, # 审核触发的任务优先级高
			metadata=metadata
		)
		
		self.dag.add_task(task)
		logger.info(
			f"创建重生成任务: {task_id}, 分镜: {panel_id}, "
			f"排除标签: {exclude_tags}, 当前版本: v{current_version}"
		)
		
		# 自动启动调度器（如果未运行）
		if not self._running:
			asyncio.create_task(self.start_scheduler())
		
		return task
	
	def create_task(
		self,
		project_id: str,
		task_type: TaskType,
		target_asset_id: Optional[str] = None,
		depends_on: Optional[List[str]] = None,
		priority: int = 0,
		metadata: Optional[Dict[str, Any]] = None
	) -> TaskNode:
		"""创建通用任务"""
		task_id = f"task_{uuid.uuid4().hex[:8]}"
		
		task = TaskNode(
			task_id=task_id,
			project_id=project_id,
			task_type=task_type,
			target_asset_id=target_asset_id,
			depends_on=depends_on or [],
			priority=priority,
			metadata=metadata or {}
		)
		
		self.dag.add_task(task)
		logger.info(f"创建任务: {task_id}, 类型: {task_type.value}")
		
		return task
	
	async def start_scheduler(self):
		"""启动任务调度器"""
		if self._running:
			logger.warning("调度器已在运行中")
			return
		
		if TaskManager._lock is None:
			TaskManager._lock = asyncio.Lock()
			
		async with TaskManager._lock:
			if self._running: # 双重检查
				return
			
			self._running = True
			logger.info("任务调度器启动")
			
			try:
				await self.dag.schedule(self.executor)
			finally:
				self._running = False
				logger.info("任务调度器停止")
	
	def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
		"""获取任务状态"""
		return self.dag.get_task_status(task_id)
	
	def cancel_task(self, task_id: str) -> bool:
		"""取消任务"""
		return self.dag.cancel_task(task_id)
	
	def get_all_tasks(self, project_id: Optional[str] = None) -> List[Dict[str, Any]]:
		"""获取所有任务"""
		tasks = []
		for task_id, task in self.dag.tasks.items():
			if project_id and task.project_id != project_id:
				continue
			
			tasks.append({
				"task_id": task.id,
				"project_id": task.project_id,
				"type": task.type.value,
				"status": task.status.value,
				"priority": task.priority,
				"created_at": task.created_at.isoformat() if task.created_at else None
			})
		
		return tasks
	
	def get_statistics(self) -> Dict[str, Any]:
		"""获取任务统计信息"""
		total = len(self.dag.tasks)
		pending = sum(1 for t in self.dag.tasks.values() if t.status == TaskStatus.PENDING)
		running = sum(1 for t in self.dag.tasks.values() if t.status == TaskStatus.RUNNING)
		done = sum(1 for t in self.dag.tasks.values() if t.status == TaskStatus.DONE)
		failed = sum(1 for t in self.dag.tasks.values() if t.status == TaskStatus.FAILED)
		
		return {
			"total": total,
			"pending": pending,
			"running": running,
			"done": done,
			"failed": failed,
			"scheduler_running": self._running,
			"mode": "real" if self.use_real_comfyui else "simulated"
		}
	
	@classmethod
	def get_instance(cls) -> 'TaskManager':
		"""获取单例实例"""
		if cls._instance is None:
			cls._instance = TaskManager()
		return cls._instance
	
	@classmethod
	def reset(cls):
		"""重置单例（仅用于测试）"""
		cls._instance = None
