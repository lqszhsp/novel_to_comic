# -*- coding: utf-8 -*-
"""
LoRA标签处理器
负责处理LoRA配置、生成标签、增强prompt
"""

from typing import List, Dict, Tuple, Optional
import re

from . import get_logger

logger = get_logger(__name__)


class LoRAProcessor:
	"""LoRA标签处理器"""
	
	def build_lora_tags(self, lora_configs: List[Dict]) -> str:
		"""
		从配置生成LoRA标签字符串
		
		Args:
			lora_configs: LoRA配置列表
				示例: [{"name": "chinese_warrior", "weight": 0.8}]
		
		Returns:
			LoRA标签字符串，如 "<lora:chinese_warrior:0.8> <lora:anime:0.6>"
		"""
		if not lora_configs:
			return ""
		
		tags = []
		for config in lora_configs:
			name = config.get("name")
			weight = config.get("weight", 1.0)
			
			if not name:
				logger.warning("LoRA配置缺少name字段，跳过")
				continue
			
			# 生成标签格式: <lora:name:weight>
			tag = f"<lora:{name}:{weight}>"
			tags.append(tag)
			
			logger.debug(f"生成LoRA标签: {tag}")
		
		result = " ".join(tags)
		logger.info(f"✅ LoRA标签构建完成: {result}")
		return result
	
	def extract_trigger_words(self, lora_configs: List[Dict]) -> List[str]:
		"""
		提取所有trigger words
		
		Args:
			lora_configs: LoRA配置列表
				示例: [{"name": "chinese_warrior", "triggerWords": ["hanfu", "martial arts"]}]
		
		Returns:
			所有trigger words的列表（去重）
		"""
		words = []
		
		for config in lora_configs:
			trigger_words = config.get("triggerWords", [])
			if isinstance(trigger_words, list):
				words.extend(trigger_words)
			elif isinstance(trigger_words, str):
				# 支持字符串形式（逗号分隔）
				words.extend([w.strip() for w in trigger_words.split(",")])
		
		# 去重并保持顺序
		unique_words = []
		for word in words:
			if word and word not in unique_words:
				unique_words.append(word)
		
		if unique_words:
			logger.info(f"📋 提取到 {len(unique_words)} 个trigger words: {unique_words}")
		
		return unique_words
	
	def enhance_prompt(
		self,
		base_prompt: str,
		lora_configs: List[Dict]
	) -> Tuple[str, str]:
		"""
		增强prompt
		
		自动将缺失的trigger words添加到prompt中
		
		Args:
			base_prompt: 基础prompt
			lora_configs: LoRA配置列表
		
		Returns:
			(enhanced_prompt, lora_tags)
			
		Example:
			输入:
				base_prompt = "a young warrior"
				lora_configs = [{"name": "chinese_warrior", "weight": 0.8, "triggerWords": ["hanfu"]}]
				
			输出:
				enhanced_prompt = "a young warrior, hanfu"
				lora_tags = "<lora:chinese_warrior:0.8>"
		"""
		if not lora_configs:
			return base_prompt, ""
		
		# 1. 提取trigger words
		trigger_words = self.extract_trigger_words(lora_configs)
		
		# 2. 检查prompt中是否已包含
		base_prompt_lower = base_prompt.lower()
		missing_words = []
		
		for word in trigger_words:
			# 使用正则匹配完整单词（避免部分匹配）
			pattern = r'\b' + re.escape(word.lower()) + r'\b'
			if not re.search(pattern, base_prompt_lower):
				missing_words.append(word)
		
		# 3. 添加缺失的trigger words
		if missing_words:
			enhanced_prompt = f"{base_prompt}, {', '.join(missing_words)}"
			logger.info(f"✨ 已添加trigger words: {missing_words}")
		else:
			enhanced_prompt = base_prompt
			logger.info("✅ Prompt已包含所有trigger words")
		
		# 4. 生成LoRA标签
		lora_tags = self.build_lora_tags(lora_configs)
		
		return enhanced_prompt, lora_tags
	
	def parse_lora_string(self, lora_string: str) -> List[Dict]:
		"""
		解析LoRA标签字符串为配置列表（反向操作）
		
		Args:
			lora_string: "<lora:chinese_warrior:0.8> <lora:anime:0.6>"
		
		Returns:
			[{"name": "chinese_warrior", "weight": 0.8}, ...]
		"""
		pattern = r'<lora:([^:]+):(\d*\.?\d+)>'
		matches = re.findall(pattern, lora_string)
		
		configs = []
		for name, weight in matches:
			configs.append({
				"name": name,
				"weight": float(weight)
			})
		
		return configs
