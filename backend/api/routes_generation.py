# -*- coding: utf-8 -*-
"""
图片生成模块 API 路由
所有图片生成相关的 HTTP 接口
"""

from fastapi import APIRouter, HTTPException, Query, Path, Depends, File, UploadFile
from pydantic import BaseModel, Field, validator
from typing import Optional, List, Dict, Any
from datetime import datetime
import uuid
import os
import aiofiles
import mimetypes
from pathlib import Path as FilePath
from PIL import Image, UnidentifiedImageError

from ..core.asset_generator_v2 import AssetGeneratorV2
from ..models.generation_models import (
    TaskStatus,
    AssetType,
    Asset,
    ImageResult
)
from ..models.workflow_models import WorkflowType
from ..utils import get_logger, safe_enum_value

logger = get_logger(__name__)

# === 路由前缀修正 ===
router = APIRouter(prefix="", tags=["generation"])  # prefix在main.py中已设置

# === 全局依赖注入 ===
def get_asset_generator() -> AssetGeneratorV2:
    # 在 main.py 中注入全局实例
    from ..main import asset_generator  # 避免循环导入
    return asset_generator

# ============================================================
# 请求/响应模型
# ============================================================

class GenerateCharacterRequest(BaseModel):
    project_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field(..., max_length=2048)
    lora_tags: Optional[str] = Field(None, max_length=512)
    width: int = Field(768, ge=64, le=2048)
    height: int = Field(1024, ge=64, le=2048)
    seed: int = Field(-1, ge=-1, le=2147483647)

    @validator('lora_tags')
    def validate_lora_tags(cls, v):
        if v is not None and len(v.strip()) == 0:
            return None
        return v


class GenerateItemRequest(BaseModel):
    project_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field(..., max_length=2048)
    lora_tags: Optional[str] = Field(None, max_length=512)
    width: int = Field(512, ge=64, le=2048)
    height: int = Field(768, ge=64, le=2048)
    seed: int = Field(-1, ge=-1, le=2147483647)

    @validator('lora_tags')
    def validate_lora_tags(cls, v):
        if v is not None and len(v.strip()) == 0:
            return None
        return v


class GenerateSceneRequest(BaseModel):
    project_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    name: str = Field(..., min_length=1, max_length=128)
    description: str = Field(..., max_length=2048)
    lora_tags: Optional[str] = Field(None, max_length=512)
    width: int = Field(1024, ge=64, le=2048)
    height: int = Field(768, ge=64, le=2048)
    seed: int = Field(-1, ge=-1, le=2147483647)

    @validator('lora_tags')
    def validate_lora_tags(cls, v):
        if v is not None and len(v.strip()) == 0:
            return None
        return v


class GenerateWithReferenceRequest(BaseModel):
    project_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    prompt: str = Field(..., min_length=1, max_length=4096)
    reference_asset_id: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    strength: float = Field(0.8, ge=0.0, le=1.0)
    width: int = Field(768, ge=64, le=2048)
    height: int = Field(1024, ge=64, le=2048)


class ComposeImagesRequest(BaseModel):
    project_id: str = Field(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    prompt: str = Field(..., max_length=4096)
    asset_id1: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    asset_id2: str = Field(..., min_length=1, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$")
    composition: str = Field(
        "blend",
        pattern=r"^(blend|overlay|mask|item-hand|side-by-side|character-foreground)$"
    )
    image1_weight: float = Field(0.6, ge=0.0, le=1.0)
    image2_weight: float = Field(0.4, ge=0.0, le=1.0)
    width: int = Field(1024, ge=64, le=2048)
    height: int = Field(768, ge=64, le=2048)

    @validator('image2_weight')
    def check_weights_sum(cls, v, values):
        w1 = values.get('image1_weight', 0.6)
        if abs(w1 + v - 1.0) > 1e-6:
            raise ValueError('image1_weight + image2_weight 必须等于 1.0')
        return v


# === 分镜请求模型 ===
class PanelInfo(BaseModel):
    panel_id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]+$")
    sequence: Optional[int] = None
    description: str = Field(..., max_length=4096)
    characters: List[str] = Field(default_factory=list)
    items: List[str] = Field(default_factory=list)
    scene: Optional[str] = None
    dialogue: Optional[str] = None
    action: Optional[str] = None
    emotion: Optional[str] = None
    lighting: Optional[str] = None
    atmosphere: Optional[str] = None
    composition: Optional[str] = None
    camera_angle: Optional[str] = None
    width: int = Field(1024, ge=512, le=2048)
    height: int = Field(768, ge=512, le=2048)
    seed: int = Field(-1, ge=-1, le=2147483647)


class GeneratePanelRequest(BaseModel):
    panel_info: PanelInfo


class GenerateAllPanelsRequest(BaseModel):
    analysis_result_id: str = Field(..., pattern=r"^[a-zA-Z0-9_-]+$")
    parallel: bool = True
    max_concurrent: int = Field(2, ge=1, le=10)


class TaskResponse(BaseModel):
    success: bool
    task_id: str
    message: str
    estimated_time: Optional[int] = None


class TaskStatusResponse(BaseModel):
    task_id: str
    project_id: Optional[str] = None
    workflow_name: Optional[str] = None
    status: str
    progress: Optional[float] = None
    message: Optional[str] = None
    result: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: Optional[datetime] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration: Optional[float] = None
    retry_count: Optional[int] = None
    can_retry: Optional[bool] = None


class UploadAssetResponse(BaseModel):
    success: bool
    asset_id: str
    message: str
    file_path: str


# ============================================================
# 辅助函数
# ============================================================

def _validate_project(project_id: str):
    if not project_id or len(project_id) < 3:
        raise HTTPException(status_code=400, detail="无效的项目ID")


def _validate_asset_exists(library, asset_id: str):
    if not library.get_asset(asset_id):
        raise HTTPException(status_code=404, detail=f"素材不存在: {asset_id}")


# ============================================================
# 工作流管理接口
# ============================================================

@router.get("/workflows")
async def list_workflows(generator: AssetGeneratorV2 = Depends(get_asset_generator)):
    try:
        workflows = generator.workflow_manager.list_workflows()
        return {
            "success": True,
            "count": len(workflows),
            "workflows": workflows
        }
    except Exception as e:
        logger.error(f"列出工作流失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务错误")


@router.get("/workflows/{name}")
async def get_workflow(
    name: str = Path(..., max_length=128, regex=r"^[a-zA-Z0-9_\-\.]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        template = generator.workflow_manager.get_workflow(name)
        if not template:
            raise HTTPException(status_code=404, detail=f"工作流不存在: {name}")
        return {
            "success": True,
            "workflow": {
                "name": template.name,
                "type": template.workflow_type.value,
                "description": template.description,
                "file_path": template.file_path,
                "required_params": template.required_params,
                "optional_params": template.optional_params,
                "placeholders": template.placeholders,
                "use_cases": template.use_cases or []
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取工作流失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务错误")


@router.get("/workflows/{name}/params")
async def get_workflow_params(
    name: str = Path(..., max_length=128, regex=r"^[a-zA-Z0-9_\-\.]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        params = generator.workflow_manager.get_workflow_params(name)
        if not params:
            raise HTTPException(status_code=404, detail=f"工作流不存在: {name}")
        params_dict = {}
        for param_name, param_info in params.items():
            params_dict[param_name] = {
                "name": param_info.name,
                "type": param_info.param_type,
                "required": param_info.required,
                "default": param_info.default,
                "description": param_info.description,
                "constraints": param_info.constraints
            }
        return {"success": True, "params": params_dict}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取工作流参数失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务错误")


# ============================================================
# 素材生成接口
# ============================================================

@router.post("/generate/character", response_model=TaskResponse)
async def generate_character(
    request: GenerateCharacterRequest,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到角色生成请求: {request.name}")
        _validate_project(request.project_id)
        task_id, _ = await generator.generate_character(
            project_id=request.project_id,
            name=request.name,
            description=request.description,
            lora_tags=request.lora_tags,
            width=request.width,
            height=request.height,
            seed=request.seed
        )
        return TaskResponse(
            success=True,
            task_id=task_id,
            message=f"角色生成任务已启动: {request.name}",
            estimated_time=60
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"角色生成请求失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成角色失败: 角色名称={request.character_name}, 错误={str(e)}")


@router.post("/generate/item", response_model=TaskResponse)
async def generate_item(
    request: GenerateItemRequest,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到物品生成请求: {request.name}")
        _validate_project(request.project_id)
        task_id, _ = await generator.generate_item(
            project_id=request.project_id,
            name=request.name,
            description=request.description,
            lora_tags=request.lora_tags,
            width=request.width,
            height=request.height,
            seed=request.seed
        )
        return TaskResponse(
            success=True,
            task_id=task_id,
            message=f"物品生成任务已启动: {request.name}",
            estimated_time=45
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"物品生成请求失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成物品失败: 物品名称={request.item_name}, 错误={str(e)}")


@router.post("/generate/scene", response_model=TaskResponse)
async def generate_scene(
    request: GenerateSceneRequest,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到场景生成请求: {request.name}")
        _validate_project(request.project_id)
        task_id, _ = await generator.generate_scene(
            project_id=request.project_id,
            name=request.name,
            description=request.description,
            lora_tags=request.lora_tags,
            width=request.width,
            height=request.height,
            seed=request.seed
        )
        return TaskResponse(
            success=True,
            task_id=task_id,
            message=f"场景生成任务已启动: {request.name}",
            estimated_time=50
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"场景生成请求失败: {e}")
        raise HTTPException(status_code=500, detail=f"生成场景失败: 场景名称={request.scene_name}, 错误={str(e)}")


@router.post("/generate/with-reference", response_model=TaskResponse)
async def generate_with_reference(
    request: GenerateWithReferenceRequest,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到单图引导生成请求，参考: {request.reference_asset_id}")
        _validate_project(request.project_id)
        library = generator.get_library(request.project_id)
        _validate_asset_exists(library, request.reference_asset_id)
        task_id, _ = await generator.generate_with_reference(
            project_id=request.project_id,
            prompt=request.prompt,
            reference_asset_id=request.reference_asset_id,
            strength=request.strength,
            width=request.width,
            height=request.height
        )
        return TaskResponse(
            success=True,
            task_id=task_id,
            message="单图引导生成任务已启动",
            estimated_time=70
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"单图引导生成失败: {e}")
        raise HTTPException(status_code=500, detail=f"引导生成失败: 错误={str(e)}")


@router.post("/generate/compose", response_model=TaskResponse)
async def compose_images(
    request: ComposeImagesRequest,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到图像合成请求: {request.asset_id1} + {request.asset_id2}")
        _validate_project(request.project_id)
        library = generator.get_library(request.project_id)
        _validate_asset_exists(library, request.asset_id1)
        _validate_asset_exists(library, request.asset_id2)
        task_id, _ = await generator.compose_images(
            project_id=request.project_id,
            prompt=request.prompt,
            asset_id1=request.asset_id1,
            asset_id2=request.asset_id2,
            composition=request.composition,
            image1_weight=request.image1_weight,
            image2_weight=request.image2_weight,
            width=request.width,
            height=request.height
        )
        return TaskResponse(
            success=True,
            task_id=task_id,
            message="图像合成任务已启动",
            estimated_time=80
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"图像合成失败: {e}")
        raise HTTPException(status_code=500, detail=f"图像合成失败: 错误={str(e)}")


# ============================================================
# 任务管理接口
# ============================================================

@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(
    task_id: str = Path(..., regex=r"^[a-zA-Z0-9_-]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        executor = generator.workflow_executor
        task = executor.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")

        response = TaskStatusResponse(
            task_id=task.task_id,
            project_id=task.project_id,
            workflow_name=task.workflow_name,
            status=task.status.value,
            created_at=task.created_at,
            started_at=task.started_at,
            completed_at=task.completed_at,
            duration=task.duration,
            retry_count=task.retry_count,
            can_retry=task.status == TaskStatus.FAILED and task.retry_count < 3
        )

        if task.status == TaskStatus.COMPLETED and task.result:
            response.result = {
                "asset_id": task.result.asset_id,
                "image_path": task.result.image_path,
                "width": task.result.width,
                "height": task.result.height,
                "file_size": task.result.file_size
            }
            response.message = f"{task.workflow_name or "图像生成"}任务已完成"
            response.progress = 1.0
        elif task.status == TaskStatus.RUNNING:
            response.message = f"{task.workflow_name or "图像生成"}任务进行中..."
            response.progress = task.progress or 0.5
        elif task.status == TaskStatus.FAILED:
            response.error_message = task.error_message or "未知错误"
            response.message = f"{task.workflow_name or "图像生成"}任务失败: {task.error_message or "未知错误"}"
        elif task.status == TaskStatus.PENDING:
            response.message = f"{task.workflow_name or "图像生成"}任务等待中"
            response.progress = 0.0

        return response
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询任务状态失败: {e}")
        raise HTTPException(status_code=500, detail=f"查询任务状态失败: 任务ID={task_id}, 错误={str(e)}")


@router.get("/tasks/{task_id}/result")
async def get_task_result(
    task_id: str = Path(..., regex=r"^[a-zA-Z0-9_-]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        task = generator.workflow_executor.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        if task.status != TaskStatus.COMPLETED:
            raise HTTPException(status_code=400, detail=f"任务未完成，状态: {task.status.value}")
        if not task.result:
            raise HTTPException(status_code=404, detail="任务结果不存在")

        return {
            "success": True,
            "task_id": task_id,
            "result": {
                "asset_id": task.result.asset_id,
                "image_path": task.result.image_path,
                "width": task.result.width,
                "height": task.result.height,
                "file_size": task.result.file_size,
                "format": getattr(task.result, "image_format", "png"),
                "metadata": task.result.metadata or {}
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取任务结果失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取任务结果失败: 任务ID={task_id}, 错误={str(e)}")



@router.get("/tasks/{task_id}/progress")
async def get_task_progress(
    task_id: str = Path(..., regex=r"^[a-zA-Z0-9_-]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    """查询任务进度（支持Redis进度跟踪）"""
    try:
        # 1. 先尝试从Redis进度跟踪器获取
        from backend.utils.distributed_adapter import get_progress_manager
        
        progress_manager = get_progress_manager()
        if progress_manager:
            try:
                # 尝试从Redis获取进度
                tracker = progress_manager.get_tracker(task_id)
                if tracker:
                    state = tracker.get_state()
                    return {
                        "success": True,
                        "task_id": task_id,
                        "progress": state.get("progress", 0.0),
                        "status": state.get("status", "running"),
                        "message": state.get("message", ""),
                        "elapsed_seconds": state.get("elapsed_seconds", 0),
                        "source": "redis"
                    }
            except Exception as e:
                logger.warning(f"Redis进度跟踪器查询失败: {e}")
        
        # 2. 降级：从任务执行器获取
        executor = generator.workflow_executor
        task = executor.get_task(task_id)
        if not task:
            raise HTTPException(status_code=404, detail=f"任务不存在: {task_id}")
        
        # 从任务状态推断进度
        progress = 0.0
        if task.status == TaskStatus.COMPLETED:
            progress = 100.0
        elif task.status == TaskStatus.FAILED:
            progress = 0.0
        elif task.status == TaskStatus.RUNNING:
            progress = 50.0  # 默认50%
        else:
            progress = 0.0
        
        return {
            "success": True,
            "task_id": task_id,
            "progress": progress,
            "status": task.status.value,
            "message": f"任务状态: {task.status.value}",
            "source": "executor"
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询任务进度失败: {e}")
        raise HTTPException(status_code=500, detail=f"查询进度失败: {str(e)}")

@router.post("/tasks/{task_id}/cancel")
async def cancel_task(
    task_id: str = Path(..., regex=r"^[a-zA-Z0-9_-]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        if not generator.workflow_executor.cancel(task_id):
            raise HTTPException(status_code=400, detail="任务无法取消")
        return {"success": True, "message": f"任务已取消: {task_id}"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"取消任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"取消任务失败: 任务ID={task_id}, 错误={str(e)}")


@router.post("/tasks/{task_id}/retry")
async def retry_task(
    task_id: str = Path(..., regex=r"^[a-zA-Z0-9_-]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        new_task_id = await generator.workflow_executor.retry(task_id)
        if not new_task_id:
            raise HTTPException(status_code=400, detail="任务无法重试")
        return {
            "success": True,
            "message": "任务已重新提交",
            "old_task_id": task_id,
            "new_task_id": new_task_id
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"重试任务失败: {e}")
        raise HTTPException(status_code=500, detail=f"重试任务失败: 任务ID={task_id}, 错误={str(e)}")


# ============================================================
# 素材库接口
# ============================================================

@router.get("/projects/{project_id}/assets")
async def list_project_assets(
    project_id: str = Path(..., min_length=3, max_length=64, regex=r"^[a-zA-Z0-9_-]+$"),
    asset_type: Optional[AssetType] = Query(None),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        _validate_project(project_id)
        library = generator.get_library(project_id)
        all_assets = library.list_assets(asset_type=asset_type)
        total = len(all_assets)
        assets_page = all_assets[offset:offset + limit]
        assets_data = [
            {
                "asset_id": a.asset_id,
                "asset_type": safe_enum_value(a.asset_type),
                "name": a.name,
                "description": a.description,
                "file_path": a.file_path,
                "width": a.width,
                "height": a.height,
                "file_size": a.file_size,
                "created_at": a.created_at.isoformat()
            }
            for a in assets_page
        ]
        return {
            "success": True,
            "total": total,
            "limit": limit,
            "offset": offset,
            "assets": assets_data
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取素材列表失败: {e}")
        raise HTTPException(status_code=500, detail="获取素材列表失败")


@router.get("/projects/{project_id}/assets/{asset_id}")
async def get_asset(
    project_id: str = Path(..., min_length=3, max_length=64, regex=r"^[a-zA-Z0-9_-]+$"),
    asset_id: str = Path(..., max_length=64, regex=r"^[a-zA-Z0-9_-]+$"),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        _validate_project(project_id)
        library = generator.get_library(project_id)
        asset = library.get_asset(asset_id)
        if not asset:
            raise HTTPException(status_code=404, detail=f"素材不存在: {asset_id}")
        return {
            "success": True,
            "asset": {
                "asset_id": asset.asset_id,
                "project_id": asset.project_id,
                "asset_type": safe_enum_value(asset.asset_type),
                "name": asset.name,
                "description": asset.description,
                "file_path": asset.file_path,
                "thumbnail_path": asset.thumbnail_path or "",
                "width": asset.width,
                "height": asset.height,
                "file_size": asset.file_size,
                "generation_params": asset.generation_params or {},
                "lora_tags": asset.lora_tags,
                "source_task_id": asset.source_task_id,
                "source_assets": asset.source_assets or [],
                "tags": asset.tags or [],
                "created_at": asset.created_at.isoformat(),
                "updated_at": asset.updated_at.isoformat() if asset.updated_at else None
            }
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取素材详情失败: {e}")
        raise HTTPException(status_code=500, detail="获取素材详情失败")


@router.post("/projects/{project_id}/assets/upload", response_model=UploadAssetResponse)
async def upload_asset(
    project_id: str = Path(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    file: UploadFile = File(...),
    asset_type: AssetType = Query(...),
    name: str = Query(..., min_length=1, max_length=128),
    description: str = Query("", max_length=2048),
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到素材上传请求: {name} ({asset_type})")
        _validate_project(project_id)

        if not file.content_type or not file.content_type.startswith("image/"):
            raise HTTPException(status_code=400, detail="只支持图片文件")

        asset_id = f"{asset_type.value}_{uuid.uuid4().hex[:12]}"
        ext = mimetypes.guess_extension(file.content_type) or ".png"
        project_dir = FilePath(f"data/assets/{project_id}")
        project_dir.mkdir(parents=True, exist_ok=True)
        file_path = project_dir / f"{asset_id}{ext}"

        async with aiofiles.open(file_path, "wb") as f:
            content = await file.read()
            await f.write(content)

        try:
            with Image.open(file_path) as img:
                width, height = img.size
        except UnidentifiedImageError:
            raise HTTPException(status_code=400, detail="无效的图片文件")

        file_size = file_path.stat().st_size
        library = generator.get_library(project_id)

        asset = Asset(
            asset_id=asset_id,
            project_id=project_id,
            asset_type=asset_type,
            name=name,
            description=description,
            file_path=str(file_path),
            width=width,
            height=height,
            file_size=file_size,
            created_at=datetime.utcnow()
        )
        library.add_asset(asset)
        library.save_metadata()

        logger.info(f"素材上传成功: {asset_id}")
        return UploadAssetResponse(
            success=True,
            asset_id=asset_id,
            message=f"素材上传成功: {name}",
            file_path=str(file_path)
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"素材上传失败: {e}")
        raise HTTPException(status_code=500, detail=f"素材上传失败: {str(e)}")


# ============================================================
# 分镜生成接口
# ============================================================

@router.post("/projects/{project_id}/generate-panel", response_model=TaskResponse)
async def generate_panel(
    project_id: str = Path(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    request: GeneratePanelRequest = ...,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到分镜生成请求: {request.panel_info.panel_id}")
        _validate_project(project_id)
        library = generator.get_library(project_id)

        for char_id in request.panel_info.characters:
            _validate_asset_exists(library, char_id)
        for item_id in request.panel_info.items:
            _validate_asset_exists(library, item_id)
        if request.panel_info.scene:
            _validate_asset_exists(library, request.panel_info.scene)

        task_id, _ = await generator.generate_panel(
            project_id=project_id,
            panel_id=request.panel_info.panel_id,
            scene_description=request.panel_info.description,
            panel_number=request.panel_info.sequence if request.panel_info.sequence else None,
            character_ids=request.panel_info.characters,
            item_ids=request.panel_info.items,
            scene_id=request.panel_info.scene,
            width=request.panel_info.width,
            height=request.panel_info.height,
            seed=request.panel_info.seed
        )
        return TaskResponse(
            success=True,
            task_id=task_id,
            message=f"分镜生成任务已启动: {request.panel_info.panel_id}",
            estimated_time=90
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"分镜生成失败: {e}")
        raise HTTPException(status_code=500, detail=f"分镜生成失败: {str(e)}")


@router.post("/projects/{project_id}/generate-all-panels", response_model=Dict[str, Any])
async def generate_all_panels(
    project_id: str = Path(..., min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_-]+$"),
    request: GenerateAllPanelsRequest = ...,
    generator: AssetGeneratorV2 = Depends(get_asset_generator)
):
    try:
        logger.info(f"收到批量分镜生成请求: {request.analysis_result_id}")
        _validate_project(project_id)

        # 假设你有一个服务获取分析结果
        from ..services.analysis_service import get_analysis_result
        analysis = await get_analysis_result(request.analysis_result_id)
        if not analysis or not analysis.panels:
            raise HTTPException(status_code=404, detail="分析结果或分镜配置不存在")

        semaphore = asyncio.Semaphore(request.max_concurrent)
        tasks = []

        async def submit_panel(panel_config):
            async with semaphore:
                task_id, _ = await generator.generate_panel(
                    project_id=project_id,
                    panel_id=panel_config.panel_id,
                    scene_description=panel_config.description,
                    character_ids=panel_config.characters,
                    item_ids=panel_config.items,
                    scene_id=panel_config.scene,
                    width=panel_config.width or 1024,
                    height=panel_config.height or 768,
                    seed=panel_config.seed or -1
                )
                return {"panel_id": panel_config.panel_id, "task_id": task_id}

        submit_tasks = [submit_panel(p) for p in analysis.panels]
        results = await asyncio.gather(*submit_tasks, return_exceptions=True)

        success = [r for r in results if not isinstance(r, Exception)]
        failed = [
            {"panel_id": p.panel_id, "error": str(e)}
            for p, e in zip(analysis.panels, results) if isinstance(e, Exception)
        ]

        return {
            "success": True,
            "message": f"已启动 {len(success)} 个分镜生成任务",
            "total": len(analysis.panels),
            "started": len(success),
            "failed": len(failed),
            "tasks": success,
            "failures": failed,
            "estimated_time_per_panel": 90
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"批量分镜生成失败: {e}")
        raise HTTPException(status_code=500, detail=f"批量分镜生成失败: {str(e)}")


# ============================================================
# 健康检查
# ============================================================

@router.get("/health")
async def health_check():
    try:
        workflow_count = len(os.listdir("data/workflow")) if os.path.exists("data/workflow") else 0
        return {
            "status": "healthy",
            "service": "image_generation",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "components": {
                "workflow_manager": workflow_count,
                "asset_generator": "ready",
                "storage": "writable" if os.access("data/assets", os.W_OK, effective_ids=True) else "readonly"
            }
        }
    except Exception as e:
        logger.error(f"健康检查失败: {e}")
        raise HTTPException(status_code=503, detail="服务不可用")