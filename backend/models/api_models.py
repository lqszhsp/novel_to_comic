"""
API请求和响应数据模型
用于FastAPI接口的数据验证
"""

from typing import Dict, List, Optional, Literal, Any
from pydantic import BaseModel, Field


class UploadNovelRequest(BaseModel):
    """上传小说请求"""

    project_name: str = Field(..., description="项目名称")
    novel_text: str = Field(..., description="小说文本内容")


class UploadNovelResponse(BaseModel):
    """上传小说响应"""

    project_id: str
    message: str


class GenerateAssetRequest(BaseModel):
    """生成资源请求"""

    project_id: str
    asset_type: Literal["character", "item", "scene"]
    asset_name: str
    description: str
    generation_params: Optional[Dict[str, Any]] = None


class GenerateAssetResponse(BaseModel):
    """生成资源响应"""

    task_id: str
    status: str
    message: str


class UploadAssetRequest(BaseModel):
    """上传资源请求"""

    project_id: str
    asset_type: Literal["character", "item", "scene"]
    asset_name: str
    # 实际的文件通过 multipart/form-data 上传


class UploadAssetResponse(BaseModel):
    """上传资源响应"""

    filename: str
    path: str
    message: str


class ProjectStatusResponse(BaseModel):
    """项目状态响应"""

    project_id: str
    current_stage: str
    stages: Dict[str, Any]
    statistics: Optional[Dict[str, Any]] = None


class TaskStatusResponse(BaseModel):
    """任务状态响应"""

    task_id: str
    type: str
    status: str
    progress: Optional[int] = None
    error: Optional[str] = None
    result_path: Optional[str] = None


class StartCompositionRequest(BaseModel):
    """开始组合请求"""

    project_id: str
    panel_index: int = Field(..., description="分镜索引")


class StartCompositionResponse(BaseModel):
    """开始组合响应"""

    task_id: str
    status: str
    message: str


class ErrorResponse(BaseModel):
    """错误响应"""

    error: str
    detail: Optional[str] = None
    code: Optional[str] = None
