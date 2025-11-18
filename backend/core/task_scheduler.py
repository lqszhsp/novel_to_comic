# -*- coding: utf-8 -*-
"""
轻量级DAG任务调度器
支持任务依赖管理、自动重试、异步执行
"""
import asyncio
from typing import Dict, List, Set, Optional, Any
from collections import deque
from datetime import datetime
import logging
from enum import Enum

logger = logging.getLogger(__name__)

class TaskStatus(Enum):
	"""任务状态枚举"""
	PENDING = "pending"
	RUNNING = "running"
	DONE = "done"
	FAILED = "failed"
	CANCELLED = "cancelled"

class TaskType(Enum):
	"""任务类型枚举"""
	GENERATE_BASE = "generate_base"
	COMPOSITE = "composite"
	REGENERATE = "regenerate"
	AUDIT = "audit"

class TaskNode:
	"""任务节点（内存中的任务表示）"""
	def __init__(
		self,
		task_id: str,
		project_id: str,
		task_type: TaskType,
		target_asset_id: Optional[str] = None,
		exclude_tags: Optional[List[str]] = None,
		depends_on: Optional[List[str]] = None,
		priority: int = 0,
		max_retries: int = 3,
		metadata: Optional[Dict[str, Any]] = None
	):
		self.id = task_id
		self.project_id = project_id
		self.type = task_type
		self.status = TaskStatus.PENDING
		self.target_asset_id = target_asset_id
		self.exclude_tags = exclude_tags or []
		self.depends_on = depends_on or []
		self.priority = priority
		self.retry_count = 0
		self.max_retries = max_retries
		self.metadata = metadata or {}
		self.created_at = datetime.utcnow()
		self.started_at: Optional[datetime] = None
		self.completed_at: Optional[datetime] = None
		self.error_message: Optional[str] = None
	
	def __repr__(self):
		return f"<TaskNode(id={self.id}, type={self.type.value}, status={self.status.value})>"

class SimpleDAG:
	"""轻量级DAG任务调度器"""
	
	def __init__(self, max_concurrent: int = 3):
		self.tasks: Dict[str, TaskNode] = {}
		self.graph: Dict[str, List[str]] = {} # task_id -> [dependency_ids]
		self.reverse_graph: Dict[str, List[str]] = {} # task_id -> [dependent_ids]
		self.running_tasks: Set[str] = set()
		self.max_concurrent = max_concurrent
		self._lock = asyncio.Lock()
	
	def add_task(self, task: TaskNode):
		"""添加任务到DAG"""
		self.tasks[task.id] = task
		self.graph[task.id] = task.depends_on
		
		# 构建反向图（哪些任务依赖当前任务）
		for dep_id in task.depends_on:
			if dep_id not in self.reverse_graph:
				self.reverse_graph[dep_id] = []
			self.reverse_graph[dep_id].append(task.id)
		
		logger.info(f"任务已添加: {task.id}, 依赖: {task.depends_on}")
	
	def get_ready_tasks(self) -> List[TaskNode]:
		"""获取可执行的任务（依赖已完成）"""
		ready = []
		for task_id, task in self.tasks.items():
			if task.status != TaskStatus.PENDING:
				continue
			
			# 检查依赖是否都已完成
			deps_done = all(
				self.tasks[dep_id].status == TaskStatus.DONE
				for dep_id in task.depends_on
				if dep_id in self.tasks
			)
			
			if deps_done:
				ready.append(task)
		
		# 按优先级排序（高优先级优先）
		ready.sort(key=lambda t: t.priority, reverse=True)
		return ready
	
	async def run_task(self, task: TaskNode, executor):
		"""执行单个任务（带重试）"""
		async with self._lock:
			task.status = TaskStatus.RUNNING
			task.started_at = datetime.utcnow()
			self.running_tasks.add(task.id)
		
		logger.info(f"开始执行任务: {task.id} (类型: {task.type.value})")
		
		try:
			# 调用执行器执行任务
			result = await executor.execute(task)
			
			# 执行成功
			async with self._lock:
				task.status = TaskStatus.DONE
				task.completed_at = datetime.utcnow()
				task.metadata['result'] = result
				self.running_tasks.discard(task.id)
			
			logger.info(f"任务完成: {task.id}")
			
			# 触发依赖任务
			await self._trigger_dependent_tasks(task.id)
			
		except Exception as e:
			logger.error(f"任务执行失败: {task.id}, 错误: {e}")
			task.error_message = str(e)
			
			# 重试逻辑
			if task.retry_count < task.max_retries:
				async with self._lock:
					task.retry_count += 1
					task.status = TaskStatus.PENDING
					self.running_tasks.discard(task.id)
				
				logger.info(f"任务重试: {task.id} (第{task.retry_count}次)")
				await asyncio.sleep(5) # 等待5秒后重试
				await self.run_task(task, executor)
			else:
				async with self._lock:
					task.status = TaskStatus.FAILED
					self.running_tasks.discard(task.id)
				
				logger.error(f"任务失败（重试次数已达上限）: {task.id}")
	
	async def _trigger_dependent_tasks(self, completed_task_id: str):
		"""触发依赖当前任务的其他任务"""
		dependent_ids = self.reverse_graph.get(completed_task_id, [])
		logger.info(f"触发依赖任务: {dependent_ids}")
	
	async def schedule(self, executor):
		"""调度任务执行"""
		logger.info("任务调度器启动")
		
		while True:
			# 获取可执行任务
			ready_tasks = self.get_ready_tasks()
			
			if not ready_tasks:
				# 没有可执行任务，检查是否全部完成
				if not self.running_tasks:
					logger.info("所有任务已完成")
					break
				else:
					# 等待运行中的任务
					await asyncio.sleep(1)
					continue
			
			# 控制并发数
			available_slots = self.max_concurrent - len(self.running_tasks)
			if available_slots <= 0:
				await asyncio.sleep(1)
				continue
			
			# 启动任务
			tasks_to_run = ready_tasks[:available_slots]
			await asyncio.gather(
				*[self.run_task(task, executor) for task in tasks_to_run],
				return_exceptions=True
			)
	
	def get_task_status(self, task_id: str) -> Optional[Dict[str, Any]]:
		"""获取任务状态"""
		task = self.tasks.get(task_id)
		if not task:
			return None
		
		# 计算进度
		progress = 0
		if task.status == TaskStatus.DONE:
			progress = 100
		elif task.status == TaskStatus.RUNNING:
			progress = 60
		elif task.status == TaskStatus.PENDING:
			progress = 0
		
		return {
			"task_id": task.id,
			"status": task.status.value,
			"progress": progress,
			"created_at": task.created_at.isoformat() if task.created_at else None,
			"started_at": task.started_at.isoformat() if task.started_at else None,
			"completed_at": task.completed_at.isoformat() if task.completed_at else None,
			"retry_count": task.retry_count,
			"error_message": task.error_message,
			"result": task.metadata.get('result')
		}
	
	def cancel_task(self, task_id: str) -> bool:
		"""取消任务"""
		task = self.tasks.get(task_id)
		if not task:
			return False
		
		if task.status in [TaskStatus.PENDING, TaskStatus.RUNNING]:
			task.status = TaskStatus.CANCELLED
			logger.info(f"任务已取消: {task_id}")
			return True
		
		return False
