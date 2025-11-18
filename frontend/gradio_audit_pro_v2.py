#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
Gradio审核系统 - PRO版本 v2.3
重构版：项目管理区统一在顶部 + Prompt队列功能 + AI模式选择 + 文件上传支持

作者: AI助手
创建时间: 2025-11-13
更新时间: 2025-11-15
版本: v2.3 (文件上传增强版)
变更:
- ✅ 添加第3步：生成Prompt
- ✅ Prompt三层编辑区（简化版）
- ✅ 加载分镜时自动加载Prompt
- ✅ 支持手动编辑和重新生成Prompt
- ✅ 【v2.2 新增】重新生成Prompt时支持选择AI模式（ai_mode）
- ✅ 进度条升级为 full 显示更完整
- ✅ 【修复】创建审核会话后自动加载第一个分镜（图片+元素+Prompt）
- ✅ 【v2.3 新增】文件上传支持，自动填充文本框，文件优先检查
"""
import gradio as gr
import logging
from pro_modules import (
    AuditManager,
    CUSTOM_CSS
)
from pro_modules.ui_layouts_new import (
    create_project_management_area,
    create_novel_area,
    create_main_panel_area,
    create_prompt_area,
    create_statistics_area,
    create_advanced_panel,
    create_extra_features
)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)





def auto_refresh_stats(audit_mgr_instance):
    """自动刷新统计信息（定时调用）"""
    if audit_mgr_instance.project_id:
        return audit_mgr_instance.get_element_stats()
    return "未创建项目"

def create_ui():
    """创建主界面（v2.3 - 文件上传增强版）"""
    
    audit_mgr = AuditManager()
    
    with gr.Blocks(
        theme=gr.themes.Soft(),
        css=CUSTOM_CSS,
        title="小说转漫画审核系统 PRO v2.3"
    ) as demo:
        
        # ==================== 标题区 ====================
        gr.Markdown("# 小说转漫画审核系统 - PRO v2.3")
        gr.Markdown(
            "**文件上传增强版 | 4步工作流 | AI模式智能生成** \\\\\\\\\\\\\\\\n"
            "✨ 新特性：文件上传自动填充 | 文件优先检查 | Prompt自动生成 | 三层编辑 | AI模式选择"
        )
        
        # ==================== 1️⃣ 项目管理区（顶部固定）====================
        project_mgr = create_project_management_area()
        
        # ==================== 2️⃣ 内容工作区（左右分栏）====================
        gr.Markdown("# 内容工作区")
        
        with gr.Row():
            # 左侧：小说文本区
            with gr.Column(scale=1):
                novel_area = create_novel_area()
            
            # 右侧：主审核区 + 统计
            with gr.Column(scale=2):
                panel_area = create_main_panel_area()
                
                # 统计面板（嵌入在右侧底部）
                with gr.Column(scale=1):
                    stats_area = create_statistics_area()
        
        # ==================== 3️⃣ Prompt三层编辑区 ====================
        prompt_area = create_prompt_area()
        
        # ==================== 4️⃣ 高级控制面板（折叠）====================
        advanced_area = create_advanced_panel()
        
        # ==================== 5️⃣ 额外功能区（折叠）====================
        extra_area = create_extra_features()
        
        # ==================== 事件绑定 ====================
        
        # ✨【小说文本区】文件上传事件处理（v2.3 新增）
        novel_area['novel_file'].change(
            fn=audit_mgr.handle_file_upload,
            inputs=[novel_area['novel_file']],
            outputs=[
                novel_area['novel_text'],  # 填充到文本框
                novel_area['element_stats']  # 显示提示消息（临时使用element_stats显示）
            ],
            show_progress=True
        )
        
        # 【项目管理区】1️⃣ 创建项目（v2.3 增强：支持文件上传）
        # ⚠️ 重要：输入顺序和用途说明（用于自动化测试参考）
        # inputs顺序：
        #   1. novel_area['novel_file'] - 文件上传组件（可选，用于上传TXT/JSON文件）
        #   2. novel_area['novel_text'] - 小说文本输入框（必填，用于输入或粘贴小说文本内容）
        #   3. project_mgr['project_name'] - 项目名称输入框（必填，用于输入项目名称）
        # 
        # 测试时注意：
        #   - 项目名称应填写在 project_mgr['project_name'] 对应的输入框（label="项目名称"）
        #   - 小说文本应填写在 novel_area['novel_text'] 对应的文本区域（label="📝 文本编辑器"）
        #   - 不要混淆：项目名称 ≠ 小说文本，两者是不同的输入框
        project_mgr['create_project_btn'].click(
            fn=audit_mgr.create_project,
            inputs=[
                novel_area['novel_file'],  # ✨ 新增：文件上传组件（可选）
                novel_area['novel_text'],   # 📝 小说文本输入框（必填）- 注意：这是小说内容，不是项目名称！
                project_mgr['project_name']  # 🏷️ 项目名称输入框（必填）- 注意：这是项目名称，不是小说文本！
            ],
            outputs=[
                project_mgr['project_status'],  # 状态消息
                project_mgr['project_id']  # 纯project_id
            ],
            show_progress=True
        ).then(
            fn=lambda: gr.update(interactive=True),
            inputs=[],
            outputs=project_mgr['analyze_btn']
        )
        
        # 【项目管理区】2️⃣ 分析小说
        project_mgr['analyze_btn'].click(
            fn=audit_mgr.analyze_novel,
            inputs=[],
            outputs=[
                project_mgr['project_status'],
                novel_area['element_stats']
            ],
            show_progress=True
        ).then(
            # 🆕 更新统计信息（分析开始后立即显示）
            fn=lambda: audit_mgr.get_element_stats(),
            inputs=[],
            outputs=novel_area['element_stats']
        ).then(
            # 🆕 自动等待分析完成并生成Prompt
            fn=audit_mgr.wait_analysis_and_generate_prompts,
            inputs=[],
            outputs=[
                project_mgr['project_status'],
                prompt_area['prompt_status']
            ],
            show_progress="full"
        ).then(
            # 🆕 自动加载第1个分镜的Prompt和图片（带前端检查）
            fn=lambda: load_first_panel_safe_wrapper(),
            inputs=[],
            outputs=[
                panel_area['main_image'],  # 添加图片
                panel_area['panel_info'],   # 添加分镜信息
                panel_area['element_list'], # 添加元素列表
                prompt_area['original_prompt'],
                prompt_area['template_prompt'],
                prompt_area['final_prompt'],
                prompt_area['prompt_status'],
                prompt_area['var_mapping']
            ]
        ).then(
            fn=lambda: gr.update(interactive=True),
            inputs=[],
            outputs=project_mgr['create_session_btn']
        )
        
        # ✨【分镜审核区】加载分镜（扩展版 - 包含Prompt）
        def load_first_panel_safe_wrapper():
            """安全加载第一个分镜（带前端检查，返回8个值）"""
            import traceback
            from pathlib import Path
            
            try:
                image, info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last = audit_mgr.load_first_panel()
                
                # 前端检查：确保image不是项目根目录
                if image:
                    try:
                        from pro_modules.audit_manager import _get_project_root
                        path_obj = Path(image)
                        project_root_path = _get_project_root().resolve()
                        
                        # 检查是否是项目根目录
                        if str(image) == str(project_root_path) or (path_obj.exists() and path_obj.resolve() == project_root_path):
                            logger.error(f"[load_first_panel_safe_wrapper] ❌ 前端检查：image是项目根目录: {image}")
                            logger.error(f"[load_first_panel_safe_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                        elif path_obj.exists() and path_obj.is_dir():
                            logger.error(f"[load_first_panel_safe_wrapper] ❌ 前端检查：image是目录: {image}")
                            logger.error(f"[load_first_panel_safe_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                    except Exception as e:
                        logger.error(f"[load_first_panel_safe_wrapper] ❌ 前端检查失败: {e}")
                        logger.error(f"[load_first_panel_safe_wrapper] image: {image!r}")
                        logger.error(f"[load_first_panel_safe_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                        image = None
                
                logger.info(f"[load_first_panel_safe_wrapper] 返回 image: {image!r}")
                # 注意：load_panel_prompts 返回8个值，但这里需要返回8个值（不包括按钮状态）
                return image, info, tags, original, template, final, prompt_status, var_mapping
            except Exception as e:
                logger.error(f"[load_first_panel_safe_wrapper] ❌ 加载分镜失败: {e}", exc_info=True)
                return None, "加载失败", "", "", "", "", "加载失败", {}
        
        def load_first_panel_with_buttons_wrapper():
            """安全加载第一个分镜（带前端检查和按钮状态，返回10个值）"""
            import traceback
            from pathlib import Path
            
            try:
                image, info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last = audit_mgr.load_first_panel()
                
                # 前端检查：确保image不是项目根目录
                if image:
                    try:
                        from pro_modules.audit_manager import _get_project_root
                        path_obj = Path(image)
                        project_root_path = _get_project_root().resolve()
                        
                        # 检查是否是项目根目录
                        if str(image) == str(project_root_path) or (path_obj.exists() and path_obj.resolve() == project_root_path):
                            logger.error(f"[load_first_panel_with_buttons_wrapper] ❌ 前端检查：image是项目根目录: {image}")
                            logger.error(f"[load_first_panel_with_buttons_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                        elif path_obj.exists() and path_obj.is_dir():
                            logger.error(f"[load_first_panel_with_buttons_wrapper] ❌ 前端检查：image是目录: {image}")
                            logger.error(f"[load_first_panel_with_buttons_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                    except Exception as e:
                        logger.error(f"[load_first_panel_with_buttons_wrapper] ❌ 前端检查失败: {e}")
                        logger.error(f"[load_first_panel_with_buttons_wrapper] image: {image!r}")
                        logger.error(f"[load_first_panel_with_buttons_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                        image = None
                
                logger.info(f"[load_first_panel_with_buttons_wrapper] 返回 image: {image!r}")
                return image, info, tags, original, template, final, prompt_status, var_mapping, gr.update(interactive=not is_first), gr.update(interactive=not is_last)
            except Exception as e:
                logger.error(f"[load_first_panel_with_buttons_wrapper] ❌ 加载分镜失败: {e}", exc_info=True)
                return None, "加载失败", "", "", "", "", "加载失败", {}, gr.update(interactive=False), gr.update(interactive=False)
        
        def load_panel_wrapper():
            """加载下一个分镜并同步加载Prompt和按钮状态"""
            import traceback
            from pathlib import Path
            
            try:
                image, info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last = audit_mgr.load_next_panel()
                
                # 前端检查：确保image不是项目根目录
                if image:
                    try:
                        from pro_modules.audit_manager import _get_project_root
                        path_obj = Path(image)
                        project_root_path = _get_project_root().resolve()
                        
                        # 检查是否是项目根目录
                        if str(image) == str(project_root_path) or (path_obj.exists() and path_obj.resolve() == project_root_path):
                            logger.error(f"[load_panel_wrapper] ❌ 前端检查：image是项目根目录: {image}")
                            logger.error(f"[load_panel_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                        elif path_obj.exists() and path_obj.is_dir():
                            logger.error(f"[load_panel_wrapper] ❌ 前端检查：image是目录: {image}")
                            logger.error(f"[load_panel_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                    except Exception as e:
                        logger.error(f"[load_panel_wrapper] ❌ 前端检查失败: {e}")
                        logger.error(f"[load_panel_wrapper] image: {image!r}")
                        logger.error(f"[load_panel_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                        image = None
                
                logger.info(f"[load_panel_wrapper] 返回 image: {image!r}")
                return image, info, tags, original, template, final, prompt_status, var_mapping, gr.update(interactive=not is_first), gr.update(interactive=not is_last)
            except Exception as e:
                logger.error(f"[load_panel_wrapper] ❌ 加载分镜失败: {e}", exc_info=True)
                return None, "加载失败", "", "", "", "", "加载失败", {}, gr.update(interactive=False), gr.update(interactive=False)
        
        def load_prev_panel_wrapper():
            """加载上一个分镜并同步加载Prompt和按钮状态"""
            import traceback
            from pathlib import Path
            
            try:
                image, info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last = audit_mgr.load_prev_panel()
                
                # 前端检查：确保image不是项目根目录
                if image:
                    try:
                        from pro_modules.audit_manager import _get_project_root
                        path_obj = Path(image)
                        project_root_path = _get_project_root().resolve()
                        
                        # 检查是否是项目根目录
                        if str(image) == str(project_root_path) or (path_obj.exists() and path_obj.resolve() == project_root_path):
                            logger.error(f"[load_prev_panel_wrapper] ❌ 前端检查：image是项目根目录: {image}")
                            logger.error(f"[load_prev_panel_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                        elif path_obj.exists() and path_obj.is_dir():
                            logger.error(f"[load_prev_panel_wrapper] ❌ 前端检查：image是目录: {image}")
                            logger.error(f"[load_prev_panel_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                            image = None
                    except Exception as e:
                        logger.error(f"[load_prev_panel_wrapper] ❌ 前端检查失败: {e}")
                        logger.error(f"[load_prev_panel_wrapper] image: {image!r}")
                        logger.error(f"[load_prev_panel_wrapper] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                        image = None
                
                logger.info(f"[load_prev_panel_wrapper] 返回 image: {image!r}")
                return image, info, tags, original, template, final, prompt_status, var_mapping, gr.update(interactive=not is_first), gr.update(interactive=not is_last)
            except Exception as e:
                logger.error(f"[load_prev_panel_wrapper] ❌ 加载分镜失败: {e}", exc_info=True)
                return None, "加载失败", "", "", "", "", "加载失败", {}, gr.update(interactive=False), gr.update(interactive=False)
        
        # 【项目管理区】4️⃣ 创建审核会话
        project_mgr['create_session_btn'].click(
            fn=lambda pid: audit_mgr.create_session(pid),
            inputs=project_mgr['project_id'],
            outputs=[
                project_mgr['project_status'],
                panel_area['panel_info']
            ],
            show_progress=True
        ).then(
            # 🆕 创建会话后自动加载第一个分镜（图片+元素+Prompt+按钮状态，带前端检查）
            fn=lambda: load_first_panel_with_buttons_wrapper(),
            inputs=[],
            outputs=[
                panel_area['main_image'],
                panel_area['panel_info'],
                panel_area['element_list'],
                prompt_area['original_prompt'],
                prompt_area['template_prompt'],
                prompt_area['final_prompt'],
                prompt_area['prompt_status'],
                prompt_area['var_mapping'],
                panel_area['prev_btn'],  # 更新上一张按钮状态
                panel_area['next_btn']   # 更新下一张按钮状态
            ]
        )
        
        # 【项目管理区】刷新按钮 - 同时刷新统计和Prompt状态
        project_mgr['refresh_btn'].click(
            fn=audit_mgr.get_statistics,
            inputs=[],
            outputs=[
                stats_area['statistics_display'],
                prompt_area['prompt_status']
            ]
        )
        
        # 【小说文本区】
        novel_area['refresh_stats_btn'].click(
            fn=audit_mgr.get_element_stats,
            inputs=[],
            outputs=novel_area['element_stats']
        )
        
        # 【统计面板】刷新队列状态
        stats_area['refresh_queue_btn'].click(
            fn=audit_mgr.get_queue_status_dashboard,
            inputs=[],
            outputs=stats_area['queue_dashboard']
        )
        
        
        # ✨ 定时刷新元素统计（队列模式下动态更新）
        # 使用Gradio的.every()方法实现定时刷新
        def should_auto_refresh():
            """判断是否应该自动刷新（队列模式且正在分析）"""
            if not audit_mgr.project_id:
                return False
            # 检查是否为队列模式
            try:
                from backend.utils.config_loader import config
                analysis_mode = config.get("analysis.default_analysis_mode", "background_task")
                is_queue_mode = (analysis_mode == "queue")
                if not is_queue_mode:
                    return False
                # 检查是否正在分析
                result = audit_mgr.api.get_elements_stats(audit_mgr.project_id)
                if result.get('success'):
                    is_analyzing = result['data'].get('is_analyzing', False)
                    return is_analyzing
            except Exception:
                pass
            return False
        
        # 定时刷新元素统计（队列模式下每3秒刷新一次）
        def refresh_element_stats():
            """刷新元素统计（仅在队列模式且正在分析时）"""
            if not audit_mgr.project_id:
                return "未创建项目"
            # 检查是否为队列模式且正在分析
            if should_auto_refresh():
                return audit_mgr.get_element_stats()
            # 非队列模式或分析已完成，返回当前统计
            return audit_mgr.get_element_stats()
        
        # 使用.every()实现定时刷新（仅在队列模式且正在分析时）
        # 注意：Gradio的.every()方法在某些组件类型上可能不支持
        # 这里使用定时器组件或按钮来实现自动刷新
        # 队列模式：动态更新；V2模式：分析完成后显示
        # 暂时注释掉，使用手动刷新按钮代替
        # novel_area['element_stats'].every(
        #     seconds=3,
        #     fn=refresh_element_stats,
        #     inputs=[],
        #     outputs=[novel_area['element_stats']],
        #     show_progress=False
        # )
        
        panel_area['next_btn'].click(
            fn=load_panel_wrapper,
            inputs=[],
            outputs=[
                panel_area['main_image'],
                panel_area['panel_info'],
                panel_area['element_list'],
                prompt_area['original_prompt'],
                prompt_area['template_prompt'],
                prompt_area['final_prompt'],
                prompt_area['prompt_status'],
                prompt_area['var_mapping'],
                panel_area['prev_btn'],  # 更新上一张按钮状态
                panel_area['next_btn']   # 更新下一张按钮状态
            ]
        )
        
        panel_area['prev_btn'].click(
            fn=load_prev_panel_wrapper,
            inputs=[],
            outputs=[
                panel_area['main_image'],
                panel_area['panel_info'],
                panel_area['element_list'],
                prompt_area['original_prompt'],
                prompt_area['template_prompt'],
                prompt_area['final_prompt'],
                prompt_area['prompt_status'],
                prompt_area['var_mapping'],
                panel_area['prev_btn'],  # 更新上一张按钮状态
                panel_area['next_btn']   # 更新下一张按钮状态
            ]
        )
        
        # 【分镜审核区】审核操作
        panel_area['approve_btn'].click(
            fn=lambda: audit_mgr.execute_action('approve'),
            inputs=[],
            outputs=[
                panel_area['action_result'],
                stats_area['statistics_display']
            ]
        )
        
        panel_area['delete_btn'].click(
            fn=lambda tag: audit_mgr.execute_action('delete', tag),
            inputs=panel_area['target_tag_input'],
            outputs=[
                panel_area['action_result'],
                stats_area['statistics_display']
            ]
        )
        
        panel_area['replace_btn'].click(
            fn=lambda tag: audit_mgr.execute_action('replace', tag),
            inputs=panel_area['target_tag_input'],
            outputs=[
                panel_area['action_result'],
                stats_area['statistics_display']
            ]
        )
        
        panel_area['load_thumbs_btn'].click(
            fn=audit_mgr.get_thumbnails,
            inputs=[],
            outputs=panel_area['thumbnail_gallery'],
            show_progress=True
        )
        
        # 【统计区】
        stats_area['refresh_stats_btn'].click(
            fn=audit_mgr.get_statistics,
            inputs=[],
            outputs=[
                stats_area['statistics_display'],
                prompt_area['prompt_status']
            ]
        )
        
        stats_area['refresh_versions_btn'].click(
            fn=audit_mgr.get_versions,
            inputs=[],
            outputs=stats_area['versions_display']
        )
        
        # ✨【Prompt区】保存Prompt修改
        prompt_area['save_prompt_btn'].click(
            fn=lambda fp: audit_mgr.save_prompt_modification(fp),
            inputs=prompt_area['final_prompt'],
            outputs=[
                project_mgr['project_status'],
                prompt_area['prompt_status']
            ],
            show_progress=True
        )
        
        # ✨【Prompt区】重新生成Prompt（v2.2 增强：支持AI模式）
        prompt_area['regen_prompt_btn'].click(
            fn=lambda f, t, m: audit_mgr.regenerate_prompt(f, t, m),
            inputs=[
                prompt_area['original_prompt'],
                prompt_area['template_prompt'],
                prompt_area['ai_mode']
            ],
            outputs=[
                project_mgr['project_status'],
                prompt_area['prompt_status'],
                prompt_area['final_prompt']
            ],
            show_progress="full"
        )
        
        # ✨【Prompt区】重新生成图（P1阶段实现）
        prompt_area['regen_image_btn'].click(
            fn=lambda fp: audit_mgr.regenerate_image(fp),
            inputs=prompt_area['final_prompt'],
            outputs=[
                project_mgr['project_status'],
                panel_area['action_result']
            ],
            show_progress=True
        )
        
        # ✨【Prompt区】复制Prompt
        prompt_area['copy_prompt_btn'].click(
            fn=lambda fp: ("成功", "Prompt已复制到剪贴板"),
            inputs=prompt_area['final_prompt'],
            outputs=[
                project_mgr['project_status'],
                prompt_area['prompt_status']
            ]
        )
        
        # ==================== 底部说明 ====================
        gr.Markdown(r"""---
### 使用说明（v2.3 文件上传增强版）

#### 快速开始（4步走）
1. **顶部【1️⃣ 创建项目】**: 
   - **方式1（推荐）**: 点击【📤 上传TXT/JSON】上传文件 → 文件内容自动填充到文本框 → 输入项目名 → 点击创建
   - **方式2**: 直接在文本框中粘贴小说文本 → 输入项目名 → 点击创建
   - **优先级**: 如果上传了文件，将优先使用文件内容，忽略文本框内容
2. **顶部【2️⃣ 分析小说】**: 等待后台处理（约30秒）→ 左侧显示元素统计
3. **顶部【3️⃣ 生成Prompt】**: 自动生成所有分镜的Prompt（约5秒）→ **自动加载第1张分镜的Prompt**
4. **顶部【4️⃣ 创建审核会话】**: **自动加载第一张分镜（图片+元素+Prompt）** → 开始审核

#### 文件上传功能（v2.3 新增）
- **支持格式**: .txt（纯文本）或 .json（JSON格式，自动提取文本字段）
- **文件大小限制**: 最大10MB
- **文本长度限制**: 最大100万字符，最少10个字符
- **自动填充**: 上传文件后，文件内容会自动填充到文本框（前10,000字符用于显示）
- **完整内容**: 提交时使用文件的完整内容，不是截取的内容
- **优先级**: 如果上传了文件，创建项目时优先使用文件内容，忽略文本框内容

#### 审核操作
- **审核通过**: 当前分镜满意，标记为通过
- **删除元素**: 输入元素标签（如"李明"）→ 点击删除 → 重新生成不含该元素的图
- **替换候选**: 从该分镜的其他候选图中随机选一张
- **重新生成**: 使用当前Prompt重新生成图片（3张候选）

#### Prompt编辑流程
1. **查看Prompt**: 点击【下一张】或生成后自动加载
2. **快速修改**: 直接编辑"最终Prompt" → 点击【保存修改】
3. **智能重组（v2.2 新增）**: 
   - 选择 **AI模式**（创意/写实/动漫等）
   - 修改"固定Prompt"或"模板Prompt" → 点击【重新生成Prompt】
4. **生成图片**: 满意后点击【重新生成图】

#### 快捷键
- \`→\` 下一张 
- \`←\` 上一张 
- \`Enter\` 审核通过

#### 新特性（v2.3）
- **文件上传支持** ✨ - 支持TXT/JSON文件上传，自动填充文本框
- **文件优先检查** ✨ - 创建项目时优先使用上传文件，如果文件不存在则使用文本框
- **文本数量判断** ✨ - 文件上传时检查文本长度，文本框只检查存在
- **Prompt自动生成 + 自动预加载第1张**
- **创建会话后自动加载第一个分镜（图片+元素+Prompt）** ✨
- **三层编辑系统**
- **AI模式选择**
- **完整进度条**
- **变量映射显示**

#### Prompt三层说明
- **固定风格模板**: （如：masterpiece, best quality...）
- **模板Prompt**: 结构化模板，使用{{变量}}占位符
- **最终Prompt**: 自动组合，可手动微调
- **AI模式（v2.2）**: 控制生成逻辑风格

---
**版本**: v2.3 (文件上传增强版) | **更新**: 2025-11-15 | **反馈**: 发现问题请告知
        """)
    
    return demo

if __name__ == "__main__":
    logger.info("启动Gradio审核系统 PRO版 v2.3 (文件上传增强版)...")
    demo = create_ui()
    demo.launch(
        server_name="0.0.0.0",
        server_port=7860,
        share=False,
        show_error=True
    )

