# -*- coding: utf-8 -*-
"""
文件工具函数
处理文件上传、读取、解析等功能

版本: v1.0
创建时间: 2025-11-15
"""
import json
import os
import logging
from typing import Tuple, Optional

logger = logging.getLogger(__name__)

# 文件大小限制（字节）
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
MAX_TEXT_LENGTH = 1_000_000  # 100万字符
MIN_TEXT_LENGTH = 10  # 最少10个字符
DISPLAY_TEXT_LENGTH = 10_000  # 文本框显示限制：1万字符


def read_uploaded_file(file_path: Optional[str]) -> Tuple[bool, str, str]:
    """
    读取上传文件内容
    
    Args:
        file_path: Gradio File组件返回的文件路径（可能是None或字符串）
        
    Returns:
        Tuple[是否成功, 文件内容或错误消息, 来源标记]
    """
    if file_path is None:
        return False, "", "无文件"
    
    # Gradio File组件可能返回字符串路径或文件对象
    if isinstance(file_path, str):
        actual_path = file_path
    elif hasattr(file_path, 'name'):
        actual_path = file_path.name
    else:
        return False, "文件路径格式错误", "错误"
    
    # 检查文件是否存在
    if not os.path.exists(actual_path):
        return False, f"文件不存在: {actual_path}", "错误"
    
    try:
        # 检查文件大小
        file_size = os.path.getsize(actual_path)
        if file_size > MAX_FILE_SIZE:
            return False, f"文件过大（{file_size / 1024 / 1024:.2f}MB），请限制在10MB以内", "错误"
        
        # 检查文件扩展名
        file_ext = os.path.splitext(actual_path)[1].lower()
        
        # 读取文件内容
        if file_ext == '.json':
            return _read_json_file(actual_path)
        elif file_ext == '.txt':
            return _read_txt_file(actual_path)
        else:
            return False, f"不支持的文件格式: {file_ext}，仅支持 .txt 或 .json", "错误"
            
    except Exception as e:
        logger.error(f"读取文件失败: {e}")
        return False, f"文件读取失败: {str(e)}", "错误"


def _read_txt_file(file_path: str) -> Tuple[bool, str, str]:
    """读取TXT文件"""
    try:
        # 尝试多种编码
        encodings = ['utf-8', 'gbk', 'gb2312', 'latin-1']
        content = None
        
        for encoding in encodings:
            try:
                with open(file_path, 'r', encoding=encoding) as f:
                    content = f.read()
                break
            except UnicodeDecodeError:
                continue
        
        if content is None:
            return False, "文件编码无法识别，请使用UTF-8编码", "错误"
        
        # 检查文本长度
        if len(content) > MAX_TEXT_LENGTH:
            return False, f"文本过长（{len(content)}字符），请限制在{MAX_TEXT_LENGTH}字符以内", "错误"
        
        if len(content.strip()) < MIN_TEXT_LENGTH:
            return False, f"文本太短（{len(content.strip())}字符），请至少输入{MIN_TEXT_LENGTH}个字符", "错误"
        
        return True, content, "上传文件"
        
    except Exception as e:
        logger.error(f"读取TXT文件失败: {e}")
        return False, f"读取文件失败: {str(e)}", "错误"


def _read_json_file(file_path: str) -> Tuple[bool, str, str]:
    """读取JSON文件并提取文本内容"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        # 尝试从常见字段提取文本
        text_fields = ['novel_text', 'content', 'text', 'text_content', 'story']
        content = None
        
        for field in text_fields:
            if field in data and isinstance(data[field], str):
                content = data[field]
                break
        
        # 如果没有找到文本字段，尝试将整个JSON转换为字符串
        if content is None:
            # 如果是简单的字符串值
            if isinstance(data, str):
                content = data
            else:
                return False, "JSON文件中未找到文本字段（novel_text/content/text等）", "错误"
        
        # 检查文本长度
        if len(content) > MAX_TEXT_LENGTH:
            return False, f"文本过长（{len(content)}字符），请限制在{MAX_TEXT_LENGTH}字符以内", "错误"
        
        if len(content.strip()) < MIN_TEXT_LENGTH:
            return False, f"文本太短（{len(content.strip())}字符），请至少输入{MIN_TEXT_LENGTH}个字符", "错误"
        
        return True, content, "上传文件（JSON）"
        
    except json.JSONDecodeError as e:
        return False, f"JSON格式错误: {str(e)}", "错误"
    except Exception as e:
        logger.error(f"读取JSON文件失败: {e}")
        return False, f"读取文件失败: {str(e)}", "错误"


def truncate_text_for_display(text: str, max_length: int = DISPLAY_TEXT_LENGTH) -> str:
    """
    截取文本用于显示（保留完整内容用于提交）
    
    Args:
        text: 完整文本
        max_length: 最大显示长度
        
    Returns:
        截取后的文本（如果超过长度，会添加提示）
    """
    if len(text) <= max_length:
        return text
    
    truncated = text[:max_length]
    return f"{truncated}\\n\\n... [文本已截取显示，完整内容：{len(text)}字符，提交时将使用完整内容] ..."


def validate_text_content(text: str) -> Tuple[bool, str]:
    """
    验证文本内容
    
    Args:
        text: 文本内容
        
    Returns:
        Tuple[是否有效, 错误消息]
    """
    if not text:
        return False, "文本内容为空"
    
    text_stripped = text.strip()
    
    if len(text_stripped) < MIN_TEXT_LENGTH:
        return False, f"文本太短（{len(text_stripped)}字符），请至少输入{MIN_TEXT_LENGTH}个字符"
    
    if len(text_stripped) > MAX_TEXT_LENGTH:
        return False, f"文本过长（{len(text_stripped)}字符），请限制在{MAX_TEXT_LENGTH}字符以内"
    
    return True, ""

