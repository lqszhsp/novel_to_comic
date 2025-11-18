# -*- coding: utf-8 -*-
"""
队列模式补丁 - 修改analyze-queue接口并添加analysis-status接口
"""
import os
from fastapi import HTTPException
from rq import Queue
from redis import Redis
from ..core.queue_manager import QueueManager
from ..core.state_manager import StateManager
from ..core.project_manager import ProjectManager
from ..utils import get_logger

logger = get_logger(__name__)
project_manager = ProjectManager()

# 检查RQ是否可用
try:
    from rq import Queue
    from redis import Redis
    RQ_AVAILABLE = True
except ImportError:
    RQ_AVAILABLE = False


def patch_analyze_queue_route(router):
    """修改analyze-queue接口，保存job_id到状态"""
    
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
            if not RQ_AVAILABLE:
                # 如果RQ不可用，回退到后台任务
                logger.warning("RQ不可用，回退到BackgroundTasks模式")
                from fastapi import BackgroundTasks
                from ..core.novel_analyzer_refactored import NovelAnalyzer as NovelAnalyzerRefactored
                novel_analyzer_refactored = NovelAnalyzerRefactored()
                background_tasks = BackgroundTasks()
                background_tasks.add_task(novel_analyzer_refactored.analyze_novel, project_id)
                return {
                    "status": "success",
                    "message": "分析任务已启动（后台任务模式）",
                    "project_id": project_id,
                    "job_id": None,
                    "mode": "background_task"
                }
            
            # 验证项目存在
            state = project_manager.get_project_state(project_id)
            if not state:
                raise HTTPException(status_code=404, detail="项目不存在")
            
            # 使用QueueManager入队
            job_id = QueueManager.enqueue_analysis(project_id)
            
            # 保存job_id到项目状态
            state_manager = StateManager(project_id)
            state_manager.update_stage_status(
                "analysis",
                "queued",
                job_id=job_id  # 保存job_id
            )
            
            logger.info(f"✅ 分析任务已加入队列: project={project_id}, job_id={job_id}")
            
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


def add_analysis_status_route(router):
    """添加analysis-status接口"""
    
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
            analysis_stage = state.get("stages", {}).get("analysis", {})
            job_id = None
            
            # 尝试从StageStatus对象获取job_id
            if hasattr(analysis_stage, 'job_id'):
                job_id = analysis_stage.job_id
            elif isinstance(analysis_stage, dict):
                job_id = analysis_stage.get('job_id')
            
            if not job_id:
                # 如果没有job_id，尝试从state.json文件读取
                state_manager = StateManager(project_id)
                project_state = state_manager.load_state()
                if project_state:
                    analysis_stage_obj = project_state.stages.get("analysis")
                    if analysis_stage_obj and hasattr(analysis_stage_obj, 'job_id'):
                        job_id = analysis_stage_obj.job_id
            
            if not job_id:
                # 没有job_id，返回状态管理器中的状态
                status = analysis_stage.get("status") if isinstance(analysis_stage, dict) else getattr(analysis_stage, "status", "pending")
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
            
            # 合并状态管理器中的信息
            state_manager = StateManager(project_id)
            project_state = state_manager.load_state()
            analysis_stage_obj = project_state.stages.get("analysis") if project_state else None
            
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

EOF_4D628E87 && chmod 755 '/AI2/novel_to_comic/backend/api/routes_queue_patch.py' && echo '写入成功: /AI2/novel_to_comic/backend/api/routes_queue_patch.py'
