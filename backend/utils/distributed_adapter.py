#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
分布式适配器
自动根据配置选择内存版本或Redis版本
统一配置控制：队列模式使用Redis，V2模式使用内存
"""
import os
from typing import Union, Optional

from . import get_logger
from .config_loader import config

logger = get_logger(__name__)

# Redis配置（从config读取，支持环境变量覆盖）
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379")

def _should_use_redis() -> bool:
	"""
	判断是否应该使用Redis
	逻辑：
	1. 队列模式（queue）: 自动启用Redis
	2. V2模式（background_task）: 不使用Redis
	3. 如果配置了use_redis=true/false，可以手动覆盖
	4. 如果配置为空或不存在，默认使用队列模式（queue）
	"""
	# 读取分析模式：如果配置为空或不存在，默认使用队列模式
	analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
	use_redis_config = config.get("analysis.use_redis", "auto")
	
	# 如果手动配置了use_redis，使用配置值
	if use_redis_config != "auto":
		return use_redis_config in [True, "true", "True", 1]
	
	# 自动模式：根据analysis_mode决定
	if analysis_mode == "queue":
		# 队列模式：使用Redis
		return True
	elif analysis_mode == "background_task":
		# V2模式：不使用Redis
		return False
	else:
		# 其他模式：默认不使用Redis
		return False

# 统一控制变量
USE_REDIS = _should_use_redis()


def get_cache():
	"""获取缓存实例（自动选择）"""
	# 如果配置为空或不存在，默认使用队列模式
	analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
	
	if USE_REDIS:
		try:
			from .redis_cache import get_global_redis_cache
			logger.info(f"使用Redis缓存（{analysis_mode}模式）")
			return get_global_redis_cache(redis_url=f"{REDIS_URL}/1")
		except ImportError as e:
			logger.warning(f"Redis缓存不可用，降级到内存缓存: {e}")
		except Exception as e:
			logger.warning(f"Redis连接失败，降级到内存缓存: {e}")

	# 降级到内存缓存
	from .asset_cache import get_global_cache
	logger.info(f"使用内存缓存（{analysis_mode}模式）")
	return get_global_cache()


def get_executor(max_workers: int = 5):
	"""获取执行器实例（自动选择）"""
	# 如果配置为空或不存在，默认使用队列模式
	analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
	
	if USE_REDIS:
		try:
			from .rq_executor import RQExecutor
			logger.info(f"使用RQ分布式执行器（{analysis_mode}模式）")
			return RQExecutor(
				redis_url=f"{REDIS_URL}/0",
				queue_name="asset_generation",
				max_workers=max_workers
			)
		except ImportError as e:
			logger.warning(f"RQ执行器不可用，降级到并发执行器: {e}")
		except Exception as e:
			logger.warning(f"Redis连接失败，降级到并发执行器: {e}")

	# 降级到并发执行器
	from .concurrent_executor import ConcurrentExecutor
	logger.info(f"使用内存并发执行器（{analysis_mode}模式）")
	return ConcurrentExecutor(max_workers=max_workers)


def get_progress_manager():
	"""获取进度管理器实例（自动选择）"""
	# 如果配置为空或不存在，默认使用队列模式
	analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
	
	if USE_REDIS:
		try:
			from .progress_tracker_redis import get_redis_progress_manager
			logger.info(f"使用Redis进度跟踪器（{analysis_mode}模式）")
			return get_redis_progress_manager(redis_url=f"{REDIS_URL}/0")
		except ImportError as e:
			logger.warning(f"Redis进度跟踪器不可用，降级到内存版本: {e}")
		except Exception as e:
			logger.warning(f"Redis连接失败，降级到内存版本: {e}")

	# 降级到内存版本
	from .progress_tracker import ProgressTrackerManager
	logger.info(f"使用内存进度跟踪器（{analysis_mode}模式）")
	return ProgressTrackerManager()


def get_config() -> dict:
	"""获取当前配置"""
	analysis_mode = config.get("analysis.default_analysis_mode", "background_task")
	return {
		"use_redis": USE_REDIS,
		"analysis_mode": analysis_mode,
		"redis_url": REDIS_URL if USE_REDIS else None,
		"cache_backend": "redis" if USE_REDIS else "memory",
		"executor_backend": "rq" if USE_REDIS else "asyncio",
		"progress_backend": "redis" if USE_REDIS else "memory"
	}

