# -*- coding: utf-8 -*-
"""
工作流模板解析器
负责解析占位符并替换为实际参数值
"""

import re
import copy
from typing import Dict, Any, List, Optional

from ..models.workflow_models import WorkflowTemplate
from ..utils import get_logger

logger = get_logger(__name__)


class TemplateParser:
	"""模板解析器"""
	
	# 占位符正则表达式: %param_name% 或 %param_name|default_value%
	PLACEHOLDER_PATTERN = re.compile(r'%([\w]+)(?:\|([^%]+))?%')
	
	def parse(
		self,
		template: WorkflowTemplate,
		params: Dict[str, Any]
	) -> Dict[str, Any]:
		"""
		解析工作流模板，返回可执行的JSON
		
		Args:
			template: 工作流模板
			params: 输入参数
			
		Returns:
			解析后的工作流JSON
			
		Raises:
			ValueError: 缺少必需参数
		"""
		# 验证必需参数
		missing_params = self.validate_params(template, params)
		if missing_params:
			raise ValueError(f"缺少必需参数: {', '.join(missing_params)}")
		
		# 深拷贝模板JSON（避免修改原始数据）
		workflow_json = copy.deepcopy(template.json_data)
		
		# 合并参数（用户参数 + 默认参数）
		full_params = dict(template.optional_params)
		full_params.update(params)
		
		# 递归替换占位符
		parsed_workflow = self._replace_placeholders(
			workflow_json,
			full_params,
			template.optional_params
		)
		
		logger.debug(f"模板解析完成: {template.name}")
		return parsed_workflow
	
	def validate_params(
		self,
		template: WorkflowTemplate,
		params: Dict[str, Any]
	) -> List[str]:
		"""
		验证参数，返回缺失的必需参数列表
		
		Args:
			template: 工作流模板
			params: 输入参数
			
		Returns:
			缺失的参数名称列表
		"""
		missing = []
		for required_param in template.required_params:
			if required_param not in params:
				missing.append(required_param)
		return missing
	
	def extract_placeholders(self, workflow_json: Dict) -> List[str]:
		"""
		提取JSON中的所有占位符
		
		Args:
			workflow_json: 工作流JSON
			
		Returns:
			占位符列表
		"""
		placeholders = set()
		
		def _traverse(obj):
			if isinstance(obj, dict):
				for value in obj.values():
					_traverse(value)
			elif isinstance(obj, list):
				for item in obj:
					_traverse(item)
			elif isinstance(obj, str):
				matches = self.PLACEHOLDER_PATTERN.findall(obj)
				for match in matches:
					placeholders.add(match[0])
		
		_traverse(workflow_json)
		return sorted(list(placeholders))
	
	def _replace_placeholders(
		self,
		obj: Any,
		params: Dict[str, Any],
		defaults: Dict[str, Any]
	) -> Any:
		"""
		递归替换占位符
		
		Args:
			obj: 要处理的对象
			params: 参数字典
			defaults: 默认值字典
			
		Returns:
			替换后的对象
		"""
		if isinstance(obj, str):
			return self._replace_string_placeholders(obj, params, defaults)
		
		elif isinstance(obj, dict):
			return {
				key: self._replace_placeholders(value, params, defaults)
				for key, value in obj.items()
			}
		
		elif isinstance(obj, list):
			return [
				self._replace_placeholders(item, params, defaults)
				for item in obj
			]
		
		return obj
	
	def _replace_string_placeholders(
		self,
		text: str,
		params: Dict[str, Any],
		defaults: Dict[str, Any]
	) -> Any:
		"""
		替换字符串中的占位符
		
		Args:
			text: 原始字符串
			params: 参数字典
			defaults: 默认值字典
			
		Returns:
			替换后的值（可能是字符串或其他类型）
		"""
		def replace_match(match):
			param_name = match.group(1)
			default_value = match.group(2)
			
			# 优先级: 用户提供 > 模板默认 > 占位符默认
			if param_name in params:
				value = params[param_name]
			elif param_name in defaults:
				value = defaults[param_name]
			elif default_value is not None:
				value = default_value
			else:
				raise ValueError(f"缺少参数: {param_name}")
			
			return str(value)
		
		# 检查是否是纯占位符（整个字符串就是一个占位符）
		if self.PLACEHOLDER_PATTERN.fullmatch(text):
			match = self.PLACEHOLDER_PATTERN.match(text)
			param_name = match.group(1)
			default_value = match.group(2)
			
			if param_name in params:
				value = params[param_name]
			elif param_name in defaults:
				value = defaults[param_name]
			elif default_value is not None:
				value = self._convert_type(default_value)
			else:
				raise ValueError(f"缺少参数: {param_name}")
			
			# 返回原始类型（不转换为字符串）
			return value
		
		# 字符串中包含多个占位符，进行替换
		return self.PLACEHOLDER_PATTERN.sub(replace_match, text)
	
	def _convert_type(self, value: str) -> Any:
		"""
		智能类型转换
		
		Args:
			value: 字符串值
			
		Returns:
			转换后的值
		"""
		# 布尔值
		if value.lower() in ['true', 'false']:
			return value.lower() == 'true'
		
		# None
		if value.lower() == 'none' or value.lower() == 'null':
			return None
		
		# 整数
		if '.' not in value:
			try:
				return int(value)
			except ValueError:
				pass
		
		# 浮点数
		try:
			return float(value)
		except ValueError:
			pass
		
		# 字符串
		return value
	
	def inject_image(
		self,
		workflow: Dict,
		node_id: str,
		image_path: str
	) -> Dict:
		"""
		注入图片到指定节点
		
		Args:
			workflow: 工作流JSON
			node_id: 节点ID
			image_path: 图片路径
			
		Returns:
			修改后的工作流
		"""
		if node_id in workflow:
			if "inputs" in workflow[node_id]:
				workflow[node_id]["inputs"]["image"] = image_path
				logger.debug(f"已注入图片到节点 {node_id}: {image_path}")
		else:
			logger.warning(f"节点 {node_id} 不存在")
		
		return workflow
