"""
ComfyUI客户端
负责与ComfyUI服务器通信，提交任务并获取结果
"""

import json
import asyncio
import uuid
from typing import Dict, Any, Optional
import httpx
from pathlib import Path

from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class ComfyUIClient:
    """ComfyUI客户端类"""

    def __init__(self):
        self.base_url = config.get("comfyui.url", "http://localhost:8188")
        self.timeout = config.get("comfyui.timeout", 300)
        self.max_retries = config.get("comfyui.max_retries", 3)
        self.retry_delay = config.get("comfyui.retry_delay", 30)
        self.client = httpx.AsyncClient(timeout=self.timeout)
        logger.info(f"ComfyUI客户端初始化: {self.base_url}")

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.client.aclose()

    async def check_connection(self) -> bool:
        """检查ComfyUI服务器连接"""
        try:
            response = await self.client.get(f"{self.base_url}/system_stats")
            if response.status_code == 200:
                logger.info("ComfyUI连接成功")
                return True
            else:
                logger.error(f"ComfyUI连接失败: {response.status_code}")
                return False
        except Exception as e:
            logger.error(f"ComfyUI连接异常: {e}")
            return False

    async def queue_prompt(self, workflow: Dict[str, Any]) -> str:
        """提交工作流到队列"""
        prompt_id = str(uuid.uuid4())

        payload = {"prompt": workflow, "client_id": prompt_id}

        try:
            response = await self.client.post(f"{self.base_url}/prompt", json=payload)
            response.raise_for_status()

            result = response.json()
            prompt_id = result.get("prompt_id")
            logger.info(f"任务已提交到队列: {prompt_id}")
            return prompt_id

        except Exception as e:
            logger.error(f"提交任务失败: {e}")
            raise

    async def get_history(self, prompt_id: str) -> Optional[Dict]:
        """获取任务执行历史"""
        try:
            response = await self.client.get(f"{self.base_url}/history/{prompt_id}")
            response.raise_for_status()
            history = response.json()
            return history.get(prompt_id)

        except Exception as e:
            logger.error(f"获取历史失败: {e}")
            return None

    async def wait_for_completion(self, prompt_id: str) -> Dict:
        """等待任务完成"""
        logger.info(f"等待任务完成: {prompt_id}")

        while True:
            history = await self.get_history(prompt_id)

            if history is not None:
                status = history.get("status", {})

                if status.get("completed", False):
                    logger.info(f"任务完成: {prompt_id}")
                    return history

                if "error" in status:
                    error_msg = status["error"]
                    logger.error(f"任务失败: {error_msg}")
                    raise Exception(f"ComfyUI任务失败: {error_msg}")

            await asyncio.sleep(2)

    async def download_image(
        self, filename: str, subfolder: str = "", folder_type: str = "output"
    ) -> bytes:
        """下载生成的图片"""
        url = f"{self.base_url}/view"
        params = {"filename": filename, "subfolder": subfolder, "type": folder_type}

        try:
            response = await self.client.get(url, params=params)
            response.raise_for_status()
            logger.info(f"图片下载成功: {filename}")
            return response.content

        except Exception as e:
            logger.error(f"下载图片失败: {e}")
            raise

    async def generate_image(self, workflow: Dict[str, Any], output_path: Path) -> str:
        """生成图片的完整流程"""
        # 提交任务
        prompt_id = await self.queue_prompt(workflow)

        # 等待完成
        history = await self.wait_for_completion(prompt_id)

        # 获取输出文件信息
        outputs = history.get("outputs", {})
        if not outputs:
            raise Exception("未找到输出文件")

        # 查找第一个图片输出
        for node_id, node_output in outputs.items():
            if "images" in node_output:
                image_info = node_output["images"][0]
                filename = image_info["filename"]
                subfolder = image_info.get("subfolder", "")

                # 下载图片
                image_data = await self.download_image(filename, subfolder)

                # 保存到指定路径
                output_path.parent.mkdir(parents=True, exist_ok=True)
                with open(output_path, "wb") as f:
                    f.write(image_data)

                logger.info(f"图片已保存: {output_path}")
                return str(output_path)

        raise Exception("工作流未生成图片")
