"""工具模块"""

import logging
import sys
import os
import time
from pathlib import Path
from logging.handlers import RotatingFileHandler
from typing import Any, Dict, Optional

from .config_loader import config, ConfigLoader
from .file_lock import FileLock, file_lock

_loggers = {}


def get_logger(name: str = "app") -> logging.Logger:
    """获取已配置的 logger 实例（单例模式）"""
    if name in _loggers:
        return _loggers[name]

    logger = logging.getLogger(name)
    
    # 检查环境变量，如果DEBUG_GENERATION=1则设置为DEBUG级别
    debug_mode = os.getenv("DEBUG_GENERATION", "0") in ("1", "true", "True", "TRUE")
    logger.setLevel(logging.DEBUG if debug_mode else logging.INFO)

    if not logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )

        log_file = Path("logs") / "app.log"
        log_file.parent.mkdir(parents=True, exist_ok=True)

        fh = RotatingFileHandler(
            str(log_file), maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
        )
        fh.setFormatter(formatter)
        logger.addHandler(fh)

        ch = logging.StreamHandler(sys.stdout)
        ch.setFormatter(formatter)
        logger.addHandler(ch)

    _loggers[name] = logger
    return logger


def is_debug_generation() -> bool:
    """检查是否启用生成调试模式"""
    return os.getenv("DEBUG_GENERATION", "0") in ("1", "true", "True", "TRUE")


def debug_log(logger: logging.Logger, step: str, data: Optional[Dict[str, Any]] = None, **kwargs):
    """
    统一的debug日志输出函数
    
    Args:
        logger: logger实例
        step: 步骤名称
        data: 要记录的数据字典
        **kwargs: 额外的键值对
    """
    if not is_debug_generation():
        return
    
    # 合并所有数据
    log_data = {}
    if data:
        log_data.update(data)
    if kwargs:
        log_data.update(kwargs)
    
    # 格式化输出
    if log_data:
        # 限制长字符串的输出长度
        formatted_data = {}
        for k, v in log_data.items():
            if isinstance(v, str) and len(v) > 200:
                formatted_data[k] = v[:200] + "...(truncated)"
            elif isinstance(v, (dict, list)) and len(str(v)) > 500:
                formatted_data[k] = str(v)[:500] + "...(truncated)"
            else:
                formatted_data[k] = v
        logger.debug(f"[DEBUG_GEN] {step} | Data: {formatted_data}")
    else:
        logger.debug(f"[DEBUG_GEN] {step}")


def debug_timer(logger: logging.Logger, step: str):
    """
    创建计时器上下文管理器，用于测量代码执行时间
    
    Usage:
        with debug_timer(logger, "生成图片"):
            # 执行代码
    """
    class Timer:
        def __init__(self, logger, step):
            self.logger = logger
            self.step = step
            self.start_time = None
        
        def __enter__(self):
            if is_debug_generation():
                self.start_time = time.time()
                logger.debug(f"[DEBUG_GEN] ⏱️ START: {self.step}")
            return self
        
        def __exit__(self, exc_type, exc_val, exc_tb):
            if is_debug_generation() and self.start_time:
                elapsed = time.time() - self.start_time
                status = "✅" if exc_type is None else "❌"
                logger.debug(f"[DEBUG_GEN] ⏱️ END: {self.step} | {status} | 耗时: {elapsed:.3f}秒")
            return False
    
    return Timer(logger, step)


__all__ = ["get_logger", "config", "ConfigLoader", "FileLock", "file_lock", 
           "is_debug_generation", "debug_log", "debug_timer", "safe_enum_value"]

# ============================================================
# 枚举值安全转换工具
# ============================================================

from enum import Enum
from typing import Any


def safe_enum_value(value: Any) -> str:
    """
    安全地将枚举类型或字符串转换为字符串值

    Args:
        value: 枚举实例、字符串或其他类型

    Returns:
        对应的字符串值

    Examples:
        >>> safe_enum_value(AssetType.CHARACTER)
        'character'
        >>> safe_enum_value('character')
        'character'
    """
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, str):
        return value
    return str(value)
