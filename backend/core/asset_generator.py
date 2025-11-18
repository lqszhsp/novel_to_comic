"""
资源生成管理器 - 重构版
使用WorkflowManager + TemplateParser + WorkflowExecutor
"""

import uuid
import asyncio
from pathlib import Path
from typing import Optional, Dict, Any, Literal
from datetime import datetime

from .state_manager import StateManager
from .project_manager import ProjectManager
from ..models.state_models import TaskStatus
from ..comfyui.client import ComfyUIClient
from ..comfyui.workflow_manager import WorkflowManager
from ..comfyui.template_parser import TemplateParser
from ..comfyui.workflow_executor import WorkflowExecutor
from .template_manager import template_manager
from ..utils import get_logger, debug_log, debug_timer
from ..utils.config_loader import config

logger = get_logger(__name__)


class AssetGenerator:
	"""资源生成管理器 - 使用模板化工作流"""

	def __init__(self):
		with debug_timer(logger, "AssetGenerator初始化"):
			# 初始化新架构组件
			workflow_dir = Path(config.get("workflow.directory", "data/workflow"))
			debug_log(logger, "初始化WorkflowManager", {"workflow_dir": str(workflow_dir)})
			self.workflow_manager = WorkflowManager(str(workflow_dir))
			
			debug_log(logger, "初始化TemplateParser")
			self.template_parser = TemplateParser()
			
			# ComfyUI客户端
			debug_log(logger, "初始化ComfyUIClient")
			self.comfyui_client = ComfyUIClient()
			
			# 工作流执行器
			debug_log(logger, "初始化WorkflowExecutor")
			self.workflow_executor = WorkflowExecutor(self.comfyui_client)
			
			self.project_manager = ProjectManager()
			
			logger.info("AssetGenerator初始化完成（模板化架构）")
			debug_log(logger, "AssetGenerator初始化完成", {
				"workflow_dir": str(workflow_dir),
				"workflows_loaded": len(self.workflow_manager.workflows)
			})

	async def generate_character(
		self,
		project_id: str,
		character_name: str,
		description: str,
		view_type: Literal["full_body", "half_body", "side_view"] = "full_body",
		**kwargs,
	) -> str:
		"""生成角色图片"""
		debug_log(logger, "generate_character调用", {
			"project_id": project_id,
			"character_name": character_name,
			"view_type": view_type,
			"kwargs": kwargs
		})
		return await self._generate_asset(
			project_id=project_id,
			asset_type="character",
			asset_name=character_name,
			description=description,
			view_type=view_type,
			**kwargs,
		)

	async def generate_item(
		self, project_id: str, item_name: str, description: str, **kwargs
	) -> str:
		"""生成物品图片"""
		debug_log(logger, "generate_item调用", {
			"project_id": project_id,
			"item_name": item_name,
			"kwargs": kwargs
		})
		return await self._generate_asset(
			project_id=project_id,
			asset_type="item",
			asset_name=item_name,
			description=description,
			**kwargs,
		)

	async def generate_scene(
		self, project_id: str, scene_name: str, description: str, **kwargs
	) -> str:
		"""生成场景图片"""
		debug_log(logger, "generate_scene调用", {
			"project_id": project_id,
			"scene_name": scene_name,
			"kwargs": kwargs
		})
		return await self._generate_asset(
			project_id=project_id,
			asset_type="scene",
			asset_name=scene_name,
			description=description,
			**kwargs,
		)

	async def _generate_asset(
		self,
		project_id: str,
		asset_type: str,
		asset_name: str,
		description: str,
		**kwargs,
	) -> str:
		"""通用资源生成方法"""
		with debug_timer(logger, f"_generate_asset [{asset_type}/{asset_name}]"):
			debug_log(logger, "开始生成资源", {
				"project_id": project_id,
				"asset_type": asset_type,
				"asset_name": asset_name,
				"description_length": len(description),
				"kwargs": kwargs
			})
			
			# 生成任务ID
			task_id = str(uuid.uuid4())

			# 创建任务
			task = TaskStatus(
				task_id=task_id,
				type=asset_type,
				filename=f"{asset_name}.png",
				status="pending",
				prompt=description,
				method="generated",
				created_at=datetime.now().isoformat(),
				generation_params=kwargs,
			)

			debug_log(logger, "任务已创建", {
				"task_id": task_id,
				"asset_type": asset_type,
				"asset_name": asset_name
			})

			# 添加到状态
			state_manager = StateManager(project_id)
			state_manager.add_task("asset_generation", task)
			
			debug_log(logger, "任务已添加到状态管理器", {"task_id": task_id})

			# 异步执行生成（不阻塞）
			asyncio.create_task(
				self._execute_generation(
					project_id, task_id, asset_type, asset_name, description, kwargs
				)
			)

			logger.info(f"资源生成任务已创建: {task_id} ({asset_type}/{asset_name})")
			debug_log(logger, "异步任务已启动", {"task_id": task_id})
			return task_id

	async def _execute_generation(
		self,
		project_id: str,
		task_id: str,
		asset_type: str,
		asset_name: str,
		description: str,
		generation_params: Dict[str, Any],
	):
		"""执行实际的生成任务"""
		with debug_timer(logger, f"_execute_generation [{task_id}]"):
			state_manager = StateManager(project_id)

			debug_log(logger, "开始执行生成任务", {
				"task_id": task_id,
				"project_id": project_id,
				"asset_type": asset_type,
				"asset_name": asset_name
			})

			try:
				# 更新状态为运行中
				state_manager.update_task(
					"asset_generation",
					task_id,
					status="running",
					started_at=datetime.now().isoformat(),
				)
				debug_log(logger, "任务状态已更新为running", {"task_id": task_id})

				# === 新架构：使用WorkflowManager + TemplateParser ===
				
				# 1. 选择工作流模板
				with debug_timer(logger, "选择工作流模板"):
					workflow_name = self._select_workflow(asset_type, generation_params)
					debug_log(logger, "工作流模板已选择", {
						"task_id": task_id,
						"workflow_name": workflow_name,
						"asset_type": asset_type
					})
					logger.info(f"使用工作流模板: {workflow_name}")
				
				# 2. 加载工作流模板
				with debug_timer(logger, "加载工作流模板"):
					template = self.workflow_manager.get_workflow(workflow_name)
					if not template:
						raise ValueError(f"工作流模板不存在: {workflow_name}")
					debug_log(logger, "工作流模板已加载", {
						"task_id": task_id,
						"workflow_name": workflow_name,
						"template_type": template.workflow_type.value,
						"required_params": template.required_params
					})
				
				# 3. 准备参数
				with debug_timer(logger, "准备参数"):
					params = self._prepare_params(
						asset_type, 
						description, 
						generation_params
					)
					debug_log(logger, "参数已准备", {
						"task_id": task_id,
						"params_keys": list(params.keys()),
						"prompt_length": len(params.get("prompt", ""))
					})
				
				# 4. 解析模板（替换占位符）
				with debug_timer(logger, "解析模板"):
					parsed_workflow = self.template_parser.parse(template, params)
					debug_log(logger, "工作流解析完成", {
						"task_id": task_id,
						"nodes_count": len(parsed_workflow) if isinstance(parsed_workflow, dict) else 0
					})
					logger.debug(f"工作流解析完成: {len(parsed_workflow)}个节点")
				
				# 5. 提交到WorkflowExecutor执行
				with debug_timer(logger, "提交到WorkflowExecutor"):
					executor_task_id = await self.workflow_executor.submit(
						workflow=parsed_workflow,
						params=params,
						project_id=project_id,
						workflow_name=workflow_name
					)
					debug_log(logger, "工作流已提交", {
						"task_id": task_id,
						"executor_task_id": executor_task_id
					})
					logger.info(f"工作流已提交: {executor_task_id}")
				
				# 6. 等待完成（带超时）
				timeout = config.get("comfyui.timeout", 900)
				debug_log(logger, "开始等待任务完成", {
					"task_id": task_id,
					"executor_task_id": executor_task_id,
					"timeout": timeout
				})
				
				with debug_timer(logger, "等待任务完成"):
					result = await self.workflow_executor.wait_for_completion(
						executor_task_id, 
						timeout=timeout
					)
				
				debug_log(logger, "任务执行完成", {
					"task_id": task_id,
					"executor_task_id": executor_task_id,
					"result_path": result.image_path,
					"result_size": f"{result.width}x{result.height}"
				})
				
				# 7. 保存结果
				asset_dir = self.project_manager.get_asset_dir(project_id, asset_type)
				output_path = asset_dir / f"{asset_name}.png"
				
				debug_log(logger, "准备保存结果", {
					"task_id": task_id,
					"output_path": str(output_path),
					"source_path": result.image_path
				})
				
				# 复制生成的图片到目标位置
				if result.image_path:
					import shutil
					with debug_timer(logger, "复制图片文件"):
						shutil.copy(result.image_path, output_path)
					result_path = str(output_path)
					debug_log(logger, "图片已复制", {
						"task_id": task_id,
						"from": result.image_path,
						"to": result_path
					})
				else:
					result_path = result.image_path

				# 更新状态为完成
				state_manager.update_task(
					"asset_generation",
					task_id,
					status="completed",
					result={
						"image_path": result_path,
						"width": result.width,
						"height": result.height
					},
					completed_at=datetime.now().isoformat(),
				)

				logger.info(f"资源生成完成: {task_id} -> {result_path}")
				debug_log(logger, "资源生成完成", {
					"task_id": task_id,
					"result_path": result_path,
					"size": f"{result.width}x{result.height}"
				})

			except Exception as e:
				logger.error(f"资源生成失败: {task_id}, 错误: {e}")
				debug_log(logger, "资源生成失败", {
					"task_id": task_id,
					"error": str(e),
					"error_type": type(e).__name__
				}, exc_info=True)

				# 获取当前任务状态
				task = state_manager.get_task_status("asset_generation", task_id)

				if task and task.retry_count < task.max_retries:
					# 重试
					state_manager.update_task(
						"asset_generation",
						task_id,
						status="failed",
						error=str(e),
						retry_count=task.retry_count + 1,
						last_error_at=datetime.now().isoformat(),
					)

					# 延迟后重试
					retry_delay = config.get("comfyui.retry_delay", 30)
					logger.info(f"将在 {retry_delay} 秒后重试任务 {task_id}")
					debug_log(logger, "准备重试任务", {
						"task_id": task_id,
						"retry_count": task.retry_count + 1,
						"retry_delay": retry_delay
					})
					await asyncio.sleep(retry_delay)

					# 递归重试
					await self._execute_generation(
						project_id,
						task_id,
						asset_type,
						asset_name,
						description,
						generation_params,
					)
				else:
					# 永久失败
					state_manager.update_task(
						"asset_generation",
						task_id,
						status="failed_permanent",
						error=str(e),
						last_error_at=datetime.now().isoformat(),
					)
					debug_log(logger, "任务永久失败", {
						"task_id": task_id,
						"error": str(e)
					})

	def _select_workflow(self, asset_type: str, params: Dict) -> str:
		"""根据资源类型和参数选择工作流模板"""
		# 目前使用基础生成流
		# 未来可以根据参数选择不同的工作流（如引导流、合成流）
		workflow_name = "flux1+auto_lora_api"
		debug_log(logger, "选择工作流", {
			"asset_type": asset_type,
			"selected_workflow": workflow_name
		})
		return workflow_name

	def _prepare_params(
		self, 
		asset_type: str, 
		description: str, 
		generation_params: Dict[str, Any]
	) -> Dict[str, Any]:
		"""准备工作流参数"""
		debug_log(logger, "开始准备参数", {
			"asset_type": asset_type,
			"description_length": len(description),
			"generation_params_keys": list(generation_params.keys())
		})
		
		params = {
			"prompt": description,
			"negative_prompt": template_manager.get_global_style_template("negative_prompt") or "",
		}
		
		# 添加可选参数
		if "width" in generation_params:
			params["width"] = generation_params["width"]
			
		if "height" in generation_params:
			params["height"] = generation_params["height"]
			
		if "seed" in generation_params:
			params["seed"] = generation_params["seed"]
			
		if "lora_tags" in generation_params:
			params["lora_tags"] = generation_params["lora_tags"]
			
		# 角色特定参数
		if asset_type == "character" and "view_type" in generation_params:
			view_type = generation_params["view_type"]
			# 可以在这里添加view_type相关的prompt修饰
			if view_type == "full_body":
				params["prompt"] += ", full body shot, standing pose"
			elif view_type == "half_body":
				params["prompt"] += ", half body shot, portrait"
			elif view_type == "side_view":
				params["prompt"] += ", side view, profile"
			
			debug_log(logger, "添加view_type修饰", {
				"view_type": view_type,
				"prompt_after": params["prompt"][:100]
			})
		
		debug_log(logger, "参数准备完成", {
			"params_keys": list(params.keys()),
			"prompt_length": len(params.get("prompt", ""))
		})
		
		return params
