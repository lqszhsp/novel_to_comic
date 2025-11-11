# -*- coding: utf-8 -*-
"""
ComfyUI工作流管理器
负责加载、验证和管理工作流模板
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Optional, Any

from ..models.workflow_models import WorkflowTemplate, WorkflowType, ParamInfo
from ..utils import get_logger

logger = get_logger(__name__)


class WorkflowManager:
	"""工作流管理器"""
	
	def __init__(self, workflow_dir: str):
		"""
		初始化工作流管理器
		
		Args:
			workflow_dir: 工作流JSON文件目录
		"""
		self.workflow_dir = Path(workflow_dir)
		self.workflows: Dict[str, WorkflowTemplate] = {}
		
		# 工作流类型映射
		self.type_mapping = {
			"flux1+auto_lora": WorkflowType.BASE,
			"flux_kontext_dev_basic": WorkflowType.SINGLE_REFERENCE,
			"Flux-Kontext-Multi-Image": WorkflowType.MULTI_REFERENCE
		}
		
		# 加载所有工作流
		self._load_all_workflows()
		
		logger.info(f"工作流管理器初始化完成，已加载 {len(self.workflows)} 个工作流")
	
	def _load_all_workflows(self):
		"""加载目录中的所有工作流"""
		if not self.workflow_dir.exists():
			logger.error(f"工作流目录不存在: {self.workflow_dir}")
			return
		
		# 遍历所有JSON文件
		for json_file in self.workflow_dir.glob("*.json"):
			try:
				self._load_workflow_file(json_file)
			except Exception as e:
				logger.error(f"加载工作流失败 {json_file.name}: {e}")
	
	def _load_workflow_file(self, file_path: Path):
		"""加载单个工作流文件"""
		name = file_path.stem # 文件名（不含扩展名）
		
		# 读取JSON
		with open(file_path, 'r', encoding='utf-8') as f:
			json_data = json.load(f)
		
		# 检测工作流类型
		workflow_type = self._detect_workflow_type(name)
		
		# 提取占位符
		placeholders = self._extract_placeholders(json_data)
		
		# 分类参数
		required_params, optional_params = self._categorize_params(
			workflow_type, placeholders
		)
		
		# 创建模板对象
		template = WorkflowTemplate(
			name=name,
			file_path=str(file_path),
			workflow_type=workflow_type,
			json_data=json_data,
			required_params=required_params,
			optional_params=optional_params,
			placeholders=placeholders,
			description=self._get_description(workflow_type),
			use_cases=self._get_use_cases(workflow_type)
		)
		
		self.workflows[name] = template
		logger.info(f"✅ 已加载工作流: {name} ({workflow_type.value})")
	
	def _detect_workflow_type(self, name: str) -> WorkflowType:
		"""根据文件名检测工作流类型"""
		for pattern, workflow_type in self.type_mapping.items():
			if pattern in name:
				return workflow_type
		
		# 默认返回基础类型
		return WorkflowType.BASE
	
	def _extract_placeholders(self, json_data: Dict) -> List[str]:
		"""
		提取JSON中的所有占位符
		
		占位符格式: %param_name% 或 %param_name|default_value%
		"""
		placeholders = set()
		
		# 正则表达式匹配占位符
		pattern = r'%([\w]+)(?:\|[^%]+)?%'
		
		# 递归遍历JSON
		def _traverse(obj):
			if isinstance(obj, dict):
				for value in obj.values():
					_traverse(value)
			elif isinstance(obj, list):
				for item in obj:
					_traverse(item)
			elif isinstance(obj, str):
				# 查找占位符
				matches = re.findall(pattern, obj)
				for match in matches:
					placeholders.add(match)
		
		_traverse(json_data)
		
		return sorted(list(placeholders))
	
	def _categorize_params(self, workflow_type: WorkflowType, placeholders: List[str]) -> tuple:
		"""
		将参数分类为必需和可选
		
		Returns:
			(required_params, optional_params)
		"""
		# 必需参数定义
		required_map = {
			WorkflowType.BASE: ["prompt"],
			WorkflowType.SINGLE_REFERENCE: ["prompt", "reference_image"],
			WorkflowType.MULTI_REFERENCE: ["prompt", "image1", "image2"]
		}
		
		# 可选参数默认值
		optional_defaults = {
			"width": 512,
			"height": 512,
			"seed": -1,
			"steps": 20,
			"cfg_scale": 7.0,
			"lora_tags": "",
			"strength": 0.8,
			"composition": "blend",
			"image1_weight": 0.6,
			"image2_weight": 0.4,
			"sampler": "euler_a",
			"scheduler": "normal",
			"negative_prompt": ""
		}
		
		required = required_map.get(workflow_type, ["prompt"])
		
		# 分离可选参数
		optional = {}
		for param in placeholders:
			if param not in required and param in optional_defaults:
				optional[param] = optional_defaults[param]
		
		return required, optional
	
	def _get_description(self, workflow_type: WorkflowType) -> str:
		"""获取工作流描述"""
		descriptions = {
			WorkflowType.BASE: "基础素材生成（支持LoRA）",
			WorkflowType.SINGLE_REFERENCE: "基于参考图生成（保持一致性）",
			WorkflowType.MULTI_REFERENCE: "多图合成"
		}
		return descriptions.get(workflow_type, "")
	
	def _get_use_cases(self, workflow_type: WorkflowType) -> List[str]:
		"""获取使用场景"""
		use_cases_map = {
			WorkflowType.BASE: ["角色生成", "物品生成", "场景生成"],
			WorkflowType.SINGLE_REFERENCE: ["角色姿态变化", "角色动作", "场景变化"],
			WorkflowType.MULTI_REFERENCE: ["角色+场景", "角色+物品", "多角色互动"]
		}
		return use_cases_map.get(workflow_type, [])
	
	def get_workflow(self, name: str) -> Optional[WorkflowTemplate]:
		"""
		获取指定工作流模板
		
		Args:
			name: 工作流名称
			
		Returns:
			工作流模板对象，如果不存在则返回None
		"""
		return self.workflows.get(name)
	
	def list_workflows(self) -> List[Dict[str, Any]]:
		"""
		列出所有工作流信息
		
		Returns:
			工作流信息列表
		"""
		workflow_list = []
		
		for name, template in self.workflows.items():
			workflow_list.append({
				"name": name,
				"type": template.workflow_type.value,
				"description": template.description,
				"use_cases": template.use_cases,
				"required_params": template.required_params,
				"optional_params": list(template.optional_params.keys())
			})
		
		return workflow_list
	
	def get_workflow_params(self, name: str) -> Optional[Dict[str, ParamInfo]]:
		"""
		获取工作流参数定义
		
		Args:
			name: 工作流名称
			
		Returns:
			参数定义字典
		"""
		template = self.get_workflow(name)
		if not template:
			return None
		
		params = {}
		
		# 必需参数
		for param_name in template.required_params:
			params[param_name] = ParamInfo(
				name=param_name,
				param_type=self._infer_param_type(param_name),
				required=True,
				description=self._get_param_description(param_name)
			)
		
		# 可选参数
		for param_name, default_value in template.optional_params.items():
			params[param_name] = ParamInfo(
				name=param_name,
				param_type=self._infer_param_type(param_name, default_value),
				required=False,
				default=default_value,
				description=self._get_param_description(param_name),
				constraints=self._get_param_constraints(param_name)
			)
		
		return params
	
	def _infer_param_type(self, param_name: str, value: Any = None) -> str:
		"""推断参数类型"""
		if "image" in param_name:
			return "image"
		
		if value is not None:
			if isinstance(value, bool):
				return "bool"
			elif isinstance(value, int):
				return "int"
			elif isinstance(value, float):
				return "float"
		
		return "string"
	
	def _get_param_description(self, param_name: str) -> str:
		"""获取参数描述"""
		descriptions = {
			"prompt": "详细的生成描述",
			"width": "图像宽度（像素）",
			"height": "图像高度（像素）",
			"seed": "随机种子（-1为随机）",
			"steps": "采样步数",
			"cfg_scale": "CFG强度",
			"lora_tags": "LoRA标签",
			"strength": "参考图影响强度（0-1）",
			"reference_image": "参考图片路径或ID",
			"image1": "第一张图片（主体）",
			"image2": "第二张图片（背景/辅助）",
			"composition": "合成方式",
			"image1_weight": "图1的权重",
			"image2_weight": "图2的权重"
		}
		return descriptions.get(param_name, "")
	
	def _get_param_constraints(self, param_name: str) -> Optional[Dict[str, Any]]:
		"""获取参数约束"""
		constraints_map = {
			"width": {"min": 256, "max": 2048, "step": 64},
			"height": {"min": 256, "max": 2048, "step": 64},
			"steps": {"min": 10, "max": 50, "step": 1},
			"cfg_scale": {"min": 1.0, "max": 20.0, "step": 0.5},
			"strength": {"min": 0.0, "max": 1.0, "step": 0.05},
			"image1_weight": {"min": 0.0, "max": 1.0, "step": 0.05},
			"image2_weight": {"min": 0.0, "max": 1.0, "step": 0.05}
		}
		return constraints_map.get(param_name)
	
	def validate_workflow(self, name: str) -> bool:
		"""
		验证工作流有效性
		
		Args:
			name: 工作流名称
			
		Returns:
			是否有效
		"""
		template = self.get_workflow(name)
		if not template:
			return False
		
		# 检查JSON数据是否为空
		if not template.json_data:
			return False
		
		# 检查是否有必需参数
		if not template.required_params:
			return False
		
		return True
	
	def reload(self):
		"""重新加载所有工作流"""
		logger.info("重新加载工作流...")
		self.workflows.clear()
		self._load_all_workflows()
