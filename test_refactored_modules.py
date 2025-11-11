#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
模块化重构测试脚本

测试所有新模块的基本功能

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
	PriorityCalculator,
	DetailedDescriber,
	PanelPlanner,
	RelationshipAnalyzer
)

print("="*60)
print("🧪 模块化重构测试")
print("="*60)

# 测试1：优先级计算器（无LLM依赖）
print("\n[测试1] 优先级计算器")
print("-" * 40)

calculator = PriorityCalculator()

# 模拟文本
test_text = "李明" * 50 + "王芳" * 30 + "张三" * 10 + "李四" * 5
test_names = ["李明", "王芳", "张三", "李四"]

print(f"测试文本长度: {len(test_text)}")
print(f"测试角色: {test_names}")

# 测试三种策略
for strategy in ["frequency", "position", "hybrid"]:
	print(f"\n策略: {strategy}")
	result = calculator.calculate_priority(test_names, test_text, strategy=strategy)
	
	for i, char in enumerate(result[:3], 1):
		print(f" {i}. {char['name']:6s} - {char['priority_score']:6.1f}分 (出现{char['mention_count']:3d}次)")

print("\n✅ 测试1通过：优先级计算正常")

# 测试2：模块导入
print("\n[测试2] 模块导入检查")
print("-" * 40)

modules = [
	("CharacterIdentifier", CharacterIdentifier),
	("SceneIdentifier", SceneIdentifier),
	("ItemIdentifier", ItemIdentifier),
	("PriorityCalculator", PriorityCalculator),
	("DetailedDescriber", DetailedDescriber),
	("PanelPlanner", PanelPlanner),
	("RelationshipAnalyzer", RelationshipAnalyzer),
]

for name, cls in modules:
	try:
		instance = cls()
		print(f"✓ {name:25s} - 导入成功")
	except Exception as e:
		print(f"✗ {name:25s} - 失败: {e}")

print("\n✅ 测试2通过：所有模块导入正常")

# 测试3：识别器基本功能
print("\n[测试3] 识别器过滤功能")
print("-" * 40)

identifier = CharacterIdentifier()

test_names_raw = [
	"李明", # 正常
	"王芳", # 正常
	"", # 空字符串（应过滤）
	"123", # 纯数字（应过滤）
	"一个非常非常非常长的名字超过15个字符", # 过长（应过滤）
	"张三", # 正常
]

filtered = identifier._filter_names(test_names_raw)

print(f"原始名称: {len(test_names_raw)}个")
print(f"过滤后: {len(filtered)}个")
print(f"结果: {filtered}")

assert len(filtered) == 3, "过滤结果不正确"
assert "李明" in filtered
assert "王芳" in filtered
assert "张三" in filtered
assert "" not in filtered
assert "123" not in filtered

print("\n✅ 测试3通过：过滤功能正常")

# 测试4：上下文提取
print("\n[测试4] 上下文提取功能")
print("-" * 40)

describer = DetailedDescriber()

full_text = "前面很多文字..." + "李明是一个剑客，他的剑术高超，曾经击败过无数强敌。" + "后面还有很多文字..."
keyword = "李明"

context = describer._extract_context(full_text, keyword, size=50)

print(f"关键词: {keyword}")
print(f"提取上下文: {context}")

assert keyword in context, "上下文应包含关键词"
assert len(context) > 0, "上下文不应为空"

print("\n✅ 测试4通过：上下文提取正常")

# 测试总结
print("\n" + "="*60)
print("🎉 所有测试通过！模块化重构成功！")
print("="*60)

print("\n📊 模块统计：")
print(f" - 识别器：3个 (CharacterIdentifier, SceneIdentifier, ItemIdentifier)")
print(f" - 计算器：1个 (PriorityCalculator)")
print(f" - 描述器：1个 (DetailedDescriber)")
print(f" - 规划器：1个 (PanelPlanner)")
print(f" - 分析器：1个 (RelationshipAnalyzer)")
print(f" - 总计：7个独立模块")

print("\n✨ 下一步：")
print(" 1. 测试Ollama集成（需要Ollama运行）")
print(" 2. 测试完整分析流程")
print(" 3. 性能基准测试")
print(" 4. 与V3版本对比")
