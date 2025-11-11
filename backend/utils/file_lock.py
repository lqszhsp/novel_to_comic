"""文件锁工具"""
import fcntl
import time
from pathlib import Path
from typing import Optional

class FileLock:
    def __init__(self, file_path: str, timeout: int = 10):
        self.file_path = Path(file_path)
        self.timeout = timeout
        self.lock_file = None
    
    def __enter__(self):
        self.acquire()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.release()
        return False
    
    def acquire(self):
        lock_path = self.file_path.with_suffix(self.file_path.suffix + '.lock')
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_file = open(lock_path, 'w')
        start_time = time.time()
        while True:
            try:
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except IOError:
                if time.time() - start_time >= self.timeout:
                    raise TimeoutError(f'Could not acquire lock on {self.file_path}')
                time.sleep(0.1)
    
    def release(self):
        if self.lock_file:
            try:
                fcntl.flock(self.lock_file.fileno(), fcntl.LOCK_UN)
                self.lock_file.close()
            except Exception:
                pass
            self.lock_file = None

def file_lock(file_path: str, timeout: int = 10):
    return FileLock(file_path, timeout)
