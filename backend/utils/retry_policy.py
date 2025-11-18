#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
重试策略
提供指数退避、自定义条件重试等机制
"""
import asyncio
from typing import Callable, Optional, Type, Tuple
from datetime import datetime
import random

from . import get_logger

logger = get_logger(__name__)


class RetryPolicy:
	"""重试策略（指数退避）"""

	def __init__(
		self,
		max_retries: int = 3,
		base_delay: float = 1.0,
		max_delay: float = 60.0,
		exponential_base: float = 2.0,
		jitter: bool = True
	):
		"""
		初始化重试策略

		Args:
			max_retries: 最大重试次数
			base_delay: 基础延迟（秒）
			max_delay: 最大延迟（秒）
			exponential_base: 指数底数
			jitter: 是否添加随机抖动
		"""
		self.max_retries = max_retries
		self.base_delay = base_delay
		self.max_delay = max_delay
		self.exponential_base = exponential_base
		self.jitter = jitter
		logger.info(f"重试策略初始化: max_retries={max_retries}, base_delay={base_delay}s")

	def calculate_delay(self, attempt: int) -> float:
		"""
		计算延迟时间（指数退避）

		Args:
			attempt: 当前重试次数（从0开始）

		Returns:
			延迟秒数
		"""
		# 指数退避
		delay = min(
			self.base_delay * (self.exponential_base ** attempt),
			self.max_delay
		)

		# 添加随机抖动（避免雷鸣效应）
		if self.jitter:
			delay = delay * (0.5 + random.random())

		return delay

	async def execute_with_retry(
		self,
		func: Callable,
		*args,
		retry_on: Optional[Tuple[Type[Exception], ...]] = None,
		on_retry: Optional[Callable] = None,
		**kwargs
	):
		"""
		执行函数并在失败时重试

		Args:
			func: 要执行的异步函数
			*args: 位置参数
			retry_on: 需要重试的异常类型元组（默认所有异常）
			on_retry: 重试时的回调函数 (attempt, exception, delay)
			**kwargs: 关键字参数

		Returns:
			函数执行结果

		Raises:
			最后一次执行的异常
		"""
		if retry_on is None:
			retry_on = (Exception,)

		last_exception = None

		for attempt in range(self.max_retries + 1):
			try:
				if attempt > 0:
					logger.info(f"重试第 {attempt}/{self.max_retries} 次...")

				result = await func(*args, **kwargs)
				
				if attempt > 0:
					logger.info(f"重试成功！")

				return result

			except retry_on as e:
				last_exception = e

				if attempt < self.max_retries:
					delay = self.calculate_delay(attempt)
					logger.warning(f"执行失败: {e}, 将在 {delay:.2f}s 后重试 ({attempt + 1}/{self.max_retries})")

					# 调用回调
					if on_retry:
						try:
							if asyncio.iscoroutinefunction(on_retry):
								await on_retry(attempt + 1, e, delay)
							else:
								on_retry(attempt + 1, e, delay)
						except Exception as callback_error:
							logger.error(f"重试回调失败: {callback_error}")

					await asyncio.sleep(delay)
				else:
					logger.error(f"达到最大重试次数 ({self.max_retries})，放弃执行")

		# 所有重试都失败，抛出最后一次异常
		if last_exception:
			raise last_exception


# 预定义策略
class RetryPolicies:
	"""常用重试策略集合"""

	@staticmethod
	def quick() -> RetryPolicy:
		"""快速重试（3次，短延迟）"""
		return RetryPolicy(
			max_retries=3,
			base_delay=0.5,
			max_delay=5.0
		)

	@staticmethod
	def standard() -> RetryPolicy:
		"""标准重试（3次，中等延迟）"""
		return RetryPolicy(
			max_retries=3,
			base_delay=1.0,
			max_delay=30.0
		)

	@staticmethod
	def aggressive() -> RetryPolicy:
		"""激进重试（5次，长延迟）"""
		return RetryPolicy(
			max_retries=5,
			base_delay=2.0,
			max_delay=120.0
		)

	@staticmethod
	def conservative() -> RetryPolicy:
		"""保守重试（2次，短延迟）"""
		return RetryPolicy(
			max_retries=2,
			base_delay=1.0,
			max_delay=10.0
		)

