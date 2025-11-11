# -*- coding: utf-8 -*-
"""
图片处理工具
负责图片上传、复制、格式转换等操作
"""

import base64
import shutil
import uuid
from pathlib import Path
from typing import Optional, Union
from PIL import Image
import io

from ..utils import get_logger

logger = get_logger(__name__)


class ImageHandler:
	"""图片处理器"""
	
	def __init__(
		self,
		comfyui_input_dir: Optional[str] = None,
		comfyui_client = None
	):
		"""
		初始化图片处理器
		
		Args:
			comfyui_input_dir: ComfyUI的input目录（本地模式）
			comfyui_client: ComfyUI客户端（上传模式）
		"""
		self.input_dir = Path(comfyui_input_dir) if comfyui_input_dir else None
		self.client = comfyui_client
		
		if self.input_dir:
			logger.info(f"图片处理器初始化（本地模式）: {self.input_dir}")
		else:
			logger.info("图片处理器初始化（上传模式）")
	
	def copy_to_input(self, source_path: Union[str, Path]) -> str:
		"""
		复制图片到ComfyUI的input目录
		
		Args:
			source_path: 源图片路径
			
		Returns:
			ComfyUI中的文件名
			
		Raises:
			ValueError: input目录未配置
			FileNotFoundError: 源文件不存在
		"""
		if not self.input_dir:
			raise ValueError("ComfyUI input目录未配置")
		
		source = Path(source_path)
		if not source.exists():
			raise FileNotFoundError(f"源文件不存在: {source}")
		
		# 生成唯一文件名
		filename = f"{uuid.uuid4().hex[:12]}_{source.name}"
		dest = self.input_dir / filename
		
		# 复制文件
		shutil.copy2(source, dest)
		
		logger.info(f"📋 图片已复制: {source.name} -> {filename}")
		return filename
	
	async def upload_image(self, image_path: Union[str, Path]) -> str:
		"""
		上传图片到ComfyUI
		
		Args:
			image_path: 图片路径
			
		Returns:
			ComfyUI中的文件名
			
		Raises:
			ValueError: 客户端未配置
		"""
		if not self.client:
			raise ValueError("ComfyUI客户端未配置")
		
		# 这里需要实现上传逻辑
		# 暂时使用复制方式
		if self.input_dir:
			return self.copy_to_input(image_path)
		
		raise NotImplementedError("上传功能待实现")
	
	async def prepare_image(self, image_source: str) -> str:
		"""
		智能处理图片
		
		支持:
		- 本地路径
		- base64数据
		- URL（待实现）
		
		Args:
			image_source: 图片源
			
		Returns:
			ComfyUI可用的图片引用
		"""
		# 检查是否是base64
		if image_source.startswith('data:image'):
			return await self._handle_base64(image_source)
		
		# 检查是否是本地路径
		if Path(image_source).exists():
			if self.input_dir:
				return self.copy_to_input(image_source)
			else:
				return await self.upload_image(image_source)
		
		# 否则假定是URL或已存在的文件名
		return image_source
	
	async def _handle_base64(self, base64_data: str) -> str:
		"""
		处理base64图片数据
		
		Args:
			base64_data: base64编码的图片
			
		Returns:
			保存后的文件名
		"""
		# 解析base64
		header, encoded = base64_data.split(',', 1)
		image_data = base64.b64decode(encoded)
		
		# 生成临时文件
		temp_filename = f"temp_{uuid.uuid4().hex[:12]}.png"
		
		if self.input_dir:
			temp_path = self.input_dir / temp_filename
			with open(temp_path, 'wb') as f:
				f.write(image_data)
			return temp_filename
		
		raise ValueError("无法保存base64图片")
	
	@staticmethod
	def image_to_base64(image_path: Union[str, Path]) -> str:
		"""
		将图片转换为base64
		
		Args:
			image_path: 图片路径
			
		Returns:
			base64字符串
		"""
		with open(image_path, 'rb') as f:
			image_data = f.read()
		return base64.b64encode(image_data).decode('utf-8')
	
	@staticmethod
	def base64_to_image(base64_str: str, output_path: Union[str, Path]):
		"""
		将base64转换为图片文件
		
		Args:
			base64_str: base64字符串
			output_path: 输出路径
		"""
		image_data = base64.b64decode(base64_str)
		image = Image.open(io.BytesIO(image_data))
		image.save(output_path)
	
	@staticmethod
	def create_thumbnail(
		image_path: Union[str, Path],
		thumbnail_path: Union[str, Path],
		size: tuple = (256, 256)
	):
		"""
		创建缩略图
		
		Args:
			image_path: 原图路径
			thumbnail_path: 缩略图路径
			size: 缩略图尺寸
		"""
		with Image.open(image_path) as img:
			img.thumbnail(size, Image.Resampling.LANCZOS)
			img.save(thumbnail_path)
		
		logger.info(f"🖼️ 缩略图已创建: {thumbnail_path}")
