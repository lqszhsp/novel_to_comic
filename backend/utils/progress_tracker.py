#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
进度跟踪器
实时跟踪任务执行进度，支持嵌套任务和WebSocket推送
"""
from typing import Optional, Dict, Any, List
from datetime import datetime
import threading
import json

from . import get_logger

logger = get_logger(__name__)


class ProgressTracker:
	"""进度跟踪器"""

	def __init__(self, task_id: str, total_steps: int = 100):
		"""
		初始化进度跟踪器

		Args:
			task_id: 任务ID
			total_steps: 总步数
		"""
		self.task_id = task_id
		self.total_steps = total_steps
		self.current_step = 0
		self.status = "pending" # pending/running/completed/failed
		self.message = ""
		self.start_time: Optional[datetime] = None
		self.end_time: Optional[datetime] = None
		self.error: Optional[str] = None
		self._lock = threading.Lock()
		self._listeners: List[callable] = [] # 进度更新监听器
		logger.info(f"进度跟踪器创建: {task_id} (总步数: {total_steps})")

	def start(self, message: str = "任务开始") -> None:
		"""开始任务"""
		with self._lock:
			self.status = "running"
			self.start_time = datetime.now()
			self.message = message
			logger.info(f"[{self.task_id}] {message}")
			self._notify_listeners()

	def update(
		self,
		step: Optional[int] = None,
		message: Optional[str] = None,
		increment: int = 1
	) -> None:
		"""
		更新进度

		Args:
			step: 当前步数（绝对值）
			message: 状态消息
			increment: 增量（当step为None时使用）
		"""
		with self._lock:
			if step is not None:
				self.current_step = min(step, self.total_steps)
			else:
				self.current_step = min(self.current_step + increment, self.total_steps)

			if message:
				self.message = message

			progress_pct = (self.current_step / self.total_steps) * 100
			logger.debug(f"[{self.task_id}] {progress_pct:.1f}% - {self.message}")
			self._notify_listeners()

	def complete(self, message: str = "任务完成") -> None:
		"""完成任务"""
		with self._lock:
			self.status = "completed"
			self.current_step = self.total_steps
			self.end_time = datetime.now()
			self.message = message

			duration = (self.end_time - self.start_time).total_seconds() if self.start_time else 0
			logger.info(f"[{self.task_id}] {message} (耗时: {duration:.2f}s)")
			self._notify_listeners()

	def fail(self, error: str) -> None:
		"""任务失败"""
		with self._lock:
			self.status = "failed"
			self.end_time = datetime.now()
			self.error = error
			# 从task_id提取任务类型
			task_type = "未知任务"
			if "analyze" in self.task_id:
				task_type = "小说分析"
			elif "generate" in self.task_id or "asset" in self.task_id:
				task_type = "图像生成"
			elif "prompt" in self.task_id:
				task_type = "Prompt生成"
			self.message = f"{task_type}任务失败 (ID: {self.task_id}): {error}"
			logger.error(f"[{self.task_id}] {self.message}")
			self._notify_listeners()

	def get_progress(self) -> float:
		"""
		获取进度百分比

		Returns:
			0-100的进度值
		"""
		with self._lock:
			return (self.current_step / self.total_steps) * 100

	def get_state(self) -> Dict[str, Any]:
		"""
		获取完整状态

		Returns:
			状态字典
		"""
		with self._lock:
			state = {
				"task_id": self.task_id,
				"status": self.status,
				"progress": self.get_progress(),
				"current_step": self.current_step,
				"total_steps": self.total_steps,
				"message": self.message,
				"start_time": self.start_time.isoformat() if self.start_time else None,
				"end_time": self.end_time.isoformat() if self.end_time else None
			}

			if self.error:
				state["error"] = self.error

			if self.start_time and self.status == "running":
				state["elapsed_seconds"] = (datetime.now() - self.start_time).total_seconds()
			elif self.start_time and self.end_time:
				state["elapsed_seconds"] = (self.end_time - self.start_time).total_seconds()

			return state

	def add_listener(self, callback: callable) -> None:
		"""
		添加进度更新监听器

		Args:
			callback: 回调函数，接收状态字典作为参数
		"""
		self._listeners.append(callback)

	def remove_listener(self, callback: callable) -> None:
		"""移除监听器"""
		if callback in self._listeners:
			self._listeners.remove(callback)

	def _notify_listeners(self) -> None:
		"""通知所有监听器"""
		state = self.get_state()
		for callback in self._listeners:
			try:
				callback(state)
			except Exception as e:
				logger.error(f"监听器回调失败: {e}")


# 全局进度跟踪器管理器
class ProgressTrackerManager:
	"""全局进度跟踪器管理器"""

	_instance = None
	_lock = threading.Lock()

	def __new__(cls):
		if cls._instance is None:
			with cls._lock:
				if cls._instance is None:
					cls._instance = super().__new__(cls)
		return cls._instance

	def __init__(self):
		if not hasattr(self, 'initialized'):
			self.trackers: Dict[str, ProgressTracker] = {}
			self.initialized = True
			logger.info("进度跟踪器管理器初始化")

	def create_tracker(
		self,
		task_id: str,
		total_steps: int = 100
	) -> ProgressTracker:
		"""
		创建新的进度跟踪器

		Args:
			task_id: 任务ID
			total_steps: 总步数

		Returns:
			进度跟踪器实例
		"""
		tracker = ProgressTracker(task_id, total_steps)
		self.trackers[task_id] = tracker
		return tracker

	def get_tracker(self, task_id: str) -> Optional[ProgressTracker]:
		"""
		获取跟踪器

		Args:
			task_id: 任务ID

		Returns:
			跟踪器实例或None
		"""
		return self.trackers.get(task_id)

	def remove_tracker(self, task_id: str) -> bool:
		"""
		移除跟踪器

		Args:
			task_id: 任务ID

		Returns:
			是否成功移除
		"""
		if task_id in self.trackers:
			del self.trackers[task_id]
			return True
		return False

	def get_all_states(self) -> Dict[str, Dict[str, Any]]:
		"""
		获取所有跟踪器的状态

		Returns:
			任务ID -> 状态字典
		"""
		return {
			task_id: tracker.get_state()
			for task_id, tracker in self.trackers.items()
		}

	def cleanup_completed(self, max_age_seconds: int = 3600) -> int:
		"""
		清理已完成的旧任务

		Args:
			max_age_seconds: 最大保留时间（秒）

		Returns:
			清理的数量
		"""
		now = datetime.now()
		to_remove = []

		for task_id, tracker in self.trackers.items():
			if tracker.status in ["completed", "failed"] and tracker.end_time:
				age = (now - tracker.end_time).total_seconds()
				if age > max_age_seconds:
					to_remove.append(task_id)

		for task_id in to_remove:
			del self.trackers[task_id]

		if to_remove:
			logger.info(f"清理了 {len(to_remove)} 个过期任务")

		return len(to_remove)


# 全局管理器实例
def get_progress_manager() -> ProgressTrackerManager:
	"""获取全局进度管理器"""
	return ProgressTrackerManager()

