import asyncio
import sys
sys.path.insert(0, ".")

from backend.llm.ollama_client import OllamaClient

async def test_ollama():
 print("测试Ollama连接...")
 
 async with OllamaClient() as ollama:
 health = await ollama.check_health()
 print(f"Ollama健康状态: {health}")
 
 text = "裴凌走进房间，李明正在看书。"
 prompt = f"""从以下文本提取角色名称：

{text}

请用JSON格式返回：
{{
 "characters": [
 {{"name": "角色名"}}
 ]
}}
"""
 
 print("测试角色提取...")
 result = await ollama.extract_json(
 prompt=prompt,
 text="",
 system_prompt="你是角色识别专家",
 temperature=0.3
 )
 
 print(f"提取结果: {result}")
 
 if result and "characters" in result:
 print(f"识别到 {len(result["characters"])} 个角色")
 for char in result["characters"]:
 print(f" - {char.get("name", "未知")}")
 else:
 print("未识别到角色或格式错误")

if __name__ == "__main__":
 asyncio.run(test_ollama())
