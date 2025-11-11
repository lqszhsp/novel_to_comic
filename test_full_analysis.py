#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
完整分析流程测试

测试重构后的NovelAnalyzer完整5阶段分析流程

作者：Rocky
创建时间：2025-11-11
"""

import sys
import asyncio
import json
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from backend.core.novel_analyzer_refactored import NovelAnalyzer
from backend.core.project_manager import ProjectManager

print("="*60)
print("🧪 完整分析流程测试")
print("="*60)

# 测试小说（更长的文本）
test_novel = """
第一章：江湖初遇

在江南的一个小镇上，住着一个名叫李明的年轻剑客。
李明自幼习武，剑术高超，是镇上有名的侠客。他身材魁梧，
黑色长发束于脑后，双眼炯炯有神，手持一把祖传的龙泉剑。

这天，李明来到镇上的悦来客栈，准备歇脚喝茶。
客栈大厅里坐满了人，热闹非凡。木制的桌椅整齐摆放，
墙上挂着几幅山水画，显得古色古香。

突然，一位穿着白衣的姑娘走进客栈，她就是王芳。
王芳是江湖上有名的女侠，容貌清秀，一头乌黑长发，
手持一把青锋剑。她的剑术在江湖上也是数一数二的。

李明看到王芳，立刻站起身来打招呼。
"王姑娘，好久不见！"李明笑着说道。
"王姑娘，确实好久不见了。"王芳回应道。

两人在客栈里聊了很久，成为了好友。
客栈掌柜张三端来了两壶好酒和几盘小菜。
张三是个胖胖的中年人，脸上总是挂着笑容。

李明和王芳边喝边聊，畅谈江湖事。
他们聊到了最近江湖上的风波，也聊到了各自的武功。

夜幕降临，客栈外传来一阵急促的脚步声。
几个黑衣人突然冲进客栈，为首的是江湖恶霸赵虎。
赵虎身材高大，满脸横肉，手持一把大刀。

"李明，今天就是你的死期！"赵虎恶狠狠地说。

李明和王芳对视一眼，拔出各自的宝剑。
一场激烈的战斗即将开始...
"""

print(f"\n📖 测试小说长度: {len(test_novel)}字")
print(f"预期：角色4个、场景2个、物品3个、分镜10+个")

async def test_full_analysis():
	"""测试完整分析流程"""
	print("\n" + "-"*60)
	print("开始完整5阶段分析...")
	print("-"*60)
	
	try:
		# 创建临时项目
		project_manager = ProjectManager()
		
		print(f"\n📁 创建测试项目...")
		project_id = project_manager.create_project(
			project_name="重构测试项目",
			novel_text=test_novel
		)
		print(f"✓ 项目ID: {project_id}")
		
		# 创建分析器
		analyzer = NovelAnalyzer()
		
		# 执行分析
		print("\n🚀 开始分析...\n")
		import time
		start_time = time.time()
		
		result = await analyzer.analyze_novel(
			project_id=project_id,
			novel_text=test_novel
		)
		
		elapsed = time.time() - start_time
		
		# 分析结果
		print("\n" + "="*60)
		print("📊 分析结果")
		print("="*60)
		
		print(f"\n⏱️ 总耗时: {elapsed:.2f}秒")
		
		print(f"\n👤 角色分析:")
		print(f" - 识别数量: {len(result['characters'])}个")
		for i, char in enumerate(result['characters'][:5], 1):
			print(f" {i}. {char['name']:8s} - {char['role']:4s} ({char.get('priority_score', 0):.1f}分)")
			if 'description' in char and not char.get('fallback'):
				desc_preview = char['description'][:50] + "..." if len(char['description']) > 50 else char['description']
				print(f" 描述: {desc_preview}")
		
		print(f"\n🏞️ 场景分析:")
		print(f" - 识别数量: {len(result['scenes'])}个")
		for i, scene in enumerate(result['scenes'][:5], 1):
			print(f" {i}. {scene['name']}")
		
		print(f"\n⚔️ 物品分析:")
		print(f" - 识别数量: {len(result['items'])}个")
		for i, item in enumerate(result['items'][:5], 1):
			print(f" {i}. {item['name']}")
		
		print(f"\n🎬 分镜规划:")
		print(f" - 场景划分: {len(result['scene_divisions'])}个")
		print(f" - 分镜总数: {len(result['panels'])}个")
		if result['panels']:
			print(f" - 示例分镜:")
			for i, panel in enumerate(result['panels'][:3], 1):
				desc = panel.get('description', '')[:60] + "..." if len(panel.get('description', '')) > 60 else panel.get('description', '')
				print(f" {i}. {desc}")
		
		print(f"\n🕸️ 关系图谱:")
		print(f" - 关系数量: {len(result['relationships'])}个")
		for i, rel in enumerate(result['relationships'][:3], 1):
			print(f" {i}. {rel['from']} → {rel['to']} ({rel['type']})")
		
		print(f"\n📈 元数据:")
		meta = result.get('metadata', {})
		print(f" - 版本: {meta.get('version', 'unknown')}")
		print(f" - Ollama使用: {meta.get('ollama_used', False)}")
		print(f" - 分析时间: {meta.get('analyzed_at', 'unknown')}")
		
		# 验证结果
		print("\n" + "-"*60)
		print("✅ 验证结果")
		print("-"*60)
		
		checks = [
			("角色数量 > 0", len(result['characters']) > 0),
			("场景数量 > 0", len(result['scenes']) > 0),
			("分镜数量 > 0", len(result['panels']) > 0),
			("包含元数据", 'metadata' in result),
			("耗时 < 60秒", elapsed < 60),
		]
		
		passed = 0
		for desc, check in checks:
			status = "✅" if check else "❌"
			print(f"{status} {desc}")
			if check:
				passed += 1
		
		print(f"\n通过: {passed}/{len(checks)}")
		
		if passed == len(checks):
			print("\n🎉 完整流程测试通过！")
			return True
		else:
			print(f"\n⚠️ {len(checks)-passed}项验证失败")
			return False
		
	except Exception as e:
		print(f"\n❌ 测试失败: {e}")
		import traceback
		traceback.print_exc()
		return False

if __name__ == "__main__":
	success = asyncio.run(test_full_analysis())
	sys.exit(0 if success else 1)
