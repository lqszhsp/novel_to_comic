#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Redis进度跟踪器
基于Redis的分布式进度跟踪，支持跨进程共享
"""
from typing import Optional, Dict, Any
from datetime import datetime
import json

try:
	from redis import Redis
except ImportError:
	Redis = None

from . import get_logger

logger = get_logger(__name__)


class RedisProgressTracker:
	"""Redis进度跟踪器（分布式）"""

	def __init__(
		self,
		task_id: str,
		total_steps: int = 100,
		redis_url: str = "redis://localhost:6379/0"
	):
		"""
		初始化进度跟踪器

		Args:
			task_id: 任务ID
			total_steps: 总步数
			redis_url: Redis连接URL
		"""
		if Redis is None:
			raise ImportError("需要安装redis: pip install redis")

		self.task_id = task_id
		self.total_steps = total_steps
		self.redis_client = Redis.from_url(redis_url, decode_responses=True)
		self._key = f"progress:{task_id}"

		# 初始化状态
		if not self.redis_client.exists(self._key):
			self._save_state({
				"task_id": task_id,
				"total_steps": total_steps,
				"current_step": 0,
				"status": "pending",
				"message": "",
				"start_time": None,
				"end_time": None,
				"error": None
			})

		logger.info(f"Redis进度跟踪器创建: {task_id} (总步数: {total_steps})")

	def _save_state(self, state: Dict[str, Any]) -> None:
		"""保存状态到Redis"""
		self.redis_client.set(self._key, json.dumps(state), ex=86400) # 24小时过期

	def _load_state(self) -> Dict[str, Any]:
		"""从Redis加载状态"""
		data = self.redis_client.get(self._key)
		if data:
			return json.loads(data)
		return {}

	def start(self, message: str = "任务开始") -> None:
		"""开始任务"""
		state = self._load_state()
		state["status"] = "running"
		state["start_time"] = datetime.now().isoformat()
		state["message"] = message
		self._save_state(state)
		logger.info(f"[{self.task_id}] {message}")

	def update(
		self,
		step: Optional[int] = None,
		message: Optional[str] = None,
		increment: int = 1
	) -> None:
		"""更新进度"""
		state = self._load_state()

		if step is not None:
			state["current_step"] = min(step, self.total_steps)
		else:
			state["current_step"] = min(state.get("current_step", 0) + increment, self.total_steps)

		if message:
			state["message"] = message

		self._save_state(state)

		progress_pct = (state["current_step"] / self.total_steps) * 100
		logger.debug(f"[{self.task_id}] {progress_pct:.1f}% - {state['message']}")

	def complete(self, message: str = "任务完成") -> None:
		"""完成任务"""
		state = self._load_state()
		state["status"] = "completed"
		state["current_step"] = self.total_steps
		state["end_time"] = datetime.now().isoformat()
		state["message"] = message
		self._save_state(state)

		if state.get("start_time"):
			start = datetime.fromisoformat(state["start_time"])
			end = datetime.fromisoformat(state["end_time"])
			duration = (end - start).total_seconds()
			logger.info(f"[{self.task_id}] {message} (耗时: {duration:.2f}s)")
		else:
			logger.info(f"[{self.task_id}] {message}")

	def fail(self, error: str) -> None:
		"""任务失败"""
		state = self._load_state()
		state["status"] = "failed"
		state["end_time"] = datetime.now().isoformat()
		state["error"] = error
		# 从task_id提取任务类型
		task_type = "未知任务"
		if "analyze" in self.task_id:
			task_type = "小说分析"
		elif "generate" in self.task_id or "asset" in self.task_id:
			task_type = "图像生成"
		elif "prompt" in self.task_id:
			task_type = "Prompt生成"
		state["message"] = f"{task_type}任务失败 (ID: {self.task_id}): {error}"
		self._save_state(state)
		logger.error(f"[{self.task_id}] {state['message']}")

	def get_progress(self) -> float:
		"""获取进度百分比"""
		state = self._load_state()
		current = state.get("current_step", 0)
		return (current / self.total_steps) * 100

	def get_state(self) -> Dict[str, Any]:
		"""获取完整状态"""
		state = self._load_state()

		# 计算进度
		state["progress"] = self.get_progress()

		# 计算耗时
		if state.get("start_time"):
			start = datetime.fromisoformat(state["start_time"])
			if state["status"] == "running":
				state["elapsed_seconds"] = (datetime.now() - start).total_seconds()
			elif state.get("end_time"):
				end = datetime.fromisoformat(state["end_time"])
				state["elapsed_seconds"] = (end - start).total_seconds()

		return state

	def delete(self) -> None:
		"""删除跟踪器"""
		self.redis_client.delete(self._key)
		logger.info(f"进度跟踪器已删除: {self.task_id}")


class RedisProgressTrackerManager:
	"""Redis进度跟踪器管理器（分布式）"""

	def __init__(self, redis_url: str = "redis://localhost:6379/0"):
		if Redis is None:
			raise ImportError("需要安装redis: pip install redis")

		self.redis_url = redis_url
		self.redis_client = Redis.from_url(redis_url, decode_responses=True)
		logger.info("Redis进度跟踪器管理器初始化")

	def create_tracker(
		self,
		task_id: str,
		total_steps: int = 100
	) -> RedisProgressTracker:
		"""创建新的进度跟踪器"""
		return RedisProgressTracker(task_id, total_steps, self.redis_url)

	def get_tracker(self, task_id: str) -> Optional[RedisProgressTracker]:
		"""获取跟踪器"""
		key = f"progress:{task_id}"
		if self.redis_client.exists(key):
			# 从Redis重建跟踪器
			data = json.loads(self.redis_client.get(key))
			return RedisProgressTracker(
				task_id,
				data.get("total_steps", 100),
				self.redis_url
			)
		return None

	def remove_tracker(self, task_id: str) -> bool:
		"""移除跟踪器"""
		key = f"progress:{task_id}"
		result = self.redis_client.delete(key)
		return bool(result)

	def get_all_states(self) -> Dict[str, Dict[str, Any]]:
		"""获取所有跟踪器的状态"""
		pattern = "progress:*"
		keys = self.redis_client.keys(pattern)

		states = {}
		for key in keys:
			task_id = key.replace("progress:", "")
			data = self.redis_client.get(key)
			if data:
				state = json.loads(data)
				states[task_id] = state

		return states

	def cleanup_completed(self, max_age_seconds: int = 3600) -> int:
		"""清理已完成的旧任务"""
		now = datetime.now()
		pattern = "progress:*"
		keys = self.redis_client.keys(pattern)

		to_remove = []
		for key in keys:
			data = self.redis_client.get(key)
			if data:
				state = json.loads(data)
				if state.get("status") in ["completed", "failed"] and state.get("end_time"):
					end_time = datetime.fromisoformat(state["end_time"])
					age = (now - end_time).total_seconds()
					if age > max_age_seconds:
						to_remove.append(key)

		if to_remove:
			self.redis_client.delete(*to_remove)
			logger.info(f"清理了 {len(to_remove)} 个过期任务")

		return len(to_remove)


# 全局管理器实例
_global_redis_manager: Optional[RedisProgressTrackerManager] = None


def get_redis_progress_manager(
	redis_url: str = "redis://localhost:6379/0"
) -> RedisProgressTrackerManager:
	"""获取全局Redis进度管理器"""
	global _global_redis_manager
	if _global_redis_manager is None:
		_global_redis_manager = RedisProgressTrackerManager(redis_url)
	return _global_redis_manager

