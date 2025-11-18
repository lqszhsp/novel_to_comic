# -*- coding: utf-8 -*-
"""
LLM调用缓存系统
支持内存LRU缓存和Redis缓存，减少重复LLM调用

版本: v1.0
创建时间: 2025-11-15
"""
import hashlib
import json
from typing import Optional, Dict, Any
from functools import lru_cache
import logging

try:
    from redis import Redis
    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    Redis = None

from . import get_logger
from .config_loader import config

logger = get_logger(__name__)


class MemoryLLMCache:
    """内存LRU缓存（简单快速）"""
    
    def __init__(self, max_size: int = 1000):
        """
        初始化内存缓存
        
        Args:
            max_size: 最大缓存项数
        """
        self.cache: Dict[str, Any] = {}
        self.max_size = max_size
        self.hits = 0
        self.misses = 0
        logger.info(f"内存LLM缓存初始化: max_size={max_size}")
    
    def _get_cache_key(self, prompt: str, text: str, system_prompt: Optional[str] = None) -> str:
        """生成缓存键"""
        # 只使用前500字符生成键（避免键过长）
        content = f"{prompt[:500]}:{text[:500]}:{system_prompt or ''}"
        return hashlib.md5(content.encode('utf-8')).hexdigest()
    
    def get(self, prompt: str, text: str, system_prompt: Optional[str] = None) -> Optional[Any]:
        """获取缓存"""
        cache_key = self._get_cache_key(prompt, text, system_prompt)
        
        if cache_key in self.cache:
            self.hits += 1
            logger.debug(f"内存缓存命中: {cache_key[:8]}...")
            return self.cache[cache_key]
        
        self.misses += 1
        return None
    
    def set(self, prompt: str, text: str, result: Any, system_prompt: Optional[str] = None) -> None:
        """设置缓存"""
        cache_key = self._get_cache_key(prompt, text, system_prompt)
        
        # 如果超过最大大小，删除最旧的项（简单FIFO）
        if len(self.cache) >= self.max_size:
            # 删除第一个键（FIFO）
            oldest_key = next(iter(self.cache))
            del self.cache[oldest_key]
        
        self.cache[cache_key] = result
        logger.debug(f"内存缓存保存: {cache_key[:8]}...")
    
    def clear(self) -> None:
        """清空缓存"""
        self.cache.clear()
        self.hits = 0
        self.misses = 0
        logger.info("内存缓存已清空")
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        total = self.hits + self.misses
        hit_rate = (self.hits / total * 100) if total > 0 else 0
        
        return {
            "size": len(self.cache),
            "hits": self.hits,
            "misses": self.misses,
            "hit_rate": f"{hit_rate:.2f}%",
            "max_size": self.max_size,
            "backend": "memory"
        }


class RedisLLMCache:
    """Redis缓存（分布式、持久化）"""
    
    def __init__(
        self,
        redis_url: str = "redis://localhost:6379/2",
        ttl_seconds: int = 3600 * 24,  # 24小时
        key_prefix: str = "llm_cache:"
    ):
        """
        初始化Redis缓存
        
        Args:
            redis_url: Redis连接URL
            ttl_seconds: 缓存过期时间（秒）
            key_prefix: 缓存键前缀
        """
        if not REDIS_AVAILABLE:
            raise ImportError("需要安装redis: pip install redis")
        
        self.redis_client = Redis.from_url(redis_url, decode_responses=True)
        self.ttl = ttl_seconds
        self.key_prefix = key_prefix
        self._stats_key = f"{key_prefix}stats"
        
        # 初始化统计
        if not self.redis_client.exists(self._stats_key):
            self.redis_client.hset(
                self._stats_key,
                mapping={"hits": 0, "misses": 0}
            )
        
        logger.info(f"Redis LLM缓存初始化: {redis_url}, ttl={ttl_seconds}s")
    
    def _get_cache_key(self, prompt: str, text: str, system_prompt: Optional[str] = None) -> str:
        """生成缓存键"""
        content = f"{prompt[:500]}:{text[:500]}:{system_prompt or ''}"
        return f"{self.key_prefix}{hashlib.md5(content.encode('utf-8')).hexdigest()}"
    
    def get(self, prompt: str, text: str, system_prompt: Optional[str] = None) -> Optional[Any]:
        """获取缓存"""
        cache_key = self._get_cache_key(prompt, text, system_prompt)
        
        try:
            cached_data = self.redis_client.get(cache_key)
            
            if cached_data is None:
                self.redis_client.hincrby(self._stats_key, "misses", 1)
                logger.debug(f"Redis缓存未命中: {cache_key[:16]}...")
                return None
            
            # 命中
            self.redis_client.hincrby(self._stats_key, "hits", 1)
            logger.debug(f"Redis缓存命中: {cache_key[:16]}...")
            
            # 解析JSON
            return json.loads(cached_data)
            
        except Exception as e:
            logger.error(f"Redis缓存读取失败: {e}")
            return None
    
    def set(self, prompt: str, text: str, result: Any, system_prompt: Optional[str] = None) -> None:
        """设置缓存"""
        cache_key = self._get_cache_key(prompt, text, system_prompt)
        
        try:
            # 序列化为JSON
            data = json.dumps(result, ensure_ascii=False)
            self.redis_client.setex(cache_key, self.ttl, data)
            logger.debug(f"Redis缓存保存: {cache_key[:16]}...")
        except Exception as e:
            logger.error(f"Redis缓存写入失败: {e}")
    
    def clear(self) -> None:
        """清空缓存"""
        pattern = f"{self.key_prefix}*"
        keys = self.redis_client.keys(pattern)
        if keys:
            self.redis_client.delete(*keys)
        logger.info(f"Redis缓存已清空: {len(keys)}个键")
        
        # 重置统计
        self.redis_client.hset(
            self._stats_key,
            mapping={"hits": 0, "misses": 0}
        )
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        try:
            stats_data = self.redis_client.hgetall(self._stats_key)
            hits = int(stats_data.get("hits", 0))
            misses = int(stats_data.get("misses", 0))
            total = hits + misses
            hit_rate = (hits / total * 100) if total > 0 else 0
            
            # 获取当前缓存大小
            pattern = f"{self.key_prefix}*"
            size = len(self.redis_client.keys(pattern)) - 1  # 减去stats键
            
            return {
                "size": size,
                "hits": hits,
                "misses": misses,
                "hit_rate": f"{hit_rate:.2f}%",
                "ttl_seconds": self.ttl,
                "backend": "redis"
            }
        except Exception as e:
            logger.error(f"获取Redis缓存统计失败: {e}")
            return {"error": str(e)}


class HybridLLMCache:
    """混合缓存（内存+Redis，两层缓存）"""
    
    def __init__(
        self,
        memory_max_size: int = 1000,
        redis_url: Optional[str] = None,
        redis_ttl: int = 3600 * 24
    ):
        """
        初始化混合缓存
        
        Args:
            memory_max_size: 内存缓存最大大小
            redis_url: Redis连接URL（None则只使用内存缓存）
            redis_ttl: Redis缓存TTL（秒）
        """
        self.memory_cache = MemoryLLMCache(max_size=memory_max_size)
        
        if redis_url and REDIS_AVAILABLE:
            try:
                self.redis_cache = RedisLLMCache(redis_url=redis_url, ttl_seconds=redis_ttl)
                self.use_redis = True
            except Exception as e:
                logger.warning(f"Redis缓存初始化失败，仅使用内存缓存: {e}")
                self.redis_cache = None
                self.use_redis = False
        else:
            self.redis_cache = None
            self.use_redis = False
        
        logger.info(f"混合LLM缓存初始化: 内存={memory_max_size}, Redis={'启用' if self.use_redis else '禁用'}")
    
    def get(self, prompt: str, text: str, system_prompt: Optional[str] = None) -> Optional[Any]:
        """获取缓存（先查内存，再查Redis）"""
        # 1. 先查内存缓存
        result = self.memory_cache.get(prompt, text, system_prompt)
        if result is not None:
            return result
        
        # 2. 再查Redis缓存
        if self.use_redis:
            result = self.redis_cache.get(prompt, text, system_prompt)
            if result is not None:
                # 回填到内存缓存
                self.memory_cache.set(prompt, text, result, system_prompt)
                return result
        
        return None
    
    def set(self, prompt: str, text: str, result: Any, system_prompt: Optional[str] = None) -> None:
        """设置缓存（同时写入内存和Redis）"""
        # 写入内存缓存
        self.memory_cache.set(prompt, text, result, system_prompt)
        
        # 写入Redis缓存
        if self.use_redis:
            self.redis_cache.set(prompt, text, result, system_prompt)
    
    def clear(self) -> None:
        """清空所有缓存"""
        self.memory_cache.clear()
        if self.use_redis:
            self.redis_cache.clear()
    
    def get_stats(self) -> Dict[str, Any]:
        """获取统计信息"""
        stats = {
            "memory": self.memory_cache.get_stats(),
            "use_redis": self.use_redis
        }
        
        if self.use_redis:
            stats["redis"] = self.redis_cache.get_stats()
        
        return stats


# 全局缓存实例
_global_llm_cache: Optional[HybridLLMCache] = None


def get_llm_cache() -> HybridLLMCache:
    """获取全局LLM缓存实例（单例模式）"""
    global _global_llm_cache
    
    if _global_llm_cache is None:
        # 从配置读取
        memory_max_size = config.get("llm_cache.memory_max_size", 1000)
        redis_url = config.get("llm_cache.redis_url", None)
        redis_ttl = config.get("llm_cache.redis_ttl", 3600 * 24)
        enabled = config.get("llm_cache.enabled", True)
        
        if enabled:
            _global_llm_cache = HybridLLMCache(
                memory_max_size=memory_max_size,
                redis_url=redis_url,
                redis_ttl=redis_ttl
            )
        else:
            # 如果禁用缓存，创建一个空的缓存对象（所有操作都是no-op）
            _global_llm_cache = HybridLLMCache(memory_max_size=0)
            logger.info("LLM缓存已禁用")
    
    return _global_llm_cache

