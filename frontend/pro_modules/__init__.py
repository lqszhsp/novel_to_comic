# -*- coding: utf-8 -*-
"""
Gradio审核系统Pro版 - 模块化组件 v2.1
包含Prompt队列集成

更新: 2025-11-14 06:30
"""
from .config import *
from .api_client import APIClient
from .prompt_manager import PromptManager
from .audit_manager import AuditManager
from .queue_client import PromptQueueClient # ✨ 修正类名

# 保持旧的UI布局导入（兼容性）
try:
	from .ui_layouts import (
		create_top_toolbar,
		create_novel_area as create_novel_area_old,
		create_main_panel_area as create_main_panel_area_old,
		create_prompt_area as create_prompt_area_old,
		create_statistics_area as create_statistics_area_old,
		create_advanced_panel as create_advanced_panel_old,
		create_extra_features as create_extra_features_old
	)
except ImportError:
	pass

# 新的UI布局导入
from .ui_layouts_new import (
	create_project_management_area,
	create_novel_area,
	create_main_panel_area,
	create_prompt_area,
	create_statistics_area,
	create_advanced_panel,
	create_extra_features
)

__version__ = "2.1.0"
__all__ = [
	"APIClient",
	"PromptManager",
	"AuditManager",
	"PromptQueueClient",
	"create_project_management_area",
	"create_novel_area",
	"create_main_panel_area",
	"create_prompt_area",
	"create_statistics_area",
	"create_advanced_panel",
	"create_extra_features",
	"CUSTOM_CSS",
	"API_BASE"
]

