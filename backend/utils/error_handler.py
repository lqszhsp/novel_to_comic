#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
统一错误处理器
提供友好的错误消息和异常分类
"""
from typing import Optional, Dict, Any, Type
from datetime import datetime
import traceback

from . import get_logger

logger = get_logger(__name__)


class ErrorCategory:
	"""错误分类"""
	VALIDATION = "validation" # 参数验证错误
	RESOURCE_NOT_FOUND = "resource_not_found" # 资源不存在
	PERMISSION_DENIED = "permission_denied" # 权限不足
	EXTERNAL_SERVICE = "external_service" # 外部服务错误（ComfyUI等）
	INTERNAL = "internal" # 内部错误
	TIMEOUT = "timeout" # 超时
	NETWORK = "network" # 网络错误


class ApplicationError(Exception):
	"""应用级异常基类"""

	def __init__(
		self,
		message: str,
		category: str = ErrorCategory.INTERNAL,
		details: Optional[Dict[str, Any]] = None,
		original_error: Optional[Exception] = None
	):
		super().__init__(message)
		self.message = message
		self.category = category
		self.details = details or {}
		self.original_error = original_error
		self.timestamp = datetime.now()

	def to_dict(self) -> Dict[str, Any]:
		"""转换为字典格式"""
		result = {
			"error": True,
			"message": self.message,
			"category": self.category,
			"timestamp": self.timestamp.isoformat()
		}

		if self.details:
			result["details"] = self.details

		if self.original_error:
			result["original_error"] = str(self.original_error)

		return result


class ValidationError(ApplicationError):
	"""参数验证错误"""

	def __init__(self, message: str, field: Optional[str] = None, **kwargs):
		details = kwargs.pop("details", {})
		if field:
			details["field"] = field
		super().__init__(
			message,
			category=ErrorCategory.VALIDATION,
			details=details,
			**kwargs
		)


class ResourceNotFoundError(ApplicationError):
	"""资源不存在错误"""

	def __init__(self, resource_type: str, resource_id: str, **kwargs):
		message = f"{resource_type} 不存在: {resource_id}"
		details = kwargs.pop("details", {})
		details.update({
			"resource_type": resource_type,
			"resource_id": resource_id
		})
		super().__init__(
			message,
			category=ErrorCategory.RESOURCE_NOT_FOUND,
			details=details,
			**kwargs
		)


class ExternalServiceError(ApplicationError):
	"""外部服务错误"""

	def __init__(self, service_name: str, message: str, **kwargs):
		full_message = f"{service_name} 错误: {message}"
		details = kwargs.pop("details", {})
		details["service"] = service_name
		super().__init__(
			full_message,
			category=ErrorCategory.EXTERNAL_SERVICE,
			details=details,
			**kwargs
		)


class TimeoutError(ApplicationError):
	"""超时错误"""

	def __init__(self, operation: str, timeout_seconds: float, **kwargs):
		message = f"{operation} 超时 (>{timeout_seconds}s)"
		details = kwargs.pop("details", {})
		details.update({
			"operation": operation,
			"timeout_seconds": timeout_seconds
		})
		super().__init__(
			message,
			category=ErrorCategory.TIMEOUT,
			details=details,
			**kwargs
		)


class ErrorHandler:
	"""统一错误处理器"""

	@staticmethod
	def handle_error(
		error: Exception,
		context: Optional[Dict[str, Any]] = None
	) -> Dict[str, Any]:
		"""
		处理异常并返回友好的错误响应

		Args:
			error: 异常对象
			context: 上下文信息

		Returns:
			错误响应字典
		"""
		# 如果是应用级异常，直接返回
		if isinstance(error, ApplicationError):
			logger.error(f"应用错误: {error.message}", exc_info=True)
			return error.to_dict()

		# 其他异常，包装为内部错误
		logger.error(f"未捕获的异常: {error}", exc_info=True)

		app_error = ApplicationError(
			message="内部服务器错误",
			category=ErrorCategory.INTERNAL,
			details={
				"type": type(error).__name__,
				"traceback": traceback.format_exc()
			},
			original_error=error
		)

		if context:
			app_error.details.update(context)

		return app_error.to_dict()

	@staticmethod
	def get_user_friendly_message(error: Exception) -> str:
		"""
		获取用户友好的错误消息

		Args:
			error: 异常对象

		Returns:
			友好的错误消息
		"""
		if isinstance(error, ApplicationError):
			return error.message

		# 常见异常的友好提示
		error_messages = {
			FileNotFoundError: "文件未找到",
			PermissionError: "权限不足",
			ValueError: "参数值错误",
			KeyError: "缺少必需的参数",
			TypeError: "参数类型错误",
			ConnectionError: "网络连接失败",
		}

		for exc_type, message in error_messages.items():
			if isinstance(error, exc_type):
				return f"{message}: {str(error)}"

		return "操作失败，请稍后重试"

	@staticmethod
	def classify_error(error: Exception) -> str:
		"""
		分类异常

		Args:
			error: 异常对象

		Returns:
			错误类别
		"""
		if isinstance(error, ApplicationError):
			return error.category

		# 根据异常类型自动分类
		if isinstance(error, (FileNotFoundError, KeyError)):
			return ErrorCategory.RESOURCE_NOT_FOUND
		elif isinstance(error, PermissionError):
			return ErrorCategory.PERMISSION_DENIED
		elif isinstance(error, (ValueError, TypeError)):
			return ErrorCategory.VALIDATION
		elif isinstance(error, (ConnectionError, OSError)):
			return ErrorCategory.NETWORK
		else:
			return ErrorCategory.INTERNAL

