# -*- coding: utf-8 -*-
"""
WorkflowManager 单元测试
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from backend.comfyui.workflow_manager import WorkflowManager
from backend.comfyui.template_parser import TemplateParser
from backend.models.workflow_models import WorkflowType


class TestWorkflowManager:
	"""WorkflowManager 测试类"""
	
	def test_load_workflows(self):
		"""测试加载工作流"""
		manager = WorkflowManager("data/workflow")
		
		# 验证加载了工作流
		assert len(manager.workflows) > 0
		print(f"✅ 已加载 {len(manager.workflows)} 个工作流")
		
		# 验证每个工作流类型正确
		for name, template in manager.workflows.items():
			assert template.workflow_type in WorkflowType
			print(f" - {name}: {template.workflow_type.value}")
	
	def test_get_workflow(self):
		"""测试获取指定工作流"""
		manager = WorkflowManager("data/workflow")
		
		# 获取基础生成工作流
		template = manager.get_workflow("flux1+auto_lora_api")
		assert template is not None
		assert template.workflow_type == WorkflowType.BASE
		assert "prompt" in template.required_params
		print(f"✅ 基础工作流加载成功")
		print(f" 必需参数: {template.required_params}")
		print(f" 可选参数: {list(template.optional_params.keys())}")
	
	def test_get_workflow_params(self):
		"""测试获取工作流参数定义"""
		manager = WorkflowManager("data/workflow")
		params = manager.get_workflow_params("flux1+auto_lora_api")
		
		assert params is not None
		assert "prompt" in params
		assert params["prompt"].required == True
		
		if "width" in params:
			assert params["width"].required == False
			assert params["width"].default == 512
		
		print("✅ 参数定义获取成功")
		for name, info in params.items():
			print(f" {name}: {info.param_type} (必需: {info.required})")
	
	def test_list_workflows(self):
		"""测试列出所有工作流"""
		manager = WorkflowManager("data/workflow")
		workflows = manager.list_workflows()
		
		assert len(workflows) > 0
		assert isinstance(workflows[0], dict)
		assert "name" in workflows[0]
		assert "type" in workflows[0]
		
		print("✅ 工作流列表:")
		for wf in workflows:
			print(f" - {wf['name']} ({wf['type']})")
			print(f" 用途: {', '.join(wf['use_cases'])}")


class TestTemplateParser:
	"""TemplateParser 测试类"""
	
	def test_parse_simple_placeholder(self):
		"""测试简单占位符解析"""
		parser = TemplateParser()
		manager = WorkflowManager("data/workflow")
		
		template = manager.get_workflow("flux1+auto_lora_api")
		assert template is not None
		
		# 提供必需参数
		params = {"prompt": "test prompt"}
		
		# 解析
		parsed = parser.parse(template, params)
		
		# 验证prompt已替换
		assert parsed is not None
		print("✅ 简单占位符解析成功")
	
	def test_parse_with_defaults(self):
		"""测试带默认值的解析"""
		parser = TemplateParser()
		manager = WorkflowManager("data/workflow")
		
		template = manager.get_workflow("flux1+auto_lora_api")
		params = {"prompt": "test"} # 不提供width/height
		
		parsed = parser.parse(template, params)
		
		# 应该使用默认值
		assert parsed is not None
		print("✅ 默认值处理成功")
	
	def test_validate_params(self):
		"""测试参数验证"""
		parser = TemplateParser()
		manager = WorkflowManager("data/workflow")
		
		template = manager.get_workflow("flux1+auto_lora_api")
		
		# 缺少必需参数
		missing = parser.validate_params(template, {})
		assert "prompt" in missing
		
		# 提供必需参数
		missing = parser.validate_params(template, {"prompt": "test"})
		assert len(missing) == 0
		
		print("✅ 参数验证成功")
	
	def test_type_conversion(self):
		"""测试类型转换"""
		parser = TemplateParser()
		
		# 整数
		assert parser._convert_type("123") == 123
		
		# 浮点数
		assert parser._convert_type("3.14") == 3.14
		
		# 布尔值
		assert parser._convert_type("true") == True
		assert parser._convert_type("false") == False
		
		# 字符串
		assert parser._convert_type("hello") == "hello"
		
		print("✅ 类型转换成功")


if __name__ == "__main__":
	print("\n" + "="*60)
	print("测试 WorkflowManager")
	print("="*60 + "\n")
	
	test_wm = TestWorkflowManager()
	test_wm.test_load_workflows()
	print()
	test_wm.test_get_workflow()
	print()
	test_wm.test_get_workflow_params()
	print()
	test_wm.test_list_workflows()
	
	print("\n" + "="*60)
	print("测试 TemplateParser")
	print("="*60 + "\n")
	
	test_tp = TestTemplateParser()
	test_tp.test_parse_simple_placeholder()
	print()
	test_tp.test_parse_with_defaults()
	print()
	test_tp.test_validate_params()
	print()
	test_tp.test_type_conversion()
	
	print("\n" + "="*60)
	print("✅ 所有测试通过！")
	print("="*60)
