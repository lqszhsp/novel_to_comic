import asyncio
import httpx
import json

async def test():
 client = httpx.AsyncClient(
 base_url="https://ai.t8star.cn/v1",
 headers={
 "Authorization": "Bearer sk-M6BZHAr3nwmGoHS2FSdnfF7ebxZSRhKyl3MCUYbTKUB8nWV3",
 "Content-Type": "application/json",
 },
 timeout=30
 )
 
 print("="*60)
 print("测试1: 不带JSON模式 - grok-4-fast-reasoning")
 print("="*60)
 try:
 response = await client.post("/chat/completions", json={
 "model": "grok-4-fast-reasoning",
 "messages": [{"role": "user", "content": "用一句话介绍你自己"}],
 "max_tokens": 100
 })
 print(f"✅ 状态码: {response.status_code}")
 result = response.json()
 print(f"✅ 响应: {result['choices'][0]['message']['content']}")
 except Exception as e:
 print(f"❌ 失败: {type(e).__name__}: {e}")
 
 print("\n" + "="*60)
 print("测试2: 带JSON模式")
 print("="*60)
 try:
 response = await client.post("/chat/completions", json={
 "model": "grok-4-fast-reasoning",
 "messages": [{"role": "user", "content": "返回JSON"}],
 "max_tokens": 100,
 "response_format": {"type": "json_object"}
 })
 print(f"✅ 状态码: {response.status_code}")
 result = response.json()
 print(f"✅ 响应: {result['choices'][0]['message']['content']}")
 except Exception as e:
 print(f"❌ 失败: {type(e).__name__}: {e}")
 
 await client.aclose()

asyncio.run(test())
