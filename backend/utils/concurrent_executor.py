#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
并发执行控制器
管理异步任务的并发执行，限制并发数量
"""
import asyncio
from typing import Callable, List, Any, Optional
from datetime import datetime

from . import get_logger

logger = get_logger(__name__)


class ConcurrentExecutor:
	"""并发执行控制器"""

	def __init__(self, max_workers: int = 5):
		"""
		初始化并发控制器

		Args:
			max_workers: 最大并发数
		"""
		self.max_workers = max_workers
		self.semaphore = asyncio.Semaphore(max_workers)
		self._active_tasks = 0
		self._completed_tasks = 0
		self._failed_tasks = 0
		logger.info(f"并发控制器初始化: max_workers={max_workers}")

	async def execute(
		self,
		func: Callable,
		*args,
		**kwargs
	) -> Any:
		"""
		执行单个异步任务（带并发控制）

		Args:
			func: 异步函数
			*args: 位置参数
			**kwargs: 关键字参数

		Returns:
			函数执行结果
		"""
		async with self.semaphore:
			self._active_tasks += 1
			logger.debug(f"开始执行任务 (活跃: {self._active_tasks}/{self.max_workers})")

			try:
				result = await func(*args, **kwargs)
				self._completed_tasks += 1
				return result
			except Exception as e:
				self._failed_tasks += 1
				logger.error(f"任务执行失败: {e}")
				raise
			finally:
				self._active_tasks -= 1

	async def execute_batch(
		self,
		tasks: List[tuple],
		return_exceptions: bool = False
	) -> List[Any]:
		"""
		批量执行异步任务

		Args:
			tasks: 任务列表，每个任务为 (func, args, kwargs) 元组
			return_exceptions: 是否返回异常而不是抛出

		Returns:
			结果列表
		"""
		logger.info(f"开始批量执行 {len(tasks)} 个任务...")
		start_time = datetime.now()

		coroutines = [
			self.execute(func, *args, **kwargs)
			for func, args, kwargs in tasks
		]

		results = await asyncio.gather(
			*coroutines,
			return_exceptions=return_exceptions
		)

		duration = (datetime.now() - start_time).total_seconds()
		logger.info(f"批量执行完成: {len(tasks)}任务, 耗时{duration:.2f}s")

		return results

	async def map(
		self,
		func: Callable,
		items: List[Any],
		**common_kwargs
	) -> List[Any]:
		"""
		将函数映射到多个输入（类似map函数）

		Args:
			func: 异步函数
			items: 输入列表
			**common_kwargs: 公共关键字参数

		Returns:
			结果列表
		"""
		logger.info(f"开始映射执行 {len(items)} 个项目...")

		tasks = [
			(func, (item,), common_kwargs)
			for item in items
		]

		return await self.execute_batch(tasks)

	def get_stats(self) -> dict:
		"""
		获取执行统计信息

		Returns:
			统计字典
		"""
		return {
			"max_workers": self.max_workers,
			"active_tasks": self._active_tasks,
			"completed_tasks": self._completed_tasks,
			"failed_tasks": self._failed_tasks,
			"success_rate": f"{(self._completed_tasks / (self._completed_tasks + self._failed_tasks) * 100):.2f}%" if (self._completed_tasks + self._failed_tasks) > 0 else "N/A"
		}

	def reset_stats(self) -> None:
		"""重置统计信息"""
		self._completed_tasks = 0
		self._failed_tasks = 0
		logger.info("统计信息已重置")

