"""
项目状态API路由
提供统一的状态查询接口

更新：2025-11-15
- 重新定义状态节点
- 统一状态返回格式
- 支持工作流程状态查询
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any, Optional, Literal
from pathlib import Path
import json

from ..utils import get_logger
from ..core.project_manager import ProjectManager
from ..core.state_manager import StateManager

logger = get_logger(__name__)
router = APIRouter()

project_manager = ProjectManager()


class WorkflowStageStatus(BaseModel):
    """工作流程阶段状态"""
    stage: str
    status: Literal["pending", "running", "completed", "failed", "skipped"]
    progress: Optional[int] = None  # 0-100
    message: Optional[str] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    can_proceed: bool = False  # 是否可以进入下一阶段


class ProjectWorkflowStatus(BaseModel):
    """项目工作流程状态"""
    project_id: str
    current_stage: str
    stages: Dict[str, WorkflowStageStatus]
    overall_progress: int  # 0-100
    can_create_project: bool = True
    can_analyze: bool = False
    can_generate_prompts: bool = False
    can_create_session: bool = False
    statistics: Optional[Dict[str, Any]] = None


def _check_file_exists(project_dir: Path, filename: str) -> bool:
    """检查文件是否存在"""
    return (project_dir / filename).exists()


def _get_analysis_status(project_dir: Path, state: Dict) -> WorkflowStageStatus:
    """获取分析阶段状态"""
    analysis_stage = state.get("stages", {}).get("analysis", {})
    status = analysis_stage.get("status", "pending")
    
    # 检查分析结果文件
    has_result = _check_file_exists(project_dir, "analysis_result.json")
    
    if has_result:
        # 读取分析结果获取统计
        try:
            with open(project_dir / "analysis_result.json", 'r', encoding='utf-8') as f:
                analysis_data = json.load(f)
            panels_count = len(analysis_data.get('panels', []))
            if panels_count > 0:
                status = "completed"
        except:
            pass
    
    return WorkflowStageStatus(
        stage="analysis",
        status=status,
        progress=100 if status == "completed" else (50 if status == "running" else 0),
        message="分析小说内容，提取角色、场景、物品和分镜" if status != "completed" else "分析完成",
        started_at=analysis_stage.get("started_at"),
        completed_at=analysis_stage.get("completed_at"),
        can_proceed=status == "completed"
    )


def _get_prompt_generation_status(project_dir: Path, state: Dict) -> WorkflowStageStatus:
    """获取Prompt生成阶段状态"""
    prompt_stage = state.get("stages", {}).get("prompt_generation", {})
    status = prompt_stage.get("status", "pending")
    
    # 检查prompts.json文件
    has_prompts_file = _check_file_exists(project_dir, "prompts.json")
    has_prompts_data = False
    
    if has_prompts_file:
        try:
            with open(project_dir / "prompts.json", 'r', encoding='utf-8') as f:
                prompts_data = json.load(f)
            has_prompts_data = bool(prompts_data) and len(prompts_data) > 0
        except:
            pass
    
    if has_prompts_data:
        status = "completed"
        # 计算进度
        try:
            with open(project_dir / "analysis_result.json", 'r', encoding='utf-8') as f:
                analysis_data = json.load(f)
            total_panels = len(analysis_data.get('panels', []))
            completed_panels = len(prompts_data)
            progress = int((completed_panels / total_panels * 100)) if total_panels > 0 else 100
        except:
            progress = 100
    elif status == "running":
        progress = prompt_stage.get("progress", {}).get("completed", 0) if isinstance(prompt_stage.get("progress"), dict) else 0
    else:
        progress = 0
    
    return WorkflowStageStatus(
        stage="prompt_generation",
        status=status,
        progress=progress,
        message="生成Prompt变体" if status != "completed" else "Prompt生成完成",
        started_at=prompt_stage.get("started_at"),
        completed_at=prompt_stage.get("completed_at"),
        can_proceed=status == "completed"
    )


@router.get("/projects/{project_id}/workflow-status", response_model=ProjectWorkflowStatus)
async def get_workflow_status(project_id: str):
    """
    获取项目工作流程状态（统一状态API）
    
    返回格式：
    {
        "project_id": "...",
        "current_stage": "analysis",
        "stages": {
            "project_creation": {...},
            "analysis": {...},
            "prompt_generation": {...},
            "audit_session": {...}
        },
        "overall_progress": 50,
        "can_create_project": true,
        "can_analyze": false,
        "can_generate_prompts": false,
        "can_create_session": false
    }
    """
    try:
        # 检查项目是否存在
        project_dir = project_manager.get_project_dir(project_id)
        if not project_dir.exists():
            raise HTTPException(status_code=404, detail="项目不存在")
        
        # 加载状态
        state_manager = StateManager(project_id)
        state = state_manager.load_state()
        
        if not state:
            # 如果状态文件不存在，创建初始状态
            state = state_manager.create_initial_state()
        
        # 转换为字典
        state_dict = state.model_dump() if hasattr(state, 'model_dump') else state
        
        # 获取各阶段状态
        stages = {}
        
        # 1. 项目创建阶段（总是已完成）
        stages["project_creation"] = WorkflowStageStatus(
            stage="project_creation",
            status="completed",
            progress=100,
            message="项目已创建",
            completed_at=state_dict.get("created_at"),
            can_proceed=True
        )
        
        # 2. 分析阶段
        stages["analysis"] = _get_analysis_status(project_dir, state_dict)
        
        # 3. Prompt生成阶段
        stages["prompt_generation"] = _get_prompt_generation_status(project_dir, state_dict)
        
        # 4. 审核会话阶段（检查是否有审核会话）
        has_audit_session = _check_file_exists(project_dir / "audit", "session.json")
        stages["audit_session"] = WorkflowStageStatus(
            stage="audit_session",
            status="completed" if has_audit_session else "pending",
            progress=100 if has_audit_session else 0,
            message="审核会话已创建" if has_audit_session else "等待创建审核会话",
            can_proceed=has_audit_session
        )
        
        # 计算总体进度
        stage_weights = {
            "project_creation": 0.1,
            "analysis": 0.3,
            "prompt_generation": 0.3,
            "audit_session": 0.3
        }
        overall_progress = sum(
            stages[stage].progress * weight
            for stage, weight in stage_weights.items()
            if stage in stages
        )
        
        # 确定当前阶段
        current_stage = state_dict.get("current_stage", "project_creation")
        
        # 确定可执行的操作
        can_analyze = stages["project_creation"].can_proceed
        can_generate_prompts = stages["analysis"].can_proceed
        can_create_session = stages["prompt_generation"].can_proceed
        
        # 获取统计信息
        statistics = None
        if stages["analysis"].status == "completed":
            try:
                with open(project_dir / "analysis_result.json", 'r', encoding='utf-8') as f:
                    analysis_data = json.load(f)
                statistics = {
                    "characters_count": len(analysis_data.get('characters', [])),
                    "scenes_count": len(analysis_data.get('scenes', [])),
                    "items_count": len(analysis_data.get('items', [])),
                    "panels_count": len(analysis_data.get('panels', []))
                }
            except:
                pass
        
        return ProjectWorkflowStatus(
            project_id=project_id,
            current_stage=current_stage,
            stages=stages,
            overall_progress=int(overall_progress),
            can_create_project=True,
            can_analyze=can_analyze,
            can_generate_prompts=can_generate_prompts,
            can_create_session=can_create_session,
            statistics=statistics
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取工作流程状态失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"获取工作流程状态失败: project_id={project_id}, 错误={str(e)}")


@router.get("/projects/{project_id}/status")
async def get_project_status(project_id: str):
    """
    获取项目状态（向后兼容，重定向到workflow-status）
    """
    workflow_status = await get_workflow_status(project_id)
    
    # 转换为旧格式以保持兼容性
    return {
        "project_id": workflow_status.project_id,
        "current_stage": workflow_status.current_stage,
        "stages": {
            stage: {
                "status": status.status,
                "progress": status.progress,
                "message": status.message
            }
            for stage, status in workflow_status.stages.items()
        },
        "statistics": workflow_status.statistics
    }

