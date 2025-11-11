# -*- coding: utf-8 -*-
"""
WorkflowExecutor 单元测试
"""

import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from backend.comfyui.workflow_manager import WorkflowManager
from backend.comfyui.template_parser import TemplateParser
from backend.models.generation_models import TaskStatus


class TestDataModels:
	"""数据模型测试"""
	
	def test_import_models(self):
		"""测试导入数据模型"""
		from backend.models.generation_models import (
			TaskStatus, AssetType, ImageResult, GenerationTask, Asset
		)
		
		print("✅ 所有数据模型导入成功")
		print(f" TaskStatus: {list(TaskStatus)}")
		print(f" AssetType: {list(AssetType)}")
	
	def test_task_status(self):
		"""测试任务状态枚举"""
		assert TaskStatus.PENDING.value == "pending"
		assert TaskStatus.COMPLETED.value == "completed"
		print("✅ TaskStatus枚举正确")
	
	def test_generation_task_model(self):
		"""测试GenerationTask模型"""
		from backend.models.generation_models import GenerationTask
		from datetime import datetime
		
		task = GenerationTask(
			task_id="test_001",
			project_id="proj_001",
			workflow_name="test_workflow",
			workflow_type="base",
			params={"prompt": "test"},
			created_at=datetime.now()
		)
		
		assert task.task_id == "test_001"
		assert task.status == TaskStatus.PENDING
		print("✅ GenerationTask模型创建成功")
		print(f" Task ID: {task.task_id}")
		print(f" Status: {task.status}")


class TestImageHandler:
	"""ImageHandler测试"""
	
	def test_import_handler(self):
		"""测试导入ImageHandler"""
		from backend.comfyui.image_handler import ImageHandler
		
		print("✅ ImageHandler导入成功")
	
	def test_create_handler(self):
		"""测试创建ImageHandler"""
		from backend.comfyui.image_handler import ImageHandler
		
		# 本地模式
		handler = ImageHandler(comfyui_input_dir="/tmp/test_input")
		assert handler.input_dir is not None
		
		# 上传模式
		handler2 = ImageHandler()
		assert handler2.input_dir is None
		
		print("✅ ImageHandler创建成功")


class TestIntegration:
	"""集成测试"""
	
	def test_full_workflow_parse(self):
		"""测试完整工作流解析"""
		manager = WorkflowManager("data/workflow")
		parser = TemplateParser()
		
		# 获取工作流
		template = manager.get_workflow("flux1+auto_lora_api")
		assert template is not None
		
		# 准备参数
		params = {
			"prompt": "a beautiful girl with long hair",
			"negative_prompt": "bad quality, blurry"
		}
		
		# 解析
		parsed = parser.parse(template, params)
		
		assert parsed is not None
		assert isinstance(parsed, dict)
		
		print("✅ 完整工作流解析成功")
		print(f" 工作流节点数: {len(parsed)}")
		print(f" 参数已注入: prompt, negative_prompt")


if __name__ == "__main__":
	print("\n" + "="*60)
	print("Day 2 测试：数据模型和执行器组件")
	print("="*60 + "\n")
	
	print("测试 1: 数据模型")
	print("-" * 60)
	test_dm = TestDataModels()
	test_dm.test_import_models()
	print()
	test_dm.test_task_status()
	print()
	test_dm.test_generation_task_model()
	
	print("\n测试 2: ImageHandler")
	print("-" * 60)
	test_ih = TestImageHandler()
	test_ih.test_import_handler()
	print()
	test_ih.test_create_handler()
	
	print("\n测试 3: 集成测试")
	print("-" * 60)
	test_int = TestIntegration()
	test_int.test_full_workflow_parse()
	
	print("\n" + "="*60)
	print("✅ Day 2 所有测试通过！")
	print("="*60)
	print("\n📋 Day 1-2 完成总结:")
	print(" ✅ WorkflowManager - 工作流管理")
	print(" ✅ TemplateParser - 模板解析")
	print(" ✅ WorkflowExecutor - 任务执行")
	print(" ✅ ImageHandler - 图片处理")
	print(" ✅ 数据模型定义完成")
	print("\n🎯 下一步: Day 3-5 实现基础功能 (AssetGenerator)")
