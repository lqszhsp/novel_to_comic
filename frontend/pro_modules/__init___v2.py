"""
Gradio审核系统Pro版 - 模块化组件 v2.0
支持新旧版本
"""
from .config import *
from .api_client import APIClient
from .prompt_manager import PromptManager
from .audit_manager import AuditManager

# v1.0 旧版布局
from .ui_layouts import (
	create_top_toolbar,
	create_novel_area as create_novel_area_v1,
	create_main_panel_area as create_main_panel_area_v1,
	create_prompt_area,
	create_statistics_area,
	create_advanced_panel,
	create_extra_features
)

# v2.0 新版布局
from .ui_layouts_new import (
	create_project_management_area,
	create_novel_area as create_novel_area_v2,
	create_main_panel_area as create_main_panel_area_v2
)

__version__ = "2.0.0"
__all__ = [
	"APIClient",
	"PromptManager",
	"AuditManager",
	# v1.0
	"create_top_toolbar",
	"create_novel_area_v1",
	"create_main_panel_area_v1",
	# v2.0
	"create_project_management_area",
	"create_novel_area_v2",
	"create_main_panel_area_v2",
	# 通用
	"create_prompt_area",
	"create_statistics_area",
	"create_advanced_panel",
	"create_extra_features"
]
