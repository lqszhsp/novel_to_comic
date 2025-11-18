# -*- coding: utf-8 -*-
"""
Prompt队列客户端（简化版）
封装Prompt生成和管理API

创建时间: 2025-11-14 06:30
版本: v1.2 - 移除硬编码路径，使用相对路径
"""
import requests
import logging
from typing import Dict, Any
from urllib.parse import quote
from pathlib import Path
from .config import API_BASE

logger = logging.getLogger(__name__)

def _get_project_root() -> Path:
	"""获取项目根目录（从当前文件位置推断）"""
	current_file = Path(__file__).resolve()
	# 从 frontend/pro_modules/queue_client.py 向上两级到项目根目录
	project_root = current_file.parent.parent.parent
	return project_root

class PromptQueueClient:
	"""Prompt队列API客户端（简化版 - 后端自动处理变体）"""
	
	@staticmethod
	def generate_prompts(project_id: str) -> Dict[str, Any]:
		"""触发Prompt生成队列任务"""
		try:
			response = requests.post(
				f"{API_BASE}/api/projects/{quote(project_id, safe='')}/generate-prompts-queue"
			)
			response.raise_for_status()
			return {"success": True, "data": response.json()}
		except Exception as e:
			logger.error(f"生成Prompt失败: {e}")
			return {"success": False, "error": str(e)}
	
	@staticmethod
	def get_prompts_status(project_id: str) -> Dict[str, Any]:
		"""查询Prompt生成状态"""
		try:
			response = requests.get(
				f"{API_BASE}/api/projects/{quote(project_id, safe='')}/prompts-status"
			)
			response.raise_for_status()
			return {"success": True, "data": response.json()}
		except Exception as e:
			logger.error(f"查询Prompt状态失败: {e}")
			return {"success": False, "error": str(e)}
	
	@staticmethod
	def get_panel_prompts(project_id: str, panel_id: int) -> Dict[str, Any]:
		"""获取指定分镜的Prompt（直接从prompts.json文件读取）"""
		try:
			import json
			
			# 验证project_id
			if not project_id or not project_id.strip():
				return {"success": False, "error": "项目ID不能为空"}
			
			# 获取项目根目录
			project_root = _get_project_root()
			
			# 尝试多个可能的路径（相对路径）
			possible_paths = [
				project_root / "data" / "projects" / project_id,
				Path("data/projects") / project_id,
				Path("../data/projects") / project_id,
				Path("../../data/projects") / project_id,
			]
			
			project_dir = None
			for path in possible_paths:
				# 检查路径是否存在且是目录
				if path.exists() and path.is_dir():
					project_dir = path
					break
			
			if project_dir is None:
				return {"success": False, "error": f"找不到项目目录: {project_id}"}
			
			prompts_file = project_dir / "prompts.json"
			
			# 检查文件是否存在且是文件（不是目录）
			if not prompts_file.exists():
				return {"success": False, "error": "prompts.json文件不存在"}
			
			if not prompts_file.is_file():
				return {"success": False, "error": f"prompts.json路径是目录而不是文件: {prompts_file}"}
			
			with open(prompts_file, 'r', encoding='utf-8') as f:
				prompts_data = json.load(f)
			
			# 检查prompts_data是否为空
			if not prompts_data or not isinstance(prompts_data, dict):
				return {"success": False, "error": "prompts.json文件为空或格式错误"}
			
			# 获取指定分镜的数据
			panel_key = f"panel_{panel_id}"
			if panel_key not in prompts_data:
				return {"success": False, "error": f"分镜 {panel_id} 的Prompt数据不存在"}
			
			panel_data = prompts_data[panel_key]
			
			# 返回数据（格式与API返回一致）
			return {
				"success": True,
				"data": {
					"prompts": panel_data.get("prompts", []),
					"selected_prompt_id": panel_data.get("selected_prompt_id", ""),
					"panel_description": panel_data.get("panel_description", ""),
					"status": panel_data.get("status", "unknown")
				}
			}
			
		except FileNotFoundError as e:
			logger.error(f"文件不存在: {e}")
			return {"success": False, "error": f"文件不存在: {e}"}
		except IsADirectoryError as e:
			logger.error(f"路径是目录而不是文件: {e}")
			return {"success": False, "error": f"路径是目录而不是文件: {e}"}
		except json.JSONDecodeError as e:
			logger.error(f"JSON解析失败: {e}")
			return {"success": False, "error": f"JSON解析失败: {e}"}
		except Exception as e:
			logger.error(f"获取分镜Prompt失败: {e}")
			return {"success": False, "error": str(e)}
	
	@staticmethod
	def update_prompt(project_id: str, panel_id: int, final_prompt: str) -> Dict[str, Any]:
		"""保存手动编辑的Prompt"""
		try:
			# 先获取当前选中的prompt_id
			data = PromptQueueClient.get_panel_prompts(project_id, panel_id)
			if not data['success']:
				return data
			
			selected_id = data['data'].get('selected_prompt_id')
			if not selected_id:
				return {"success": False, "error": "未找到选中的Prompt ID"}
			
			# 更新Prompt
			response = requests.put(
				f"{API_BASE}/api/projects/{quote(project_id, safe='')}/panel/{panel_id}/prompts",
				json={
					"prompt_id": selected_id,
					"final": final_prompt
				}
			)
			response.raise_for_status()
			return {"success": True, "data": response.json()}
		except Exception as e:
			logger.error(f"更新Prompt失败: {e}")
			return {"success": False, "error": str(e)}

