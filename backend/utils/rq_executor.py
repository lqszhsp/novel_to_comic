#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
RQ任务执行器
基于RQ（Redis Queue）的分布式任务执行
"""
import asyncio
from typing import Callable, List, Any, Optional, Dict
from datetime import datetime
import time

try:
	from rq import Queue
	from rq.job import Job
	from redis import Redis
except ImportError:
	Queue = None
	Job = None
	Redis = None

from . import get_logger

logger = get_logger(__name__)


class RQExecutor:
	"""RQ任务执行器（分布式）"""

	def __init__(
		self,
		redis_url: str = "redis://localhost:6379/0",
		queue_name: str = "default",
		max_workers: int = 5
	):
		"""
		初始化RQ执行器

		Args:
			redis_url: Redis连接URL
			queue_name: 队列名称
			max_workers: 最大并发数（用于统计）
		"""
		if Queue is None or Redis is None:
			raise ImportError("需要安装rq: pip install rq")

		self.redis_conn = Redis.from_url(redis_url)
		self.queue = Queue(queue_name, connection=self.redis_conn)
		self.max_workers = max_workers
		self._completed_tasks = 0
		self._failed_tasks = 0

		logger.info(f"RQ执行器初始化: queue={queue_name}, max_workers={max_workers}")

	async def execute(
		self,
		func: Callable,
		*args,
		timeout: int = 3600,
		**kwargs
	) -> Any:
		"""
		执行单个任务（异步等待）

		Args:
			func: 要执行的函数
			*args: 位置参数
			timeout: 任务超时（秒）
			**kwargs: 关键字参数

		Returns:
			函数执行结果
		"""
		logger.debug(f"提交RQ任务: {func.__name__}")

		# 提交到RQ队列
		job = self.queue.enqueue(
			func,
			*args,
			timeout=timeout,
			**kwargs
		)

		# 异步等待完成
		while not job.is_finished and not job.is_failed:
			await asyncio.sleep(0.5)
			job.refresh()

		if job.is_failed:
			self._failed_tasks += 1
			logger.error(f"RQ任务失败: {job.exc_info}")
			raise Exception(f"RQ任务失败 (job_id={job.id}): {job.exc_info}")

		self._completed_tasks += 1
		logger.debug(f"RQ任务完成: {func.__name__}")
		return job.result

	async def execute_batch(
		self,
		tasks: List[tuple],
		return_exceptions: bool = False,
		timeout: int = 3600
	) -> List[Any]:
		"""
		批量执行任务

		Args:
			tasks: 任务列表，每个任务为 (func, args, kwargs) 元组
			return_exceptions: 是否返回异常而不是抛出
			timeout: 任务超时（秒）

		Returns:
			结果列表
		"""
		logger.info(f"批量提交 {len(tasks)} 个RQ任务...")
		start_time = datetime.now()

		# 提交所有任务
		jobs = []
		for func, args, kwargs in tasks:
			job = self.queue.enqueue(
				func,
				*args,
				timeout=timeout,
				**kwargs
			)
			jobs.append(job)

		# 等待所有任务完成
		results = []
		for job in jobs:
			while not job.is_finished and not job.is_failed:
				await asyncio.sleep(0.5)
				job.refresh()

			if job.is_failed:
				self._failed_tasks += 1
				if return_exceptions:
					results.append(Exception(job.exc_info))
				else:
					raise Exception(f"RQ任务失败 (job_id={job.id}): {job.exc_info}")
			else:
				self._completed_tasks += 1
				results.append(job.result)

		duration = (datetime.now() - start_time).total_seconds()
		logger.info(f"批量执行完成: {len(tasks)}任务, 耗时{duration:.2f}s")

		return results

	async def map(
		self,
		func: Callable,
		items: List[Any],
		timeout: int = 3600,
		**common_kwargs
	) -> List[Any]:
		"""
		将函数映射到多个输入

		Args:
			func: 函数
			items: 输入列表
			timeout: 超时
			**common_kwargs: 公共关键字参数

		Returns:
			结果列表
		"""
		logger.info(f"映射执行 {len(items)} 个项目...")

		tasks = [
			(func, (item,), common_kwargs)
			for item in items
		]

		return await self.execute_batch(tasks, timeout=timeout)

	def get_stats(self) -> Dict[str, Any]:
		"""
		获取执行统计信息

		Returns:
			统计字典
		"""
		# 获取队列状态
		queued_count = len(self.queue)
		started_count = self.queue.started_job_registry.count
		finished_count = self.queue.finished_job_registry.count
		failed_count = self.queue.failed_job_registry.count

		return {
			"max_workers": self.max_workers,
			"queued_jobs": queued_count,
			"started_jobs": started_count,
			"completed_tasks": self._completed_tasks,
			"failed_tasks": self._failed_tasks,
			"finished_jobs": finished_count,
			"failed_jobs": failed_count,
			"success_rate": f"{(self._completed_tasks / (self._completed_tasks + self._failed_tasks) * 100):.2f}%" if (self._completed_tasks + self._failed_tasks) > 0 else "N/A",
			"backend": "rq"
		}

	def reset_stats(self) -> None:
		"""重置统计信息"""
		self._completed_tasks = 0
		self._failed_tasks = 0
		logger.info("统计信息已重置")

	def get_job_status(self, job_id: str) -> Optional[Dict[str, Any]]:
		"""
		获取任务状态

		Args:
			job_id: 任务ID

		Returns:
			任务状态字典
		"""
		try:
			job = Job.fetch(job_id, connection=self.redis_conn)
			return {
				"job_id": job.id,
				"status": job.get_status(),
				"created_at": job.created_at.isoformat() if job.created_at else None,
				"started_at": job.started_at.isoformat() if job.started_at else None,
				"ended_at": job.ended_at.isoformat() if job.ended_at else None,
				"result": job.result if job.is_finished else None,
				"exc_info": job.exc_info if job.is_failed else None
			}
		except Exception as e:
			logger.error(f"获取任务状态失败: {e}")
			return None

