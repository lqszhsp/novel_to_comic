# -*- coding: utf-8 -*-
"""
UI布局组件 - 重构版
优化后的布局：项目管理区统一在顶部

版本: v2.0
更新: 2025-11-13
"""
import gradio as gr
from .config import (
	STYLE_MODELS, LIGHTING_OPTIONS, CAMERA_OPTIONS,
	COMPOSITION_OPTIONS, QUALITY_OPTIONS, RESOLUTION_OPTIONS
)

# ============================================================
# 新增：项目管理区（顶部固定）
# ============================================================

def create_project_management_area():
	"""创建顶部项目管理区（全新设计）"""
	
	gr.Markdown("## 🏷️ 项目管理")
	gr.Markdown("**项目信息始终可见 | 快速操作中心 | 状态实时更新**")
	
	# 主信息栏（横向4列）
	with gr.Row():
		project_name = gr.Textbox(
			label="📝 项目名称",
			placeholder="例如：剑影江湖 - 第5章",
			value="",
			scale=3
		)
		
		project_id = gr.Textbox(
			label="🆔 项目ID",
			interactive=False,
			placeholder="创建后自动生成",
			scale=2
		)
		
		project_status = gr.Textbox(
			label="📊 状态",
			interactive=False,
			value="⚪ 未创建",
			scale=2
		)
		
		# 右侧快捷按钮（垂直排列）
		with gr.Column(scale=1, min_width=100):
			save_btn = gr.Button("💾 保存", size="sm", interactive=False)
			export_btn = gr.Button("📤 导出", size="sm", interactive=False)
	
	gr.Markdown("---")
	
	# 快速操作栏（核心工作流）
	gr.Markdown("### ⚡ 快速操作")
	with gr.Row():
		create_project_btn = gr.Button(
			"🎬 1️⃣ 创建项目",
			variant="primary",
			scale=2,
			size="lg"
		)
		
		analyze_btn = gr.Button(
			"📖 2️⃣ 分析小说",
			variant="secondary",
			scale=2,
			size="lg",
			interactive=False
		)
		
		create_session_btn = gr.Button(
			"🎯 3️⃣ 创建审核会话",
			variant="secondary",
			scale=2,
			size="lg",
			interactive=False
		)
		
		refresh_btn = gr.Button(
			"🔄 刷新",
			scale=1,
			size="lg"
		)
	
	# 进度指示器
	with gr.Row():
		progress_indicator = gr.HTML(
			value="""
			<div style=\"display: flex; gap: 15px; padding: 10px; background: #f0f0f0; border-radius: 5px;\">
				<span style=\"color: #999;\">⚪ 1. 创建项目</span>
				<span style=\"color: #999;\">⚪ 2. 分析小说</span>
				<span style=\"color: #999;\">⚪ 3. 审核分镜</span>
			</div>
			"""
		)
	
	gr.Markdown("---")
	
	return {
		"project_name": project_name,
		"project_id": project_id,
		"project_status": project_status,
		"create_project_btn": create_project_btn,
		"analyze_btn": analyze_btn,
		"create_session_btn": create_session_btn,
		"save_btn": save_btn,
		"export_btn": export_btn,
		"refresh_btn": refresh_btn,
		"progress_indicator": progress_indicator
	}

# ============================================================
# 简化：小说文本区（只负责文本编辑）
# ============================================================

def create_novel_area():
	"""简化的小说文本区（只负责文本编辑和统计）"""
	
	gr.Markdown("## ① 小说文本区")
	gr.Markdown("**编辑内容 | 上传文件 | 查看统计**")
	
	with gr.Row():
		novel_file = gr.File(
			label="📤 上传TXT/JSON",
			file_types=[".txt", ".json"],
			scale=1
		)
	
	novel_text = gr.Textbox(
		lines=15,
		placeholder="粘贴小说文本或上传文件...\n\n支持格式：\n- 纯文本（.txt）\n- JSON格式（.json）",
		label="📝 文本编辑器",
		show_copy_button=True
	)
	
	with gr.Accordion("📊 元素统计与预览", open=False):
		element_stats = gr.Markdown(
			"点击顶部【📖 2️⃣ 分析小说】按钮后，这里会显示：\n\n"
			"- 🎭 角色数量\n"
			"- 🏞️ 场景数量\n"
			"- 🗡️ 物品数量\n"
			"- 📖 分镜数量"
		)
		refresh_stats_btn = gr.Button("🔄 刷新统计", size="sm")
	
	return {
		"novel_file": novel_file,
		"novel_text": novel_text,
		"element_stats": element_stats,
		"refresh_stats_btn": refresh_stats_btn
	}

# ============================================================
# 简化：主分镜审核区（移除会话管理）
# ============================================================

def create_main_panel_area():
	"""主分镜审核区（移除会话管理，简化操作）"""
	
	gr.Markdown("## ② 分镜审核区")
	gr.Markdown("**查看分镜 | 执行审核 | 查看历史**")
	
	main_image = gr.Image(
		height=500,
		label="🖼️ 当前分镜",
		show_label=True,
		show_download_button=True
	)
	
	with gr.Row():
		panel_info = gr.Markdown(
			"### 📋 未加载分镜\n\n"
			"请先完成以下步骤：\n"
			"1. 创建项目\n"
			"2. 分析小说\n"
			"3. 创建审核会话"
		)
	
	with gr.Row():
		prev_btn = gr.Button("⬅️ 上一张", scale=1, size="lg")
		approve_btn = gr.Button(
			"✅ 审核通过",
			scale=2,
			variant="primary",
			size="lg"
		)
		next_btn = gr.Button("➡️ 下一张", scale=1, size="lg")
	
	gr.Markdown("### 🛠️ 编辑操作")
	with gr.Row():
		target_tag_input = gr.Textbox(
			label="🏷️ 元素标签",
			placeholder="输入要操作的元素（如：李明）",
			scale=3
		)
		delete_btn = gr.Button("🗑️ 删除", scale=1, variant="stop")
		replace_btn = gr.Button("🔄 替换", scale=1)
		regen_btn = gr.Button("🎨 重新生成", scale=1, variant="secondary")
	
	action_result = gr.Textbox(
		label="📢 操作结果",
		interactive=False,
		lines=2
	)
	
	with gr.Accordion("📋 可操作元素列表", open=False):
		element_list = gr.CheckboxGroup(
			label="当前分镜包含的元素",
			choices=[],
			info="选择后可快速填入上方的'元素标签'输入框"
		)
	
	gr.Markdown("### 📸 分镜缩略图队列")
	thumbnail_gallery = gr.Gallery(
		label="所有分镜预览（点击跳转）",
		columns=6,
		rows=1,
		height=120,
		object_fit="contain",
		show_label=True
	)
	load_thumbs_btn = gr.Button("🔄 加载缩略图", size="sm")
	
	return {
		"main_image": main_image,
		"panel_info": panel_info,
		"prev_btn": prev_btn,
		"approve_btn": approve_btn,
		"next_btn": next_btn,
		"target_tag_input": target_tag_input,
		"delete_btn": delete_btn,
		"replace_btn": replace_btn,
		"regen_btn": regen_btn,
		"action_result": action_result,
		"element_list": element_list,
		"thumbnail_gallery": thumbnail_gallery,
		"load_thumbs_btn": load_thumbs_btn
	}

# ============================================================
# 保持不变：Prompt编辑区
# ============================================================

def create_prompt_area():
	"""Prompt三层编辑区（保持原样）"""
	
	with gr.Accordion("## ③ Prompt 三层编辑区", open=False):
		
		with gr.Tab("🔒 固定Prompt（全局风格）"):
			fixed_prompt = gr.Textbox(
				lines=3,
				label="全局固定风格",
				value="masterpiece, best quality, ultra detailed, cinematic lighting, sharp focus"
			)
			lock_fixed = gr.Checkbox(label="🔒 锁定（防止误改）", value=True)
			edit_fixed_btn = gr.Button("✏️ 编辑固定Prompt")
		
		with gr.Tab("🤖 AI模板Prompt（结构化）"):
			template_prompt = gr.Textbox(
				lines=4,
				label="SillyTavern式模板",
				value="{{char}} wearing {{cloth}} holding {{item}} standing in {{scene}}, {{action}}, {{expression}}",
				placeholder="使用{{变量}}占位符"
			)
			
			with gr.Row():
				ai_complete_btn = gr.Button("🤖 AI自动补全", variant="primary")
				manual_edit_btn = gr.Button("✏️ 手动编辑")
			
			gr.Markdown("""
**可用变量**: `{{char}}`, `{{cloth}}`, `{{item}}`, `{{scene}}`, `{{action}}`, `{{expression}}`, `{{time}}`, `{{weather}}`
			""")
		
		with gr.Tab("📄 最终Prompt（只读）"):
			final_prompt = gr.Textbox(
				lines=6,
				label="生成的完整Prompt",
				interactive=False,
				placeholder="AI会在这里生成最终的完整prompt...",
				show_copy_button=True
			)
			
			with gr.Row():
				copy_prompt_btn = gr.Button("📋 复制Prompt")
				highlight_vars_btn = gr.Button("🔦 高亮变量")
			
			var_mapping = gr.Markdown("**变量映射**: 暂无")
	
	# 添加缺失的组件
	# original_prompt: 原始Prompt（从后端获取）
	original_prompt = gr.Textbox(
		label="📝 原始Prompt",
		interactive=False,
		lines=3,
		placeholder="从后端加载的原始Prompt..."
	)
	
	# prompt_status: Prompt生成状态
	prompt_status = gr.Textbox(
		label="📢 Prompt状态",
		interactive=False,
		lines=1,
		value="等待生成..."
	)
	
	# save_prompt_btn: 保存Prompt按钮
	save_prompt_btn = gr.Button(
		"💾 保存Prompt",
		variant="secondary",
		size="sm"
	)
	
	# regen_prompt_btn: 重新生成Prompt按钮
	regen_prompt_btn = gr.Button(
		"🎨 重新生成Prompt",
		variant="primary",
		size="sm"
	)
	
	# regen_image_btn: 重新生成图片按钮
	regen_image_btn = gr.Button(
		"🖼️ 重新生成图片",
		variant="secondary",
		size="sm"
	)
	
	# ai_mode: AI模式选择
	ai_mode = gr.Radio(
		choices=["auto", "fast", "quality"],
		value="auto",
		label="🤖 AI模式",
		info="auto: 自动选择 | fast: 快速模式 | quality: 质量模式"
	)
	
	return {
		"fixed_prompt": fixed_prompt,
		"lock_fixed": lock_fixed,
		"edit_fixed_btn": edit_fixed_btn,
		"template_prompt": template_prompt,
		"ai_complete_btn": ai_complete_btn,
		"manual_edit_btn": manual_edit_btn,
		"final_prompt": final_prompt,
		"copy_prompt_btn": copy_prompt_btn,
		"highlight_vars_btn": highlight_vars_btn,
		"var_mapping": var_mapping,
		"original_prompt": original_prompt,
		"prompt_status": prompt_status,
		"save_prompt_btn": save_prompt_btn,
		"regen_prompt_btn": regen_prompt_btn,
		"regen_image_btn": regen_image_btn,
		"ai_mode": ai_mode
	}

# ============================================================
# 保持不变：统计面板
# ============================================================

def create_statistics_area():
	"""统计面板（保持原样）"""
	
	gr.Markdown("## 📊 统计面板")
	
	statistics_display = gr.Markdown(
		"点击【🔄 刷新统计】查看项目进度：\n\n"
		"- 总分镜数\n"
		"- 已审核数\n"
		"- 通过率\n"
		"- 重生成次数"
	)
	refresh_stats_btn = gr.Button("🔄 刷新统计", variant="secondary")
	
	with gr.Accordion("📚 版本历史", open=False):
		versions_display = gr.Markdown("请先加载分镜")
		refresh_versions_btn = gr.Button("🔄 刷新版本", size="sm")
	
	# ========== 队列仪表盘（新增）==========
	gr.Markdown("---")
	gr.Markdown("## 📈 队列状态仪表盘")
	
	queue_dashboard = gr.Markdown(
		"点击【🔄 刷新队列状态】查看任务积压情况\n\n"
		"💡 提示：队列模式显示实时队列状态，V2模式显示模式切换提示"
	)
	refresh_queue_btn = gr.Button("🔄 刷新队列状态", variant="secondary", size="sm")
	
	return {
		"statistics_display": statistics_display,
		"refresh_stats_btn": refresh_stats_btn,
		"versions_display": versions_display,
		"refresh_versions_btn": refresh_versions_btn,
		"queue_dashboard": queue_dashboard,
		"refresh_queue_btn": refresh_queue_btn
	}

# ============================================================
# 保持不变：高级控制面板
# ============================================================

def create_advanced_panel():
	"""高级控制面板（保持原样）"""
	
	with gr.Accordion("## ④ 高级控制面板", open=False):
		
		gr.Markdown("### 🎨 风格与参数")
		with gr.Row():
			style_model = gr.Dropdown(choices=STYLE_MODELS, value="flux-realism-lora", label="风格模型")
			lighting = gr.Dropdown(choices=LIGHTING_OPTIONS, value="自动匹配", label="光照方案")
			camera_angle = gr.Dropdown(choices=CAMERA_OPTIONS, value="自动", label="镜头视角")
		
		with gr.Row():
			composition = gr.Dropdown(choices=COMPOSITION_OPTIONS, value="三分法", label="构图规则")
			quality_boost = gr.Dropdown(choices=QUALITY_OPTIONS, value="开启", label="质量增强")
			seed = gr.Number(value=-1, label="随机种子", precision=0)
		
		gr.Markdown("### ❌ 负向提示词")
		with gr.Row():
			negative_prompt = gr.Textbox(
				lines=2,
				value="blurry, deformed, extra limbs, ugly, poorly drawn, bad anatomy",
				label="Negative Prompt"
			)
		
		gr.Markdown("### 🎛️ ControlNet 权重设置")
		with gr.Row():
			ip_adapter_weight = gr.Slider(0, 1, value=0.8, label="IP-Adapter权重")
			openpose_weight = gr.Slider(0, 1, value=0.6, label="OpenPose权重")
			depth_weight = gr.Slider(0, 1, value=0.4, label="Depth权重")
		
		with gr.Row():
			ref_strength = gr.Slider(0.1, 0.9, value=0.7, label="参考图强度")
			resolution = gr.Dropdown(choices=RESOLUTION_OPTIONS, value="1024x1536（竖图）", label="分辨率")
		
		gr.Markdown("### 🔄 批量操作")
		with gr.Row():
			batch_regen_btn = gr.Button("🔄 批量重新生成未通过图", interactive=False)
			save_template_btn = gr.Button("💾 保存配置模板", interactive=False)
	
	return {
		"style_model": style_model,
		"lighting": lighting,
		"camera_angle": camera_angle,
		"composition": composition,
		"quality_boost": quality_boost,
		"seed": seed,
		"negative_prompt": negative_prompt,
		"ip_adapter_weight": ip_adapter_weight,
		"openpose_weight": openpose_weight,
		"depth_weight": depth_weight,
		"ref_strength": ref_strength,
		"resolution": resolution,
		"batch_regen_btn": batch_regen_btn,
		"save_template_btn": save_template_btn
	}

# ============================================================
# 保持不变：额外功能区
# ============================================================

def create_extra_features():
	"""额外功能区（保持原样）"""
	
	with gr.Accordion("## ⚡ 额外功能", open=False):
		
		with gr.Tab("📷 参考图预览"):
			gr.Markdown("显示当前分镜使用的参考图")
			ref_image_gallery = gr.Gallery(label="参考图", columns=4, height=200)
		
		with gr.Tab("✅ 批量审核模式"):
			gr.Markdown("同时查看9张缩略图，快速批量审核")
			batch_gallery = gr.Gallery(columns=3, rows=3, height=400)
			with gr.Row():
				batch_approve_btn = gr.Button("✅ 批量通过")
				batch_reject_btn = gr.Button("❌ 批量拒绝")
		
		with gr.Tab("☁️ 提示词热词云"):
			keyword_stats = gr.Markdown("本章高频词统计")
		
		with gr.Tab("📊 历史对比"):
			with gr.Row():
				history_v1 = gr.Image(label="v1版本")
				history_v2 = gr.Image(label="v2版本")
			comparison_slider = gr.Slider(0, 100, value=50, label="对比滑块")
	
	return {
		"ref_image_gallery": ref_image_gallery,
		"batch_gallery": batch_gallery,
		"batch_approve_btn": batch_approve_btn,
		"batch_reject_btn": batch_reject_btn,
		"keyword_stats": keyword_stats,
		"history_v1": history_v1,
		"history_v2": history_v2,
		"comparison_slider": comparison_slider
	}
