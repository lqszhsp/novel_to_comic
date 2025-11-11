#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Ollama集成测试

测试重构后的识别器模块与Ollama的集成

作者：Rocky
创建时间：2025-11-11
"""

import sys
import asyncio
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from backend.core.analyzers import (
	CharacterIdentifier,
	SceneIdentifier,
	ItemIdentifier
)
from backend.llm.ollama_client import OllamaClient

print("="*60)
print("🧪 Ollama集成测试")
print("="*60)

# 测试文本
test_novel = """
在江南的一个小镇上，住着一个名叫李明的年轻剑客。
李明自幼习武，剑术高超，是镇上有名的侠客。

这天，李明来到镇上的悦来客栈，准备歇脚喝茶。
客栈大厅里坐满了人，热闹非凡。

突然，一位穿着白衣的姑娘走进客栈，她就是王芳。
王芳是江湖上有名的女侠，手持一把青锋剑。

李明看到王芳，立刻站起身来打招呼。
两人在客栈里聊了很久，成为了好友。

客栈掌柜张三端来了两壶好酒。
李明和王芳边喝边聊，畅谈江湖事。

夜幕降临，客栈外传来一阵急促的脚步声。
"""

print(f"\n📖 测试文本长度: {len(test_novel)}字")
print(f"预期识别：角色3个（李明、王芳、张三）场景2个（客栈、大厅）物品1个（青锋剑）")

async def test_ollama_health():
	"""测试1：Ollama健康检查"""
	print("\n" + "-"*60)
	print("[测试1] Ollama健康检查")
	print("-"*60)
	
	try:
		async with OllamaClient() as ollama:
			health = await ollama.check_health()
			if health:
				print("✅ Ollama服务正常")
				return True
			else:
				print("❌ Ollama服务异常")
				return False
	except Exception as e:
		print(f"❌ 连接失败: {e}")
		return False

async def test_character_identifier():
	"""测试2：角色识别器"""
	print("\n" + "-"*60)
	print("[测试2] 角色识别器")
	print("-"*60)
	
	identifier = CharacterIdentifier()
	chunks = [test_novel]
	
	try:
		async with OllamaClient() as ollama:
			char_names = await identifier.quick_identify(ollama, chunks)
			
			print(f"\n识别到 {len(char_names)} 个角色:")
			for i, name in enumerate(char_names, 1):
				print(f" {i}. {name}")
			
			# 验证预期角色
			expected = ["李明", "王芳", "张三"]
			found = sum(1 for e in expected if e in char_names)
			print(f"\n✓ 预期角色: {expected}")
			print(f"✓ 找到: {found}/{len(expected)}")
			
			if found >= 2:
				print("✅ 测试通过（召回率 >= 67%）")
				return True
			else:
				print("⚠️ 测试警告（召回率低）")
				return False
			
	except Exception as e:
		print(f"❌ 测试失败: {e}")
		import traceback
		traceback.print_exc()
		return False

async def test_scene_identifier():
	"""测试3：场景识别器"""
	print("\n" + "-"*60)
	print("[测试3] 场景识别器")
	print("-"*60)
	
	identifier = SceneIdentifier()
	chunks = [test_novel]
	
	try:
		async with OllamaClient() as ollama:
			scene_names = await identifier.quick_identify(ollama, chunks)
			
			print(f"\n识别到 {len(scene_names)} 个场景:")
			for i, name in enumerate(scene_names, 1):
				print(f" {i}. {name}")
			
			# 验证预期场景
			expected = ["客栈", "大厅"]
			found = sum(1 for e in expected if any(e in s for s in scene_names))
			print(f"\n✓ 预期场景: {expected}")
			print(f"✓ 找到: {found}/{len(expected)}")
			
			if found >= 1:
				print("✅ 测试通过")
				return True
			else:
				print("⚠️ 测试警告")
				return False
			
	except Exception as e:
		print(f"❌ 测试失败: {e}")
		import traceback
		traceback.print_exc()
		return False

async def test_item_identifier():
	"""测试4：物品识别器"""
	print("\n" + "-"*60)
	print("[测试4] 物品识别器")
	print("-"*60)
	
	identifier = ItemIdentifier()
	chunks = [test_novel]
	
	try:
		async with OllamaClient() as ollama:
			item_names = await identifier.quick_identify(ollama, chunks)
			
			print(f"\n识别到 {len(item_names)} 个物品:")
			for i, name in enumerate(item_names, 1):
				print(f" {i}. {name}")
			
			# 验证预期物品
			expected = ["青锋剑", "剑"]
			found = sum(1 for e in expected if any(e in s for s in item_names))
			print(f"\n✓ 预期物品: {expected}")
			print(f"✓ 找到: {found}/{len(expected)}")
			
			if len(item_names) > 0:
				print("✅ 测试通过（至少识别到物品）")
				return True
			else:
				print("⚠️ 测试警告（未识别到物品）")
				return False
			
	except Exception as e:
		print(f"❌ 测试失败: {e}")
		import traceback
		traceback.print_exc()
		return False

async def test_parallel_identification():
	"""测试5：并行识别（性能测试）"""
	print("\n" + "-"*60)
	print("[测试5] 并行识别性能测试")
	print("-"*60)
	
	import time
	
	char_id = CharacterIdentifier()
	scene_id = SceneIdentifier()
	item_id = ItemIdentifier()
	chunks = [test_novel]
	
	try:
		async with OllamaClient() as ollama:
			# 测试并行执行
			print("\n🔄 并行执行3个识别器...")
			start = time.time()
			
			char_names, scene_names, item_names = await asyncio.gather(
				char_id.quick_identify(ollama, chunks),
				scene_id.quick_identify(ollama, chunks),
				item_id.quick_identify(ollama, chunks)
			)
			
			elapsed = time.time() - start
			
			print(f"\n✓ 角色: {len(char_names)}个")
			print(f"✓ 场景: {len(scene_names)}个")
			print(f"✓ 物品: {len(item_names)}个")
			print(f"✓ 总耗时: {elapsed:.2f}秒")
			
			if elapsed < 30:
				print(f"✅ 性能测试通过（< 30秒）")
				return True
			else:
				print(f"⚠️ 性能警告（耗时较长）")
				return False
			
	except Exception as e:
		print(f"❌ 测试失败: {e}")
		import traceback
		traceback.print_exc()
		return False

async def main():
	"""主测试流程"""
	results = []
	
	# 执行所有测试
	results.append(("Ollama健康检查", await test_ollama_health()))
	results.append(("角色识别器", await test_character_identifier()))
	results.append(("场景识别器", await test_scene_identifier()))
	results.append(("物品识别器", await test_item_identifier()))
	results.append(("并行识别性能", await test_parallel_identification()))
	
	# 测试总结
	print("\n" + "="*60)
	print("📊 测试总结")
	print("="*60)
	
	passed = sum(1 for _, r in results if r)
	total = len(results)
	
	for name, result in results:
		status = "✅ 通过" if result else "❌ 失败"
		print(f"{name:20s} - {status}")
	
	print(f"\n总计: {passed}/{total} 测试通过")
	print(f"通过率: {passed/total*100:.1f}%")
	
	if passed == total:
		print("\n🎉 所有测试通过！Ollama集成正常！")
	else:
		print(f"\n⚠️ {total-passed}个测试失败，请检查日志")

if __name__ == "__main__":
	asyncio.run(main())
