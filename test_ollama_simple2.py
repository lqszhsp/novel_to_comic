import asyncio
import httpx
import json

async def test():
 client = httpx.AsyncClient(base_url="http://localhost:11434", timeout=30.0)
 
 payload = {
 "model": "qwen3:14b",
 "prompt": """从以下文本提取角色名称，并返回JSON格式：

文本：裴凌和李明在房间里看书。

JSON格式：{"characters": [{"name": "角色名1"}, {"name": "角色名2"}]}

请直接返回JSON，不要任何解释。""",
 "stream": False
 }
 
 print("发送请求（不带format）...")
 response = await client.post("/api/generate", json=payload)
 result = response.json()
 
 content = result.get("response", "")
 print("响应:", content)
 
 # 尝试解析JSON
 try:
 data = json.loads(content)
 print("\n✅ JSON解析成功:", data)
 except:
 print("\n⚠️ 无法解析为JSON")
 
 await client.aclose()

asyncio.run(test())
