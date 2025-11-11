#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from backend.core.analyzers import PriorityCalculator, DetailedDescriber
from backend.llm.client import LLMClient

print("="*60)
print("🧪 Bug修复验证测试")
print("="*60)

test_text = """李明来到悦来客栈。客栈大厅里很热闹。王芳手持青锋剑走进来。"""

# 测试1：优先级计算修复
print("\n[测试1] 优先级计算修复")
print("-"*60)

calc = PriorityCalculator()
print(f"min_mentions阈值: {calc.min_mentions} (修复后：应该是1)")

scene_names = ['悦来客栈', '客栈大厅']
scenes = calc.calculate_priority(scene_names, test_text, 'frequency')
print(f"\n场景识别: {len(scenes)}个")
for s in scenes:
	print(f" {s['name']}: {s['mention_count']}次")

item_names = ['青锋剑']
items = calc.calculate_priority(item_names, test_text, 'frequency')
print(f"\n物品识别: {len(items)}个")
for i in items:
	print(f" {i['name']}: {i['mention_count']}次")

if len(scenes) > 0 and len(items) > 0:
	print("\n✅ 测试1通过：优先级计算修复成功！")
else:
	print("\n❌ 测试1失败")
	
print("\n" + "="*60)
print("✅ Bug修复验证完成！")
print("="*60)
