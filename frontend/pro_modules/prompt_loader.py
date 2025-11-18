#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Prompt加载器 - P0.5/P1前端集成

功能：
1. 从prompts.json加载Prompt数据
2. 提供Prompt变体选择
3. 支持手动编辑保存
"""
import json
import requests
import logging
from backend.utils.prompt_debug import prompt_debug_log

logger = logging.getLogger(__name__)
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from .config import API_BASE

class PromptLoader:
	"""
	Prompt加载器
	"""
	
	def __init__(self, base_url: str = None):
		if base_url is None:
			base_url = f"{API_BASE}/api"
		self.base_url = base_url
		self.current_project_id = None
		self.current_panel_id = 1
	
	def load_panel_prompts(self, project_id: str, panel_id: int) -> Optional[Dict]:
		prompt_debug_log(logger, "api_call", "load_panel_prompts开始", {"project_id": project_id, "panel_id": panel_id})
		"""
		加载指定分镜的Prompt数据
		
		Returns:
			{
				"prompts": [...], # 3个变体
				"selected_prompt_id": "prompt_1_v1",
				"panel_description": "..."
			}
		"""
		try:
			url = f"{self.base_url}/projects/{project_id}/panel/{panel_id}/prompts"
			prompt_debug_log(logger, "api_call", "发送GET请求", {"url": url, "project_id": project_id, "panel_id": panel_id})
			response = requests.get(url, timeout=5)
			prompt_debug_log(logger, "api_call", "收到响应", {"status_code": response.status_code})
			
			if response.status_code == 200:
				return response.json()
			elif response.status_code == 404:
				# Prompt未生成
				return None
			else:
				print(f"⚠️ 加载Prompt失败: {response.status_code}")
				return None
				
		except Exception as e:
			print(f"❌ 加载Prompt异常: {e}")
			return None
	
	def get_prompt_variants(self, data: Dict) -> List[Tuple[str, str]]:
		"""
		获取Prompt变体列表（用于下拉框）
		
		Returns:
			[("变体1 (seed:9528)", "prompt_1_v1"), ...]
		"""
		if not data or 'prompts' not in data:
			return []
		
		variants = []
		for i, prompt in enumerate(data['prompts'], 1):
			prompt_id = prompt.get('id', f'unknown_{i}')
			seed = prompt.get('seed', 'N/A')
			modified = prompt.get('modified', False)
			
			# 标签
			label = f"变体{i} (seed:{seed})"
			if modified:
				label = f"✏️ {label} [已修改]"
			
			variants.append((label, prompt_id))
		
		return variants
	
	def get_selected_prompt(self, data: Dict) -> Tuple[str, str, str]:
		"""
		获取当前选中的Prompt
		
		Returns:
			(original, template, final)
		"""
		if not data or 'prompts' not in data:
			return ("", "", "")
		
		selected_id = data.get('selected_prompt_id')
		
		# 找到选中的Prompt
		for prompt in data['prompts']:
			if prompt.get('id') == selected_id:
				return (
					prompt.get('original', ''),
					prompt.get('template', ''),
					prompt.get('final', '')
				)
		
		# 默认返回第一个
		if data['prompts']:
			first = data['prompts'][0]
			return (
				first.get('original', ''),
				first.get('template', ''),
				first.get('final', '')
			)
		
		return ("", "", "")
	
	def select_variant(self, project_id: str, panel_id: int, prompt_id: str) -> bool:
		"""
		选择Prompt变体
		"""
		try:
			url = f"{self.base_url}/projects/{project_id}/panel/{panel_id}/prompts"
			response = requests.put(
				url,
				json={"selected_prompt_id": prompt_id},
				timeout=5
			)
			return response.status_code == 200
			
		except Exception as e:
			print(f"❌ 选择变体失败: {e}")
			return False
	
	def update_prompt(self, project_id: str, panel_id: int, prompt_id: str, new_final: str) -> bool:
		"""
		手动修改Prompt内容
		"""
		try:
			url = f"{self.base_url}/projects/{project_id}/panel/{panel_id}/prompts"
			response = requests.put(
				url,
				json={
					"prompt_id": prompt_id,
					"final": new_final
				},
				timeout=5
			)
			return response.status_code == 200
			
		except Exception as e:
			print(f"❌ 修改Prompt失败: {e}")
			return False

