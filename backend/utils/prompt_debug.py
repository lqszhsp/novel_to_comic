# -*- coding: utf-8 -*-
"""
Prompt生成流程Debug工具

功能：
1. 从config读取debug开关
2. 提供统一的debug日志输出函数
3. 支持不同级别的debug日志（API调用、队列操作、模板选择等）
"""
import logging
import time
from typing import Optional, Dict, Any, Callable
from functools import wraps

from .config_loader import config


def is_prompt_debug_enabled() -> bool:
    """检查是否启用prompt debug"""
    return config.get('prompt_debug.enabled', False)


def should_log_api_calls() -> bool:
    """检查是否记录API调用"""
    if not is_prompt_debug_enabled():
        return False
    return config.get('prompt_debug.log_api_calls', True)


def should_log_queue_operations() -> bool:
    """检查是否记录队列操作"""
    if not is_prompt_debug_enabled():
        return False
    return config.get('prompt_debug.log_queue_operations', True)


def should_log_template_selection() -> bool:
    """检查是否记录模板选择"""
    if not is_prompt_debug_enabled():
        return False
    return config.get('prompt_debug.log_template_selection', True)


def should_log_prompt_generation() -> bool:
    """检查是否记录Prompt生成"""
    if not is_prompt_debug_enabled():
        return False
    return config.get('prompt_debug.log_prompt_generation', True)


def should_log_file_operations() -> bool:
    """检查是否记录文件操作"""
    if not is_prompt_debug_enabled():
        return False
    return config.get('prompt_debug.log_file_operations', True)


def get_log_level() -> int:
    """获取日志级别"""
    level_str = config.get('prompt_debug.log_level', 'DEBUG').upper()
    level_map = {
        'DEBUG': logging.DEBUG,
        'INFO': logging.INFO,
        'WARNING': logging.WARNING,
        'ERROR': logging.ERROR,
    }
    return level_map.get(level_str, logging.DEBUG)


def prompt_debug_log(
    logger: logging.Logger,
    category: str,
    step: str,
    data: Optional[Dict[str, Any]] = None,
    **kwargs
):
    """
    统一的prompt debug日志输出函数
    
    Args:
        logger: logger实例
        category: 日志类别 (api_call, queue_op, template, generation, file_op)
        step: 步骤名称
        data: 要记录的数据字典
        **kwargs: 额外的键值对
    """
    if not is_prompt_debug_enabled():
        return
    
    # 检查该类别是否应该记录
    category_checks = {
        'api_call': should_log_api_calls,
        'queue_op': should_log_queue_operations,
        'template': should_log_template_selection,
        'generation': should_log_prompt_generation,
        'file_op': should_log_file_operations,
    }
    
    check_func = category_checks.get(category)
    if check_func and not check_func():
        return
    
    # 合并所有数据
    log_data = {}
    if data:
        log_data.update(data)
    if kwargs:
        log_data.update(kwargs)
    
    # 格式化输出
    category_emoji = {
        'api_call': '🌐',
        'queue_op': '📬',
        'template': '📋',
        'generation': '🎨',
        'file_op': '📁',
    }
    emoji = category_emoji.get(category, '🔍')
    
    if log_data:
        # 限制长字符串的输出长度
        formatted_data = {}
        for k, v in log_data.items():
            if isinstance(v, str) and len(v) > 300:
                formatted_data[k] = v[:300] + "...(truncated)"
            elif isinstance(v, (dict, list)) and len(str(v)) > 500:
                formatted_data[k] = str(v)[:500] + "...(truncated)"
            else:
                formatted_data[k] = v
        
        logger.log(
            get_log_level(),
            f"{emoji} [PROMPT_DEBUG] [{category.upper()}] {step} | Data: {formatted_data}"
        )
    else:
        logger.log(
            get_log_level(),
            f"{emoji} [PROMPT_DEBUG] [{category.upper()}] {step}"
        )


class PromptDebugTimer:
    """Prompt debug计时器上下文管理器"""
    
    def __init__(self, logger: logging.Logger, category: str, step: str):
        self.logger = logger
        self.category = category
        self.step = step
        self.start_time = None
    
    def __enter__(self):
        if is_prompt_debug_enabled():
            self.start_time = time.time()
            prompt_debug_log(self.logger, self.category, f"⏱️ START: {self.step}")
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        if is_prompt_debug_enabled() and self.start_time:
            elapsed = time.time() - self.start_time
            status = "✅" if exc_type is None else "❌"
            prompt_debug_log(
                self.logger,
                self.category,
                f"⏱️ END: {self.step} | {status} | 耗时: {elapsed:.3f}秒",
                elapsed_seconds=elapsed,
                success=(exc_type is None)
            )
        return False


def prompt_debug_timer(logger: logging.Logger, category: str, step: str):
    """
    创建计时器上下文管理器
    
    Usage:
        with prompt_debug_timer(logger, 'generation', '生成Prompt'):
            # 执行代码
    """
    return PromptDebugTimer(logger, category, step)
