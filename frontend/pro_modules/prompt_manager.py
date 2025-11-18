# -*- coding: utf-8 -*-
"""
Prompt三层管理器
管理固定Prompt、AI模板、最终Prompt的生成和变量替换
"""
from typing import Dict, Any
from .config import DEFAULT_STYLE_TEMPLATE, DEFAULT_TEMPLATE

class PromptManager:
	"""Prompt管理器"""
	
	def __init__(self):
		self.style_template = DEFAULT_STYLE_TEMPLATE
		self.template_prompt = DEFAULT_TEMPLATE
		self.variables = {}
	
	def update_style_template(self, prompt: str):
		"""更新固定Prompt"""
		self.style_template = prompt
	
	def update_template(self, template: str):
		"""更新模板Prompt"""
		self.template_prompt = template
	
	def update_variables(self, variables: Dict[str, str]):
		"""更新变量映射"""
		self.variables.update(variables)
	
	def generate_final_prompt(self) -> str:
		"""生成最终Prompt"""
		result = self.template_prompt
		
		# 替换变量
		for key, value in self.variables.items():
			placeholder = f"{{{{{key}}}}}"
			if placeholder in result:
				result = result.replace(placeholder, value)
		
		# 组合固定Prompt
		final = f"{self.style_template}\n\n{result}"
		return final
	
	def get_variable_mapping_text(self) -> str:
		"""获取变量映射的显示文本"""
		if not self.variables:
			return "### 🔤 变量映射\n━━━━━━━━━━━━━━━━\n暂无变量"
		
		result = "### 🔤 变量映射\n━━━━━━━━━━━━━━━━\n"
		for key, value in self.variables.items():
			result += f"**{{{{{key}}}}}** → {value}\n"
		return result
	
	def highlight_variables(self, text: str) -> str:
		"""高亮显示Prompt中的变量（用于最终Prompt显示）"""
		result = text
		for key, value in self.variables.items():
			# 简单标记（Gradio Markdown会显示）
			if value in result:
				result = result.replace(value, f"**{value}**")
		return result
	
	def get_prompt_info(self) -> Dict[str, str]:
		"""获取三层Prompt信息（用于显示）"""
		return {
			"style_template": self.style_template,
			"template": self.template_prompt,
			"final": self.generate_final_prompt(),
			"variables": self.get_variable_mapping_text()
		}
