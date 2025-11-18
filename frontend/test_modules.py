#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""测试模块完整性"""

import sys
sys.path.insert(0, '/AI2/novel_to_comic/frontend')

print("🧪 测试模块导入...")
print("━" * 50)

try:
	from pro_modules import config
	print("✅ config模块导入成功")
	print(f" API_BASE: {config.API_BASE}")
except Exception as e:
	print(f"❌ config模块导入失败: {e}")

try:
	from pro_modules.api_client import APIClient
	print("✅ api_client模块导入成功")
	print(f" 方法数: {len([m for m in dir(APIClient) if not m.startswith('_')])}")
except Exception as e:
	print(f"❌ api_client模块导入失败: {e}")

try:
	from pro_modules.prompt_manager import PromptManager
	print("✅ prompt_manager模块导入成功")
	pm = PromptManager()
	print(f" 固定Prompt长度: {len(pm.fixed_prompt)}")
except Exception as e:
	print(f"❌ prompt_manager模块导入失败: {e}")

try:
	from pro_modules.audit_manager import AuditManager
	print("✅ audit_manager模块导入成功")
	am = AuditManager()
	print(f" 初始化成功: project_id={am.project_id}")
except Exception as e:
	print(f"❌ audit_manager模块导入失败: {e}")

try:
	from pro_modules import ui_layouts
	print("✅ ui_layouts模块导入成功")
	print(f" 组件函数数: {len([f for f in dir(ui_layouts) if f.startswith('create_')])}")
except Exception as e:
	print(f"❌ ui_layouts模块导入失败: {e}")

print("━" * 50)
print("\n🎉 所有核心模块测试完成！")
print("\n📊 模块统计:")
import os
for root, dirs, files in os.walk('pro_modules'):
	for file in files:
		if file.endswith('.py'):
			path = os.path.join(root, file)
			size = os.path.getsize(path)
			lines = len(open(path).readlines())
			print(f" {file:20s} {lines:4d}行 {size:6d}字节")
