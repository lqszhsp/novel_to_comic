#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整集成测试 - 测试重构后的分析模块

测试流程：
1. Ollama健康检查
2. 识别器测试（Ollama）
3. 优先级计算测试
4. 完整分析流程测试（小样本）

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
	ItemIdentifier,
	PriorityCalculator
)
from backend.llm.ollama_client import OllamaClient

print("="*70)
print("🧪 小说分析模块 - 完整集成测试")
print("="*70)

# 测试用小说文本
TEST_NOVEL = """
李明是一个年轻的剑客，他身材魁梧，一头黑色长发束于脑后。
这天，他来到了天香客栈，这是一座古色古香的三层木楼。
客栈大厅里人声鼎沸，李明走到柜台前，取出了一把青锋剑。
"小二，来壶好酒！"李明朗声说道。

就在这时，一位身穿白衣的女子走了进来，正是王芳。
王芳是江湖中有名的侠女，她手持一把银色长鞭。
两人四目相对，李明感到一股熟悉的气息。

"李大侠，好久不见。"王芳微笑着说。
"王姑娘，你怎么也在这里？"李明惊讶地问。

他们在客栈的雅间里坐下，开始讨论最近江湖上的异动。
原来，最近有人在寻找传说中的灵珠，这颗灵珠拥有神奇的力量。
李明和王芳决定联手，前往蜀山派调查此事。

客栈外，夜幕降临，月光洒在青石板路上。
两人整装待发，准备踏上新的征程。
"""

print(f"\n📖 测试文本：{len(TEST_NOVEL)}字")
print("-" * 70)

async def test_ollama_health():
	"""测试1：Ollama健康检查"""
	print("\n[测试1] Ollama健康检查")
	print("-" * 70)
	
	try:
		async with OllamaClient() as ollama:
			health = await ollama.check_health()
			if health:
				print("✅ Ollama服务正常")
				print(f" 模型: {ollama.model}")
				print(f" 地址: {ollama.base_url}")
				return True
			else:
				print("❌ Ollama服务不可用")
				return False
	except Exception as e:
		print(f"❌ 健康检查失败: {e}")
		return False

async def test_character_identifier():
	"""测试2：角色识别器"""
	print("\n[测试2] 角色识别器（Ollama）")
	print("-" * 70)
	
	identifier = CharacterIdentifier()
	chunks = [TEST_NOVEL] # 简单起见，整个文本作为一个块
	
	try:
		async with OllamaClient() as ollama:
			print("🔍 开始识别角色...")
			char_names = await identifier.quick_identify(ollama, chunks)
			
			print(f"✅ 识别到 {len(char_names)} 个角色：")
			for i, name in enumerate(char_names, 1):
				print(f" {i}. {name}")
			
			# 验证
			assert "李明" in char_names, "应该识别到李明"
			assert "王芳" in char_names, "应该识别到王芳"
			
			return char_names
	except Exception as e:
		print(f"❌ 角色识别失败: {e}")
		import traceback
		traceback.print_exc()
		return []

async def test_scene_identifier():
	"""测试3：场景识别器"""
	print("\n[测试3] 场景识别器（Ollama）")
	print("-" * 70)
	
	identifier = SceneIdentifier()
	chunks = [TEST_NOVEL]
	
	try:
		async with OllamaClient() as ollama:
			print("🔍 开始识别场景...")
			scene_names = await identifier.quick_identify(ollama, chunks)
			
			print(f"✅ 识别到 {len(scene_names)} 个场景：")
			for i, name in enumerate(scene_names, 1):
				print(f" {i}. {name}")
			
			return scene_names
	except Exception as e:
		print(f"❌ 场景识别失败: {e}")
		import traceback
		traceback.print_exc()
		return []

async def test_item_identifier():
	"""测试4：物品识别器"""
	print("\n[测试4] 物品识别器（Ollama）")
	print("-" * 70)
	
	identifier = ItemIdentifier()
	chunks = [TEST_NOVEL]
	
	try:
		async with OllamaClient() as ollama:
			print("🔍 开始识别物品...")
			item_names = await identifier.quick_identify(ollama, chunks)
			
			print(f"✅ 识别到 {len(item_names)} 个物品：")
			for i, name in enumerate(item_names, 1):
				print(f" {i}. {name}")
			
			return item_names
	except Exception as e:
		print(f"❌ 物品识别失败: {e}")
		import traceback
		traceback.print_exc()
		return []

def test_priority_calculator(char_names):
	"""测试5：优先级计算"""
	print("\n[测试5] 优先级计算器")
	print("-" * 70)
	
	if not char_names:
		print("⚠️ 跳过（无角色数据）")
		return []
	
	calculator = PriorityCalculator()
	
	print("🎯 计算优先级（hybrid策略）...")
	prioritized = calculator.calculate_priority(
		char_names, TEST_NOVEL, strategy="hybrid"
	)
	
	print(f"✅ 优先级排序完成：")
	for i, char in enumerate(prioritized, 1):
		print(f" {i}. {char['name']:10s} - {char['priority_score']:6.1f}分 "
			 f"(出现{char['mention_count']:2d}次, "
			 f"位置{char['position_ratio']:.2%})")
	
	return prioritized

async def test_parallel_identification():
	"""测试6：并行识别（重点测试）"""
	print("\n[测试6] 并行识别测试（3路并行）")
	print("-" * 70)
	
	import time
	
	char_identifier = CharacterIdentifier()
	scene_identifier = SceneIdentifier()
	item_identifier = ItemIdentifier()
	
	chunks = [TEST_NOVEL]
	
	try:
		async with OllamaClient() as ollama:
			print("🚀 开始并行识别（3个识别器同时运行）...")
			
			start = time.time()
			
			# 并行执行
			char_names, scene_names, item_names = await asyncio.gather(
				char_identifier.quick_identify(ollama, chunks),
				scene_identifier.quick_identify(ollama, chunks),
				item_identifier.quick_identify(ollama, chunks)
			)
			
			elapsed = time.time() - start
			
			print(f"✅ 并行识别完成（耗时{elapsed:.1f}秒）")
			print(f" 角色: {len(char_names)}个")
			print(f" 场景: {len(scene_names)}个")
			print(f" 物品: {len(item_names)}个")
			
			return char_names, scene_names, item_names, elapsed
	except Exception as e:
		print(f"❌ 并行识别失败: {e}")
		import traceback
		traceback.print_exc()
		return [], [], [], 0

async def main():
	"""主测试流程"""
	
	# 测试1：健康检查
	health_ok = await test_ollama_health()
	if not health_ok:
		print("\n❌ Ollama服务不可用，测试终止")
		return
	
	# 测试2-4：单独测试各识别器
	char_names = await test_character_identifier()
	scene_names = await test_scene_identifier()
	item_names = await test_item_identifier()
	
	# 测试5：优先级计算
	prioritized = test_priority_calculator(char_names)
	
	# 测试6：并行识别
	char_names_p, scene_names_p, item_names_p, parallel_time = await test_parallel_identification()
	
	# 测试总结
	print("\n" + "="*70)
	print("📊 测试总结")
	print("="*70)
	
	passed = 0
	total = 6
	
	if health_ok:
		passed += 1
		print("✅ [1/6] Ollama健康检查 - 通过")
	else:
		print("❌ [1/6] Ollama健康检查 - 失败")
	
	if len(char_names) > 0:
		passed += 1
		print(f"✅ [2/6] 角色识别 - 通过（识别{len(char_names)}个）")
	else:
		print("❌ [2/6] 角色识别 - 失败")
	
	if len(scene_names) > 0:
		passed += 1
		print(f"✅ [3/6] 场景识别 - 通过（识别{len(scene_names)}个）")
	else:
		print("❌ [3/6] 场景识别 - 失败")
	
	if len(item_names) > 0:
		passed += 1
		print(f"✅ [4/6] 物品识别 - 通过（识别{len(item_names)}个）")
	else:
		print("❌ [4/6] 物品识别 - 失败")
	
	if len(prioritized) > 0:
		passed += 1
		print(f"✅ [5/6] 优先级计算 - 通过（排序{len(prioritized)}个）")
	else:
		print("❌ [5/6] 优先级计算 - 失败")
	
	if len(char_names_p) > 0 and len(scene_names_p) > 0 and len(item_names_p) > 0:
		passed += 1
		print(f"✅ [6/6] 并行识别 - 通过（耗时{parallel_time:.1f}秒）")
	else:
		print("❌ [6/6] 并行识别 - 失败")
	
	print("\n" + "="*70)
	if passed == total:
		print(f"🎉 所有测试通过！({passed}/{total})")
	else:
		print(f"⚠️ 部分测试失败：{passed}/{total} 通过")
	print("="*70)
	
	print("\n✨ 下一步建议：")
	if passed == total:
		print(" 1. 运行完整分析流程测试（包含OpenAI）")
		print(" 2. 集成到API接口")
		print(" 3. 进行性能基准测试")
	else:
		print(" 1. 检查失败的模块")
		print(" 2. 查看详细错误信息")
		print(" 3. 修复问题后重新测试")

if __name__ == "__main__":
	asyncio.run(main())
