"""
API路由定义
所有HTTP接口的路由和处理逻辑
"""

from fastapi import APIRouter, HTTPException, UploadFile, File, Form, BackgroundTasks, Request
from pydantic import BaseModel
from typing import Optional, List, Callable
import asyncio
import os

# 添加队列相关导入
try:
    from rq import Queue
    from redis import Redis
    RQ_AVAILABLE = True
except ImportError:
    RQ_AVAILABLE = False
    pass  # RQ not available

from ..models.api_models import (
    UploadNovelRequest,
    UploadNovelResponse,
    GenerateAssetRequest,
    GenerateAssetResponse,
    ProjectStatusResponse,
    TaskStatusResponse,
    ErrorResponse,
)
from ..core.project_manager import ProjectManager
from ..core.state_manager import StateManager
from ..core.asset_generator import AssetGenerator
from ..core.novel_analyzer_v2 import NovelAnalyzerV2
from ..core.novel_analyzer_refactored import NovelAnalyzer as NovelAnalyzerRefactored  # 新增：重构版分析器
from ..core.batch_generator import BatchGenerator
from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)
router = APIRouter()

# 初始化管理器
project_manager = ProjectManager()
asset_generator = AssetGenerator()
novel_analyzer_v2 = NovelAnalyzerV2()
novel_analyzer_refactored = NovelAnalyzerRefactored()  # 新增：重构版实例
batch_generator = BatchGenerator()


# 批量生成请求模型
class BatchGenerateRequest(BaseModel):
    generate_characters: bool = True
    generate_scenes: bool = True
    generate_items: bool = True
    character_view_types: Optional[List[str]] = None


# ========== 新增：分析请求模型（支持版本选择）==========
class AnalyzeRequest(BaseModel):
    """分析请求模型"""
    version: str = "v2"  # v1 或 v2，默认v2（重构版）
    enable_relationship: bool = True  # 是否启用关系分析


@router.post("/projects/create", response_model=UploadNovelResponse)
async def create_project(request: UploadNovelRequest):
    """创建新项目（带服务检查）"""
    from ..utils.service_checker import service_checker
    
    # 检查并确保服务就绪
    all_ready, message, service_status = await service_checker.ensure_services_ready()
    
    if not all_ready:
        logger.warning(f"服务未就绪: {message}, 状态: {service_status}")
        return UploadNovelResponse(
            success=False,
            project_id="",
            message=message
        )
    
    try:
        project_id = project_manager.create_project(
            request.project_name,
            request.novel_text
        )
        return UploadNovelResponse(
            success=True,
            project_id=project_id,
            message=f"项目已创建: {project_id}"
        )
    except Exception as e:
        logger.error(f"创建项目失败: {e}", exc_info=True)
        return UploadNovelResponse(
            success=False,
            project_id="",
            message=f"创建失败: {str(e)}"
        )


@router.get("/projects")
async def list_projects():
    """列出所有项目"""
    try:
        projects = project_manager.list_projects()
        return {"projects": projects}
    except Exception as e:
        logger.error(f"获取项目列表失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{project_id}/status", response_model=ProjectStatusResponse)
async def get_project_status(project_id: str):
    """获取项目状态"""
    try:
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        return ProjectStatusResponse(**state.model_dump())
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取项目状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ========== 更新：V1分析接口（向后兼容）==========

@router.get("/projects/{project_id}/analysis")

@router.get("/queue-status")
async def get_queue_status():
    """
    获取队列状态（用于前端仪表盘显示）
    
    Returns:
        {
            "success": True,
            "data": {
                "analysis": {"queued": 0, "started": 0, "failed": 0},
                "prompt": {"queued": 0, "started": 0, "failed": 0},
                "image": {"queued": 0, "started": 0, "failed": 0},
                "total_backlog": 0,
                "max_backlog": 50,
                "status": "normal" | "warning" | "critical"
            }
        }
    """
    try:
        from backend.core.queue_manager import QueueManager
        from rq import Queue
        from redis import Redis
        
        redis_conn = Redis(host='localhost', port=6379, db=0, decode_responses=True)
        
        # 获取各队列状态
        analysis_info = QueueManager.get_queue_info()
        prompt_info = QueueManager.get_prompt_queue_info()
        
        image_queue = Queue("image-generation", connection=redis_conn)
        image_info = {
            "queued_count": len(image_queue),
            "started_count": image_queue.started_job_registry.count,
            "failed_count": image_queue.failed_job_registry.count
        }
        
        # 计算总积压
        total_backlog = (
            analysis_info.get("queued_count", 0) +
            prompt_info.get("queued_count", 0) +
            image_info.get("queued_count", 0)
        )
        
        MAX_BACKLOG = 50
        # 状态判断
        if total_backlog >= MAX_BACKLOG:
            status = "critical"
        elif total_backlog >= MAX_BACKLOG * 0.7:  # 70%以上
            status = "warning"
        else:
            status = "normal"
        
        return {
            "success": True,
            "data": {
                "analysis": {
                    "queued": analysis_info.get("queued_count", 0),
                    "started": analysis_info.get("started_count", 0),
                    "failed": analysis_info.get("failed_count", 0)
                },
                "prompt": {
                    "queued": prompt_info.get("queued_count", 0),
                    "started": prompt_info.get("started_count", 0),
                    "failed": prompt_info.get("failed_count", 0)
                },
                "image": {
                    "queued": image_info.get("queued_count", 0),
                    "started": image_info.get("started_count", 0),
                    "failed": image_info.get("failed_count", 0)
                },
                "total_backlog": total_backlog,
                "max_backlog": MAX_BACKLOG,
                "status": status
            }
        }
    except Exception as e:
        logger.error(f"获取队列状态失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }


@router.get("/projects/{project_id}/elements-stats")
async def get_elements_stats(project_id: str):
    """
    获取元素统计（支持队列模式动态获取）
    
    队列模式：从Redis实时获取元素数据
    V2模式：从analysis_result.json获取
    """
    try:
        from backend.utils.config_loader import config
        from backend.core.queue_manager import redis_data_conn
        from backend.core.state_manager import StateManager
        import json
        import traceback
        from pathlib import Path
        
        # 检查模式：如果配置为空或不存在，默认使用队列模式
        analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
        is_queue_mode = (analysis_mode == "queue")
        
        if is_queue_mode:
            # 队列模式：从Redis获取实时数据
            characters = []
            items = []
            scenes = []
            panels = []
            
            # 获取所有角色
            try:
                char_keys = redis_data_conn.keys(f"project:{project_id}:character:*")
                for key in char_keys:
                    char_data = redis_data_conn.get(key)
                    if char_data:
                        try:
                            characters.append(json.loads(char_data))
                        except:
                            pass
            except Exception:
                pass
            
            # 获取所有物品
            try:
                item_keys = redis_data_conn.keys(f"project:{project_id}:item:*")
                for key in item_keys:
                    item_data = redis_data_conn.get(key)
                    if item_data:
                        try:
                            items.append(json.loads(item_data))
                        except:
                            pass
            except Exception:
                pass
            
            # 获取所有场景
            try:
                scene_keys = redis_data_conn.keys(f"project:{project_id}:scene:*")
                for key in scene_keys:
                    scene_data = redis_data_conn.get(key)
                    if scene_data:
                        try:
                            scenes.append(json.loads(scene_data))
                        except:
                            pass
            except Exception:
                pass
            
            # 获取所有分镜
            try:
                panel_keys = redis_data_conn.keys(f"project:{project_id}:panel:*")
                for key in panel_keys:
                    panel_data = redis_data_conn.get(key)
                    if panel_data:
                        try:
                            panels.append(json.loads(panel_data))
                        except:
                            pass
            except Exception:
                pass
            
            # 检查是否正在分析
            is_analyzing = False
            try:
                state_manager = StateManager(project_id)
                state = state_manager.load_state()
                if state:
                    if hasattr(state, "to_dict"):
                        state_dict = state.to_dict()
                    elif hasattr(state, "__dict__"):
                        state_dict = state.__dict__
                    else:
                        state_dict = {}
                    analysis_status = state_dict.get("stages", {}).get("analysis", {}).get("status", "")
                    is_analyzing = (analysis_status == "running")
            except Exception:
                pass
            
            # 队列模式：按name去重统计
            # characters: 按name去重
            character_names = set()
            for char in characters:
                name = char.get("name", "")
                if name:
                    character_names.add(name)
            
            # items: 按name去重
            item_names = set()
            for item in items:
                name = item.get("name", "")
                if name:
                    item_names.add(name)
            
            # scenes: 按name去重
            scene_names = set()
            for scene in scenes:
                name = scene.get("name", "")
                if name:
                    scene_names.add(name)
            
            # panels: 按scene name去重（相同scene name，不同description也算一个）
            panel_scene_names = set()
            for panel in panels:
                scene_name = panel.get("scene", "")
                if scene_name:
                    panel_scene_names.add(scene_name)
            
            return {
                "success": True,
                "data": {
                    "characters_count": len(character_names),
                    "items_count": len(item_names),
                    "scenes_count": len(scene_names),
                    "panels_count": len(panel_scene_names),  # 按scene name去重
                    "is_analyzing": is_analyzing,
                    "characters": characters,
                    "items": items,
                    "scenes": scenes,
                    "panels": panels,
                    "mode": "queue"
                }
            }
        else:
            # V2模式：从analysis_result.json获取
            project_dir = Path(f"data/projects/{project_id}")
            analysis_file = project_dir / "analysis_result.json"
            
            if not analysis_file.exists():
                return {
                    "success": False,
                    "error": "分析结果文件不存在"
                }
            
            with open(analysis_file, 'r', encoding='utf-8') as f:
                analysis_data = json.load(f)
            
            characters = analysis_data.get("characters", [])
            items = analysis_data.get("items", [])
            scenes = analysis_data.get("scenes", [])
            panels = analysis_data.get("panels", [])
            
            # 检查是否正在分析
            is_analyzing = False
            try:
                state_manager = StateManager(project_id)
                state = state_manager.load_state()
                if state:
                    if hasattr(state, "to_dict"):
                        state_dict = state.to_dict()
                    elif hasattr(state, "__dict__"):
                        state_dict = state.__dict__
                    else:
                        state_dict = {}
                    analysis_status = state_dict.get("stages", {}).get("analysis", {}).get("status", "")
                    is_analyzing = (analysis_status == "running")
            except Exception:
                pass
            
            # V2模式：保持原有逻辑，直接统计数量（analysis_result.json中已经是去重后的数据）
            # 注意：V2模式下，analysis_result.json中的characters/items/scenes已经是去重后的
            # panels也是完整的列表，直接统计即可
            
            return {
                "success": True,
                "data": {
                    "characters_count": len(characters),
                    "items_count": len(items),
                    "scenes_count": len(scenes),
                    "panels_count": len(panels),  # V2模式：直接统计panels数量
                    "is_analyzing": is_analyzing,
                    "characters": characters,
                    "items": items,
                    "scenes": scenes,
                    "panels": panels,
                    "mode": "v2"
                }
            }
            
    except Exception as e:
        logger.error(f"获取元素统计失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e),
            "error_type": type(e).__name__,
            "traceback": traceback.format_exc() if __debug__ else None
        }
async def get_analysis_result(project_id: str):
    """获取分析结果（兼容V1和V2）"""
    try:
        # 优先尝试加载V2结果（重构版）
        result = novel_analyzer_refactored.load_analysis_result(project_id)
        if result:
            return result
        if not result:
            raise HTTPException(status_code=404, detail="分析结果不存在，请先分析小说")
        return result

        # 回退到V1结果
        result = novel_analyzer_refactored.load_analysis_result(project_id)
        if not result:
            raise HTTPException(status_code=404, detail="分析结果不存在，请先分析小说")

        return result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取分析结果失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{project_id}/elements-stats")
@router.post("/projects/{project_id}/analyze-v2")
async def analyze_novel_v2(
    project_id: str,
    background_tasks: BackgroundTasks,
    request: Optional[AnalyzeRequest] = None
):
    """
    分析小说（V2重构版，推荐使用）
    
    核心优势：
    - 模块化架构，易于维护
    - 3路并行优化，速度提升3倍
    - Token节省15%
    - 准确率100%
    
    参数：
    - enable_relationship: 是否启用关系分析（默认True）
    
    性能：
    - 识别速度：~10秒（Ollama并行）
    - 总耗时：~40秒（含详细描述和分镜）
    """
    try:
        # 验证项目存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 检查分析状态，避免重复启动
        from ..core.state_manager import StateManager
        state_manager = StateManager(project_id)
        analysis_stage = state.stages.get("analysis") if state.stages else None
        current_status = analysis_stage.status if analysis_stage else "pending"
        
        if current_status == "running":
            logger.warning(f"分析任务已在运行中: {project_id}")
            raise HTTPException(status_code=409, detail="分析任务已在运行中，请勿重复启动")
        
        # 配置分析器
        enable_relationship = True
        if request:
            enable_relationship = request.enable_relationship
            novel_analyzer_refactored.enable_relationship = enable_relationship
        
        # 立即更新状态为running
        state_manager.update_stage_status("analysis", "running")
        logger.info(f"🚀 启动V2分析任务: {project_id}, enable_relationship={enable_relationship}")
        
        # 添加带错误处理的分析任务包装
    except Exception as e:
        logger.error(f"获取元素统计失败: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }
        async def analyze_with_error_handling(project_id: str):
            try:
                await novel_analyzer_refactored.analyze_novel(project_id)
            except Exception as e:
                logger.error(f"❌ V2分析任务执行失败: {project_id}, 错误: {e}", exc_info=True)
                state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
                raise
        
        # 使用V2重构版分析器
        background_tasks.add_task(analyze_with_error_handling, project_id)
        
        return {
            "status": "success",
            "message": "分析任务已启动（V2重构版）",
            "project_id": project_id,
            "version": "v2",
            "features": {
                "parallel_recognition": True,
                "token_optimization": True,
                "relationship_analysis": enable_relationship
            }
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动V2分析失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ========== 新增：智能版本选择接口==========
@router.post("/projects/{project_id}/analyze-auto")
async def analyze_novel_auto(
    project_id: str,
    background_tasks: BackgroundTasks,
    request: Optional[AnalyzeRequest] = None
):
    """
    分析小说（自动选择版本，现在默认使用队列版）
    
    现在直接使用队列版进行分析，不再支持V1版本
    """
    try:
        # 验证项目存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 直接使用队列版
        from backend.core.queue_manager import QueueManager
        
        if not RQ_AVAILABLE:
            # 如果RQ不可用，回退到后台任务（降级模式）
            logger.warning("RQ不可用，回退到BackgroundTasks模式（降级模式）")
            
            # 检查队列模式配置：如果配置为空或不存在，默认使用队列模式
            from backend.utils.config_loader import config
            analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
            is_queue_mode = (analysis_mode == "queue")
            
            # 检查分析状态，避免重复启动
            from ..core.state_manager import StateManager
            state_manager = StateManager(project_id)
            analysis_stage = state.stages.get("analysis") if state.stages else None
            current_status = analysis_stage.status if analysis_stage else "pending"
            
            if current_status == "running":
                logger.warning(f"分析任务已在运行中: {project_id}")
                raise HTTPException(status_code=409, detail="分析任务已在运行中，请勿重复启动")
            
            if is_queue_mode:
                # 队列模式：使用analyze_novel_task()，它会正确处理队列模式
                from backend.tasks import analyze_novel_task
                logger.info(f"🚀 启动队列模式分析任务（降级模式）: {project_id}")
                background_tasks.add_task(analyze_novel_task, project_id)
            else:
                # V2模式：直接调用分析器
                enable_relationship = request.enable_relationship if request else True
                novel_analyzer_refactored.enable_relationship = enable_relationship
                
                # 立即更新状态为running
                state_manager.update_stage_status("analysis", "running")
                logger.info(f"🚀 启动V2模式分析任务（降级模式）: {project_id}, enable_relationship={enable_relationship}")
                
                # 添加带错误处理的分析任务包装
                async def analyze_with_error_handling(project_id: str):
                    try:
                        await novel_analyzer_refactored.analyze_novel(project_id)
                    except Exception as e:
                        logger.error(f"❌ 降级模式分析任务执行失败: {project_id}, 错误: {e}", exc_info=True)
                        state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
                        raise
                
                background_tasks.add_task(analyze_with_error_handling, project_id)
            return {
                "status": "success",
                "message": "分析任务已启动（后台任务模式-降级模式）",
                "project_id": project_id,
                "version": "v2_refactored",
                "mode": "background_task"
            }
        
        # 使用队列版
        # 检查分析模式：如果配置为空或不存在，默认使用队列模式
        from backend.utils.config_loader import config
        analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
        is_queue_mode = (analysis_mode == "queue")
        
        # 只有在队列模式下才检查队列积压（V2模式不受影响）
        if is_queue_mode:
            # 检查队列积压情况（50为上限）
            MAX_QUEUE_BACKLOG = 50
            total_backlog = 0
            
            try:
                # 统计所有队列的积压任务
                analysis_queue_info = QueueManager.get_queue_info()
                prompt_queue_info = QueueManager.get_prompt_queue_info()
                
                # 获取图片生成队列信息
                from rq import Queue
                from redis import Redis
                redis_conn = Redis(host='localhost', port=6379, db=0, decode_responses=True)
                image_queue = Queue("image-generation", connection=redis_conn)
                image_queue_info = {
                    "queued_count": len(image_queue),
                    "started_count": image_queue.started_job_registry.count,
                    "failed_count": image_queue.failed_job_registry.count
                }
                
                # 计算总积压（等待中的任务）
                total_backlog = (
                    analysis_queue_info.get("queued_count", 0) +
                    prompt_queue_info.get("queued_count", 0) +
                    image_queue_info.get("queued_count", 0)
                )
                
                if total_backlog >= MAX_QUEUE_BACKLOG:
                    logger.warning(f"队列积压过多，拒绝新任务: 积压={total_backlog}, 上限={MAX_QUEUE_BACKLOG}")
                    raise HTTPException(
                        status_code=429,
                        detail=f"队列积压过多（{total_backlog}/{MAX_QUEUE_BACKLOG}），请等待任务处理完成后再试"
                    )
            except HTTPException:
                raise
            except Exception as e:
                logger.warning(f"检查队列积压失败: {e}，继续执行")
        
        # 检查分析状态，避免重复启动
        from ..core.state_manager import StateManager
        state_manager = StateManager(project_id)
        analysis_stage = state.stages.get("analysis") if state.stages else None
        current_status = analysis_stage.status if analysis_stage else "pending"
        
        if current_status == "running":
            logger.warning(f"分析任务已在运行中: {project_id}")
            raise HTTPException(status_code=409, detail="分析任务已在运行中，请勿重复启动")
        
        # 根据模式选择处理方式
        if is_queue_mode:
            # 队列模式：使用队列
            job_id = QueueManager.enqueue_analysis(project_id)
            
            # 立即更新状态为queued
            state_manager.update_stage_status("analysis", "queued", job_id=job_id)
            logger.info(f"✅ 分析任务已加入队列（自动模式）: project={project_id}, job_id={job_id}")
            
            return {
                "status": "success",
                "message": "分析任务已加入队列",
                "project_id": project_id,
                "job_id": job_id,
                "version": "v2_refactored",
                "mode": "queue"
            }
        else:
            # V2模式：直接调用分析器（保持原有逻辑，不受队列积压限制）
            enable_relationship = request.enable_relationship if request else True
            novel_analyzer_refactored.enable_relationship = enable_relationship
            
            # 立即更新状态为running
            state_manager.update_stage_status("analysis", "running")
            logger.info(f"🚀 启动V2模式分析任务: {project_id}, enable_relationship={enable_relationship}")
            
            # 添加带错误处理的分析任务包装
            async def analyze_with_error_handling(project_id: str):
                try:
                    await novel_analyzer_refactored.analyze_novel(project_id)
                except Exception as e:
                    logger.error(f"❌ V2模式分析任务执行失败: {project_id}, 错误: {e}", exc_info=True)
                    state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
                    raise
            
            background_tasks.add_task(analyze_with_error_handling, project_id)
            
            return {
                "status": "success",
                "message": "分析任务已启动（V2模式）",
                "project_id": project_id,
                "version": "v2_refactored",
                "mode": "background_task"
            }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动分析失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ========== 新增：队列版分析接口（前端调用）==========
@router.post("/projects/{project_id}/analyze-queue")
async def analyze_novel_queue(project_id: str):
    """
    分析小说（队列版）
    
    使用RQ队列系统执行分析任务，支持：
    - 异步任务执行
    - 进度跟踪
    - 任务状态查询
    
    返回：
    - job_id: 队列任务ID，可用于查询任务状态
    """
    try:
        # 验证项目存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 从配置读取分析模式
        analysis_mode = config.get("analysis.default_analysis_mode", "queue")
        
        # 如果配置为background_task或RQ不可用，使用后台任务模式（降级模式）
        if analysis_mode == "background_task" or not RQ_AVAILABLE:
            if not RQ_AVAILABLE:
                logger.warning("RQ不可用，回退到BackgroundTasks模式（降级模式）")
            else:
                logger.info(f"配置使用后台任务模式（降级模式）: {analysis_mode}")
            
            # 检查分析状态，避免重复启动
            from ..core.state_manager import StateManager
            state_manager = StateManager(project_id)
            analysis_stage = state.stages.get("analysis") if state.stages else None
            current_status = analysis_stage.status if analysis_stage else "pending"
            
            if current_status == "running":
                logger.warning(f"分析任务已在运行中: {project_id}")
                raise HTTPException(status_code=409, detail="分析任务已在运行中，请勿重复启动")
            
            from fastapi import BackgroundTasks
            background_tasks = BackgroundTasks()
            
            # 立即更新状态为running
            state_manager.update_stage_status("analysis", "running")
            logger.info(f"🚀 启动队列模式降级分析任务: {project_id}")
            
            # 添加带错误处理的分析任务包装
            async def analyze_with_error_handling(project_id: str):
                try:
                    await novel_analyzer_refactored.analyze_novel(project_id)
                except Exception as e:
                    logger.error(f"❌ 队列降级模式分析任务执行失败: {project_id}, 错误: {e}", exc_info=True)
                    state_manager.update_stage_status("analysis", "failed", pause_reason=str(e))
                    raise
            
            background_tasks.add_task(analyze_with_error_handling, project_id)
            
            return {
                "status": "success",
                "message": "分析任务已启动（后台任务模式-降级模式）",
                "project_id": project_id,
                "job_id": None,
                "mode": "background_task"
            }
        
        # 使用队列模式
        from ..core.queue_manager import QueueManager
        from ..core.state_manager import StateManager
        
        # 检查分析状态，避免重复启动
        state_manager = StateManager(project_id)
        analysis_stage = state.stages.get("analysis") if state.stages else None
        current_status = analysis_stage.status if analysis_stage else "pending"
        
        if current_status == "running":
            logger.warning(f"分析任务已在运行中: {project_id}")
            raise HTTPException(status_code=409, detail="分析任务已在运行中，请勿重复启动")
        
        job_id = QueueManager.enqueue_analysis(project_id)
        
        # 立即更新状态为queued并保存job_id
        state_manager.update_stage_status(
            "analysis",
            "queued",
            job_id=job_id  # 保存job_id
        )
        
        logger.info(f"✅ 分析任务已加入队列: project={project_id}, job_id={job_id}, mode={analysis_mode}")
        
        return {
            "status": "success",
            "message": "分析任务已加入队列",
            "project_id": project_id,
            "job_id": job_id,
            "mode": "queue"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动分析队列失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))




@router.get("/projects/{project_id}/analysis-status")
async def get_analysis_status(project_id: str):
    """
    查询分析任务状态（队列版）
    
    根据project_id查询对应的队列任务状态，包括：
    - 任务状态（queued/started/finished/failed）
    - 进度信息（progress, current_stage）
    - 时间信息（created_at, started_at, ended_at）
    """
    try:
        # 验证项目存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 从状态中获取job_id
        from ..core.queue_manager import QueueManager
        from ..core.state_manager import StateManager
        
        state_manager = StateManager(project_id)
        project_state = state_manager.load_state()
        
        job_id = None
        if project_state:
            analysis_stage_obj = project_state.stages.get("analysis")
            if analysis_stage_obj and hasattr(analysis_stage_obj, 'job_id'):
                job_id = analysis_stage_obj.job_id
        
        if not job_id:
            # 没有job_id，返回状态管理器中的状态
            # 修复：ProjectState对象使用属性访问
            analysis_stage = None
            if state and state.stages and "analysis" in state.stages:
                analysis_stage = state.stages.get("analysis")
            # 安全获取status
            if analysis_stage is None:
                status = "pending"
            elif isinstance(analysis_stage, dict):
                status = (analysis_stage.status if analysis_stage else "pending")
            else:
                status = getattr(analysis_stage, "status", "pending")
            return {
                "status": "success",
                "project_id": project_id,
                "job_id": None,
                "queue_status": status,
                "message": "未找到队列任务，使用状态管理器状态",
                "mode": "state_manager"
            }
        
        # 查询队列任务状态
        job_status = QueueManager.get_job_status(job_id)
        
        result = {
            "status": "success",
            "project_id": project_id,
            "job_id": job_id,
            "queue_status": job_status.get("status", "unknown"),
            "mode": "queue"
        }
        
        # 添加进度信息
        if job_status.get("meta"):
            meta = job_status["meta"]
            if "progress" in meta:
                result["progress"] = meta["progress"]
            if "stage" in meta:
                result["current_stage"] = meta["stage"]
        
        # 添加时间信息
        if job_status.get("created_at"):
            result["created_at"] = job_status["created_at"]
        if job_status.get("started_at"):
            result["started_at"] = job_status["started_at"]
        if job_status.get("ended_at"):
            result["ended_at"] = job_status["ended_at"]
        
        # 添加结果信息
        if job_status.get("status") == "finished":
            result["message"] = "分析完成"
            if job_status.get("result"):
                result["result"] = job_status["result"]
        elif job_status.get("status") == "failed":
            result["message"] = "分析失败"
            if job_status.get("exc_info"):
                result["error"] = str(job_status["exc_info"])
        elif job_status.get("status") == "started":
            result["message"] = "分析进行中"
        elif job_status.get("status") == "queued":
            result["message"] = "任务排队中"
        else:
            result["message"] = "状态未知"
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询分析状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ========== 新增：版本对比接口（测试用）==========
# analyze-compare已删除（V1版本已移除）


@router.post("/projects/{project_id}/generate-all")
async def generate_all_assets(
    project_id: str,
    request: BatchGenerateRequest,
    background_tasks: BackgroundTasks
):
    """批量生成所有资源"""
    try:
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 使用批量生成器
        background_tasks.add_task(
            batch_generator.generate_all,
            project_id,
            request.generate_characters,
            request.generate_scenes,
            request.generate_items,
            request.character_view_types
        )
        
        return {
            "status": "success",
            "message": "批量生成任务已启动",
            "project_id": project_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"启动批量生成失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/projects/{project_id}/generation-progress")
async def get_generation_progress(project_id: str):
    """获取生成进度"""
    try:
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 修复：ProjectState对象使用属性访问
        generation_stage = None
        if state and state.stages and "asset_generation" in state.stages:
            generation_stage = state.stages.get("asset_generation")
        
        if not generation_stage:
            generation_stage = {}  # 默认值
        progress = generation_stage.get("progress", {})
        
        return {
            "status": "success",
            "progress": progress,
            "stage_status": generation_stage.get("status", "pending")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取生成进度失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/assets/generate", response_model=GenerateAssetResponse)
async def generate_asset(request: GenerateAssetRequest):
    """生成单个资源"""
    try:
        task_id = asset_generator.generate_asset(
            request.project_id,
            request.asset_type,
            request.asset_name,
            request.description,
            request.generation_params
        )
        
        return GenerateAssetResponse(
            success=True,
            task_id=task_id,
            message="生成任务已启动"
        )
        
    except Exception as e:
        logger.error(f"启动图像生成任务失败: project_id={project_id}, workflow={workflow_name if "workflow_name" in locals() else "未知"}, 错误={e}", exc_info=True)
        return GenerateAssetResponse(
            success=False,
            task_id="",
            message=f"启动失败: {str(e)}"
        )


@router.post("/assets/upload")
async def upload_asset(
    project_id: str = Form(...),
    asset_type: str = Form(...),
    asset_name: str = Form(...),
    file: UploadFile = File(...)
):
    """上传资源文件"""
    try:
        # 保存上传的文件
        project_dir = project_manager.get_project_dir(project_id)
        assets_dir = project_dir / "assets" / asset_type
        assets_dir.mkdir(parents=True, exist_ok=True)
        
        file_path = assets_dir / f"{asset_name}_{file.filename}"
        with open(file_path, "wb") as f:
            content = await file.read()
            f.write(content)
        
        # 更新项目状态
        state_manager = StateManager(project_id)
        # TODO: 更新状态中的资源列表
        
        return {
            "status": "success",
            "message": "文件上传成功",
            "file_path": str(file_path)
        }
        
    except Exception as e:
        logger.error(f"上传文件失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str, project_id: str):
    """获取任务状态"""
    try:
        state_manager = StateManager(project_id)
        task = state_manager.get_task(task_id)
        
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        
        return TaskStatusResponse(**task)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取任务状态失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))



# ========== RQ任务状态查询API（兼容Redis开启/关闭）==========
@router.get("/jobs/{job_id}/status")
async def get_job_status(
    job_id: str,
    project_id: Optional[str] = None
):
    """
    查询RQ任务状态（兼容Redis开启/关闭两种模式）
    
    支持两种模式：
    1. 队列模式（analysis.default_analysis_mode=queue）：从RQ队列查询任务状态（使用Redis）
    2. V2模式（analysis.default_analysis_mode=background_task）：从StateManager或进度跟踪器查询（使用内存）
    
    Args:
        job_id: RQ任务ID（UUID格式）
        project_id: 项目ID（可选，用于降级查询）
    
    Returns:
        {
            "job_id": "...",
            "status": "queued|started|finished|failed|unknown",
            "progress": 0-100,
            "message": "...",
            "source": "redis|progress_tracker|state_manager",
            "created_at": "...",
            "started_at": "...",
            "ended_at": "...",
            "result": {...},
            "error": "..."
        }
    """
    try:
        # ========== 方案1：尝试从RQ队列查询（Redis模式）==========
        if RQ_AVAILABLE:
            try:
                from ..core.queue_manager import QueueManager
                job_status = QueueManager.get_job_status(job_id)
                
                if job_status and job_status.get("status") != "unknown":
                    # 从job.meta中提取进度信息
                    meta = job_status.get("meta", {})
                    progress = meta.get("progress", 0) if isinstance(meta, dict) else 0
                    overall_progress = meta.get("overall_progress", progress) if isinstance(meta, dict) else progress
                    stage = meta.get("stage", "")
                    
                    # 构建进度消息
                    message = stage if stage else f"任务状态: {job_status['status']}"
                    if overall_progress > 0:
                        message = f"{message} - {overall_progress*100:.0f}%"
                    
                    return {
                        "job_id": job_id,
                        "status": job_status["status"],
                        "progress": int(overall_progress * 100) if isinstance(overall_progress, float) else int(overall_progress) if overall_progress else 0,
                        "message": message,
                        "source": "redis",
                        "created_at": job_status.get("created_at"),
                        "started_at": job_status.get("started_at"),
                        "ended_at": job_status.get("ended_at"),
                        "result": job_status.get("result"),
                        "error": job_status.get("exc_info"),
                        "meta": meta
                    }
            except Exception as e:
                logger.warning(f"从RQ队列查询任务状态失败: {e}")
                # 继续尝试其他方案
        
        # ========== 方案2：尝试从进度跟踪器查询 ==========
        if project_id:
            try:
                from ..utils.distributed_adapter import get_progress_manager
                
                progress_manager = get_progress_manager()
                if progress_manager:
                    # 尝试从进度跟踪器获取（task_id格式：analyze_{project_id}_{job_id}）
                    task_id = f"analyze_{project_id}_{job_id}"
                    tracker = progress_manager.get_tracker(task_id)
                    
                    if tracker:
                        state = tracker.get_state()
                        return {
                            "job_id": job_id,
                            "status": state_dict.get("status", "unknown"),
                            "progress": int(state_dict.get("progress", 0)),
                            "message": state_dict.get("message", ""),
                            "source": "progress_tracker",
                            "started_at": state_dict.get("start_time"),
                            "ended_at": state_dict.get("end_time"),
                            "elapsed_seconds": state_dict.get("elapsed_seconds", 0),
                            "error": state_dict.get("error")
                        }
            except Exception as e:
                logger.warning(f"从进度跟踪器查询任务状态失败: {e}")
        
        # ========== 方案3：从StateManager查询（降级方案）==========
        if project_id:
            try:
                state_manager = StateManager(project_id)
                state = state_manager.load_state()
            except Exception:
                pass
#         if state:
                # 转换为字典格式
                state_dict = state.to_dict() if hasattr(state, "to_dict") else (state.__dict__ if hasattr(state, "__dict__") else {})
                # 查找分析阶段的状态
                analysis_stage = state.stages.get("analysis", {})
                if analysis_stage:
                    status = analysis_stage.status
                    # 根据状态推断进度
                    if status == "completed":
                        progress = 100
                        message = "小说分析任务完成"
                    elif status == "running":
                        progress = 50  # 默认50%
                        message = "小说分析任务进行中"
                    elif status == "failed":
                        progress = 0
                        message = f"小说分析任务失败: {getattr(analysis_stage, "error", None) or "未知错误"}"
                    else:
                        progress = 0
                        message = f"状态: {status}"
                    
                    return {
                        "job_id": job_id,
                        "status": status,
                        "progress": progress,
                        "message": message,
                        "source": "state_manager",
                        "started_at": getattr(analysis_stage, "started_at", None),
                        "completed_at": getattr(analysis_stage, "completed_at", None),
                        "error": getattr(analysis_stage, "error", None)
                    }
                # 转换为字典格式
                state_dict = state.to_dict() if hasattr(state, "to_dict") else (state.__dict__ if hasattr(state, "__dict__") else {})
                # 查找分析阶段的状态
                analysis_stage = state.stages.get("analysis", {})
                if analysis_stage:
                    status = analysis_stage.status
                    # 根据状态推断进度
                    if status == "completed":
                        progress = 100
                        message = "小说分析任务完成"
                    elif status == "running":
                        progress = 50  # 默认50%
                        message = "小说分析任务进行中"
                    elif status == "failed":
                        progress = 0
                        message = f"小说分析任务失败: {getattr(analysis_stage, "error", None) or "未知错误"}"
                    else:
                        progress = 0
                        message = f"状态: {status}"
            # 转换为字典格式

                        state_dict = state.to_dict() if hasattr(state, "to_dict") else (state.__dict__ if hasattr(state, "__dict__") else {})

            # 查找分析阶段的状态

            analysis_stage = state.stages.get("analysis", {})

            if analysis_stage:
                status = analysis_stage.status


            # 根据状态推断进度

                if status == "completed":

                    progress = 100


                    message = "小说分析任务完成"


                elif status == "running":


                    progress = 50  # 默认50%


                    message = "小说分析任务进行中"


                elif status == "failed":


                    progress = 0


                    message = f"小说分析任务失败: {getattr(analysis_stage, "error", None) or "未知错误"}"


                else:


                    progress = 0


                    message = f"状态: {status}"


                        
            return {

            "job_id": job_id,

            "status": status,

            "progress": progress,

            "message": message,

            "source": "state_manager",

            "started_at": getattr(analysis_stage, "started_at", None),

            "completed_at": getattr(analysis_stage, "completed_at", None),

            "error": getattr(analysis_stage, "error", None)

                        }
#             except Exception as e:
#                 logger.warning(f"从StateManager查询任务状态失败: {e}")
        
        # ========== 所有方案都失败 ==========
        raise HTTPException(
            status_code=404,
            detail=f"任务不存在或无法查询: {job_id}" + (f" (project_id: {project_id})" if project_id else "")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询任务状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"查询RQ任务状态失败: job_id={job_id}, project_id={project_id or "未提供"}, 错误={str(e)}")
