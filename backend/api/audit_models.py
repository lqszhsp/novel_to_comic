# -*- coding: utf-8 -*-
"""
API请求和响应模型
"""
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime

class PanelTag(BaseModel):
	"""分镜元素标签"""
	name: str = Field(..., description="元素名称")
	type: str = Field(..., description="元素类型：character/item/scene")
	bbox: List[int] = Field(..., description="边界框坐标 [x1, y1, x2, y2]")

class CandidateVersion(BaseModel):
	"""候选版本"""
	version: int
	image_url: str

class PromptInfo(BaseModel):
	"""Prompt信息"""
	style_template: str = Field(..., description="风格化模板")
	template: str = Field(..., description="AI模板Prompt")
	final: str = Field(..., description="最终生成的Prompt")

class ProgressInfo(BaseModel):
	"""进度信息"""
	current: int
	total: int
	percentage: int

class NextPanelResponse(BaseModel):
	"""获取下一个分镜的响应"""
	panel_id: str
	order: int
	description: Optional[str] = None
	dialogue: Optional[str] = None
	current_version: int
	image_url: str
	thumbnail_url: Optional[str] = None
	candidates: List[CandidateVersion] = []
	tags: List[PanelTag] = []
	prompts: PromptInfo
	progress: ProgressInfo

class AuditActionRequest(BaseModel):
	"""审核动作请求"""
	session_id: str = Field(..., description="会话ID")
	panel_id: str = Field(..., description="分镜ID")
	action_type: str = Field(..., description="动作类型：delete/replace/approve/reject")
	target_tag: Optional[str] = Field(None, description="目标元素标签（delete/replace时需要）")
	keep_candidate: bool = Field(False, description="是否保留为候选版本")
	reason: Optional[str] = Field(None, description="操作原因")

class AuditActionResponse(BaseModel):
	"""审核动作响应"""
	status: str
	message: str
	task_id: Optional[str] = None
	estimated_time: Optional[int] = None
	action_id: Optional[int] = None
	next_panel_id: Optional[str] = None

class TaskStatusResponse(BaseModel):
	"""任务状态响应"""
	task_id: str
	status: str = Field(..., description="pending/running/done/failed/cancelled")
	progress: int = Field(..., description="进度百分比 0-100")
	started_at: Optional[datetime] = None
	completed_at: Optional[datetime] = None
	estimated_remaining: Optional[int] = Field(None, description="预计剩余秒数")
	result: Optional[Dict[str, Any]] = None

class CreateSessionRequest(BaseModel):
	"""创建会话请求"""
	project_id: str
	user_id: str = "admin"

class CreateSessionResponse(BaseModel):
	"""创建会话响应"""
	session_id: str
	project_id: str
	panels_total: int
	started_at: datetime

class SessionInfoResponse(BaseModel):
	"""会话信息响应"""
	session_id: str
	project_id: str
	user_id: str
	status: str
	started_at: datetime
	ended_at: Optional[datetime] = None
	current_panel: Optional[str] = None
	panels_reviewed: int
	panels_total: Optional[int] = None
	progress_percentage: Optional[int] = None

class APIResponse(BaseModel):
	"""统一API响应格式"""
	code: int = 200
	message: str = "success"
	data: Any
	timestamp: Optional[datetime] = None
