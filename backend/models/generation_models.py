# -*- coding: utf-8 -*-
"""
生成任务相关数据模型
"""

from enum import Enum
from datetime import datetime
from typing import Dict, Any, Optional, List
from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
	"""生成任务状态"""
	PENDING = "pending" # 等待中
	SUBMITTED = "submitted" # 已提交
	RUNNING = "running" # 运行中
	COMPLETED = "completed" # 已完成
	FAILED = "failed" # 失败
	CANCELLED = "cancelled" # 已取消


class AssetType(str, Enum):
	"""素材类型"""
	CHARACTER = "character" # 角色
	ITEM = "item" # 物品
	SCENE = "scene" # 场景
	COMPOSITION = "composition" # 合成图
	PANEL = "panel" # 最终分镜


class ImageResult(BaseModel):
	"""图片生成结果"""
	task_id: str
	"""任务ID"""
	
	image_path: str
	"""图片文件路径（相对或绝对）"""
	
	image_base64: Optional[str] = None
	"""base64编码（可选）"""
	
	thumbnail_path: Optional[str] = None
	"""缩略图路径"""
	
	width: int
	"""图片宽度"""
	
	height: int
	"""图片高度"""
	
	file_size: int = 0
	"""文件大小（字节）"""
	
	image_format: str = "png"
	"""图片格式"""
	
	metadata: Dict[str, Any] = Field(default_factory=dict)
	"""元数据（如生成参数）"""
	
	@property
	def aspect_ratio(self) -> float:
		"""宽高比"""
		return self.width / self.height if self.height > 0 else 0
	
	class Config:
		use_enum_values = True


class GenerationTask(BaseModel):
	"""图片生成任务"""
	task_id: str
	"""任务唯一ID（UUID）"""
	
	project_id: str
	"""所属项目ID"""
	
	workflow_name: str
	"""使用的工作流名称"""
	
	workflow_type: str
	"""工作流类型"""
	
	params: Dict[str, Any]
	"""输入参数（原始）"""
	
	workflow_json: Optional[Dict] = None
	"""解析后的工作流JSON"""
	
	status: TaskStatus = TaskStatus.PENDING
	"""任务状态"""
	
	comfyui_prompt_id: Optional[str] = None
	"""ComfyUI返回的prompt_id"""
	
	result: Optional[ImageResult] = None
	"""生成结果"""
	
	error_message: Optional[str] = None
	"""错误信息（失败时）"""
	
	retry_count: int = 0
	"""重试次数"""
	
	created_at: datetime
	"""创建时间"""
	
	started_at: Optional[datetime] = None
	"""开始时间"""
	
	completed_at: Optional[datetime] = None
	"""完成时间"""
	
	@property
	def duration(self) -> Optional[float]:
		"""任务耗时（秒）"""
		if self.started_at and self.completed_at:
			return (self.completed_at - self.started_at).total_seconds()
		return None
	
	class Config:
		use_enum_values = True


class Asset(BaseModel):
	"""素材对象"""
	asset_id: str
	"""素材唯一ID"""
	
	project_id: str
	"""所属项目"""
	
	asset_type: AssetType
	"""素材类型"""
	
	name: str
	"""素材名称（如 '李明', '青锋剑'）"""
	
	description: str = ""
	"""详细描述"""
	
	file_path: str
	"""文件路径"""
	
	thumbnail_path: Optional[str] = None
	"""缩略图路径"""
	
	width: int = 0
	"""宽度"""
	
	height: int = 0
	"""高度"""
	
	file_size: int = 0
	"""文件大小"""
	
	generation_params: Dict[str, Any] = Field(default_factory=dict)
	"""生成参数"""
	
	lora_tags: Optional[str] = None
	"""使用的LoRA标签"""
	
	source_task_id: Optional[str] = None
	"""来源任务ID"""
	
	source_assets: List[str] = Field(default_factory=list)
	"""来源素材ID列表（用于组合素材）"""
	
	tags: List[str] = Field(default_factory=list)
	"""标签"""
	
	created_at: datetime
	"""创建时间"""
	
	updated_at: Optional[datetime] = None
	"""更新时间"""
	
	class Config:
		use_enum_values = True


class PanelInfo(BaseModel):
	"""分镜信息（来自分析结果）"""
	panel_id: str
	"""分镜ID"""
	
	sequence: int
	"""分镜序号"""
	
	description: str
	"""分镜描述"""
	
	characters: List[str] = Field(default_factory=list)
	"""出现的角色名称列表"""
	
	items: List[str] = Field(default_factory=list)
	"""出现的物品名称列表"""
	
	scene: str = ""
	"""场景名称"""
	
	dialogue: Optional[str] = None
	"""对话内容"""
	
	action: Optional[str] = None
	"""动作描述"""
	
	emotion: Optional[str] = None
	"""情感氛围"""
	
	lighting: Optional[str] = None
	"""光照条件"""
	
	atmosphere: Optional[str] = None
	"""氛围描述"""
	
	composition: Optional[str] = None
	"""构图建议"""
	
	camera_angle: Optional[str] = None
	"""镜头角度"""


class Panel(BaseModel):
	"""最终分镜对象"""
	panel_id: str
	"""分镜ID"""
	
	project_id: str
	"""所属项目"""
	
	sequence: int = 0
	"""分镜序号"""
	
	image_path: str
	"""图片路径"""
	
	thumbnail_path: Optional[str] = None
	"""缩略图路径"""
	
	description: str = ""
	"""分镜描述"""
	
	characters: List[str] = Field(default_factory=list)
	"""包含的角色"""
	
	items: List[str] = Field(default_factory=list)
	"""包含的物品"""
	
	scene: str = ""
	"""场景名称"""
	
	dialogue: Optional[str] = None
	"""对话内容"""
	
	width: int = 0
	"""图片宽度"""
	
	height: int = 0
	"""图片高度"""
	
	file_size: int = 0
	"""文件大小"""
	
	metadata: Dict[str, Any] = Field(default_factory=dict)
	"""元数据"""
	
	source_assets: List[str] = Field(default_factory=list)
	"""来源素材ID列表"""
	
	generation_tasks: List[str] = Field(default_factory=list)
	"""生成任务ID列表"""
	
	created_at: datetime
	"""创建时间"""
	
	updated_at: Optional[datetime] = None
	"""更新时间"""
