"""
LLM客户端 - 基于OpenAI兼容接口
"""
import json
import re
import traceback
from typing import Dict, Any, List, Optional, AsyncGenerator
import httpx

from ..utils import get_logger
from ..utils.config_loader import config

logger = get_logger(__name__)

class LLMClient:
    """LLM客户端类"""
    
    def __init__(self):
        self.base_url = config.get("llm.base_url", "https://ai.t8star.cn/v1").rstrip("/")
        self.api_key = config.get("llm.api_key", "")
        self.model = config.get("llm.model", "grok-4-fast-non-reasoning")
        self.max_tokens = int(config.get("llm.max_tokens", 4000))
        self.temperature = float(config.get("llm.temperature", 0.7))
        self.timeout = float(config.get("llm.timeout", 60.0))
        self.supports_json_mode = config.get("llm.supports_json_mode", self._is_openai_model())
        
        if not self.api_key:
            logger.warning("LLM API密钥未配置")
        if not self.base_url:
            raise ValueError("LLM base_url 未配置")
        
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(self.timeout),
            limits=httpx.Limits(max_keepalive_connections=5, max_connections=100),
        )
        logger.info(f"LLM客户端初始化: {self.base_url} | 模型: {self.model}")
    
    def _is_openai_model(self) -> bool:
        openai_prefixes = ("gpt-3.5", "gpt-4", "gpt-4o")
        return any(self.model.startswith(p) for p in openai_prefixes)
    
    async def __aenter__(self) -> "LLMClient":
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb) -> bool:
        try:
            await self.client.aclose()
            logger.debug("LLM客户端已关闭")
        except Exception as e:
            logger.debug(f"关闭异常: {e}")
        return False
    
    async def chat_completion(self, messages: List[Dict[str, str]], temperature: Optional[float] = None, max_tokens: Optional[int] = None, json_mode: bool = False, stream: bool = False, **kwargs) -> str | AsyncGenerator[str, None]:
        if stream:
            return self._stream_chat_completion(messages, temperature, max_tokens, json_mode, **kwargs)
        
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            "stream": False,
        }
        
        if json_mode and self.supports_json_mode:
            payload["response_format"] = {"type": "json_object"}
            logger.debug("启用 JSON 模式")
        elif json_mode and not self.supports_json_mode:
            logger.debug(f"模型 {self.model} 不支持JSON模式")
        
        payload.update(kwargs)
        
        logger.debug("="*60)
        logger.debug(f"[REQUEST] URL: {self.base_url}/chat/completions")
        logger.debug(f"[REQUEST] Model: {self.model}")
        logger.debug(f"[REQUEST] Messages: {len(messages)}条")
        logger.debug(f"[REQUEST] Timeout: {self.timeout}秒")
        logger.debug(f"[REQUEST] Payload: {json.dumps(payload, ensure_ascii=False)[:500]}")
        logger.debug("="*60)
        
        try:
            logger.info(f"发送LLM请求: {self.model}, {len(messages)}条消息")
            
            response = await self.client.post("/chat/completions", json=payload)
            
            logger.debug(f"[RESPONSE] 状态码: {response.status_code}")
            logger.debug(f"[RESPONSE] Headers: {dict(response.headers)}")
            
            response.raise_for_status()
            result = response.json()
            
            logger.debug(f"[RESPONSE] 内容: {json.dumps(result, ensure_ascii=False)[:500]}")
            
            choice = result["choices"][0]
            content = choice["message"]["content"]
            usage = result.get("usage", {})
            
            logger.info(f"LLM响应成功 | Input: {usage.get('prompt_tokens', 0)} | Output: {usage.get('completion_tokens', 0)} tokens")
            logger.debug(f"返回内容: {content[:200]}...")
            
            return content
            
        except httpx.HTTPStatusError as e:
            logger.error(f"[ERROR] HTTP {e.response.status_code}: {e.response.text[:300]}")
            raise
        except httpx.ReadTimeout as e:
            logger.error(f"[ERROR] 请求超时({self.timeout}秒) | URL: {self.base_url}")
            raise
        except httpx.ConnectError as e:
            logger.error(f"[ERROR] 连接失败: {self.base_url} | {str(e)}")
            raise
        except Exception as e:
            logger.error(f"[ERROR] {type(e).__name__}: {str(e)}")
            logger.error(f"堆栈: {traceback.format_exc()}")
            raise
    
    async def _stream_chat_completion(self, messages, temperature, max_tokens, json_mode, **kwargs):
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature if temperature is not None else self.temperature,
            "max_tokens": max_tokens if max_tokens is not None else self.max_tokens,
            "stream": True,
        }
        if json_mode and self.supports_json_mode:
            payload["response_format"] = {"type": "json_object"}
        payload.update(kwargs)
        
        try:
            async with self.client.stream("POST", "/chat/completions", json=payload) as response:
                response.raise_for_status()
                buffer = ""
                async for chunk in response.aiter_lines():
                    if not chunk.strip() or not chunk.startswith("data: ") or chunk == "data: [DONE]":
                        continue
                    data = chunk[6:]
                    try:
                        json_data = json.loads(data)
                        content = json_data["choices"][0]["delta"].get("content", "")
                        if content:
                            buffer += content
                            yield content
                    except json.JSONDecodeError:
                        continue
            if buffer:
                logger.info(f"流式响应完成: {len(buffer)}字符")
        except Exception as e:
            logger.error(f"流式请求异常: {e}")
            raise
    
    async def analyze_text(self, prompt: str, text: str, system_prompt: Optional[str] = None, json_mode: bool = False, **kwargs) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        user_content = f"{prompt}\n\n=== 输入文本 ===\n{text}"
        messages.append({"role": "user", "content": user_content})
        return await self.chat_completion(messages, json_mode=json_mode, **kwargs)
    
    async def extract_json(self, prompt: str, text: str, system_prompt: Optional[str] = None, **kwargs) -> Dict[str, Any]:
        response = await self.analyze_text(prompt=prompt, text=text, system_prompt=system_prompt, json_mode=True, **kwargs)
        cleaned = self._extract_json_from_response(response)
        try:
            result = json.loads(cleaned)
            if not isinstance(result, dict):
                raise ValueError("提取的 JSON 不是对象")
            logger.debug("JSON 提取成功")
            return result
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {e}\n响应: {response[:500]}")
            raise ValueError(f"模型返回无效 JSON: {e}")
        except Exception as e:
            logger.error(f"JSON提取异常: {e}")
            raise
    
    @staticmethod
    def _extract_json_from_response(text: str) -> str:
        text = text.strip()
        match = re.search(r"```(?:json)?\s*({.*?})\s*```", text, re.DOTALL)
        if match:
            return match.group(1).strip()
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            candidate = text[start : end + 1]
            if candidate.count("{") <= candidate.count("}") + 2:
                return candidate
        return text
