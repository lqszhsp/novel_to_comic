"""
配置加载器（v2.0 - 支持自动查找配置文件）

功能：
- 单例模式，全局共享配置
- 支持自动查找配置文件
- 支持环境变量覆盖
- 支持点号分隔的嵌套键访问
"""
import yaml
from pathlib import Path
from typing import Any, Dict
import os

class ConfigLoader:
    """
    配置加载器类（单例模式）
    
    使用示例：
        config = ConfigLoader()
        value = config.get('llm.api_key')
        port = config.get('server.port', 8080)  # 带默认值
    """
    _instance = None
    _config = None
    
    def __new__(cls):
        """单例模式实现"""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        """初始化配置加载器"""
        if self._config is None:
            self.load_config()
    
    def _find_config_file(self, config_path: str = 'config/settings.yaml') -> Path:
        """
        查找配置文件（支持相对路径和绝对路径）
        
        查找顺序：
        1. 如果config_path是绝对路径，直接使用
        2. 从当前工作目录查找
        3. 从项目根目录查找（从当前文件位置推断）
        4. 从backend目录向上查找
        
        Args:
            config_path: 配置文件路径（相对或绝对）
            
        Returns:
            找到的配置文件路径
        """
        config_file = Path(config_path)
        
        # 如果是绝对路径且存在，直接返回
        if config_file.is_absolute() and config_file.exists() and config_file.is_file():
            return config_file
        
        # 从当前工作目录查找
        if config_file.exists() and config_file.is_file():
            return config_file
        
        # 从项目根目录查找（从当前文件位置推断）
        # 从 backend/utils/config_loader.py 向上两级到项目根目录
        backend_dir = Path(__file__).parent.parent.parent  # backend目录
        project_root = backend_dir.parent  # 项目根目录
        project_config = project_root / config_path
        if project_config.exists() and project_config.is_file():
            return project_config
        
        # 从backend目录向上查找（假设在backend/utils/config_loader.py中调用）
        backend_dir = Path(__file__).parent.parent.parent  # backend目录
        project_root_from_backend = backend_dir.parent  # 项目根目录
        backend_config = project_root_from_backend / config_path
        if backend_config.exists() and backend_config.is_file():
            return backend_config
        
        # 如果都找不到，返回原始路径（让调用者处理）
        return config_file
    
    def load_config(self, config_path: str = 'config/settings.yaml') -> None:
        """
        加载配置文件
        
        Args:
            config_path: 配置文件路径（相对或绝对）
        """
        config_file = self._find_config_file(config_path)
        
        # 修复：检查是否是文件，而不是目录
        if not config_file.exists() or not config_file.is_file():
            # 如果找不到配置文件或路径是目录，使用空配置
            if config_file.exists() and config_file.is_dir():
                import warnings
                warnings.warn(f"配置路径是目录而不是文件: {config_file}，使用空配置")
            self._config = {}
            return
        
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                self._config = yaml.safe_load(f) or {}
        except (OSError, IOError) as e:
            # 如果打开文件失败（比如是目录），使用空配置
            import warnings
            warnings.warn(f"无法读取配置文件 {config_file}: {e}，使用空配置")
            self._config = {}
        
        # 应用环境变量覆盖
        self._apply_env_overrides()
    
    def _apply_env_overrides(self):
        """
        应用环境变量覆盖配置
        
        支持的环境变量：
        - COMFYUI_URL: 覆盖ComfyUI服务器地址
        - LLM_API_KEY: 覆盖LLM API密钥
        - OLLAMA_BASE_URL: 覆盖Ollama服务器地址
        - OLLAMA_MODEL: 覆盖Ollama模型名称
        """
        # ComfyUI URL覆盖
        if os.getenv('COMFYUI_URL'):
            self._config.setdefault('comfyui', {})['url'] = os.getenv('COMFYUI_URL')
        
        # LLM API密钥覆盖
        if os.getenv('LLM_API_KEY'):
            self._config.setdefault('llm', {})['api_key'] = os.getenv('LLM_API_KEY')
        
        # Ollama服务器地址覆盖
        if os.getenv('OLLAMA_BASE_URL'):
            self._config.setdefault('ollama', {})['base_url'] = os.getenv('OLLAMA_BASE_URL')
        
        # Ollama模型名称覆盖
        if os.getenv('OLLAMA_MODEL'):
            self._config.setdefault('ollama', {})['model'] = os.getenv('OLLAMA_MODEL')
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        获取配置值（支持点号分隔的嵌套键）
        
        示例：
            config.get('llm.api_key')  # 获取 llm.api_key
            config.get('server.port', 8080)  # 获取 server.port，如果不存在返回8080
        
        Args:
            key: 配置键（如 'llm_manager.modules.quick_identify.provider'）
            default: 默认值（如果配置不存在）
        
        Returns:
            配置值，如果不存在或为空字符串，返回default
        """
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
            if value is None:
                return default
        # 处理空字符串：如果值是空字符串，返回默认值
        if isinstance(value, str) and not value.strip():
            return default
        return value
    
    @property
    def config(self) -> Dict:
        """
        获取完整配置字典
        
        Returns:
            完整的配置字典
        """
        return self._config or {}

# 创建全局配置实例（单例）
config = ConfigLoader()
