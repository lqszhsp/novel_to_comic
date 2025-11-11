# -*- coding: utf-8 -*-
"""
工作流相关数据模型
"""

from enum import Enum
from dataclasses import dataclass
from typing import Dict, List, Any, Optional


class WorkflowType(str, Enum):
	"""工作流类型枚举"""
	BASE = "base" # 基础素材生成
	SINGLE_REFERENCE = "single_ref" # 单图引导生成
	MULTI_REFERENCE = "multi_ref" # 多图合成


@dataclass
class ParamInfo:
	"""参数详细信息"""
	name: str
	"""参数名称"""
	
	param_type: str
	"""参数类型：string, int, float, bool, image"""
	
	required: bool
	"""是否必需"""
	
	default: Any = None
	"""默认值（可选参数才有）"""
	
	description: str = ""
	"""参数描述"""
	
	constraints: Optional[Dict[str, Any]] = None
	"""参数约束，如 {'min': 1, 'max': 2048}"""


@dataclass
class WorkflowTemplate:
	"""工作流模板数据结构"""
	
	name: str
	"""工作流名称（如 'flux1+auto_lora_api'）"""
	
	file_path: str
	"""JSON文件路径"""
	
	workflow_type: WorkflowType
	"""工作流类型"""
	
	json_data: Dict
	"""原始JSON数据（ComfyUI工作流）"""
	
	required_params: List[str]
	"""必需参数列表，如 ['prompt', 'image1']"""
	
	optional_params: Dict[str, Any]
	"""可选参数及默认值，如 {'width': 512, 'height': 512}"""
	
	placeholders: List[str]
	"""占位符列表，如 ['prompt', 'width', 'lora_tags']"""
	
	description: str = ""
	"""工作流描述"""
	
	use_cases: Optional[List[str]] = None
	"""使用场景列表"""
	
	def __post_init__(self):
		if self.use_cases is None:
			self.use_cases = []
