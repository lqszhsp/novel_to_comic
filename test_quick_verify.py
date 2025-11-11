#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import sys
import asyncio
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from backend.core.novel_analyzer_refactored import NovelAnalyzer
from backend.core.project_manager import ProjectManager

print("="*60)
print("🧪 快速端到端验证测试")
print("="*60)

test_novel = """李明来到悦来客栈。客栈大厅里坐满了人。王芳手持青锋剑走了进来。张三端来了酒菜。"""

print(f"\n📖 测试文本: {len(test_novel)}字")

async def quick_test():
	try:
		# 创建项目
		pm = ProjectManager()
		project_id = pm.create_project("快速验证测试", test_novel)
		print(f"✓ 项目创建: {project_id}")
		
		# 分析（只测试前3个阶段）
		analyzer = NovelAnalyzer()
		analyzer.enable_relationship = False # 跳过关系分析加快速度
		
		print("\n🚀 开始分析（前3阶段）...")
		import time
		start = time.time()
		
		result = await analyzer.analyze_novel(project_id, test_novel)
		
		elapsed = time.time() - start
		
		print(f"\n⏱️ 耗时: {elapsed:.1f}秒")
		print(f"\n📊 结果统计:")
		print(f" 👤 角色: {len(result['characters'])}个")
		print(f" 🏞️ 场景: {len(result['scenes'])}个")
		print(f" ⚔️ 物品: {len(result['items'])}个")
		print(f" 🎬 分镜: {len(result['panels'])}个")
		
		# 验证修复
		if len(result['scenes']) > 0 and len(result['items']) > 0:
			print("\n✅ Bug修复验证成功！场景和物品都能正常识别！")
			return True
		else:
			print(f"\n⚠️ 仍有问题：场景{len(result['scenes'])}个，物品{len(result['items'])}个")
			return False
			
	except Exception as e:
		print(f"\n❌ 测试失败: {e}")
		import traceback
		traceback.print_exc()
		return False

asyncio.run(quick_test())
