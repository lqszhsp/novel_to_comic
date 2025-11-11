"""配置加载器"""
import yaml
from pathlib import Path
from typing import Any, Dict
import os

class ConfigLoader:
    _instance = None
    _config = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        if self._config is None:
            self.load_config()
    
    def load_config(self, config_path: str = 'config/settings.yaml') -> None:
        config_file = Path(config_path)
        if not config_file.exists():
            self._config = {}
            return
        with open(config_file, 'r', encoding='utf-8') as f:
            self._config = yaml.safe_load(f) or {}
        self._apply_env_overrides()
    
    def _apply_env_overrides(self):
        if os.getenv('COMFYUI_URL'):
            self._config.setdefault('comfyui', {})['url'] = os.getenv('COMFYUI_URL')
        if os.getenv('LLM_API_KEY'):
            self._config.setdefault('llm', {})['api_key'] = os.getenv('LLM_API_KEY')
    
    def get(self, key: str, default: Any = None) -> Any:
        keys = key.split('.')
        value = self._config
        for k in keys:
            if isinstance(value, dict):
                value = value.get(k)
            else:
                return default
            if value is None:
                return default
        return value
    
    @property
    def config(self) -> Dict:
        return self._config or {}

config = ConfigLoader()
