"""工具模块"""

import logging
import sys
from pathlib import Path
from logging.handlers import RotatingFileHandler

from .config_loader import config, ConfigLoader
from .file_lock import FileLock, file_lock

_loggers = {}


def get_logger(name="app"):
    if name in _loggers:
        return _loggers[name]
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        formatter = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
        )
        log_file = Path("logs/app.log")
        log_file.parent.mkdir(parents=True, exist_ok=True)
        fh = RotatingFileHandler(
            str(log_file), maxBytes=10485760, backupCount=5, encoding="utf-8"
        )
        fh.setFormatter(formatter)
        logger.addHandler(fh)
        ch = logging.StreamHandler(sys.stdout)
        ch.setFormatter(formatter)
        logger.addHandler(ch)
    _loggers[name] = logger
    return logger


__all__ = ["get_logger", "config", "ConfigLoader", "FileLock", "file_lock"]
