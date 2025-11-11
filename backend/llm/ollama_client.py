"""
Ollama本地LLM客户端 - 用于快速识别任务
"""
import json
from typing import Dict, Any, Optional
import httpx

from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)


class OllamaClient:
 """Ollama本地LLM客户端（快速识别层）"""
 
 def __init__(self):
  self.base_url = config.get("ollama.base_url", "http://localhost:11434")
  self.model = config.get("ollama.model", "qwen3:14b")
  self.timeout = float(config.get("ollama.timeout", 30.0))
  
  self.client = httpx.AsyncClient(
   base_url=self.base_url,
   timeout=httpx.Timeout(self.timeout),
  )
  logger.info(f"Ollama客户端初始化: {self.base_url} | 模型: {self.model}")
 
 async def __aenter__(self):
  return self
 
 async def __aexit__(self, exc_type, exc_val, exc_tb):
  await self.client.aclose()
  return False
 
 async def generate(self, prompt: str, system: Optional[str] = None, temperature: float = 0.7) -> str:
  """生成文本"""
  try:
   payload = {
    "model": self.model,
    "prompt": prompt,
    "stream": False,
    "options": {"temperature": temperature}
   }
   
   if system:
    payload["system"] = system
   
   logger.debug(f"Ollama请求: {self.model}")
   
   response = await self.client.post("/api/generate", json=payload)
   response.raise_for_status()
   
   result = response.json()
   content = result.get("response", "")
   
   logger.info(f"Ollama响应成功 | 模型: {self.model}")
   return content
   
  except httpx.TimeoutException:
   logger.error(f"Ollama请求超时({self.timeout}秒)")
   raise
  except Exception as e:
   logger.error(f"Ollama请求失败: {e}")
   raise
 
 async def extract_json(self, prompt: str, text: str, system_prompt: Optional[str] = None, temperature: float = 0.3) -> Dict[str, Any]:
  """提取JSON格式数据"""
  full_prompt = f"{prompt}\n\n【文本内容】\n{text}\n\n请直接返回JSON格式，不要有任何解释。"
  
  try:
   content = await self.generate(prompt=full_prompt, system=system_prompt, temperature=temperature)
   
   # 清理markdown包装
   content = content.strip()
   if content.startswith("```json"):
    content = content[7:]
   if content.startswith("```"):
    content = content[3:]
   if content.endswith("```"):
    content = content[:-3]
   content = content.strip()
   
   # 解析JSON
   result = json.loads(content)
   return result
   
  except json.JSONDecodeError as e:
   logger.error(f"Ollama JSON解析失败: {e}\n内容: {content[:200]}")
   return {}
  except Exception as e:
   logger.error(f"Ollama提取JSON失败: {e}")
   return {}
 
 async def check_health(self) -> bool:
  """检查Ollama服务健康状态"""
  try:
   response = await self.client.get("/api/tags")
   return response.status_code == 200
  except:
   return False
