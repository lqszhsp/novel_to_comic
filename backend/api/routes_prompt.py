"""
Prompt API路由
处理prompt的读取、更新和选择
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, Dict, Any, Tuple
from pathlib import Path
import json

from ..utils import get_logger
from backend.utils.prompt_debug import prompt_debug_log, prompt_debug_timer
from ..core.project_manager import ProjectManager

logger = get_logger(__name__)
router = APIRouter()

project_manager = ProjectManager()


class PromptUpdateRequest(BaseModel):
    """Prompt更新请求"""
    selected_prompt_id: Optional[str] = None
    prompt_id: Optional[str] = None
    final: Optional[str] = None


def _check_analysis_result(project_dir: Path) -> Tuple[bool, Optional[str]]:
    """
    检查分析结果是否存在
    
    Returns:
        (exists, message): 分析结果是否存在，以及提示信息
    """
    analysis_file = project_dir / "analysis_result.json"
    if not analysis_file.exists():
        return False, "分析结果不存在，请先完成小说分析"
    
    try:
        with open(analysis_file, 'r', encoding='utf-8') as f:
            analysis_data = json.load(f)
        
        panels = analysis_data.get('panels', [])
        if not panels:
            return False, "分析结果中没有分镜数据，请重新分析"
        
        return True, f"分析结果存在，包含 {len(panels)} 个分镜"
    except Exception as e:
        logger.warning(f"读取分析结果失败: {e}")
        return False, "分析结果文件格式错误"


@router.get("/projects/{project_id}/panel/{panel_id}/prompts")
async def get_panel_prompts(project_id: str, panel_id: int):
    # Prompt Debug: API调用开始
    with prompt_debug_timer(logger, "api_call", f"get_panel_prompts: project={project_id}, panel={panel_id}"):
        prompt_debug_log(logger, "api_call", "get_panel_prompts开始", {"project_id": project_id, "panel_id": panel_id})
    """
    获取指定分镜的Prompt数据
    
    Args:
        project_id: 项目ID
        panel_id: 分镜ID（从1开始）
    
    Returns:
        {
            "prompts": [...],  # 3个变体
            "selected_prompt_id": "prompt_1_v1",
            "panel_description": "..."
        }
    """
    try:
        prompt_debug_log(logger, "api_call", "开始处理get_panel_prompts请求", {"project_id": project_id, "panel_id": panel_id})
        # 检查项目是否存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # ========== 检查模式 ==========
        from backend.utils.config_loader import config
        from backend.core.queue_manager import QueueManager
        
        analysis_mode = config.get("analysis.default_analysis_mode", "background_task")
        is_queue_mode = (analysis_mode == "queue")
        
        # ========== 队列模式：从Redis读取 ==========
        if is_queue_mode:
            prompt_data = QueueManager.get_panel_prompts(project_id, panel_id)
            if prompt_data:
                return {
                    "prompts": prompt_data.get("prompts", []),
                    "selected_prompt_id": prompt_data.get("selected_prompt_id"),
                    "panel_description": prompt_data.get("panel_description", ""),
                    "status": prompt_data.get("status", "generated")
                }
            else:
                # Redis中没有数据，检查是否在队列中
                raise HTTPException(
                    status_code=404,
                    detail=f"分镜 {panel_id} 的Prompt数据不存在（队列模式）。可能正在生成中，请稍后重试。"
                )
        
        # ========== V2/降级模式：从文件读取 ==========
        project_dir = project_manager.get_project_dir(project_id)
        prompts_file = project_dir / "prompts.json"
        
        # 如果文件不存在或为空，检查分析结果
        if not prompts_file.exists():
            has_analysis, analysis_msg = _check_analysis_result(project_dir)
            if has_analysis:
                raise HTTPException(
                    status_code=404, 
                    detail="Prompt文件不存在，请先生成Prompt。分析结果已存在，可以开始生成Prompt。"
                )
            else:
                raise HTTPException(
                    status_code=404, 
                    detail=f"Prompt文件不存在。{analysis_msg}"
                )
        
        with open(prompts_file, 'r', encoding='utf-8') as f:
            prompts_data = json.load(f)
        
        # 检查文件是否为空
        if not prompts_data or len(prompts_data) == 0:
            has_analysis, analysis_msg = _check_analysis_result(project_dir)
            if has_analysis:
                raise HTTPException(
                    status_code=404,
                    detail="Prompt数据为空，请先生成Prompt。分析结果已存在，可以开始生成Prompt。"
                )
            else:
                raise HTTPException(
                    status_code=404,
                    detail=f"Prompt数据为空。{analysis_msg}"
                )
        
        # 获取指定分镜的prompt数据
        panel_key = f"panel_{panel_id}"
        if panel_key not in prompts_data:
            # 检查该分镜是否在分析结果中存在
            analysis_file = project_dir / "analysis_result.json"
            panel_exists = False
            if analysis_file.exists():
                try:
                    with open(analysis_file, 'r', encoding='utf-8') as f:
                        analysis_data = json.load(f)
                    panels = analysis_data.get('panels', [])
                    # 检查分镜编号是否存在
                    panel_exists = any(
                        p.get('panel_number') == panel_id or 
                        p.get('panel_id') == panel_id or
                        (isinstance(p, dict) and str(panel_id) in str(p.values()))
                        for p in panels
                    )
                except:
                    pass
            
            if panel_exists:
                raise HTTPException(
                    status_code=404,
                    detail=f"分镜 {panel_id} 的Prompt数据不存在，但该分镜在分析结果中存在。请先生成Prompt。"
                )
            else:
                raise HTTPException(
                    status_code=404,
                    detail=f"分镜 {panel_id} 的Prompt数据不存在，且该分镜在分析结果中也不存在。"
                )
        
        panel_prompts = prompts_data[panel_key]
        
        return {
            "prompts": panel_prompts.get("prompts", []),
            "selected_prompt_id": panel_prompts.get("selected_prompt_id"),
            "panel_description": panel_prompts.get("panel_description", ""),
            "status": panel_prompts.get("status", "unknown")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取Prompt数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取Prompt数据失败: project_id={project_id}, panel_id={panel_id}, 错误={str(e)}")


@router.put("/projects/{project_id}/panel/{panel_id}/prompts")
async def update_panel_prompts(project_id: str, panel_id: int, request: PromptUpdateRequest):
    """
    更新指定分镜的Prompt数据
    
    支持两种操作：
    1. 选择Prompt变体：传入 selected_prompt_id
    2. 修改Prompt内容：传入 prompt_id 和 final
    
    Args:
        project_id: 项目ID
        panel_id: 分镜ID
        request: 更新请求
    """
    try:
        prompt_debug_log(logger, "api_call", "开始处理generate_prompts_queue请求", {"project_id": project_id})
        # 检查项目是否存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 读取prompts.json文件
        project_dir = project_manager.get_project_dir(project_id)
        prompts_file = project_dir / "prompts.json"
        
        if not prompts_file.exists():
            raise HTTPException(status_code=404, detail="Prompt文件不存在")
        
        with open(prompts_file, 'r', encoding='utf-8') as f:
            prompts_data = json.load(f)
        
        # 检查文件是否为空
        if not prompts_data or len(prompts_data) == 0:
            raise HTTPException(
                status_code=404,
                detail="Prompt数据为空，请先生成Prompt"
            )
        
        # 获取指定分镜的prompt数据
        panel_key = f"panel_{panel_id}"
        if panel_key not in prompts_data:
            raise HTTPException(status_code=404, detail=f"分镜 {panel_id} 的Prompt数据不存在")
        
        panel_prompts = prompts_data[panel_key]
        prompts_list = panel_prompts.get("prompts", [])
        
        # 操作1: 选择Prompt变体
        if request.selected_prompt_id:
            # 验证prompt_id是否存在
            prompt_exists = any(p.get("id") == request.selected_prompt_id for p in prompts_list)
            if not prompt_exists:
                raise HTTPException(status_code=404, detail=f"Prompt变体 {request.selected_prompt_id} 不存在")
            
            panel_prompts["selected_prompt_id"] = request.selected_prompt_id
            logger.info(f"✅ 已选择Prompt变体: {request.selected_prompt_id}")
        
        # 操作2: 修改Prompt内容
        elif request.prompt_id and request.final is not None:
            # 找到对应的prompt并更新
            updated = False
            for prompt in prompts_list:
                if prompt.get("id") == request.prompt_id:
                    prompt["final"] = request.final
                    prompt["modified"] = True
                    updated = True
                    logger.info(f"✅ 已更新Prompt内容: {request.prompt_id}")
                    break
            
            if not updated:
                raise HTTPException(status_code=404, detail=f"Prompt变体 {request.prompt_id} 不存在")
        
        else:
            raise HTTPException(status_code=400, detail="请提供 selected_prompt_id 或 (prompt_id + final)")
        
        # 保存更新后的数据
        with open(prompts_file, 'w', encoding='utf-8') as f:
            json.dump(prompts_data, f, ensure_ascii=False, indent=2)
        
        return {
            "status": "success",
            "message": "Prompt数据已更新",
            "panel_id": panel_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新Prompt数据失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"更新Prompt数据失败: project_id={project_id}, panel_id={panel_id}, 错误={str(e)}")


@router.post("/projects/{project_id}/generate-prompts-queue")
async def generate_prompts_queue(project_id: str):
    # Prompt Debug: 队列操作开始
    prompt_debug_log(logger, "queue_op", "generate_prompts_queue开始", {"project_id": project_id})
    """
    触发Prompt生成队列任务
    
    Args:
        project_id: 项目ID
    
    Returns:
        {
            "status": "success",
            "job_id": "...",
            "message": "Prompt生成任务已加入队列"
        }
    """
    try:
        prompt_debug_log(logger, "api_call", "开始处理generate_prompts_queue请求", {"project_id": project_id})
        # 检查项目是否存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 检查分析结果是否存在
        project_dir = project_manager.get_project_dir(project_id)
        analysis_file = project_dir / "analysis_result.json"
        if not analysis_file.exists():
            raise HTTPException(
                status_code=400,
                detail="分析结果不存在，请先完成小说分析"
            )
        
        # 导入队列管理器
        from ..core.queue_manager import QueueManager
        
        # 将Prompt生成任务加入队列
        job_id = QueueManager.enqueue_prompt_generation(project_id)
        
        prompt_debug_log(logger, "queue_op", "Prompt生成任务已加入队列", {"project_id": project_id, "job_id": job_id})
        logger.info(f"✅ Prompt生成任务已加入队列: project={project_id}, job_id={job_id}")
        
        return {
            "status": "success",
            "job_id": job_id,
            "message": "Prompt生成任务已加入队列",
            "project_id": project_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"触发Prompt生成失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"触发Prompt生成失败: project_id={project_id}, 错误={str(e)}")


@router.get("/projects/{project_id}/prompts-status")
async def get_prompts_status(project_id: str):
    """
    查询Prompt生成状态
    
    Args:
        project_id: 项目ID
    
    Returns:
        {
            "status": "completed|pending|failed",
            "progress": {...},
            "message": "..."
        }
    """
    try:
        prompt_debug_log(logger, "api_call", "开始处理generate_prompts_queue请求", {"project_id": project_id})
        # 检查项目是否存在
        state = project_manager.get_project_state(project_id)
        if not state:
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 检查prompts.json文件
        project_dir = project_manager.get_project_dir(project_id)
        prompts_file = project_dir / "prompts.json"
        
        if not prompts_file.exists():
            return {
                "status": "pending",
                "message": "Prompt文件不存在，等待生成",
                "progress": 0
            }
        
        with open(prompts_file, 'r', encoding='utf-8') as f:
            prompts_data = json.load(f)
        
        if not prompts_data or len(prompts_data) == 0:
            return {
                "status": "pending",
                "message": "Prompt数据为空，等待生成",
                "progress": 0
            }
        
        # 统计已生成的分镜数量
        panel_count = len(prompts_data)
        
        # 检查分析结果中的分镜数量
        analysis_file = project_dir / "analysis_result.json"
        total_panels = 0
        if analysis_file.exists():
            try:
                with open(analysis_file, 'r', encoding='utf-8') as f:
                    analysis_data = json.load(f)
                total_panels = len(analysis_data.get('panels', []))
            except:
                pass
        
        progress = (panel_count / total_panels * 100) if total_panels > 0 else 100
        
        return {
            "status": "completed" if panel_count > 0 else "pending",
            "message": f"已生成 {panel_count} 个分镜的Prompt" if panel_count > 0 else "等待生成",
            "progress": int(progress),
            "panel_count": panel_count,
            "total_panels": total_panels
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"查询Prompt状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"查询Prompt状态失败: project_id={project_id}, 错误={str(e)}")


@router.post("/projects/{project_id}/panel/{panel_number}/generate-image")
async def generate_panel_image(
    project_id: str,
    panel_number: int,
    request: Dict[str, Any]
):
    """
    生成分镜图片（统一接口，内部根据config自动选择模式）
    
    前端统一调用此接口，不需要区分模式
    API内部根据config/settings.yaml中的analysis.default_analysis_mode判断：
    - queue: 推入Redis队列，返回job_id
    - background_task: 直接生成，返回image_path
    
    Args:
        project_id: 项目ID
        panel_number: 分镜编号
        request: {"final_prompt": "..."}
    
    Returns:
        统一格式:
        {
            "success": True/False,
            "status": "queued" | "success" | "failed",
            "job_id": "...",  # 队列模式
            "image_path": "...",  # V2/降级模式
            "message": "..."
        }
    """
    try:
        from backend.utils.config_loader import config
        from backend.core.queue_manager import QueueManager
        
        # 获取final_prompt
        final_prompt = request.get("final_prompt", "")
        if not final_prompt:
            return {
                "success": False,
                "status": "failed",
                "message": "final_prompt不能为空"
            }
        
        # 读取分析模式配置（统一控制）
        analysis_mode = config.get("analysis.default_analysis_mode", "queue")
        
        # 检查RQ是否可用
        try:
            from rq import Queue
            RQ_AVAILABLE = True
        except ImportError:
            RQ_AVAILABLE = False
        
        # 根据配置选择模式
        if analysis_mode == "queue" and RQ_AVAILABLE:
            # 队列模式：推入Redis队列
            try:
                job_id = QueueManager.enqueue_image_generation(
                    project_id=project_id,
                    panel_number=panel_number,
                    final_prompt=final_prompt
                )
                return {
                    "success": True,
                    "status": "queued",
                    "job_id": job_id,
                    "message": "图片生成任务已加入队列"
                }
            except Exception as e:
                logger.error(f"队列模式入队失败: {e}", exc_info=True)
                # 降级到直接生成
                analysis_mode = "background_task"
        
        # V2/降级模式：直接生成
        if analysis_mode == "background_task" or not RQ_AVAILABLE:
            try:
                from backend.tasks_image_generation import generate_panel_image_sync
                image_path = generate_panel_image_sync(
                    project_id=project_id,
                    panel_number=panel_number,
                    final_prompt=final_prompt
                )
                
                if image_path:
                    return {
                        "success": True,
                        "status": "success",
                        "image_path": image_path,
                        "message": "图片生成完成"
                    }
                else:
                    return {
                        "success": False,
                        "status": "failed",
                        "message": "图片生成失败"
                    }
            except Exception as e:
                logger.error(f"直接生成失败: {e}", exc_info=True)
                return {
                    "success": False,
                    "status": "failed",
                    "message": f"图片生成失败: {str(e)}"
                }
        
        # 不应该到达这里
        return {
            "success": False,
            "status": "failed",
            "message": "未知错误"
        }
                
    except Exception as e:
        logger.error(f"生成分镜图片失败: {e}", exc_info=True)
        return {
            "success": False,
            "status": "failed",
            "message": f"生成分镜图片失败: {str(e)}"
        }


@router.get("/jobs/{job_id}/status")
async def get_job_status(job_id: str):
    """
    获取任务状态（队列模式）
    
    Args:
        job_id: 任务ID
    
    Returns:
        {
            "status": "queued" | "started" | "finished" | "failed",
            "result": {...},
            "error": "..."
        }
    """
    try:
        from backend.core.queue_manager import QueueManager
        from rq.job import Job
        from rq import get_current_job
        
        status = QueueManager.get_job_status(job_id)
        return status
        
    except Exception as e:
        logger.error(f"查询任务状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"查询任务状态失败: {str(e)}")
