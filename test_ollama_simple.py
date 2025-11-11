import asyncio
import httpx
import time

async def test():
	client = httpx.AsyncClient(base_url='http://localhost:11434', timeout=httpx.Timeout(60.0))
	
	payload = {
		'model': 'qwen3:14b',
		'prompt': '请用一句话介绍自己',
		'stream': False
	}
	
	print('发送简单请求到Ollama...')
	start = time.time()
	
	try:
		response = await client.post('/api/generate', json=payload)
		elapsed = time.time() - start
		
		result = response.json()
		print(f'✅ 响应成功！耗时: {elapsed:.1f}秒')
		print(f'响应内容: {result.get("response", "")[:100]}')
	except Exception as e:
		print(f'❌ 请求失败: {e}')
	finally:
		await client.aclose()

asyncio.run(test())
