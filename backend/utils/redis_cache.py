#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Redis素材缓存系统
基于Redis的分布式缓存，支持跨进程共享
"""
from typing import Optional, Dict, Any
from datetime import timedelta
import json
import pickle

try:
	from redis import Redis
except ImportError:
	Redis = None

from ..models.generation_models import Asset
from . import get_logger

logger = get_logger(__name__)


class RedisAssetCache:
	"""Redis素材缓存（分布式）"""

	def __init__(
		self,
		redis_url: str = "redis://localhost:6379/1",
		ttl_seconds: int = 7200,
		key_prefix: str = "asset_cache:"
	):
		"""
		初始化Redis缓存

		Args:
			redis_url: Redis连接URL
			ttl_seconds: 缓存过期时间（秒）
			key_prefix: 缓存键前缀
		"""
		if Redis is None:
			raise ImportError("需要安装redis: pip install redis")

		self.redis_client = Redis.from_url(redis_url, decode_responses=False)
		self.ttl = timedelta(seconds=ttl_seconds)
		self.key_prefix = key_prefix
		self._stats_key = f"{key_prefix}stats"

		# 初始化统计
		if not self.redis_client.exists(self._stats_key):
			self.redis_client.hset(
				self._stats_key,
				mapping={"hits": 0, "misses": 0}
			)

		logger.info(f"Redis素材缓存初始化: {redis_url}, ttl={ttl_seconds}s")

	def _make_key(self, key: str) -> str:
		"""生成完整的Redis键"""
		return f"{self.key_prefix}{key}"

	def get(self, key: str) -> Optional[Asset]:
		"""
		获取缓存的素材

		Args:
			key: 缓存键（asset_id）

		Returns:
			素材对象或None
		"""
		redis_key = self._make_key(key)
		data = self.redis_client.get(redis_key)

		if data is None:
			self.redis_client.hincrby(self._stats_key, "misses", 1)
			logger.debug(f"缓存未命中: {key}")
			return None

		# 命中
		self.redis_client.hincrby(self._stats_key, "hits", 1)
		logger.debug(f"缓存命中: {key}")

		try:
			asset = pickle.loads(data)
			return asset
		except Exception as e:
			logger.error(f"缓存反序列化失败: {e}")
			return None

	def put(self, key: str, asset: Asset) -> None:
		"""
		添加素材到缓存

		Args:
			key: 缓存键
			asset: 素材对象
		"""
		redis_key = self._make_key(key)

		try:
			data = pickle.dumps(asset)
			self.redis_client.setex(
				redis_key,
				int(self.ttl.total_seconds()),
				data
			)
			logger.debug(f"缓存添加: {key}")
		except Exception as e:
			logger.error(f"缓存序列化失败: {e}")

	def remove(self, key: str) -> bool:
		"""
		移除缓存项

		Args:
			key: 缓存键

		Returns:
			是否成功移除
		"""
		redis_key = self._make_key(key)
		result = self.redis_client.delete(redis_key)
		if result:
			logger.debug(f"缓存移除: {key}")
		return bool(result)

	def clear(self) -> None:
		"""清空缓存"""
		pattern = f"{self.key_prefix}*"
		keys = self.redis_client.keys(pattern)
		if keys:
			self.redis_client.delete(*keys)
		logger.info(f"缓存已清空: {len(keys)}个键")

		# 重置统计
		self.redis_client.hset(
			self._stats_key,
			mapping={"hits": 0, "misses": 0}
		)

	def get_stats(self) -> Dict[str, Any]:
		"""
		获取缓存统计信息

		Returns:
			统计字典
		"""
		stats_data = self.redis_client.hgetall(self._stats_key)
		hits = int(stats_data.get(b"hits", 0))
		misses = int(stats_data.get(b"misses", 0))
		total = hits + misses
		hit_rate = (hits / total * 100) if total > 0 else 0

		# 获取当前缓存大小
		pattern = f"{self.key_prefix}*"
		size = len(self.redis_client.keys(pattern)) - 1 # 减去stats键

		return {
			"size": size,
			"hits": hits,
			"misses": misses,
			"hit_rate": f"{hit_rate:.2f}%",
			"ttl_seconds": self.ttl.total_seconds(),
			"backend": "redis"
		}

	def preload(self, assets: list) -> None:
		"""
		预加载素材列表

		Args:
			assets: 素材列表
		"""
		logger.info(f"预加载 {len(assets)} 个素材到Redis...")
		for asset in assets:
			self.put(asset.asset_id, asset)
		logger.info("预加载完成")


# 全局单例缓存实例
_global_redis_cache: Optional[RedisAssetCache] = None


def get_global_redis_cache(
	redis_url: str = "redis://localhost:6379/1"
) -> RedisAssetCache:
	"""获取全局Redis缓存实例"""
	global _global_redis_cache
	if _global_redis_cache is None:
		_global_redis_cache = RedisAssetCache(redis_url=redis_url)
	return _global_redis_cache

