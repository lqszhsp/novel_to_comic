# -*- coding: utf-8 -*-
"""
前端配置文件
支持从统一config/settings.yaml读取配置，也支持环境变量覆盖
"""
import os
import sys
from pathlib import Path

# 添加backend路径以便导入ConfigLoader
backend_path = Path(__file__).parent.parent.parent / "backend"
sys.path.insert(0, str(backend_path))

try:
    from utils.config_loader import ConfigLoader
    
    # 使用统一的配置加载器
    _config_loader = ConfigLoader()
    
    # 从统一config读取后端端口和主机
    _server_host = _config_loader.get('server.host', '0.0.0.0')
    _server_port = _config_loader.get('server.port', 8081)
    
    # 如果host是0.0.0.0，前端应该使用localhost
    _api_host = 'localhost' if _server_host == '0.0.0.0' else _server_host
    
    # 构建API_BASE（支持环境变量覆盖）
    # API基础地址
    API_BASE = os.getenv("API_BASE", f"http://{_api_host}:{_server_port}")
    
    # 从统一config读取OLLAMA配置（支持环境变量覆盖）
    _ollama_base = _config_loader.get('ollama.base_url', 'http://localhost:11434')
    # Ollama服务器地址
    OLLAMA_BASE = os.getenv("OLLAMA_BASE", _ollama_base)
    
except Exception as e:
    # 如果无法加载统一config，使用默认值
    import warnings
    warnings.warn(f"无法加载统一配置文件，使用默认配置: {e}")
    # API基础地址（默认值）
    API_BASE = os.getenv("API_BASE", "http://localhost:8081")
    # Ollama服务器地址（默认值）
    OLLAMA_BASE = os.getenv("OLLAMA_BASE", "http://localhost:11434")

# ============================================
# Prompt默认值配置
# ============================================

# 默认固定风格Prompt（所有分镜共享）
DEFAULT_STYLE_TEMPLATE = "masterpiece, best quality, ultra detailed, cinematic lighting, sharp focus"

# 默认模板Prompt（使用变量占位符）
DEFAULT_TEMPLATE = "{{char}} wearing {{cloth}} holding {{item}} standing in {{scene}}, {{action}}, {{expression}}"

# 默认负向Prompt
DEFAULT_NEGATIVE = "blurry, deformed, extra limbs, ugly, poorly drawn"

# ============================================
# 高级参数默认值
# ============================================
DEFAULT_ADVANCED_PARAMS = {
    # 风格模型
    "style_model": "flux-realism-lora",
    # 光照方案
    "lighting": "自动匹配",
    # 镜头视角
    "camera_angle": "自动",
    # 构图规则
    "composition": "三分法",
    # 质量增强
    "quality_boost": "开启",
    # 随机种子（-1表示随机）
    "seed": -1,
    # 负向提示词
    "negative_prompt": DEFAULT_NEGATIVE,
    # IP-Adapter权重（0-1）
    "ip_adapter_weight": 0.8,
    # OpenPose权重（0-1）
    "openpose_weight": 0.6,
    # Depth权重（0-1）
    "depth_weight": 0.4,
    # 参考图强度（0.1-0.9）
    "ref_strength": 0.7,
    # 分辨率
    "resolution": "1024x1536（竖图）"
}

# ============================================
# UI选项列表
# ============================================

# 风格模型选项
STYLE_MODELS = ["flux-realism-lora", "anime-style", "painting-style", "watercolor"]

# 光照选项
LIGHTING_OPTIONS = ["晨光", "黄昏", "室内灯", "阴天", "夜间", "自动匹配"]

# 镜头视角选项
CAMERA_OPTIONS = ["正面", "侧面", "俯视", "广角", "特写", "自动"]

# 构图规则选项
COMPOSITION_OPTIONS = ["三分法", "居中", "对称", "引导线"]

# 质量选项
QUALITY_OPTIONS = ["开启", "关闭"]

# 分辨率选项
RESOLUTION_OPTIONS = ["1024x1536（竖图）", "1344x768（横图）", "自定义"]

# ============================================
# 自定义CSS样式
# ============================================
CUSTOM_CSS = """
.gradio-container {
    font-family: 'Microsoft YaHei', Arial, sans-serif;
}
.panel-info {
    background: #f5f5f5;
    padding: 10px;
    border-radius: 5px;
}
.stat-card {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    color: white;
    padding: 15px;
    border-radius: 10px;
    margin: 5px;
}
"""
