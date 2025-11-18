# -*- coding: utf-8 -*-
"""
服务检查模块
检查并启动项目所需的服务（Redis、ComfyUI、Ollama等）
"""

import subprocess
import time
import asyncio
import aiohttp
from typing import Dict, Optional, Tuple
from ..utils import get_logger

logger = get_logger(__name__)


class ServiceChecker:
    """服务检查器"""
    
    def __init__(self):
        self.comfyui_url = "http://192.168.1.101:8188"
        self.ollama_url = "http://localhost:11434"
        self.redis_container = "novel-redis"
        self.comfyui_container = "comfyui"
        self.ollama_container = "ollama"
    
    def check_docker_container(self, container_name: str) -> Tuple[bool, str]:
        """
        检查Docker容器状态
        
        Returns:
            (is_running, status_message)
        """
        try:
            result = subprocess.run(
                ["docker", "ps", "--filter", f"name={container_name}", "--filter", "status=running", "--format", "{{.Names}}"],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0 and container_name in result.stdout:
                return True, "运行中"
            else:
                # 检查容器是否存在（可能已停止）
                result = subprocess.run(
                    ["docker", "ps", "-a", "--filter", f"name={container_name}", "--format", "{{.Status}}"],
                    capture_output=True,
                    text=True,
                    timeout=5
                )
                
                if result.returncode == 0 and container_name in result.stdout:
                    status = result.stdout.strip()
                    if "Exited" in status or "Stopped" in status:
                        return False, "已停止"
                    elif "Starting" in status or "Restarting" in status:
                        return False, "启动中"
                    else:
                        return False, status
                else:
                    return False, "未找到"
        except Exception as e:
            logger.error(f"检查容器 {container_name} 失败: {e}")
            return False, f"检查失败: {str(e)}"
    
    async def check_comfyui(self, timeout: int = 5) -> Tuple[bool, str]:
        """
        检查ComfyUI服务
        
        Returns:
            (is_ready, status_message)
        """
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.comfyui_url}/system_stats",
                    timeout=aiohttp.ClientTimeout(total=timeout)
                ) as response:
                    if response.status == 200:
                        return True, "就绪"
                    else:
                        return False, f"响应异常: {response.status}"
        except asyncio.TimeoutError:
            return False, "启动中"
        except (aiohttp.ClientConnectorError, aiohttp.ServerConnectionError, ConnectionRefusedError) as e:
            # 连接被拒绝，可能是服务未启动或正在启动
            logger.debug(f"ComfyUI连接失败: {e}")
            return False, "启动中"
        except Exception as e:
            logger.error(f"检查ComfyUI失败: {e}", exc_info=True)
            return False, "启动中"  # 统一返回"启动中"，避免暴露技术细节
    
    async def check_ollama(self, timeout: int = 5) -> Tuple[bool, str]:
        """
        检查Ollama服务
        
        Returns:
            (is_ready, status_message)
        """
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{self.ollama_url}/api/tags",
                    timeout=aiohttp.ClientTimeout(total=timeout)
                ) as response:
                    if response.status == 200:
                        return True, "就绪"
                    else:
                        return False, f"响应异常: {response.status}"
        except asyncio.TimeoutError:
            return False, "启动中"
        except (aiohttp.ClientConnectorError, aiohttp.ServerConnectionError, ConnectionRefusedError) as e:
            # 连接被拒绝，可能是服务未启动或正在启动
            logger.debug(f"Ollama连接失败: {e}")
            return False, "启动中"
        except Exception as e:
            logger.error(f"检查Ollama失败: {e}", exc_info=True)
            return False, "启动中"  # 统一返回"启动中"，避免暴露技术细节
    
    def check_redis(self) -> Tuple[bool, str]:
        """
        检查Redis服务
        
        Returns:
            (is_ready, status_message)
        """
        try:
            result = subprocess.run(
                ["docker", "exec", self.redis_container, "redis-cli", "ping"],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode == 0 and "PONG" in result.stdout:
                return True, "就绪"
            else:
                return False, "未响应"
        except subprocess.TimeoutExpired:
            return False, "启动中"
        except Exception as e:
            logger.error(f"检查Redis失败: {e}")
            return False, f"检查失败: {str(e)}"
    
    def start_redis(self) -> Tuple[bool, str]:
        """启动Redis容器"""
        try:
            result = subprocess.run(
                ["docker", "start", self.redis_container],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                return True, "启动中"
            else:
                return False, f"启动失败: {result.stderr}"
        except Exception as e:
            logger.error(f"启动Redis失败: {e}")
            return False, f"启动失败: {str(e)}"
    
    def start_services_via_scheduler(self) -> Tuple[bool, str]:
        """通过GPU调度器启动服务"""
        try:
            import os
            script_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "gpu_scheduler.sh")
            
            # 检查路径是否存在
            if not os.path.exists(script_path):
                return False, f"GPU调度器脚本不存在: {script_path}"
            
            # 检查是否是文件而不是目录
            if os.path.isdir(script_path):
                return False, f"路径是目录而不是文件: {script_path}"
            
            if not os.path.isfile(script_path):
                return False, f"路径不是有效文件: {script_path}"
            
            # 检查文件是否可执行
            if not os.access(script_path, os.X_OK):
                logger.warning(f"脚本文件不可执行: {script_path}")
            
            # 启动服务（后台运行）
            result = subprocess.Popen(
                ["bash", script_path, "balance"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=os.path.dirname(script_path)
            )
            
            # 不等待完成，返回启动中状态
            return True, "启动中"
        except Exception as e:
            logger.error(f"通过调度器启动服务失败: {e}", exc_info=True)
            return False, f"启动失败: {str(e)}"
    
    async def check_all_services(self) -> Dict[str, Dict[str, any]]:
        """
        检查所有服务状态
        
        Returns:
            {
                "redis": {"ready": bool, "status": str, "starting": bool},
                "comfyui": {"ready": bool, "status": str, "starting": bool},
                "ollama": {"ready": bool, "status": str, "starting": bool}
            }
        """
        results = {}
        
        # 检查Redis
        redis_running, redis_status = self.check_docker_container(self.redis_container)
        if redis_running:
            redis_ready, redis_check_status = self.check_redis()
            results["redis"] = {
                "ready": redis_ready,
                "status": redis_check_status,
                "starting": False
            }
        else:
            results["redis"] = {
                "ready": False,
                "status": redis_status,
                "starting": "启动中" in redis_status or "Starting" in redis_status
            }
        
        # 检查ComfyUI
        # ComfyUI只要容器运行就认为就绪，不需要等待HTTP连接成功
        # 实际使用时（生成图片）会检查连接，这里只检查容器状态
        try:
            comfyui_running, comfyui_status = self.check_docker_container(self.comfyui_container)
            if comfyui_running:
                # 容器运行中，认为就绪（不检查HTTP连接）
                results["comfyui"] = {
                    "ready": True,
                    "status": "就绪（容器运行中）",
                    "starting": False
                }
            else:
                results["comfyui"] = {
                    "ready": False,
                    "status": comfyui_status,
                    "starting": "启动中" in comfyui_status or "Starting" in comfyui_status
                }
        except Exception as e:
            logger.warning(f"检查ComfyUI状态时出错: {e}")
            results["comfyui"] = {
                "ready": False,
                "status": "启动中",
                "starting": True
            }
        
        # 检查Ollama
        try:
            ollama_running, ollama_status = self.check_docker_container(self.ollama_container)
            if ollama_running:
                ollama_ready, ollama_check_status = await self.check_ollama()
                results["ollama"] = {
                    "ready": ollama_ready,
                    "status": ollama_check_status,
                    "starting": ollama_check_status == "启动中"
                }
            else:
                results["ollama"] = {
                    "ready": False,
                    "status": ollama_status,
                    "starting": "启动中" in ollama_status or "Starting" in ollama_status
                }
        except Exception as e:
            logger.warning(f"检查Ollama状态时出错: {e}")
            results["ollama"] = {
                "ready": False,
                "status": "启动中",
                "starting": True
            }
        
        return results
    
    
    def check_backend_process(self) -> Tuple[bool, str, list]:
        """
        检查后端进程状态，确保只有一个进程运行
        
        Returns:
            (is_single, message, pids)
        """
        try:
            import psutil
            backend_processes = []
            
            for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
                try:
                    cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                    if 'main.py' in cmdline or ('uvicorn' in cmdline and 'main:app' in cmdline):
                        backend_processes.append({
                            'pid': proc.info['pid'],
                            'cmdline': cmdline
                        })
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            
            if len(backend_processes) == 0:
                return False, "后端进程未运行", []
            elif len(backend_processes) == 1:
                return True, "后端进程正常", [backend_processes[0]['pid']]
            else:
                pids = [p['pid'] for p in backend_processes]
                return False, f"发现多个后端进程: {pids}", pids
        except ImportError:
            # 如果没有psutil，使用subprocess
            import subprocess
            result = subprocess.run(
                ['ps', 'aux'],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            backend_processes = []
            for line in result.stdout.split('\n'):
                if ('main.py' in line or ('uvicorn' in line and 'main:app' in line)) and 'grep' not in line:
                    parts = line.split()
                    if len(parts) > 1:
                        backend_processes.append(int(parts[1]))
            
            if len(backend_processes) == 0:
                return False, "后端进程未运行", []
            elif len(backend_processes) == 1:
                return True, "后端进程正常", backend_processes
            else:
                return False, f"发现多个后端进程: {backend_processes}", backend_processes

    async def ensure_services_ready(self, max_wait: int = 120) -> Tuple[bool, str, Dict]:
        """
        确保所有服务就绪，如果未启动则尝试启动
        
        Args:
            max_wait: 最大等待时间（秒）
        
        Returns:
            (all_ready, message, status_dict)
        """
        # 首先检查后端进程
        is_single, process_msg, pids = self.check_backend_process()
        if not is_single:
            logger.warning(f"后端进程检查: {process_msg}")
            if len(pids) > 1:
                # 有多个进程，返回警告但不阻止（可以后续优化为自动停止多余进程）
                logger.warning(f"发现多个后端进程 {pids}，建议统一使用一个进程")
        
        status = await self.check_all_services()
        
        # 检查是否有服务需要启动
        services_to_start = []
        if not status["redis"]["ready"] and not status["redis"]["starting"]:
            services_to_start.append("redis")
        if not status["comfyui"]["ready"] and not status["comfyui"]["starting"]:
            services_to_start.append("comfyui")
        if not status["ollama"]["ready"] and not status["ollama"]["starting"]:
            services_to_start.append("ollama")
        
        # 如果有服务需要启动
        if services_to_start:
            logger.info(f"需要启动的服务: {services_to_start}")
            
            # 启动Redis
            if "redis" in services_to_start:
                success, msg = self.start_redis()
                if success:
                    status["redis"]["starting"] = True
                    status["redis"]["status"] = "启动中"
            
            # 启动ComfyUI和Ollama（通过调度器）
            if "comfyui" in services_to_start or "ollama" in services_to_start:
                success, msg = self.start_services_via_scheduler()
                if success:
                    if "comfyui" in services_to_start:
                        status["comfyui"]["starting"] = True
                        status["comfyui"]["status"] = "启动中"
                    if "ollama" in services_to_start:
                        status["ollama"]["starting"] = True
                        status["ollama"]["status"] = "启动中"
        
        # 检查是否有服务正在启动
        any_starting = any(s["starting"] for s in status.values())
        if any_starting:
            return False, "程序启动中，请稍后...", status
        
        # 检查是否所有服务就绪
        all_ready = all(s["ready"] for s in status.values())
        if all_ready:
            return True, "所有服务已就绪", status
        else:
            # 等待服务启动
            start_time = time.time()
            while time.time() - start_time < max_wait:
                await asyncio.sleep(2)
                status = await self.check_all_services()
                
                any_starting = any(s["starting"] for s in status.values())
                if any_starting:
                    return False, "程序启动中，请稍后...", status
                
                all_ready = all(s["ready"] for s in status.values())
                if all_ready:
                    return True, "所有服务已就绪", status
            
            # 超时
            not_ready = [name for name, s in status.items() if not s["ready"]]
            return False, f"服务启动超时: {', '.join(not_ready)}", status


# 全局实例
service_checker = ServiceChecker()
