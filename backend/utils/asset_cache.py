#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
素材缓存系统
提供LRU缓存、预加载和智能淘汰机制
"""
from typing import Optional, Dict, Any
from collections import OrderedDict
from datetime import datetime, timedelta
import threading
import hashlib

from ..models.generation_models import Asset
from . import get_logger

logger = get_logger(__name__)


class AssetCache:
	"""素材缓存系统（LRU策略）"""

	def __init__(self, max_size: int = 100, ttl_seconds: int = 3600):
		"""
		初始化缓存

		Args:
			max_size: 最大缓存数量
			ttl_seconds: 缓存过期时间（秒）
		"""
		self.max_size = max_size
		self.ttl = timedelta(seconds=ttl_seconds)
		self._cache: OrderedDict[str, Dict[str, Any]] = OrderedDict()
		self._lock = threading.Lock()
		self._hits = 0
		self._misses = 0
		logger.info(f"素材缓存初始化: max_size={max_size}, ttl={ttl_seconds}s")

	def get(self, key: str) -> Optional[Asset]:
		"""
		获取缓存的素材

		Args:
			key: 缓存键（通常是asset_id）

		Returns:
			素材对象或None
		"""
		with self._lock:
			if key not in self._cache:
				self._misses += 1
				return None

			# 检查是否过期
			entry = self._cache[key]
			if datetime.now() - entry["timestamp"] > self.ttl:
				logger.debug(f"缓存过期: {key}")
				del self._cache[key]
				self._misses += 1
				return None

			# 命中：移到最后（LRU）
			self._cache.move_to_end(key)
			self._hits += 1
			logger.debug(f"缓存命中: {key}")
			return entry["asset"]

	def put(self, key: str, asset: Asset) -> None:
		"""
		添加素材到缓存

		Args:
			key: 缓存键
			asset: 素材对象
		"""
		with self._lock:
			# 如果已存在，更新并移到最后
			if key in self._cache:
				self._cache.move_to_end(key)

			# 添加新条目
			self._cache[key] = {
				"asset": asset,
				"timestamp": datetime.now()
			}

			# 超过容量，淘汰最早的
			if len(self._cache) > self.max_size:
				evicted_key = next(iter(self._cache))
				del self._cache[evicted_key]
				logger.debug(f"缓存淘汰: {evicted_key}")

			logger.debug(f"缓存添加: {key}")

	def remove(self, key: str) -> bool:
		"""
		移除缓存项

		Args:
			key: 缓存键

		Returns:
			是否成功移除
		"""
		with self._lock:
			if key in self._cache:
				del self._cache[key]
				logger.debug(f"缓存移除: {key}")
				return True
			return False

	def clear(self) -> None:
		"""清空缓存"""
		with self._lock:
			self._cache.clear()
			self._hits = 0
			self._misses = 0
			logger.info("缓存已清空")

	def get_stats(self) -> Dict[str, Any]:
		"""
		获取缓存统计信息

		Returns:
			统计字典
		"""
		with self._lock:
			total = self._hits + self._misses
			hit_rate = (self._hits / total * 100) if total > 0 else 0

			return {
				"size": len(self._cache),
				"max_size": self.max_size,
				"hits": self._hits,
				"misses": self._misses,
				"hit_rate": f"{hit_rate:.2f}%",
				"ttl_seconds": self.ttl.total_seconds()
			}

	def preload(self, assets: list[Asset]) -> None:
		"""
		预加载素材列表

		Args:
			assets: 素材列表
		"""
		logger.info(f"预加载 {len(assets)} 个素材...")
		for asset in assets:
			self.put(asset.asset_id, asset)
		logger.info("预加载完成")


# 全局单例缓存实例
_global_cache: Optional[AssetCache] = None


def get_global_cache() -> AssetCache:
	"""获取全局缓存实例"""
	global _global_cache
	if _global_cache is None:
		_global_cache = AssetCache(max_size=200, ttl_seconds=7200)
	return _global_cache

