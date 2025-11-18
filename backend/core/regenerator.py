# -*- coding: utf-8 -*-
"""
重生成执行器 - 真实ComfyUI集成版
"""
import asyncio
import logging
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime

from backend.core.task_scheduler import TaskNode
from backend.core.asset_generator import AssetGenerator
from backend.comfyui.workflow_manager import WorkflowManager
from backend.comfyui.template_parser import TemplateParser
from backend.models.workflow_models import WorkflowType

logger = logging.getLogger(__name__)

class Regenerator:
	"""重生成执行器 - 连接审核系统和ComfyUI"""
	
	def __init__(self):
		self.asset_generator = AssetGenerator()
		self.workflow_manager = self.asset_generator.workflow_manager
		self.template_parser = self.asset_generator.template_parser
		self.workflow_executor = self.asset_generator.workflow_executor
		
		logger.info("Regenerator初始化完成")
	
	async def regenerate_panel(
		self,
		project_id: str,
		panel_id: str,
		exclude_tags: List[str],
		original_prompt: Optional[str] = None,
		current_version: int = 1,
		**kwargs
	) -> Dict[str, Any]:
		"""
		重生成分镜（排除指定标签）
		
		Args:
			project_id: 项目ID
			panel_id: 分镜ID
			exclude_tags: 要排除的标签列表
			original_prompt: 原始prompt（可选）
			current_version: 当前版本号
			**kwargs: 其他参数
		
		Returns:
			重生成结果
		"""
		logger.info(
			f"开始重生成: project={project_id}, panel={panel_id}, "
			f"exclude={exclude_tags}, version={current_version}"
		)
		
		try:
			# 1. 生成新版本号
			new_version = current_version + 1
			new_panel_id = f"{panel_id}_v{new_version}"
			
			# 2. 构建修改后的prompt
			modified_prompt = self._modify_prompt(
				original_prompt or kwargs.get('description', ''),
				exclude_tags
			)
			
			logger.info(f"修改后的prompt: {modified_prompt}")
			
			# 3. 选择合适的工作流
			workflow_type = kwargs.get('workflow_type', 'panel_generation')
			
			# 4. 准备工作流参数
			params = {
				'prompt': modified_prompt,
				'negative_prompt': kwargs.get('negative_prompt', 'bad quality, blurry, distorted'),
				'width': kwargs.get('width', 512),
				'height': kwargs.get('height', 512),
				'steps': kwargs.get('steps', 20),
				'cfg_scale': kwargs.get('cfg_scale', 7.0),
				'seed': kwargs.get('seed', -1), # -1 = 随机
			}
			
			# 5. 获取并解析工作流模板
			workflow = self._get_workflow(workflow_type)
			if not workflow:
				# 回退到模拟生成
				logger.warning(f"未找到工作流 {workflow_type}，使用模拟生成")
				return await self._simulate_generation(
					panel_id, new_version, exclude_tags
				)
			
			# 6. 解析工作流模板
			parsed_workflow = self.template_parser.parse(workflow, params)
			
			# 7. 提交到ComfyUI
			task_id = await self.workflow_executor.submit(
				workflow=parsed_workflow,
				params=params,
				project_id=project_id,
				workflow_name=f"regenerate_{panel_id}",
				workflow_type=workflow_type
			)
			
			logger.info(f"已提交ComfyUI任务: {task_id}")
			
			# 8. 等待生成完成
			result = await self.workflow_executor.wait_for_completion(
				task_id,
				timeout=kwargs.get('timeout', 300) # 5分钟超时
			)
			
			# 9. 保存结果
			image_path = self._save_result(
				project_id,
				new_panel_id,
				result
			)
			
			logger.info(f"重生成完成: {new_panel_id}, 图像: {image_path}")
			
			# 10. 返回结果
			return {
				"success": True,
				"new_version": new_version,
				"new_panel_id": new_panel_id,
				"image_path": str(image_path),
				"image_url": f"/static/assets/final/pending/{new_panel_id}.png",
				"excluded_tags": exclude_tags,
				"modified_prompt": modified_prompt,
				"comfyui_task_id": task_id,
				"message": f"成功生成新版本 v{new_version}，排除标签: {', '.join(exclude_tags)}"
			}
			
		except asyncio.TimeoutError:
			logger.error(f"重生成超时: {panel_id}")
			raise
		except Exception as e:
			logger.error(f"重生成失败: {panel_id}, 错误: {e}")
			raise
	
	def _modify_prompt(self, original_prompt: str, exclude_tags: List[str]) -> str:
		"""
		修改prompt，排除指定标签
		
		Args:
			original_prompt: 原始prompt
			exclude_tags: 要排除的标签
			
		Returns:
			修改后的prompt
		"""
		if not exclude_tags:
			return original_prompt
		
		# 简单实现：移除包含排除标签的部分
		modified = original_prompt
		for tag in exclude_tags:
			# 移除包含该标签的词组
			modified = modified.replace(tag, '')
			# 清理多余空格
			modified = ' '.join(modified.split())
		
		# 添加负面提示，避免生成排除的标签
		if modified == original_prompt:
			# 如果没有直接匹配，在结尾添加排除说明
			modified = f"{original_prompt}, without {', '.join(exclude_tags)}"
		
		logger.debug(f"Prompt修改: {original_prompt} -> {modified}")
		return modified
	
	def _get_workflow(self, workflow_type: str) -> Optional[Dict[str, Any]]:
		"""
		获取工作流模板
		
		Args:
			workflow_type: 工作流类型
			
		Returns:
			工作流JSON或None
		"""
		try:
			# 尝试从WorkflowManager获取
			workflow = self.workflow_manager.get_workflow(workflow_type)
			if workflow:
				return workflow
			
			# 尝试常见的工作流名称
			for name in ['base', 'character', 'scene', 'default']:
				workflow = self.workflow_manager.get_workflow(name)
				if workflow:
					logger.info(f"使用回退工作流: {name}")
					return workflow
			
			return None
			
		except Exception as e:
			logger.error(f"获取工作流失败: {e}")
			return None
	
	def _save_result(
		self,
		project_id: str,
		panel_id: str,
		result: Any
	) -> Path:
		"""
		保存生成结果
		
		Args:
			project_id: 项目ID
			panel_id: 分镜ID
			result: 生成结果
			
		Returns:
			图像保存路径
		"""
		# 构建保存路径
		output_dir = Path("data/projects") / project_id / "01_assets/final/pending"
		output_dir.mkdir(parents=True, exist_ok=True)
		
		image_path = output_dir / f"{panel_id}.png"
		
		# 保存图像
		if hasattr(result, 'image_data'):
			# ImageResult对象
			with open(image_path, 'wb') as f:
				f.write(result.image_data)
		elif hasattr(result, 'image_path'):
			# 如果result包含路径，复制文件
			import shutil
			shutil.copy(result.image_path, image_path)
		else:
			logger.warning(f"未知的结果类型: {type(result)}")
		
		logger.info(f"图像已保存: {image_path}")
		return image_path
	
	async def _simulate_generation(
		self,
		panel_id: str,
		new_version: int,
		exclude_tags: List[str]
	) -> Dict[str, Any]:
		"""
		模拟生成（当ComfyUI不可用时的回退方案）
		
		Args:
			panel_id: 分镜ID
			new_version: 新版本号
			exclude_tags: 排除标签
			
		Returns:
			模拟结果
		"""
		logger.warning("ComfyUI不可用，使用模拟生成")
		
		# 模拟生成延迟
		await asyncio.sleep(2)
		
		new_panel_id = f"{panel_id}_v{new_version}"
		
		return {
			"success": True,
			"new_version": new_version,
			"new_panel_id": new_panel_id,
			"image_path": f"data/projects/pending/{new_panel_id}.png",
			"image_url": f"/static/assets/final/pending/{new_panel_id}.png",
			"excluded_tags": exclude_tags,
			"message": f"[模拟] 成功生成新版本 v{new_version}，排除标签: {', '.join(exclude_tags)}",
			"is_simulated": True
		}
