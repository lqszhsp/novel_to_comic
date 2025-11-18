# -*- coding: utf-8 -*-
"""
任务队列管理器（基于RQ）

职责：
1. 任务入队（enqueue）
2. 状态查询（get_job_status）
3. 任务取消（cancel_job）
4. 队列统计（get_queue_info）
5. 流式数据存储（队列模式专用）
"""
from rq import Queue, Retry
from rq.job import Job
from redis import Redis
import os
import json
from typing import Optional, Dict, Any, List
from datetime import datetime
import logging
from backend.utils.prompt_debug import prompt_debug_log

logger = logging.getLogger(__name__)

# ========== Redis连接配置 ==========
redis_conn = Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=int(os.getenv("REDIS_DB", 0)),
    password=os.getenv("REDIS_PASSWORD", None),
    decode_responses=False  # 重要：RQ需要bytes
)

# ========== Redis数据存储连接（用于流式数据，decode_responses=True） ==========
redis_data_conn = Redis(
    host=os.getenv("REDIS_HOST", "localhost"),
    port=int(os.getenv("REDIS_PORT", 6379)),
    db=int(os.getenv("REDIS_DB", 0)),
    password=os.getenv("REDIS_PASSWORD", None),
    decode_responses=True  # 用于数据存储，需要字符串
)

# ========== 创建队列 ==========
analysis_queue = Queue("novel-analysis", connection=redis_conn)
prompt_queue = Queue("prompt-generation", connection=redis_conn)  # P0新增
generation_queue = Queue("image-generation", connection=redis_conn)  # 未来使用


class QueueManager:
    """
    统一的队列管理接口
    """

    @staticmethod
    def enqueue_analysis(
        project_id: str,
        priority: str = "normal"  # high/normal/low (暂未使用)
    ) -> str:
        """
        将分析任务加入队列

        Args:
            project_id: 项目ID
            priority: 优先级（RQ默认不支持，可通过多队列实现）

        Returns:
            job_id: RQ任务ID（UUID格式）
        """
        try:
            job = analysis_queue.enqueue(
                "backend.tasks.analyze_novel_task",  # 任务函数路径
                project_id,  # 任务参数
                job_timeout=600,  # 10分钟超时
                result_ttl=3600,  # 结果保留1小时
                failure_ttl=86400,  # 失败记录保留24小时
                retry=Retry(max=2, interval=60)  # 失败重试2次，间隔60秒
            )

            logger.info(f"✅ 分析任务已入队: project={project_id}, job={job.id}")
            return job.id

        except Exception as e:
            logger.error(f"❌ 任务入队失败: {e}")
            raise

    @staticmethod
    def enqueue_prompt_generation(project_id: str) -> str:
        """
        将Prompt生成任务加入队列（P0新增）

        Args:
            project_id: 项目ID

        Returns:
            job_id: RQ任务ID（UUID格式）
        """
        try:
            prompt_debug_log(logger, "queue_op", "enqueue_prompt_generation开始", {"project_id": project_id})
            job = prompt_queue.enqueue(
                "backend.tasks.generate_prompts_task",  # 任务函数路径
                project_id,  # 任务参数
                job_timeout=1800,  # 30分钟超时（大量prompt需要较长时间）
                result_ttl=3600,  # 结果保留1小时
                failure_ttl=86400,  # 失败记录保留24小时
                retry=Retry(max=2, interval=30)  # 失败重试2次，间隔30秒
            )

            prompt_debug_log(logger, "queue_op", "Prompt生成任务入队成功", {"project_id": project_id, "job_id": job.id, "queue_name": "prompt-generation"})
            logger.info(f"✅ Prompt生成任务已入队: project={project_id}, job={job.id}")
            return job.id

        except Exception as e:
            logger.error(f"❌ Prompt任务入队失败: {e}")
            raise

    # ========== 流式数据存储方法（队列模式专用） ==========

    @staticmethod
    def store_panel_data(project_id: str, panel_data: Dict[str, Any]) -> bool:
        """
        存储分镜数据到Redis（队列模式：流式输出）

        Args:
            project_id: 项目ID
            panel_data: 分镜数据（包含panel_number, description等）

        Returns:
            success: 是否成功
        """
        try:
            panel_number = panel_data.get("panel_number", 0)
            key = f"project:{project_id}:panel:{panel_number}"

            # 存储分镜数据
            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                json.dumps(panel_data, ensure_ascii=False)
            )

            # 添加到分镜列表
            list_key = f"project:{project_id}:panels"
            redis_data_conn.sadd(list_key, panel_number)
            redis_data_conn.expire(list_key, 3600)

            logger.debug(f"✅ 分镜数据已存储: project={project_id}, panel={panel_number}")
            return True
        except Exception as e:
            logger.error(f"❌ 存储分镜数据失败: {e}")
            return False

    @staticmethod
    def store_panel_prompts(project_id: str, panel_number: int, prompts: List[Dict[str, Any]]) -> bool:
        """
        存储分镜的prompt数据到Redis（队列模式）

        Args:
            project_id: 项目ID
            panel_number: 分镜编号
            prompts: prompt列表（3个变体）

        Returns:
            success: 是否成功
        """
        try:
            key = f"project:{project_id}:panel:{panel_number}:prompts"

            prompt_data = {
                "prompts": prompts,
                "selected_prompt_id": prompts[0]["id"] if prompts else None,
                "status": "generated",
                "updated_at": datetime.now().isoformat()
            }

            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                json.dumps(prompt_data, ensure_ascii=False)
            )

            logger.debug(f"✅ Prompt数据已存储: project={project_id}, panel={panel_number}")
            return True
        except Exception as e:
            logger.error(f"❌ 存储Prompt数据失败: {e}")
            return False

    @staticmethod
    def store_final_prompt(project_id: str, panel_number: int, final_prompt: str) -> bool:
        """
        存储final_prompt到Redis（队列模式）

        Args:
            project_id: 项目ID
            panel_number: 分镜编号
            final_prompt: 最终prompt

        Returns:
            success: 是否成功
        """
        try:
            key = f"project:{project_id}:panel:{panel_number}:final_prompt"

            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                final_prompt
            )

            logger.debug(f"✅ Final prompt已存储: project={project_id}, panel={panel_number}")
            return True
        except Exception as e:
            logger.error(f"❌ 存储Final prompt失败: {e}")
            return False

    @staticmethod
    def update_panel_image_path(project_id: str, panel_number: int, image_path: str) -> bool:
        """
        更新分镜prompt数据中的图片路径（队列模式）

        原则（符合Redis介入原则）：
        - 图片文件直接保存到文件系统：data/projects/{project_id}/assets/final/panel_{panel_number}.png
        - Redis只存储路径引用（相对路径：assets/final/panel_{panel_number}.png），不存储图片文件
        - 任务完成标记：RQ任务完成后会自动标记为finished（不需要手动弹出任务ID）

        Args:
            project_id: 项目ID
            panel_number: 分镜编号
            image_path: 图片相对路径（如：assets/final/panel_{panel_number}.png）

        Returns:
            success: 是否成功
        """
        try:
            # 获取现有的prompt数据
            prompt_data = QueueManager.get_panel_prompts(project_id, panel_number)

            if not prompt_data:
                logger.warning(f"⚠️ Prompt数据不存在，无法更新图片路径: project={project_id}, panel={panel_number}")
                return False

            # 更新image_path和状态
            prompt_data["image_path"] = image_path
            prompt_data["image_status"] = "completed"
            prompt_data["image_completed_at"] = datetime.now().isoformat()

            # 保存更新后的数据
            key = f"project:{project_id}:panel:{panel_number}:prompts"
            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                json.dumps(prompt_data, ensure_ascii=False)
            )

            logger.debug(f"✅ 图片路径已更新到prompt数据: project={project_id}, panel={panel_number}, path={image_path}")
            return True
        except Exception as e:
            logger.error(f"❌ 更新图片路径失败: {e}")
            return False

    @staticmethod
    def get_panel_data(project_id: str, panel_number: int) -> Optional[Dict[str, Any]]:
        """
        从Redis获取分镜数据（队列模式）

        Args:
            project_id: 项目ID
            panel_number: 分镜编号

        Returns:
            panel_data: 分镜数据，如果不存在返回None
        """
        try:
            key = f"project:{project_id}:panel:{panel_number}"
            data = redis_data_conn.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"❌ 获取分镜数据失败: {e}")
            return None

    @staticmethod
    def get_panel_prompts(project_id: str, panel_number: int) -> Optional[Dict[str, Any]]:
        """
        从Redis获取分镜的prompt数据（队列模式）

        Args:
            project_id: 项目ID
            panel_number: 分镜编号

        Returns:
            prompt_data: prompt数据，如果不存在返回None
        """
        try:
            key = f"project:{project_id}:panel:{panel_number}:prompts"
            data = redis_data_conn.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"❌ 获取Prompt数据失败: {e}")
            return None

    @staticmethod
    def get_all_panel_numbers(project_id: str) -> List[int]:
        """
        获取所有分镜编号列表（队列模式）

        Args:
            project_id: 项目ID

        Returns:
            panel_numbers: 分镜编号列表
        """
        try:
            list_key = f"project:{project_id}:panels"
            members = redis_data_conn.smembers(list_key)
            return [int(m) for m in members] if members else []
        except Exception as e:
            logger.error(f"❌ 获取分镜列表失败: {e}")
            return []

    @staticmethod
    def store_character_data(project_id: str, character_data: Dict[str, Any]) -> bool:
        """
        存储角色数据到Redis（队列模式：流式输出）

        Args:
            project_id: 项目ID
            character_data: 角色数据（包含name, description等）

        Returns:
            success: 是否成功
        """
        try:
            char_name = character_data.get("name", "")
            key = f"project:{project_id}:character:{char_name}"

            # 存储角色数据
            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                json.dumps(character_data, ensure_ascii=False)
            )

            logger.info(f"✅ 角色数据已存储: project={project_id}, character={char_name}")
            return True
        except Exception as e:
            logger.error(f"❌ 角色数据存储失败: {e}", exc_info=True)
            return False

    @staticmethod
    def store_item_data(project_id: str, item_data: Dict[str, Any]) -> bool:
        """
        存储物品数据到Redis（队列模式：流式输出）

        Args:
            project_id: 项目ID
            item_data: 物品数据（包含name, description等）

        Returns:
            success: 是否成功
        """
        try:
            item_name = item_data.get("name", "")
            key = f"project:{project_id}:item:{item_name}"

            # 存储物品数据
            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                json.dumps(item_data, ensure_ascii=False)
            )

            logger.info(f"✅ 物品数据已存储: project={project_id}, item={item_name}")
            return True
        except Exception as e:
            logger.error(f"❌ 物品数据存储失败: {e}", exc_info=True)
            return False

    @staticmethod
    def store_scene_data(project_id: str, scene_data: Dict[str, Any]) -> bool:
        """
        存储场景数据到Redis（队列模式：流式输出）

        Args:
            project_id: 项目ID
            scene_data: 场景数据（包含name, description等）

        Returns:
            success: 是否成功
        """
        try:
            scene_name = scene_data.get("name", "")
            key = f"project:{project_id}:scene:{scene_name}"

            # 存储场景数据
            redis_data_conn.setex(
                key,
                3600,  # 1小时过期
                json.dumps(scene_data, ensure_ascii=False)
            )

            logger.info(f"✅ 场景数据已存储: project={project_id}, scene={scene_name}")
            return True
        except Exception as e:
            logger.error(f"❌ 场景数据存储失败: {e}", exc_info=True)
            return False

    @staticmethod
    def enqueue_element_prompt_generation(project_id: str, element_type: str, element_data: Dict[str, Any]) -> str:
        """
        将单个元素的prompt生成任务加入队列（队列模式：流式输出）

        Args:
            project_id: 项目ID
            element_type: 元素类型（character/item/scene）
            element_data: 元素数据

        Returns:
            job_id: RQ任务ID
        """
        try:
            element_name = element_data.get("name", "")
            logger.info(f"📝 元素Prompt生成任务入队: project={project_id}, type={element_type}, name={element_name}")

            job = prompt_queue.enqueue(
                "backend.tasks.generate_single_element_prompts_task",
                project_id,
                element_type,
                element_data,
                job_timeout=300,  # 5分钟超时
                result_ttl=3600,
            )

            logger.info(f"✅ 元素Prompt生成任务已入队: project={project_id}, type={element_type}, name={element_name}, job={job.id}")
            return job.id
        except Exception as e:
            logger.error(f"❌ 元素Prompt任务入队失败: {e}", exc_info=True)
            raise

    @staticmethod
    def enqueue_panel_prompt_generation(project_id: str, panel_data: Dict[str, Any]) -> str:
        """
        将单个分镜的prompt生成任务加入队列（队列模式：流式输出）

        Args:
            project_id: 项目ID
            panel_data: 分镜数据

        Returns:
            job_id: RQ任务ID
        """
        try:
            panel_number = panel_data.get("panel_number", 0)
            logger.info(f"📝 分镜Prompt生成任务入队: project={project_id}, panel={panel_number}")

            job = prompt_queue.enqueue(
                "backend.tasks.generate_single_panel_prompts_task",
                project_id,
                panel_data,
                job_timeout=300,  # 5分钟超时
                result_ttl=3600,
                failure_ttl=86400,
                retry=Retry(max=1, interval=30)
            )

            logger.info(f"✅ 分镜Prompt生成任务已入队: project={project_id}, panel={panel_number}, job={job.id}")
            return job.id
        except Exception as e:
            logger.error(f"❌ 分镜Prompt生成任务入队失败: {e}")
            raise

    @staticmethod
    def get_job_status(job_id: str) -> Dict[str, Any]:
        """
        查询任务状态
        """
        try:
            job = Job.fetch(job_id, connection=redis_conn)

            return {
                "job_id": job.id,
                "status": job.get_status(),
                "result": job.result if job.is_finished else None,
                "exc_info": job.exc_info if job.is_failed else None,
                "created_at": job.created_at.isoformat() if job.created_at else None,
                "started_at": job.started_at.isoformat() if job.started_at else None,
                "ended_at": job.ended_at.isoformat() if job.ended_at else None,
                "meta": job.meta  # 包含进度信息
            }

        except Exception as e:
            logger.error(f"查询任务失败: job_id={job_id}, error={e}")
            return {
                "job_id": job_id,
                "status": "unknown",
                "error": str(e)
            }

    @staticmethod
    def cancel_job(job_id: str) -> bool:
        """
        取消任务
        """
        try:
            job = Job.fetch(job_id, connection=redis_conn)

            if job.is_finished:
                logger.warning(f"任务已完成，无法取消: {job_id}")
                return False

            job.cancel()
            logger.info(f"✅ 任务已取消: {job_id}")
            return True

        except Exception as e:
            logger.error(f"取消任务失败: {e}")
            return False

    @staticmethod
    def get_queue_info() -> Dict[str, Any]:
        """
        获取队列状态统计
        """
        return {
            "queued_count": len(analysis_queue),  # 等待中
            "started_count": analysis_queue.started_job_registry.count,  # 执行中
            "finished_count": analysis_queue.finished_job_registry.count,  # 已完成
            "failed_count": analysis_queue.failed_job_registry.count,  # 失败
        }

    @staticmethod
    def get_prompt_queue_info() -> Dict[str, Any]:
        """
        获取Prompt队列状态统计（P0新增）
        """
        return {
            "queued_count": len(prompt_queue),
            "started_count": prompt_queue.started_job_registry.count,
            "finished_count": prompt_queue.finished_job_registry.count,
            "failed_count": prompt_queue.failed_job_registry.count,
        }

    @staticmethod
    def get_failed_jobs(limit: int = 10) -> list:
        """
        获取失败任务列表（用于调试）
        """
        failed_registry = analysis_queue.failed_job_registry
        failed_job_ids = failed_registry.get_job_ids(0, limit)

        failed_jobs = []
        for job_id in failed_job_ids:
            try:
                job = Job.fetch(job_id, connection=redis_conn)
                failed_jobs.append({
                    "job_id": job.id,
                    "exc_info": job.exc_info,
                    "created_at": job.created_at.isoformat() if job.created_at else None,
                    "failed_at": job.ended_at.isoformat() if job.ended_at else None
                })
            except:
                pass

        return failed_jobs

    # ========== P1新增：Prompt重新生成队列 ==========

    @staticmethod
    def enqueue_prompt_regeneration(
        project_id: str,
        panel_id: int,
        prompt_id: str,
        mode: str = "optimize"
    ) -> str:
        """
        将Prompt重新生成任务加入队列（P1新增）

        Args:
            project_id: 项目ID
            panel_id: 分镜编号
            prompt_id: 要替换的Prompt ID
            mode: 重新生成模式（optimize/creative/detailed）

        Returns:
            job_id: RQ任务ID（UUID格式）
        """
        try:
            prompt_debug_log(logger, "queue_op", "enqueue_prompt_regeneration开始", {"project_id": project_id, "panel_id": panel_id, "prompt_id": prompt_id, "mode": mode})
            job = prompt_queue.enqueue(
                "backend.tasks.regenerate_prompt_task",
                project_id,
                panel_id,
                prompt_id,
                mode,
                job_timeout=60,  # 1分钟超时（LLM调用）
                result_ttl=3600,  # 结果保留1小时
                failure_ttl=86400,  # 失败记录保留24小时
                retry=Retry(max=2, interval=30)  # 失败重试2次，间隔30秒
            )

            logger.info(
                f"✅ Prompt重新生成任务已入队: project={project_id}, "
                f"panel={panel_id}, mode={mode}, job={job.id}"
            )
            return job.id

        except Exception as e:
            logger.error(f"❌ Prompt重新生成任务入队失败: {e}")
            raise

    @staticmethod
    def enqueue_image_generation(
        project_id: str,
        panel_number: int,
        final_prompt: str,
        priority: str = "normal"
    ) -> str:
        """
        将图片生成任务加入队列

        Args:
            project_id: 项目ID
            panel_number: 分镜编号
            final_prompt: 最终prompt（用于生成图片）
            priority: 优先级（high/normal/low）

        Returns:
            job_id: RQ任务ID（UUID格式）
        """
        try:
            logger.info(f"📸 图片生成任务入队: project={project_id}, panel={panel_number}")
            job = generation_queue.enqueue(
                "backend.tasks.generate_panel_image_task",
                project_id,
                panel_number,
                final_prompt,
                job_timeout=300,  # 5分钟超时
                result_ttl=3600,  # 结果保留1小时
                failure_ttl=86400,  # 失败记录保留24小时
                retry=Retry(max=2, interval=30)  # 失败重试2次，间隔30秒
            )

            logger.info(f"✅ 图片生成任务已入队: project={project_id}, panel={panel_number}, job={job.id}")
            return job.id
        except Exception as e:
            logger.error(f"❌ 图片生成任务入队失败: {e}")
            raise

    @staticmethod
    def check_asset_sufficiency(
        project_id: str,
        element_type: str,  # "character", "item", "scene"
        element_name: str
    ) -> Dict[str, Any]:
        """
        检查素材是否充足
        
        Returns:
            {
                "sufficient": bool,  # 是否充足
                "existing_count": int,  # 已有数量
                "required_count": int,  # 需要数量
                "missing_variants": List[str],  # 缺失的变体（仅character）
                "asset_paths": List[str]  # 已有素材路径列表
            }
        """
        try:
            asset_key = f"project:{project_id}:asset:{element_type}:{element_name}"
            asset_data = redis_data_conn.get(asset_key)
            
            if not asset_data:
                # 没有素材数据，需要生成
                required_count = 3
                if element_type == "character":
                    missing_variants = ["full_body", "half_body", "headshot"]
                else:
                    missing_variants = ["v1", "v2", "v3"]
                
                return {
                    "sufficient": False,
                    "existing_count": 0,
                    "required_count": required_count,
                    "missing_variants": missing_variants,
                    "asset_paths": []
                }
            
            asset_info = json.loads(asset_data)
            
            # 检查文件系统中的实际文件
            from pathlib import Path
            project_dir = Path("data/projects") / project_id
            
            if element_type == "character":
                # 检查三种变体
                variants = ["full_body", "half_body", "headshot"]
                existing_variants = []
                asset_paths = []
                
                for variant in variants:
                    # 检查Redis中是否有该变体的路径
                    variant_key = f"project:{project_id}:asset:{element_type}:{element_name}:{variant}"
                    variant_data = redis_data_conn.get(variant_key)
                    
                    if variant_data:
                        variant_info = json.loads(variant_data)
                        image_path = variant_info.get("image_path", "")
                        if image_path:
                            full_path = project_dir / image_path
                            if full_path.exists():
                                existing_variants.append(variant)
                                asset_paths.append(image_path)
                
                missing_variants = [v for v in variants if v not in existing_variants]
                sufficient = len(existing_variants) >= 3
                
                return {
                    "sufficient": sufficient,
                    "existing_count": len(existing_variants),
                    "required_count": 3,
                    "missing_variants": missing_variants,
                    "asset_paths": asset_paths
                }
            else:
                # 物品/场景：检查3个变体
                variants = ["v1", "v2", "v3"]
                existing_variants = []
                asset_paths = []
                
                for variant in variants:
                    variant_key = f"project:{project_id}:asset:{element_type}:{element_name}:{variant}"
                    variant_data = redis_data_conn.get(variant_key)
                    
                    if variant_data:
                        variant_info = json.loads(variant_data)
                        image_path = variant_info.get("image_path", "")
                        if image_path:
                            full_path = project_dir / image_path
                            if full_path.exists():
                                existing_variants.append(variant)
                                asset_paths.append(image_path)
                
                missing_variants = [v for v in variants if v not in existing_variants]
                sufficient = len(existing_variants) >= 3
                
                return {
                    "sufficient": sufficient,
                    "existing_count": len(existing_variants),
                    "required_count": 3,
                    "missing_variants": missing_variants,
                    "asset_paths": asset_paths
                }
                
        except Exception as e:
            logger.error(f"❌ 检查素材充足性失败: {e}")
            return {
                "sufficient": False,
                "existing_count": 0,
                "required_count": 3,
                "missing_variants": ["full_body", "half_body", "headshot"] if element_type == "character" else ["v1", "v2", "v3"],
                "asset_paths": []
            }

    @staticmethod
    def enqueue_asset_generation(
        project_id: str,
        element_type: str,
        element_name: str,
        selected_prompt_id: Optional[str] = None,
        variant_type: Optional[str] = None  # "full_body", "half_body", "headshot" 或 "v1", "v2", "v3"
    ) -> str:
        """
        将素材图片生成任务加入队列
        
        Args:
            project_id: 项目ID
            element_type: 元素类型
            element_name: 元素名称
            selected_prompt_id: 选中的prompt ID
            variant_type: 变体类型（可选）
        
        Returns:
            job_id: RQ任务ID
        """
        try:
            from rq import Queue, Retry
            asset_queue = Queue("asset-generation", connection=redis_conn)
            
            job = asset_queue.enqueue(
                "backend.tasks.generate_asset_image_task",
                project_id,
                element_type,
                element_name,
                selected_prompt_id,
                variant_type,  # 传递变体类型
                job_timeout=600,
                result_ttl=3600,
                failure_ttl=86400,
                retry=Retry(max=2, interval=60)
            )
            
            logger.info(f"✅ 素材生成任务已入队: project={project_id}, type={element_type}, name={element_name}, variant={variant_type}, job={job.id}")
            return job.id
        except Exception as e:
            logger.error(f"❌ 素材生成任务入队失败: {e}")
            raise

    @staticmethod
    def store_asset_image_path(
        project_id: str,
        element_type: str,
        element_name: str,
        image_path: str,
        prompt_id: Optional[str] = None,
        asset_id: Optional[str] = None,
        variant_type: Optional[str] = None
    ) -> bool:
        """
        存储素材图片路径到Redis（支持变体）
        """
        try:
            # 获取prompt数据
            prompt_key = f"project:{project_id}:prompts:{element_type}:{element_name}"
            prompts_data = redis_data_conn.get(prompt_key)
            prompts = json.loads(prompts_data) if prompts_data else []
            
            # 构建素材数据
            asset_data = {
                "image_path": image_path,
                "prompt_id": prompt_id,
                "asset_id": asset_id,
                "variant_type": variant_type,
                "created_at": datetime.now().isoformat(),
                "prompts": prompts
            }
            
            # 存储变体数据（如果指定了变体）
            if variant_type:
                variant_key = f"project:{project_id}:asset:{element_type}:{element_name}:{variant_type}"
                redis_data_conn.setex(
                    variant_key,
                    3600,
                    json.dumps(asset_data, ensure_ascii=False)
                )
                logger.info(f"✅ 素材变体路径已存储: {variant_key}, variant={variant_type}")
            
            # 存储主数据（汇总所有变体）
            main_key = f"project:{project_id}:asset:{element_type}:{element_name}"
            existing_data = redis_data_conn.get(main_key)
            if existing_data:
                main_data = json.loads(existing_data)
            else:
                main_data = {
                    "variants": {},
                    "prompts": prompts
                }
            
            # 更新变体信息
            if variant_type:
                main_data["variants"][variant_type] = asset_data
            
            redis_data_conn.setex(
                main_key,
                3600,
                json.dumps(main_data, ensure_ascii=False)
            )
            
            logger.info(f"✅ 素材路径已存储: project={project_id}, type={element_type}, name={element_name}, variant={variant_type}")
            return True
        except Exception as e:
            logger.error(f"❌ 存储素材路径失败: {e}")
            return False

    @staticmethod
    def get_asset_image_path(
        project_id: str,
        element_type: str,
        element_name: str
    ) -> Optional[Dict[str, Any]]:
        """
        从Redis获取素材图片路径（队列模式）
        """
        try:
            asset_key = f"project:{project_id}:asset:{element_type}:{element_name}"
            data = redis_data_conn.get(asset_key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"❌ 获取素材路径失败: {e}")
            return None

    @staticmethod
    def enqueue_panel_composition(project_id: str, panel_number: int) -> str:
        """
        将panel合成任务加入队列
        """
        try:
            from rq import Queue, Retry
            composition_queue = Queue("panel-composition", connection=redis_conn)
            
            job = composition_queue.enqueue(
                "backend.tasks.compose_panel_task",
                project_id,
                panel_number,
                job_timeout=900,
                result_ttl=3600,
                failure_ttl=86400,
                retry=Retry(max=1, interval=60)
            )
            
            logger.info(f"✅ Panel合成任务已入队: project={project_id}, panel={panel_number}, job={job.id}")
            return job.id
        except Exception as e:
            logger.error(f"❌ Panel合成任务入队失败: {e}")
            raise

    @staticmethod
    def acquire_gpu_lock(worker_type: str, timeout: int = 900) -> bool:
        """
        获取GPU锁（确保只有一个worker在工作）
        """
        try:
            lock_key = "gpu_worker_lock"
            lock_value = f"{worker_type}:{datetime.now().isoformat()}"
            
            acquired = redis_conn.set(
                lock_key,
                lock_value.encode() if isinstance(lock_value, str) else lock_value,
                ex=timeout,
                nx=True
            )
            
            if acquired:
                logger.info(f"✅ GPU锁已获取: {worker_type}")
                return True
            else:
                current_lock = redis_conn.get(lock_key)
                if current_lock:
                    lock_str = current_lock.decode() if isinstance(current_lock, bytes) else current_lock
                    logger.debug(f"⏳ GPU锁被占用: {lock_str}")
                return False
                
        except Exception as e:
            logger.error(f"❌ 获取GPU锁失败: {e}")
            return False

    @staticmethod
    def release_gpu_lock(worker_type: str) -> bool:
        """
        释放GPU锁
        """
        try:
            lock_key = "gpu_worker_lock"
            current_lock = redis_conn.get(lock_key)
            
            if current_lock:
                current_value = current_lock.decode() if isinstance(current_lock, bytes) else current_lock
                if isinstance(current_value, bytes):
                    current_value = current_value.decode()
                if current_value.startswith(worker_type):
                    redis_conn.delete(lock_key)
                    logger.info(f"✅ GPU锁已释放: {worker_type}")
                    return True
                else:
                    logger.warning(f"⚠️ GPU锁不属于当前worker: {worker_type} (当前: {current_value})")
                    return False
            else:
                logger.warning(f"⚠️ GPU锁不存在")
                return False
                
        except Exception as e:
            logger.error(f"❌ 释放GPU锁失败: {e}")
            return False

    @staticmethod
    def check_gpu_lock() -> Optional[str]:
        """
        检查GPU锁状态
        """
        try:
            lock_key = "gpu_worker_lock"
            current_lock = redis_conn.get(lock_key)
            
            if current_lock:
                value = current_lock.decode() if isinstance(current_lock, bytes) else current_lock
                if isinstance(value, bytes):
                    value = value.decode()
                worker_type = value.split(":")[0] if ":" in value else value
                return worker_type
            return None
        except Exception as e:
            logger.error(f"❌ 检查GPU锁失败: {e}")
            return None