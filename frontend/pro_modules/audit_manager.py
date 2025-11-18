# -*- coding: utf-8 -*-
"""
审核流程管理器 v2.1.4
处理审核会话、分镜加载、操作执行等核心逻辑

版本: v2.1.4
更新: 2025-11-15 - 添加文件上传支持，文件优先检查逻辑
修复: 2025-11-14 14:00 - 修复project_id传递问题，确保返回纯ID
"""
from typing import Optional, Dict, Any, List, Tuple
import logging
import time  # 新增：用于轮询等待

from .api_client import APIClient
from .queue_client import PromptQueueClient  # 新增
from .prompt_manager import PromptManager
from .config import DEFAULT_ADVANCED_PARAMS
from .file_utils import read_uploaded_file, validate_text_content, truncate_text_for_display  # 新增

logger = logging.getLogger(__name__)


def _get_project_root():
    """获取项目根目录（从当前文件位置推断）"""
    from pathlib import Path
    current_file = Path(__file__).resolve()
    # 从 frontend/pro_modules/audit_manager.py 向上两级到项目根目录
    project_root = current_file.parent.parent.parent
    return project_root

class AuditManager:
    """审核管理器（v2.1.4 - 集成Prompt队列 + AI异步Prompt生成 + 文件上传支持）"""
    
    def __init__(self):
        self.api = APIClient()
        self.prompt_queue = PromptQueueClient()  # 新增
        self.prompt_mgr = PromptManager()
        
        self.project_id: Optional[str] = None
        self.session_id: Optional[str] = None
        self.current_panel_id: Optional[str] = None
        self.current_panel_number: Optional[int] = None  # 新增：记录分镜序号
        self.current_prompt_id: Optional[str] = None  # 新增：记录当前prompt ID
        self.current_panel_data: Optional[Dict] = None
        self.thumbnails_data: List[Dict] = []
        self.advanced_params = DEFAULT_ADVANCED_PARAMS.copy()
    
    # ==================== 项目管理 ====================
    
    def handle_file_upload(self, novel_file) -> Tuple[str, str]:
        """
        处理文件上传事件（自动填充文本框）
        
        Args:
            novel_file: Gradio File组件返回的文件路径
            
        Returns:
            Tuple[填充到文本框的内容, 提示消息]
        """
        success, content, source = read_uploaded_file(novel_file)
        
        if not success:
            # 文件读取失败，返回错误提示
            return "", f"❌ {content}"  # content是错误消息
        
        # 截取文本用于显示（前10,000字符）
        display_text = truncate_text_for_display(content)
        
        # 生成提示消息
        char_count = len(content)
        message = f"✅ 文件已加载（{source}）\\n📝 完整内容：{char_count:,}字符\\n💡 文本框仅显示前10,000字符，提交时将使用完整内容"
        
        return display_text, message
    
    def create_project(self, novel_file, novel_text: str, project_name: str) -> Tuple[str, str]:
        """
        创建项目（增强版 - 支持文件上传）
        
        Args:
            novel_file: 上传的文件（Gradio File对象，可能为None）
            novel_text: 文本输入框内容
            project_name: 项目名称
            
        Returns:
            Tuple[状态消息, 纯project_id]
        """
        final_text = None
        source = "未知"
        
        # 优先级1: 检查上传文件
        if novel_file is not None:
            success, content, file_source = read_uploaded_file(novel_file)
            if success:
                # 使用文件内容（忽略文本框）
                final_text = content
                source = file_source
                logger.info(f"使用上传文件创建项目: {file_source}, 长度: {len(final_text)}字符")
            else:
                # 文件读取失败，降级到文本框
                logger.warning(f"文件读取失败: {content}，降级到文本框")
                final_text = novel_text.strip() if novel_text else None
                source = "文本框（文件读取失败）"
        else:
            # 优先级2: 使用文本框内容
            final_text = novel_text.strip() if novel_text else None
            source = "文本框"
        
        # 检查文本内容是否存在
        if not final_text:
            return "错误: 请上传文件或输入小说文本", ""
        
        # 验证文本内容（数量判断）
        # 注意：文本框只检查存在，不检查数量；文件上传会检查数量
        is_valid, error_msg = validate_text_content(final_text)
        if not is_valid:
            # 如果是文件上传，检查数量；如果是文本框，只检查存在
            if novel_file is not None:
                return f"错误: {error_msg}", ""
            # 文本框不检查数量，只检查存在（已有检查）
        
        # 调用API创建项目
        logger.info(f"[AUDIT_MANAGER] 创建项目: project_name={project_name}, text_length={len(final_text) if final_text else 0}")
        result = self.api.create_project(final_text, project_name)
        logger.info(f"[AUDIT_MANAGER] API返回: success={result.get('success')}, has_data={'data' in result}")
        
        if result.get('success'):
            # 检查data字段是否存在
            if 'data' not in result:
                logger.error(f"[AUDIT_MANAGER] API返回格式错误: 缺少data字段, result={result}")
                return "失败: 创建失败: API返回格式错误（缺少data字段）", ""
            
            data = result.get('data', {})
            logger.info(f"[AUDIT_MANAGER] data内容: {data}")
            
            self.project_id = data.get('project_id')
            logger.info(f"[AUDIT_MANAGER] 获取的project_id: {self.project_id}, 类型: {type(self.project_id)}")
            
            if not self.project_id:
                logger.error(f"[AUDIT_MANAGER] project_id为空或None, data={data}")
                return "失败: 创建失败: 未返回project_id", ""
            
            # 返回状态消息和纯project_id
            logger.info(f"[AUDIT_MANAGER] 项目创建成功: project_id={self.project_id}")
            return f"成功: 项目已创建（来源：{source}）\\nID: {self.project_id}", self.project_id
        else:
            error_msg = result.get('error', '未知错误')
            logger.error(f"[AUDIT_MANAGER] 项目创建失败: {error_msg}")
            return f"失败: 创建失败: {error_msg}", ""
    
    def analyze_novel(self) -> Tuple[str, str]:
        """分析小说（队列模式带积压检查，V2模式保持原有逻辑）"""
        if not self.project_id:
            return "错误", "请先创建项目"
        
        # 先判断当前工作模式
        try:
            from backend.utils.config_loader import config
            analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
            is_queue_mode = (analysis_mode == "queue")
        except Exception:
            # 如果无法读取配置，默认假设为队列模式（安全起见）
            is_queue_mode = True
        
        # 只有在队列模式下才检查队列积压（V2模式不受影响）
        warning_msg = ""
        if is_queue_mode:
            # 检查队列积压情况
            queue_status = self.api.get_queue_status()
            if queue_status.get('success'):
                data = queue_status.get('data', {})
                total_backlog = data.get('total_backlog', 0)
                max_backlog = data.get('max_backlog', 50)
                status = data.get('status', 'normal')
                
                if total_backlog >= max_backlog:
                    # 积压过多，拒绝分析
                    return "错误", (
                        f"⚠️ 队列积压过多，无法启动新任务\n\n"
                        f"当前积压: {total_backlog}/{max_backlog}\n"
                        f"请等待任务处理完成后再试\n\n"
                        f"💡 提示：可以点击【🔄 刷新队列状态】查看实时进度"
                    )
                elif status == "warning":
                    # 积压较多，给出警告但允许继续
                    warning_msg = (
                        f"⚠️ 队列积压较多（{total_backlog}/{max_backlog}）\n"
                        f"建议等待部分任务完成后再启动新任务\n\n"
                    )
        
        # 调用分析API
        result = self.api.analyze_novel(self.project_id)
        if result['success']:
            data = result.get('data', {})
            job_id = data.get('job_id')
            mode = data.get('mode', 'queue')
            
            success_msg = ""
            if mode == 'queue' and job_id:
                success_msg = f"✅ 分析任务已加入队列（队列模式）\nJob ID: {job_id[:8]}..."
            else:
                success_msg = "✅ 分析已开始，正在后台执行（V2模式）..."
            
            if warning_msg:
                return "成功", warning_msg + success_msg
            else:
                return "成功", success_msg
        else:
            error_msg = result.get('error', '未知错误')
            # 检查是否是429错误（积压过多）- 仅队列模式会返回此错误
            if is_queue_mode and ("积压过多" in error_msg or "429" in str(result.get('status_code', ''))):
                return "错误", (
                    f"⚠️ 队列积压过多，无法启动新任务\n\n"
                    f"{error_msg}\n\n"
                    f"💡 提示：可以点击【🔄 刷新队列状态】查看实时进度"
                )
            else:
                return "失败", f"分析失败: {error_msg}"
    
    def get_analysis_status(self) -> Dict[str, Any]:
        """查询分析任务状态（队列版）"""
        if not self.project_id:
            return {"success": False, "error": "请先创建项目"}
        
        result = self.api.get_analysis_status(self.project_id)
        return result
    
    def get_element_stats(self) -> str:
        """获取元素统计（支持实时进度）"""
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info(f"[AUDIT_MANAGER] get_element_stats 被调用, project_id={self.project_id}")
        
        if not self.project_id:
            logger.warning("[AUDIT_MANAGER] project_id为空")
            return "未创建项目"
        
        try:
            # 使用新的元素统计API（支持实时进度）
            logger.info(f"[AUDIT_MANAGER] 调用API获取统计: project_id={self.project_id}")
            result = self.api.get_elements_stats(self.project_id)
            logger.info(f"[AUDIT_MANAGER] API返回: result={result is not None}, success={result.get('success') if result else None}")
            
            # 检查返回结果
            if not result:
                logger.error("[AUDIT_MANAGER] API返回空结果")
                return "获取失败: API返回空结果"
            
            if result.get('success'):
                data = result.get('data', {})
                logger.info(f"[AUDIT_MANAGER] 数据检查: data存在={bool(data)}, keys={list(data.keys()) if data else []}")
                if not data:
                    logger.error("[AUDIT_MANAGER] 返回数据为空")
                    return "获取失败: 返回数据为空"
                
                chars = data.get('characters_count', 0)
                scenes = data.get('scenes_count', 0)
                items = data.get('items_count', 0)
                panels = data.get('panels_count', 0)
                is_analyzing = data.get('is_analyzing', False)
                
                logger.info(f"[AUDIT_MANAGER] 统计成功: 角色={chars}, 场景={scenes}, 物品={items}, 分镜={panels}")
                
                status_icon = "🔄" if is_analyzing else "✅"
                status_text = "（分析中...）" if is_analyzing else "（已完成）"
                
                # 如果正在分析，添加提示信息
                refresh_hint = ""
                if is_analyzing:
                    refresh_hint = "\\n\\n💡 提示：分析进行中，请点击【🔄 刷新统计】按钮查看最新进度"
                
                return f"{status_icon} 元素统计{status_text}\\n" \
                       f"📖 角色: {chars} | 🎬 场景: {scenes} | 📦 物品: {items} | 🖼️ 分镜: {panels}{refresh_hint}"
            else:
                # 获取详细错误信息
                error_msg = result.get('error') or result.get('detail') or '未知错误'
                error_type = result.get('error_type', '')
                if error_type:
                    error_msg = f"{error_msg} ({error_type})"
                logger.error(f"[AUDIT_MANAGER] API返回失败: error={error_msg}, result={result}")
                return f"获取失败: {error_msg}"
        except KeyError as e:
            logger.error(f"[AUDIT_MANAGER] KeyError: {e}", exc_info=True)
            return f"获取失败: 数据格式错误 (缺少字段: {e})"
        except Exception as e:
            import traceback
            error_detail = str(e)
            logger.error(f"[AUDIT_MANAGER] 异常: {error_detail}", exc_info=True)
            return f"获取失败: {error_detail}"
    
    def get_total_panels_count(self) -> int:
        """
        获取分镜总数
        
        Returns:
            分镜总数，如果获取失败返回0
        """
        if not self.project_id:
            return 0
        
        # 方法1: 尝试从元素统计API获取
        result = self.api.get_elements_stats(self.project_id)
        if result['success']:
            data = result['data']
            panels_count = data.get('panels_count', 0)
            if panels_count > 0:
                return panels_count
        
        # 方法2: 从分析结果获取
        result = self.api.get_analysis_result(self.project_id)
        if result['success']:
            data = result['data']
            panels = data.get('panels', [])
            if panels:
                return len(panels)
        
        # 如果都失败，返回0
        return 0


    def wait_analysis_and_refresh_stats(self):
        """等待分析完成并自动刷新统计（使用实时元素统计API）"""
        if not self.project_id:
            return "未创建项目"
        
        import time
        max_wait = 120  # 最多等待120秒
        wait_interval = 2  # 每2秒检查一次
        
        # 使用元素统计API实时获取进度
        last_stats = None
        for _ in range(max_wait // wait_interval):
            result = self.api.get_elements_stats(self.project_id)
            if result['success']:
                data = result['data']
                is_analyzing = data.get('is_analyzing', False)
                
                # 实时获取当前统计
                stats_text = self.get_element_stats()
                last_stats = stats_text
                
                # 如果分析完成，返回最终统计并退出
                if not is_analyzing:
                    return stats_text
            
            time.sleep(wait_interval)
        
        return last_stats if last_stats else "分析超时，请手动刷新..."

    def refresh_stats_continuously(self):
        """持续刷新统计信息（用于定时调用）"""
        if not self.project_id:
            return "未创建项目"
        
        # 获取当前统计
        result = self.api.get_elements_stats(self.project_id)
        if result['success']:
            data = result['data']
            is_analyzing = data.get('is_analyzing', False)
            
            # 获取统计文本
            stats_text = self.get_element_stats()
            
            # 如果正在分析，返回带提示的文本
            if is_analyzing:
                return stats_text + " (分析中，自动刷新...)"
            else:
                return stats_text
        else:
            return f"获取失败: {result.get('error', '未知错误')}"
    
    def get_queue_status_dashboard(self) -> str:
        """获取队列状态仪表盘显示内容（V2模式显示提示，队列模式显示数值）"""
        # 先判断当前工作模式
        try:
            from backend.utils.config_loader import config
            analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
            is_queue_mode = (analysis_mode == "queue")
        except Exception:
            # 如果无法读取配置，默认假设为队列模式
            is_queue_mode = True
        
        # V2模式：显示提示信息，不显示队列数值
        if not is_queue_mode:
            dashboard = """
### 📊 队列状态仪表盘

**当前模式**: V2模式（后台任务模式）

**💡 提示**:
- 当前使用V2模式，任务在后台直接执行
- V2模式不使用队列系统，因此不显示队列状态
- 如需查看队列状态和积压情况，请切换到队列模式

**🔄 切换到队列模式**:
1. 编辑 `config/settings.yaml` 文件
2. 设置 `analysis.default_analysis_mode: queue`
3. 重启API服务

**队列模式优势**:
- ✅ 支持分布式任务执行
- ✅ 实时进度跟踪
- ✅ 队列积压监控（50任务上限）
- ✅ 支持任务重试和失败处理
- ✅ 流式处理（元素级别实时输出）

**V2模式优势**:
- ✅ 简单直接，无需Redis
- ✅ 适合单机部署
- ✅ 分析完成后显示结果
"""
            return dashboard
        
        # 队列模式：显示实际队列状态
        result = self.api.get_queue_status()
        if not result.get('success'):
            return f"❌ 获取队列状态失败: {result.get('error', '未知错误')}"
        
        data = result.get('data', {})
        analysis = data.get('analysis', {})
        prompt = data.get('prompt', {})
        image = data.get('image', {})
        total_backlog = data.get('total_backlog', 0)
        max_backlog = data.get('max_backlog', 50)
        status = data.get('status', 'normal')
        
        # 状态图标和颜色
        if status == "critical":
            status_icon = "🔴"
            status_text = "严重积压"
            status_color = "#ff4444"
        elif status == "warning":
            status_icon = "🟡"
            status_text = "积压较多"
            status_color = "#ffaa00"
        else:
            status_icon = "🟢"
            status_text = "正常"
            status_color = "#44ff44"
        
        # 计算百分比
        backlog_percent = min(100, int((total_backlog / max_backlog) * 100)) if max_backlog > 0 else 0
        
        # 生成仪表盘内容
        dashboard = f"""
### {status_icon} 队列状态: {status_text}

**当前模式**: 队列模式（Queue Mode）

**总积压任务**: {total_backlog}/{max_backlog} ({backlog_percent}%)

**进度条**: {'█' * (backlog_percent // 5)}{'░' * (20 - backlog_percent // 5)}

---

**📊 各队列详情:**

| 队列类型 | 等待中 | 执行中 | 失败 |
|---------|--------|--------|------|
| 📖 分析队列 | {analysis.get('queued', 0)} | {analysis.get('started', 0)} | {analysis.get('failed', 0)} |
| ✍️ Prompt队列 | {prompt.get('queued', 0)} | {prompt.get('started', 0)} | {prompt.get('failed', 0)} |
| 🖼️ 图片队列 | {image.get('queued', 0)} | {image.get('started', 0)} | {image.get('failed', 0)} |

---

**💡 提示:**
- 积压超过 {max_backlog} 个任务时，将拒绝新的分析请求
- 建议定期刷新查看实时状态
- 如积压过多，请等待任务处理完成
"""
        return dashboard

    

    def wait_analysis_and_generate_prompts(self) -> Tuple[str, str]:
        """等待分析完成并自动生成prompt，显示进度条，等待完成后返回第一个结果"""
        if not self.project_id:
            return "错误", "请先创建项目"
        
        import time
        max_wait = 60  # 最多等待60秒
        wait_interval = 2  # 每2秒检查一次
        
        # 等待分析完成
        for _ in range(max_wait // wait_interval):
            result = self.api.get_analysis_result(self.project_id)
            if result['success']:
                data = result['data']
                panels = data.get('panels', [])
                if len(panels) > 0:
                    # 分析完成，生成prompt
                    status, message = self.generate_prompts()
                    if status == "成功":
                        # 等待prompt生成完成
                        max_prompt_wait = 120  # 最多等待120秒
                        for _ in range(max_prompt_wait // wait_interval):
                            prompt_result = self.prompt_queue.get_prompts_status(self.project_id)
                            if prompt_result['success']:
                                prompt_data = prompt_result['data']
                                prompt_status = prompt_data.get('status', 'unknown')
                                progress = prompt_data.get('progress', 0)
                                
                                if prompt_status == 'completed':
                                    return "成功", f"Prompt生成完成！进度: 100%\n\n已生成 {prompt_data.get('panel_count', 0)} 个分镜的Prompt\n\n第一个分镜的Prompt已自动加载到③ Prompt编辑与生成"
                                elif prompt_status == 'failed':
                                    return "失败", f"Prompt生成失败: {prompt_data.get('message', '未知错误')}"
                            time.sleep(wait_interval)
                        return "失败", "Prompt生成超时，请手动刷新查看状态"
                    else:
                        return status, message
            time.sleep(wait_interval)
        
        return "失败", "分析超时，请手动生成Prompt"

    def generate_prompts(self) -> Tuple[str, str]:
        """生成Prompt（调用队列任务）"""
        if not self.project_id:
            return "错误", "请先创建项目"
        
        result = self.prompt_queue.generate_prompts(self.project_id)
        if result['success']:
            job_id = result['data'].get('job_id')
            return "成功", f"Prompt生成任务已启动\\n\\njob_id: {job_id}\\n\\n约需5秒，请稍后点击【刷新】查看状态..."
        else:
            return "失败", f"生成失败: {result['error']}"
    
    def _get_panel_image_path(self, panel_number: int) -> str:
        """获取分镜图片路径（根据prompts.json的final字段，查找对应的comfyui生成的图片）"""
        import traceback
        
        # 调试信息：记录函数调用（使用INFO级别以便在日志中看到）
        logger.info(f"[_get_panel_image_path] 开始获取图片路径: project_id={self.project_id!r}, panel_number={panel_number}")
        
        if not self.project_id:
            logger.warning(f"[_get_panel_image_path] project_id为空，返回空字符串")
            return ""
        
        from pathlib import Path
        
        # 防御性检查：确保project_id格式正确
        if not self.project_id or not self.project_id.strip():
            logger.warning(f"[_get_panel_image_path] project_id为空或无效: {self.project_id!r}")
            logger.debug(f"[_get_panel_image_path] 调用堆栈:\n{traceback.format_stack()[-5:-1]}")
            return ""
        
        # 防御性检查：确保project_id不是绝对路径
        if self.project_id.startswith('/') or '..' in self.project_id:
            logger.error(f"[_get_panel_image_path] ❌ project_id格式错误（可能是路径）: {self.project_id!r}")
            logger.error(f"[_get_panel_image_path] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
            return ""
        
        # 尝试多个可能的路径
        possible_paths = [
            Path("data/projects") / self.project_id,
            Path("../data/projects") / self.project_id,
            Path("../../data/projects") / self.project_id,
        ]
        
        # 安全地获取项目根目录
        try:
            project_root = _get_project_root()
            if project_root and project_root.exists() and project_root.is_dir():
                possible_paths.append(project_root / "data" / "projects" / self.project_id)
        except Exception as e:
            logger.warning(f"获取项目根目录失败: {e}")
        
        project_dir = None
        for path in possible_paths:
            try:
                resolved_path = path.resolve()
                # 防御性检查：确保不是项目根目录
                if resolved_path.exists() and resolved_path.is_dir():
                    # 检查是否是项目根目录（通过检查是否包含data/projects子目录）
                    if (resolved_path / "data" / "projects").exists():
                        # 这是项目根目录，跳过
                        continue
                    project_dir = resolved_path
                    break
            except Exception as e:
                logger.debug(f"检查路径失败: {path}, {e}")
                continue
        
        if project_dir is None:
            return ""
        
        # 防御性检查：确保project_dir不是项目根目录
        try:
            project_root = _get_project_root()
            if project_dir.resolve() == project_root.resolve():
                logger.warning(f"project_dir是项目根目录，跳过: {project_dir}")
                return ""
        except Exception:
            pass
        
        # 查找图片文件（优先查找assets/final目录）
        image_patterns = [
            project_dir / "assets" / "final" / f"panel_{panel_number}.png",
            project_dir / "assets" / "final" / f"panel_{panel_number}.jpg",
            project_dir / "panels" / f"panel_{panel_number}.png",
            project_dir / "panels" / f"panel_{panel_number}.jpg",
        ]
        
        for pattern in image_patterns:
            try:
                if pattern.exists():
                    resolved_path = pattern.resolve()
                    # 防御性检查：确保返回的路径不是目录
                    if resolved_path.is_dir():
                        logger.error(f"[_get_panel_image_path] ❌ 图片路径是目录而不是文件: {resolved_path}")
                        logger.error(f"[_get_panel_image_path] 模式: {pattern}")
                        logger.error(f"[_get_panel_image_path] 调用堆栈:\n{''.join(traceback.format_stack()[-5:-1])}")
                        continue
                    elif resolved_path.is_file():
                        image_path = str(resolved_path)
                        logger.info(f"[_get_panel_image_path] ✅ 找到图片文件: {image_path}")
                        return image_path
            except IsADirectoryError as e:
                logger.error(f"[_get_panel_image_path] ❌ [Errno 21] Is a directory 错误: {pattern}")
                logger.error(f"[_get_panel_image_path] 错误详情: {e}")
                logger.error(f"[_get_panel_image_path] 调用堆栈:\n{''.join(traceback.format_stack())}")
                continue
            except Exception as e:
                logger.debug(f"[_get_panel_image_path] 检查图片文件失败: {pattern}, {e}")
                continue
        
        logger.info(f"[_get_panel_image_path] 未找到图片文件，返回空字符串")
        # 确保返回空字符串而不是None（调用方会处理）
        return ""

    def get_prompts_status(self) -> str:
        """获取Prompt生成状态"""
        if not self.project_id:
            return "未创建项目"
        
        result = self.prompt_queue.get_prompts_status(self.project_id)
        if result['success']:
            status = result['data'].get('status', 'unknown')
            progress = result['data'].get('progress', 0)
            return f"状态: {status} | 进度: {progress}%"
        else:
            return f"查询失败: {result.get('error', 'unknown')}"
    

    # ==================== Prompt管理 ====================
    
    def load_panel_prompts(self, panel_number: int) -> Tuple[str, str, str, str, str, str, str, str]:
        """
        加载指定分镜的Prompt
        
        Returns:
            (image_path, panel_info, tags, original_prompt, template_prompt, final_prompt, prompt_status, var_mapping)
            注意：var_mapping 必须是字符串（Markdown格式），不能是字典
        """
        if not self.project_id or panel_number is None:
            return "", "未选择分镜", "", "", "", "", "未加载", "**当前分镜的变量值**: 暂无"
        
        result = self.prompt_queue.get_panel_prompts(self.project_id, panel_number)
        if not result['success']:
            return "", f"加载失败: {result.get('error', 'unknown')}", "", "", "", "", "加载失败", "**当前分镜的变量值**: 暂无"
        
        data = result['data']
        # API返回的数据结构：{prompts: [...], selected_prompt_id: "...", panel_description: "..."}
        prompts = data.get('prompts', [])
        panel_description = data.get('panel_description', '')
        
        # 更新当前分镜信息
        self.current_panel_number = panel_number
        
        # 提取信息
        panel_info = f"分镜 #{panel_number}: {panel_description[:50]}"
        tags = ""  # tags需要从分析结果中获取
        
        # 获取选中的prompt（如果有）
        selected_id = data.get('selected_prompt_id')
        self.current_prompt_id = selected_id  # 保存当前prompt ID
        selected_prompt = next((p for p in prompts if p.get('id') == selected_id), prompts[0] if prompts else None)
        
        if selected_prompt:
            style_template = selected_prompt.get('style_template', '')
            template = selected_prompt.get('template', '')
            final = selected_prompt.get('final', '')
            var_mapping_dict = selected_prompt.get('variables', {})
            # 格式化变量映射为Markdown字符串（确保始终是字符串）
            if var_mapping_dict and isinstance(var_mapping_dict, dict):
                var_mapping = "**当前分镜的变量值**:\n\n"
                for key, value in var_mapping_dict.items():
                    var_mapping += f"- **{key}**: {value}\n"
            else:
                var_mapping = "**当前分镜的变量值**: 暂无"
            prompt_status = f"已加载 (ID: {selected_prompt.get('id')})"
        else:
            original = template = final = ""
            var_mapping = "**当前分镜的变量值**: 暂无"
            prompt_status = "无Prompt"
        
        # 防御性检查：确保var_mapping始终是字符串
        if not isinstance(var_mapping, str):
            logger.error(f"[load_panel_prompts] ❌ var_mapping不是字符串: {type(var_mapping)}, 值: {var_mapping!r}")
            var_mapping = "**当前分镜的变量值**: 暂无"
        
        # 获取图片路径（根据prompts.json的final字段，查找对应的comfyui生成的图片）
        image_path = self._get_panel_image_path(panel_number)
        
        # 调试信息：记录获取到的image_path（使用INFO级别）
        logger.info(f"[load_panel_prompts] _get_panel_image_path返回: {image_path!r}, 类型: {type(image_path)}")
        
        # 立即检查：如果image_path是项目根目录，立即清空
        if image_path:
            try:
                from pathlib import Path
                path_obj = Path(image_path)
                project_root_path = _get_project_root().resolve()
                
                # 检查是否是项目根目录（字符串比较和路径比较）
                if str(image_path) == str(project_root_path) or (path_obj.exists() and path_obj.resolve() == project_root_path):
                    logger.error(f"[load_panel_prompts] ❌ 立即检查：image_path是项目根目录: {image_path}")
                    logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                    image_path = None
                elif path_obj.exists() and path_obj.is_dir():
                    logger.error(f"[load_panel_prompts] ❌ 立即检查：image_path是目录: {image_path}")
                    logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                    image_path = None
            except Exception as e:
                logger.warning(f"[load_panel_prompts] 立即检查失败: {e}")
        
        # 🆕 如果图片不存在且final存在，自动提交到ComfyUI生成
        if not image_path and final:
            try:
                logger.info(f"🔄 图片不存在，自动提交生成: project={self.project_id}, panel={panel_number}")
                result = self.api.generate_panel_image(
                    project_id=self.project_id,
                    panel_number=panel_number,
                    final_prompt=final
                )
                
                # 统一处理返回结果（不区分模式）
                if result.get('success') and result.get('status') == 'queued':
                    # 队列模式：等待生成完成
                    job_id = result.get('job_id')
                    logger.info(f"⏳ 图片生成任务已入队: job_id={job_id}")
                    # 轮询等待图片生成完成（暂时返回None，等待后续轮询）
                    # TODO: 实现_wait_for_image_generation函数
                    image_path = None  # 队列模式下，图片生成是异步的，需要后续轮询获取
                elif result.get('success') and result.get('status') == 'success':
                    # V2/降级模式：直接返回图片路径
                    image_path = result.get('image_path')
                    # 防御性检查：确保image_path不是项目根目录
                    if image_path:
                        try:
                            import traceback
                            from pathlib import Path
                            path_obj = Path(image_path)
                            # 如果是目录或项目根目录，清空image_path
                            if path_obj.is_dir():
                                logger.error(f"[load_panel_prompts] ❌ [Errno 21] API返回的image_path是目录: {image_path}")
                                logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                                logger.error(f"[load_panel_prompts] API响应: {result}")
                                logger.error(f"[load_panel_prompts] 调用堆栈:\n{''.join(traceback.format_stack()[-8:-1])}")
                                image_path = None
                            elif path_obj.resolve() == _get_project_root().resolve():
                                logger.error(f"[load_panel_prompts] ❌ API返回的image_path是项目根目录: {image_path}")
                                logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                                logger.error(f"[load_panel_prompts] API响应: {result}")
                                logger.error(f"[load_panel_prompts] 调用堆栈:\n{''.join(traceback.format_stack()[-8:-1])}")
                                image_path = None
                        except IsADirectoryError as e:
                            logger.error(f"[load_panel_prompts] ❌ [Errno 21] Is a directory 异常（API返回）: {image_path}")
                            logger.error(f"[load_panel_prompts] 错误详情: {e}")
                            logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                            logger.error(f"[load_panel_prompts] API响应: {result}")
                            logger.error(f"[load_panel_prompts] 完整调用堆栈:\n{''.join(traceback.format_stack())}")
                            image_path = None
                        except Exception as e:
                            logger.error(f"[load_panel_prompts] ❌ 检查API返回的image_path失败: {e}")
                            logger.error(f"[load_panel_prompts] image_path: {image_path!r}")
                            logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                            logger.error(f"[load_panel_prompts] 调用堆栈:\n{''.join(traceback.format_stack()[-8:-1])}")
                            image_path = None
                    logger.info(f"✅ 图片生成完成: {image_path}")
                else:
                    # 失败情况
                    error_msg = result.get('message', result.get('error', '未知错误'))
                    logger.warning(f"⚠️ 图片生成失败: {error_msg}")
            except Exception as e:
                logger.error(f"❌ 自动生成图片失败: {e}", exc_info=True)
                # 失败不影响其他功能，继续返回空图片路径
        
        # 防御性检查：确保image_path不是目录或项目根目录
        if image_path:
            try:
                import traceback
                from pathlib import Path
                path_obj = Path(image_path)
                
                # 如果是目录，返回None而不是目录路径
                if path_obj.is_dir():
                    logger.error(f"[load_panel_prompts] ❌ [Errno 21] image_path是目录而不是文件: {image_path}")
                    logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                    logger.error(f"[load_panel_prompts] 路径详情: exists={path_obj.exists()}, is_dir={path_obj.is_dir()}, is_file={path_obj.is_file()}")
                    logger.error(f"[load_panel_prompts] 调用堆栈:\n{''.join(traceback.format_stack()[-8:-1])}")
                    image_path = None
                # 如果是项目根目录，返回None
                elif path_obj.resolve() == _get_project_root().resolve():
                    logger.error(f"[load_panel_prompts] ❌ image_path是项目根目录: {image_path}")
                    logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                    logger.error(f"[load_panel_prompts] 项目根目录: {_get_project_root()}")
                    logger.error(f"[load_panel_prompts] 调用堆栈:\n{''.join(traceback.format_stack()[-8:-1])}")
                    image_path = None
            except IsADirectoryError as e:
                logger.error(f"[load_panel_prompts] ❌ [Errno 21] Is a directory 异常: {image_path}")
                logger.error(f"[load_panel_prompts] 错误详情: {e}")
                logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                logger.error(f"[load_panel_prompts] 完整调用堆栈:\n{''.join(traceback.format_stack())}")
                image_path = None
            except Exception as e:
                logger.error(f"[load_panel_prompts] ❌ 检查image_path失败: {e}")
                logger.error(f"[load_panel_prompts] image_path: {image_path!r}")
                logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                logger.error(f"[load_panel_prompts] 调用堆栈:\n{''.join(traceback.format_stack()[-8:-1])}")
                image_path = None
        
        # 最终防御性检查：确保返回的image_path不是项目根目录或空字符串
        if image_path:
            # 再次检查：确保不是项目根目录
            try:
                from pathlib import Path
                path_obj = Path(image_path)
                project_root_path = _get_project_root().resolve()
                
                # 检查是否是项目根目录（字符串比较和路径比较）
                if str(image_path) == str(project_root_path) or path_obj.resolve() == project_root_path:
                    logger.error(f"[load_panel_prompts] ❌ 最终检查：image_path是项目根目录，返回None: {image_path}")
                    logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                    image_path = None
                elif path_obj.is_dir():
                    logger.error(f"[load_panel_prompts] ❌ 最终检查：image_path是目录，返回None: {image_path}")
                    logger.error(f"[load_panel_prompts] project_id: {self.project_id!r}, panel_number: {panel_number}")
                    image_path = None
            except Exception as e:
                logger.warning(f"[load_panel_prompts] 最终检查失败: {e}，但继续返回")
        elif image_path == "":
            # 空字符串转换为None
            image_path = None
        
        # 最终防御性检查：确保var_mapping是字符串
        if not isinstance(var_mapping, str):
            logger.error(f"[load_panel_prompts] ❌ 最终检查：var_mapping不是字符串: {type(var_mapping)}, 值: {var_mapping!r}")
            var_mapping = "**当前分镜的变量值**: 暂无"
        
        # 记录返回值（用于调试，使用INFO级别）
        logger.info(f"[load_panel_prompts] 返回 image_path: {image_path!r}, panel_number: {panel_number}")
        logger.info(f"[load_panel_prompts] var_mapping类型: {type(var_mapping)}, 长度: {len(var_mapping) if isinstance(var_mapping, str) else 'N/A'}")
        if image_path:
            logger.info(f"[load_panel_prompts] image_path类型: {type(image_path)}, 值: {image_path!r}")
        
        # 确保返回8个值（不是9个）
        return image_path if image_path else None, panel_info, tags, original, template, final, prompt_status, var_mapping
    
    def load_next_panel(self) -> Tuple[str, str, str, str, str, str, str, str, bool, bool]:
        """加载下一个分镜，返回按钮状态"""
        if not self.project_id or self.current_panel_number is None:
            return "", "未选择分镜", "", "", "", "", "未加载", "**当前分镜的变量值**: 暂无", False, False
        
        next_number = (self.current_panel_number or 0) + 1
        total_panels = self.get_total_panels_count()
        
        # 加载分镜数据
        image_path, panel_info, tags, original, template, final, prompt_status, var_mapping = self.load_panel_prompts(next_number)
        
        # 防御性检查：确保var_mapping是字符串
        if not isinstance(var_mapping, str):
            logger.error(f"[load_next_panel] ❌ var_mapping不是字符串: {type(var_mapping)}, 值: {var_mapping!r}")
            var_mapping = "**当前分镜的变量值**: 暂无"
        
        # 判断按钮状态：第一张禁用上一张，最后一张禁用下一张
        is_first = (next_number == 1)
        is_last = (next_number >= total_panels) if total_panels > 0 else False
        
        return image_path if image_path else None, panel_info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last
    
    def load_prev_panel(self) -> Tuple[str, str, str, str, str, str, str, str, bool, bool]:
        """加载上一个分镜，返回按钮状态"""
        if not self.project_id or self.current_panel_number is None:
            return "", "未选择分镜", "", "", "", "", "未加载", "**当前分镜的变量值**: 暂无", False, False
        
        prev_number = max(1, (self.current_panel_number or 1) - 1)
        total_panels = self.get_total_panels_count()
        
        # 加载分镜数据
        image_path, panel_info, tags, original, template, final, prompt_status, var_mapping = self.load_panel_prompts(prev_number)
        
        # 防御性检查：确保var_mapping是字符串
        if not isinstance(var_mapping, str):
            logger.error(f"[load_prev_panel] ❌ var_mapping不是字符串: {type(var_mapping)}, 值: {var_mapping!r}")
            var_mapping = "**当前分镜的变量值**: 暂无"
        
        # 判断按钮状态：第一张禁用上一张，最后一张禁用下一张
        is_first = (prev_number == 1)
        is_last = (prev_number >= total_panels) if total_panels > 0 else False
        
        return image_path if image_path else None, panel_info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last
    
    # ==================== 审核会话管理 ====================
    
    def load_first_panel(self) -> Tuple[str, str, str, str, str, str, str, str, bool, bool]:
        """加载第一个分镜（用于创建会话后自动加载），返回按钮状态"""
        total_panels = self.get_total_panels_count()
        image_path, panel_info, tags, original, template, final, prompt_status, var_mapping = self.load_panel_prompts(1)
        
        # 防御性检查：确保var_mapping是字符串
        if not isinstance(var_mapping, str):
            logger.error(f"[load_first_panel] ❌ var_mapping不是字符串: {type(var_mapping)}, 值: {var_mapping!r}")
            var_mapping = "**当前分镜的变量值**: 暂无"
        
        # 第一张：禁用上一张，如果只有一张则禁用下一张
        is_first = True
        is_last = (total_panels <= 1) if total_panels > 0 else False
        
        return image_path if image_path else None, panel_info, tags, original, template, final, prompt_status, var_mapping, is_first, is_last

    def create_session(self, project_id: str) -> Tuple[str, str]:
        """
        创建审核会话
        
        Args:
            project_id: 项目ID（从UI组件获取，需要清理）
        """
        # 修复：清理project_id，移除可能的前缀和换行符
        if project_id:
            # 移除"项目已创建\\nID: "前缀
            project_id = project_id.replace("项目已创建\\nID: ", "").replace("项目已创建\\\\nID: ", "")
            # 移除"成功: 项目已创建\\nID: "前缀
            project_id = project_id.replace("成功: 项目已创建\\nID: ", "").replace("成功: 项目已创建\\\\nID: ", "")
            # 移除所有换行符和空白
            project_id = project_id.strip().replace("\\n", "").replace("\\\\n", "")
            # 更新内部project_id
            if project_id:
                self.project_id = project_id
        
        if not self.project_id:
            return "错误", "请先创建项目"
        
        result = self.api.create_session(self.project_id)
        if result['success']:
            self.session_id = result['data'].get('session_id')
            return "成功", f"会话已创建\\nID: {self.session_id}"
        else:
            return "失败", f"创建失败: {result['error']}"
    
    def get_next_panel(self) -> Dict:
        """获取下一个分镜"""
        if not self.project_id or not self.session_id:
            return {"error": "请先创建会话"}
        
        result = self.api.get_next_panel(
            self.project_id,
            self.session_id,
            self.current_panel_number
        )
        
        if result['success']:
            panel = result['data'].get('panel', {})
            self.current_panel_id = panel.get('panel_id')
            self.current_panel_number = panel.get('order')
            self.current_panel_data = panel
            return panel
        else:
            return {"error": result.get('error', 'unknown')}
    
    def get_prev_panel(self) -> Dict:
        """获取上一个分镜"""
        if not self.project_id or not self.session_id or not self.current_panel_number:
            return {"error": "请先创建会话并加载分镜"}
        
        result = self.api.get_prev_panel(
            self.project_id,
            self.session_id,
            self.current_panel_number
        )
        
        if result['success']:
            panel = result['data'].get('panel', {})
            self.current_panel_id = panel.get('panel_id')
            self.current_panel_number = panel.get('order')
            self.current_panel_data = panel
            return panel
        else:
            return {"error": result.get('error', 'unknown')}
    
    def get_thumbnails(self, limit: int = 20) -> List[Dict]:
        """获取缩略图列表"""
        if not self.project_id:
            return []
        
        result = self.api.get_thumbnails(self.project_id, limit)
        if result['success']:
            self.thumbnails_data = result['data'].get('thumbnails', [])
            return self.thumbnails_data
        else:
            return []
    
    # ==================== Prompt操作 ====================
    
    def regenerate_prompt(
        self,
        panel_number: Optional[int] = None,
        mode: str = "manual"
    ) -> Tuple[str, str]:
        """
        重新生成Prompt（支持AI模式和手动模式）
        
        Args:
            panel_number: 分镜编号（None则使用当前分镜）
            mode: 生成模式 - "manual"(手动) 或 "ai"(AI异步生成)
        """
        if not self.project_id:
            return "错误", "请先创建项目"
        
        if panel_number is None:
            panel_number = self.current_panel_number
        
        if panel_number is None:
            return "错误", "请先选择分镜"
        
        # 获取当前分镜的Prompt
        result = self.prompt_queue.get_panel_prompts(self.project_id, panel_number)
        if not result['success']:
            return "失败", f"加载Prompt失败: {result.get('error', 'unknown')}"
        
        prompts = result['data'].get('prompts', [])
        if not prompts:
            return "失败", "该分镜没有Prompt"
        
        current_prompt = prompts[0]  # 使用第一个Prompt
        
        if mode == "ai":
            # AI模式：调用后端API异步生成
            try:
                import requests
                from .config import API_BASE
                
                response = requests.post(
                    f"{API_BASE}/api/projects/{self.project_id}/panels/{panel_number}/regenerate-prompt",
                    json={"mode": "ai"}
                )
                response.raise_for_status()
                result_data = response.json()
                
                job_id = result_data.get('job_id')
                return "成功", f"AI生成任务已启动\\n\\njob_id: {job_id}\\n\\n请稍后刷新查看结果..."
            except Exception as e:
                logger.error(f"AI生成失败: {e}")
                return "失败", f"AI生成失败: {str(e)}"
        else:
            # 手动模式：使用PromptManager重新生成
            style_template = current_prompt.get('style_template', '')
            template_prompt = current_prompt.get('template', '')
            
            # 这里可以添加手动重新生成的逻辑
            # 目前只是返回成功消息
            return "成功", "手动模式：请在前端编辑Prompt"
    
    def save_prompt(
        self,
        panel_number: Optional[int],
        style_template: str,
        template: str,
        final: str
    ) -> Tuple[str, str]:
        """保存Prompt"""
        if not self.project_id:
            return "错误", "请先创建项目"
        
        if panel_number is None:
            panel_number = self.current_panel_number
        
        if panel_number is None:
            return "错误", "请先选择分镜"
        
        try:
            import requests
            from .config import API_BASE
            
            response = requests.post(
                f"{API_BASE}/api/projects/{self.project_id}/panels/{panel_number}/prompts",
                json={
                    "style_template": style_template,
                    "template": template,
                    "final": final
                }
            )
            response.raise_for_status()
            return "成功", "Prompt已保存"
        except Exception as e:
            logger.error(f"保存Prompt失败: {e}")
            return "失败", f"保存失败: {str(e)}"
    
    def approve_panel(self) -> Tuple[str, str]:
        """审核通过当前分镜"""
        if not self.project_id or not self.current_panel_id:
            return "错误", "请先加载分镜"
        
        try:
            import requests
            from .config import API_BASE
            
            response = requests.post(
                f"{API_BASE}/api/projects/{self.project_id}/panels/{self.current_panel_id}/approve",
                json={
                    "project_id": self.project_id,
                }
            )
            response.raise_for_status()
            return "成功", "分镜已审核通过"
        except Exception as e:
            logger.error(f"审核失败: {e}")
            return "失败", f"审核失败: {str(e)}"
    
    def reject_panel(self, reason: str = "") -> Tuple[str, str]:
        """审核拒绝当前分镜"""
        if not self.project_id or not self.current_panel_id:
            return "错误", "请先加载分镜"
        
        try:
            import requests
            from .config import API_BASE
            
            response = requests.post(
                f"{API_BASE}/api/projects/{self.project_id}/panels/{self.current_panel_id}/reject",
                json={
                    "project_id": self.project_id,
                    "reason": reason
                }
            )
            response.raise_for_status()
            return "成功", "分镜已拒绝"
        except Exception as e:
            logger.error(f"拒绝失败: {e}")
            return "失败", f"拒绝失败: {str(e)}"

    def get_statistics(self) -> Tuple[str, str]:
        """获取统计信息（用于刷新按钮）"""
        if not self.project_id:
            return "未创建项目", "未创建项目"
        
        # 使用新的统计API
        result = self.api.get_statistics(self.project_id)
        if result['success']:
            data = result.get('data', {})
            total_panels = data.get('total_panels', 0)
            pending = data.get('pending', 0)
            approved = data.get('approved', 0)
            rejected = data.get('rejected', 0)
            
            # 获取元素统计（从分析结果）
            element_stats = self.get_element_stats()
            
            # 组合统计信息
            stats_text = f"{element_stats}\\n\\n📊 审核统计:\\n"
            stats_text += f"总分镜: {total_panels} | 待审核: {pending} | 已批准: {approved} | 已拒绝: {rejected}"
            
            # 获取Prompt状态
            prompt_status = self.get_prompts_status()
            
            return stats_text, prompt_status
        else:
            error_msg = result.get('error', '获取失败')
            return f"获取失败: {error_msg}", "获取失败"
    def execute_action(self, session_id: str, panel_id: str, action_type: str, target_tag: str = None) -> Tuple[str, str]:
        """执行审核动作"""
        result = self.api.execute_action(session_id, panel_id, action_type, target_tag)
        if result['success']:
            return "成功", "动作已执行"
        else:
            return "失败", result.get('error', '未知错误')
    
    def get_versions(self) -> str:
        """获取版本信息"""
        return "Gradio审核系统 v2.2 (Prompt队列增强版)"
    
    def regenerate_image(self, panel_id: str) -> Tuple[str, str]:
        """重新生成图片（暂未实现）"""
        return "提示", "图片重新生成功能待实现"
    
    def save_prompt_modification(self, final_prompt: str) -> Tuple[str, str]:
        """
        保存Prompt修改（修复版 - 使用正确的API）
        
        Args:
            final_prompt: 最终prompt内容（从final_prompt文本框获取）
        
        Returns:
            (状态, 消息)
        """
        if not self.project_id:
            return "错误", "请先创建项目"
        
        if self.current_panel_number is None:
            return "错误", "请先选择分镜"
        
        if self.current_prompt_id is None:
            # 如果没有current_prompt_id，尝试获取第一个prompt
            result = self.prompt_queue.get_panel_prompts(self.project_id, self.current_panel_number)
            if result['success']:
                prompts = result['data'].get('prompts', [])
                if prompts:
                    self.current_prompt_id = prompts[0].get('id')
                else:
                    return "错误", "该分镜没有Prompt"
            else:
                return "错误", f"加载Prompt失败: {result.get('error', 'unknown')}"
        
        try:
            import requests
            from .config import API_BASE
            
            # 使用正确的API路径和方法
            response = requests.put(
                f"{API_BASE}/api/projects/{self.project_id}/panel/{self.current_panel_number}/prompts",
                json={
                    "prompt_id": self.current_prompt_id,
                    "final": final_prompt
                }
            )
            response.raise_for_status()
            return "成功", "Prompt已保存"
        except Exception as e:
            logger.error(f"保存Prompt失败: {e}")
            return "失败", f"保存失败: {str(e)}"


