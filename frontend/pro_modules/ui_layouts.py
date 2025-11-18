# -*- coding: utf-8 -*-
"""
UI布局组件
定义各个区域的UI布局
"""
import gradio as gr
from .config import (
	STYLE_MODELS, LIGHTING_OPTIONS, CAMERA_OPTIONS,
	COMPOSITION_OPTIONS, QUALITY_OPTIONS, RESOLUTION_OPTIONS
)

def create_top_toolbar():
	"""创建顶部工具栏"""
	with gr.Row():
		project_name_input = gr.Textbox(
			label="项目名称",
			placeholder="例如：剑影江湖 - 第5章",
			scale=3
		)
		
		# TODO: 需要后端支持
		save_project_btn = gr.Button("💾 保存项目", scale=1, interactive=False)
		export_pdf_btn = gr.Button("📄 导出PDF", scale=1, interactive=False)
		export_web_btn = gr.Button("🌐 导出Web", scale=1, interactive=False)
	
	return project_name_input, save_project_btn, export_pdf_btn, export_web_btn

def create_novel_area():
	"""创建小说文本区"""
	gr.Markdown("### ① 小说文本区")
	
	novel_file = gr.File(label="📤 上传TXT/JSON", file_types=[".txt", ".json"])
	novel_text = gr.Textbox(lines=20, placeholder="粘贴或上传小说文本...", label="📝 文本编辑")
	
	with gr.Row():
		create_project_btn = gr.Button("🎬 创建项目", variant="primary")
		analyze_btn = gr.Button("📖 分析小说")
	
	project_status = gr.Textbox(label="状态", interactive=False)
	project_id_display = gr.Textbox(label="项目ID", interactive=False)
	
	with gr.Accordion("📊 元素统计", open=False):
		element_stats = gr.Markdown("未分析")
		refresh_stats_btn = gr.Button("🔄 刷新统计")
	
	return {
		"novel_file": novel_file,
		"novel_text": novel_text,
		"create_project_btn": create_project_btn,
		"analyze_btn": analyze_btn,
		"project_status": project_status,
		"project_id_display": project_id_display,
		"element_stats": element_stats,
		"refresh_stats_btn": refresh_stats_btn
	}

def create_main_panel_area():
	"""创建主生图区"""
	gr.Markdown("### ② 主生图区")
	
	# 会话管理
	with gr.Row():
		session_project_id = gr.Textbox(label="项目ID（用于审核）", scale=2)
		create_session_btn = gr.Button("🎯 创建审核会话", scale=1, variant="primary")
	
	session_status = gr.Textbox(label="会话状态", interactive=False)
	
	# 大图显示
	main_image = gr.Image(height=500, label="当前分镜", show_label=True)
	
	# 分镜信息
	panel_info = gr.Markdown("### 未加载分镜")
	
	# 导航按钮
	with gr.Row():
		prev_btn = gr.Button("⬅️ 上一张", scale=1)
		approve_btn = gr.Button("✅ 审核通过", scale=2, variant="primary")
		next_btn = gr.Button("➡️ 下一张", scale=1)
	
	# 操作按钮
	with gr.Row():
		target_tag_input = gr.Textbox(label="元素标签", placeholder="例如：李明", scale=2)
		delete_btn = gr.Button("🗑️ 删除元素", scale=1)
		replace_btn = gr.Button("🔄 替换候选", scale=1)
		regen_btn = gr.Button("🎨 重新生成", scale=1)
	
	action_result = gr.Textbox(label="操作结果", interactive=False)
	
	# 元素列表
	with gr.Accordion("📋 可操作元素", open=False):
		element_list = gr.CheckboxGroup(label="元素列表", choices=[])
	
	# 缩略图队列
	gr.Markdown("### 📸 缩略图队列")
	thumbnail_gallery = gr.Gallery(
		label="分镜列表",
		columns=5,
		rows=1,
		height=150,
		object_fit="contain"
	)
	load_thumbs_btn = gr.Button("🔄 加载缩略图")
	
	return {
		"session_project_id": session_project_id,
		"create_session_btn": create_session_btn,
		"session_status": session_status,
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

def create_prompt_area():
    """创建Prompt三层编辑区"""
    with gr.Accordion("### ③ Prompt 编辑与生成", open=True):
        
        with gr.Tab("原提示词"):
            original_prompt = gr.Textbox(
                lines=3,
                label="原提示词",
                value="",
                placeholder="来自analysis_result.json的description"
            )
        
        with gr.Tab("AI模板Prompt(结构化)"):
            template_prompt = gr.Textbox(
                lines=4,
                label="AI模板Prompt(结构化)",
                value="",
                placeholder="在下一个回复中，将使用你的回复作为Flux的提示词，用于..."
            )
        
        with gr.Tab("最终Prompt(可编辑)"):
            final_prompt = gr.Textbox(
                lines=6,
                label="最终Prompt(可编辑)",
                interactive=True,
                placeholder="AI返回的结果，用于下一步交给图像生成流程"
            )
            
            with gr.Row():
                save_prompt_btn = gr.Button("💾 保存", variant="primary")
                copy_prompt_btn = gr.Button("📋 复制Prompt")
    
    return {
        "original_prompt": original_prompt,
        "template_prompt": template_prompt,
        "final_prompt": final_prompt,
        "save_prompt_btn": save_prompt_btn,
        "copy_prompt_btn": copy_prompt_btn
    }

def create_statistics_area():
	"""创建统计面板"""
	gr.Markdown("### 📊 统计面板")
	statistics_display = gr.Markdown("未创建项目")
	refresh_stats_btn = gr.Button("🔄 刷新统计")
	
	with gr.Accordion("📚 版本历史", open=False):
		versions_display = gr.Markdown("请先加载分镜")
		refresh_versions_btn = gr.Button("🔄 刷新版本")
	
	return {
		"statistics_display": statistics_display,
		"refresh_stats_btn": refresh_stats_btn,
		"versions_display": versions_display,
		"refresh_versions_btn": refresh_versions_btn
	}

def create_advanced_panel():
	"""创建高级控制面板"""
	with gr.Accordion("### ④ 高级控制面板", open=False):
		
		with gr.Row():
			style_model = gr.Dropdown(choices=STYLE_MODELS, value="flux-realism-lora", label="风格模型")
			lighting = gr.Dropdown(choices=LIGHTING_OPTIONS, value="自动匹配", label="光照方案")
			camera_angle = gr.Dropdown(choices=CAMERA_OPTIONS, value="自动", label="镜头视角")
		
		with gr.Row():
			composition = gr.Dropdown(choices=COMPOSITION_OPTIONS, value="三分法", label="构图规则")
			quality_boost = gr.Dropdown(choices=QUALITY_OPTIONS, value="开启", label="质量增强")
			seed = gr.Number(value=-1, label="随机种子", precision=0)
		
		with gr.Row():
			negative_prompt = gr.Textbox(
				lines=2,
				value="blurry, deformed, extra limbs, ugly, poorly drawn",
				label="负向Prompt"
			)
		
		gr.Markdown("#### ControlNet 权重设置")
		with gr.Row():
			ip_adapter_weight = gr.Slider(0, 1, value=0.8, label="IP-Adapter权重")
			openpose_weight = gr.Slider(0, 1, value=0.6, label="OpenPose权重")
			depth_weight = gr.Slider(0, 1, value=0.4, label="Depth权重")
		
		with gr.Row():
			ref_strength = gr.Slider(0.1, 0.9, value=0.7, label="参考图强度")
			resolution = gr.Dropdown(choices=RESOLUTION_OPTIONS, value="1024x1536（竖图）", label="分辨率")
		
		gr.Markdown("#### 批量操作")
		with gr.Row():
			# TODO: 需要后端支持
			batch_regen_btn = gr.Button("🔄 批量重新生成未通过图", interactive=False)
			# TODO: 需要后端支持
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

def create_extra_features():
	"""创建额外功能区"""
	with gr.Accordion("### ⚡ 额外功能", open=False):
		
		with gr.Tab("📷 参考图预览"):
			gr.Markdown("TODO: 显示当前分镜使用的参考图")
			ref_image_gallery = gr.Gallery(label="参考图", columns=4, height=200)
		
		with gr.Tab("✅ 批量审核模式"):
			gr.Markdown("同时查看9张缩略图，快速批量审核")
			batch_gallery = gr.Gallery(columns=3, rows=3, height=400)
			with gr.Row():
				batch_approve_btn = gr.Button("✅ 批量通过")
				batch_reject_btn = gr.Button("❌ 批量拒绝")
		
		with gr.Tab("☁️ 提示词热词云"):
			keyword_stats = gr.Markdown("TODO: 本章高频词统计")
		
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
