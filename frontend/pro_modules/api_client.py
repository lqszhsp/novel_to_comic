# -*- coding: utf-8 -*-
"""
API客户端模块
"""
import requests
from typing import Dict, Any, Optional
import logging

from .config import API_BASE

logger = logging.getLogger(__name__)

class APIClient:
    """API客户端"""
    
    @staticmethod
    def create_project(novel_text: str, project_name: str) -> Dict[str, Any]:
        """创建项目"""
        try:
            response = requests.post(
                f"{API_BASE}/api/projects/create",
                json={"novel_text": novel_text, "project_name": project_name}
            )
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"创建项目失败: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def get_analysis_result(project_id: str) -> Dict[str, Any]:
        """获取分析结果"""
        try:
            response = requests.get(
                f"{API_BASE}/api/projects/{project_id}/analysis"
            )
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"获取分析结果失败: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def create_session(project_id: str) -> Dict[str, Any]:
        """创建审核会话"""
        try:
            response = requests.post(
                f"{API_BASE}/api/audit/sessions",
                json={"project_id": project_id}
            )
            response.raise_for_status()
            return {"success": True, "data": response.json()}
        except Exception as e:
            logger.error(f"创建会话失败: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def get_prev_panel(project_id: str, session_id: str, current_order: int) -> Dict[str, Any]:
        """获取上一个分镜"""
        try:
            response = requests.get(
                f"{API_BASE}/api/audit/panels/prev",
                params={"project_id": project_id, "session_id": session_id, "current_order": current_order}
            )
            if response.status_code == 404:
                return {"success": True, "data": None, "message": "没有上一个分镜"}
            response.raise_for_status()
            return {"success": True, "data": response.json()['data']}
        except Exception as e:
            logger.error(f"获取分镜失败: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def get_queue_status() -> Dict[str, Any]:
        """获取队列状态（用于仪表盘显示）"""
        try:
            url = f"{API_BASE}/api/queue-status"
            response = requests.get(url, timeout=5)
            response.raise_for_status()
            return response.json()
        except Exception as e:
            logger.error(f"获取队列状态失败: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def get_elements_stats(project_id: str) -> Dict[str, Any]:
        """获取元素统计（支持队列模式动态获取）"""
        try:
            url = f"{API_BASE}/api/projects/{project_id}/elements-stats"
            logger.info(f"[API_CLIENT] 获取元素统计: project_id={project_id}, url={url}, API_BASE={API_BASE}")
            response = requests.get(url, timeout=10)
            logger.info(f"[API_CLIENT] 响应状态码: {response.status_code}")
            response.raise_for_status()
            result = response.json()
            logger.info(f"[API_CLIENT] 响应内容: success={result.get('success')}, has_data={'data' in result}")
            # 确保返回格式统一
            if "success" not in result:
                result["success"] = True
            logger.debug(f"元素统计API返回: success={result.get('success')}, mode={result.get('data', {}).get('mode')}")
            return result
        except requests.exceptions.Timeout as e:
            logger.error(f"[API_CLIENT] 获取元素统计超时: {e}, url={url}")
            return {"success": False, "error": f"请求超时: {str(e)}"}
        except requests.exceptions.ConnectionError as e:
            logger.error(f"[API_CLIENT] 获取元素统计连接失败: {e}, url={url}, API_BASE={API_BASE}")
            return {"success": False, "error": f"连接失败: {str(e)}"}
        except requests.exceptions.RequestException as e:
            logger.error(f"[API_CLIENT] 获取元素统计请求失败: {e}, url={url}")
            return {"success": False, "error": f"请求失败: {str(e)}"}
        except Exception as e:
            logger.error(f"[API_CLIENT] 获取元素统计失败: {e}, url={url}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def get_statistics(project_id: str) -> Dict[str, Any]:
        """获取项目统计信息"""
        try:
            url = f"{API_BASE}/api/projects/{project_id}/statistics"
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            result = response.json()
            # 确保返回格式统一
            if "success" not in result:
                result["success"] = True
            return result
        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 404:
                # 如果API不存在，返回默认值
                return {
                    "success": True,
                    "data": {
                        "total_panels": 0,
                        "pending": 0,
                        "approved": 0,
                        "rejected": 0
                    }
                }
            return {"success": False, "error": str(e)}
        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            return {"success": False, "error": str(e)}
    
    @staticmethod
    def analyze_novel(project_id: str) -> Dict[str, Any]:
        """分析小说（调用analyze-auto接口）"""
        try:
            url = f"{API_BASE}/api/projects/{project_id}/analyze-auto"
            response = requests.post(url, json={}, timeout=30)
            response.raise_for_status()
            result = response.json()
            # 确保返回格式统一
            if "success" not in result:
                result["success"] = result.get("status") == "success"
            return result
        except requests.exceptions.HTTPError as e:
            # 处理429错误（积压过多）
            if e.response.status_code == 429:
                error_detail = e.response.json().get('detail', '队列积压过多')
                return {
                    "success": False,
                    "error": error_detail,
                    "status_code": 429
                }
            return {"success": False, "error": str(e), "status_code": e.response.status_code}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    def generate_panel_image(self, project_id: str, panel_number: int, final_prompt: str) -> dict:
        """
        生成分镜图片（统一接口，前端不需要区分模式）
        
        API内部根据config自动选择模式，前端统一调用即可
        
        Args:
            project_id: 项目ID
            panel_number: 分镜编号
            final_prompt: 最终prompt
        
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
            url = f"{API_BASE}/api/projects/{project_id}/panel/{panel_number}/generate-image"
            response = requests.post(
                url,
                json={"final_prompt": final_prompt},
                timeout=30
            )
            response.raise_for_status()
            result = response.json()
            # 确保返回格式统一
            if "success" not in result:
                result["success"] = result.get("status") in ["queued", "success"]
            return result
        except Exception as e:
            return {
                "success": False,
                "status": "failed",
                "message": str(e)
            }

