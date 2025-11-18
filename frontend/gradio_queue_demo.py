#!/usr/bin/env python
# -*- coding: utf-8 -*-
import gradio as gr
import logging
from pro_modules import QueueAPIClient, QueueUIManager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def create_demo_ui():
	queue_mgr = QueueUIManager()
	
	with gr.Blocks(theme=gr.themes.Soft(), title="队列分析演示") as demo:
		gr.Markdown("# 🚀 小说转漫画 - 队列分析演示")
		gr.Markdown("**RQ (Redis Queue) 集成版本**")
		
		with gr.Row():
			with gr.Column(scale=1):
				gr.Markdown("### 📝 项目信息")
				project_id_input = gr.Textbox(label="项目ID", placeholder="裴凌测试小说_20251111_054849_94d8c9d0")
				start_btn = gr.Button("▶️ 开始分析", variant="primary")
				with gr.Row():
					cancel_btn = gr.Button("⏹️ 取消", variant="stop")
					refresh_btn = gr.Button("🔄 刷新")
				queue_status_btn = gr.Button("📊 队列统计")
			
			with gr.Column(scale=2):
				gr.Markdown("### 📊 分析状态")
				status_text = gr.Textbox(label="任务状态", value="未开始", lines=4, interactive=False)
				progress_bar = gr.Slider(label="总体进度", minimum=0, maximum=100, value=0, interactive=False)
				stage_text = gr.Textbox(label="当前阶段", value="等待中...", interactive=False)
				job_id_state = gr.State(value=None)
		
		start_btn.click(fn=queue_mgr.start_analysis, inputs=[project_id_input], outputs=[status_text, progress_bar, stage_text, job_id_state])
		refresh_btn.click(fn=queue_mgr.check_status, inputs=[project_id_input], outputs=[status_text, progress_bar, stage_text])
		cancel_btn.click(fn=queue_mgr.cancel_task, inputs=[project_id_input], outputs=[status_text])
		queue_status_btn.click(fn=queue_mgr.get_queue_info, outputs=[status_text])
	
	return demo

if __name__ == "__main__":
	demo = create_demo_ui()
	demo.launch(server_name="0.0.0.0", server_port=7861, share=False, show_error=True)
