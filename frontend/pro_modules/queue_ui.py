# -*- coding: utf-8 -*-
"""
队列UI组件
Gradio界面组件，包括进度条、状态显示等
"""
import gradio as gr
from typing import Tuple, Optional
import time
import threading
from .queue_client import QueueAPIClient


class QueueUIManager:
	"""
	队列UI管理器
	"""
	
	def __init__(self):
		self.client = QueueAPIClient()
		self.current_job_id = None
		self.polling_thread = None
		self.is_polling = False
	
	def create_queue_panel(self) -> Tuple:
		"""
		创建队列控制面板
		
		Returns:
			(start_btn, cancel_btn, status_text, progress_bar, stage_text)
		"""
		with gr.Group():
			gr.Markdown("### 🚀 队列分析（推荐）")
			gr.Markdown("任务持久化 | 实时进度 | 可取消")
			
			with gr.Row():
				start_btn = gr.Button("▶️ 开始分析", variant="primary")
				cancel_btn = gr.Button("⏹️ 取消任务", variant="stop")
				queue_status_btn = gr.Button("📊 队列状态", variant="secondary")
			
			# 状态显示
			status_text = gr.Textbox(
				label="任务状态",
				value="未开始",
				interactive=False
			)
			
			# 进度条
			progress_bar = gr.Slider(
				label="分析进度",
				minimum=0,
				maximum=100,
				value=0,
				interactive=False
			)
			
			# 阶段信息
			stage_text = gr.Textbox(
				label="当前阶段",
				value="等待中...",
				interactive=False
			)
			
			# Job ID（隐藏）
			job_id_state = gr.State(value=None)
			
		return (
			start_btn,
			cancel_btn,
			queue_status_btn,
			status_text,
			progress_bar,
			stage_text,
			job_id_state
		)
	
	def start_analysis(
		self,
		project_id: str
	) -> Tuple[str, float, str, str]:
		"""
		启动分析任务
		
		Returns:
			(status_text, progress, stage_text, job_id)
		"""
		if not project_id:
			return ("❌ 错误：请先创建项目", 0, "错误", None)
		
		# 调用API
		result = self.client.start_analysis_queue(project_id)
		
		if result.get('status') == 'success':
			job_id = result.get('job_id')
			self.current_job_id = job_id
			return (
				f"✅ 任务已启动\nJob ID: {job_id[:8]}...",
				0,
				"已加入队列",
				job_id
			)
		else:
			errorMsg = result.get('message', 'Unknown error')
			return (
				f"❌ 启动失败: {errorMsg}",
				0,
				"错误",
				None
			)
	
	def check_status(
		self,
		project_id: str
	) -> Tuple[str, float, str]:
		"""
		检查任务状态
		
		Returns:
			(status_text, progress, stage_text)
		"""
		if not project_id:
			return ("未开始", 0, "等待中")
		
		result = self.client.get_analysis_status(project_id)
		status = result.get('status', 'unknown')
		
		if status == 'pending':
			return ("⏳ 分析尚未开始", 0, "等待中")
		
		elif status == 'queued':
			return ("⏳ 排队中", 0, "等待Worker拾取")
		
		elif status == 'started':
			progress = result.get('meta', {}).get('progress', 0) * 100
			stage = result.get('meta', {}).get('stage', '分析中')
			return (
				f"🔄 分析中... {progress:.0f}%",
				progress,
				stage
			)
		
		elif status == 'finished':
			result_summary = result.get('result', {})
			char_count = result_summary.get('characters_count', 0)
			scene_count = result_summary.get('scenes_count', 0)
			panel_count = result_summary.get('panels_count', 0)
			
			return (
				f"✅ 分析完成！\n角色: {char_count} | 场景: {scene_count} | 分镜: {panel_count}",
				100,
				"已完成"
			)
		
		elif status == 'failed':
			error = result.get('error', 'Unknown error')
			return (
				f"❌ 分析失败\n{error[:100]}...",
				0,
				"失败"
			)
		
		else:
			return (f"❓ 未知状态: {status}", 0, "未知")
	
	def cancel_task(
		self,
		project_id: str
	) -> str:
		"""
		取消任务
		"""
		if not project_id:
			return "❌ 错误：请先创建项目"
		
		result = self.client.cancel_analysis(project_id)
		
		if result.get('success'):
			return "✅ 任务已取消"
		else:
			message = result.get('message', 'Unknown error')
			return f"❌ 取消失败: {message}"
	
	def get_queue_info(self) -> str:
		"""
		获取队列统计信息
		"""
		result = self.client.get_queue_status()
		
		if result.get('success'):
			queues = result.get('queues', {})
			analysis = queues.get('analysis', {})
			
			return f"""📊 队列状态：
			
排队中: {analysis.get('queued_count', 0)}
执行中: {analysis.get('started_count', 0)}
已完成: {analysis.get('finished_count', 0)}
失败: {analysis.get('failed_count', 0)}
			""".strip()
		else:
			return f"❌ 获取失败: {result.get('message', 'Unknown')}"


def create_queue_analysis_tab():
	"""
	创建队列分析选项卡（独立页面）
	"""
	queue_mgr = QueueUIManager()
	
	with gr.Tab("🚀 队列分析"):
		gr.Markdown("## 队列分析系统（推荐）")
		gr.Markdown("""**特性**：
		- ✅ 任务持久化（Redis）
		- ✅ 实时进度反馈
		- ✅ 支持取消任务
		- ✅ 服务重启不丢失
		""")
		
		# 项目ID输入
		project_id_input = gr.Textbox(
			label="项目ID",
			placeholder="输入项目ID..."
		)
		
		# 创建队列面板
		(
			start_btn,
			cancel_btn,
			queue_status_btn,
			status_text,
			progress_bar,
			stage_text,
			job_id_state
		) = queue_mgr.create_queue_panel()
		
		# 自动刷新（每2秒）
		auto_refresh = gr.Checkbox(
			label="自动刷新状态",
			value=True
		)
		
		# 绑定事件
		start_btn.click(
			fn=queue_mgr.start_analysis,
			inputs=[project_id_input],
			outputs=[status_text, progress_bar, stage_text, job_id_state]
		)
		
		cancel_btn.click(
			fn=queue_mgr.cancel_task,
			inputs=[project_id_input],
			outputs=[status_text]
		)
		
		queue_status_btn.click(
			fn=queue_mgr.get_queue_info,
			outputs=[status_text]
		)
		
		# 手动刷新按钮
		refresh_btn = gr.Button("🔄 刷新状态")
		refresh_btn.click(
			fn=queue_mgr.check_status,
			inputs=[project_id_input],
			outputs=[status_text, progress_bar, stage_text]
		)
		
		return queue_mgr
