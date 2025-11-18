"""
小说转漫画系统 - 主应用程序
FastAPI服务器入口
"""
import sys
import os
from pathlib import Path

# ========== 虚拟环境检查 ==========
def check_virtual_environment():
	"""检查是否在虚拟环境中运行"""
	is_in_venv = False
	warning_messages = []
	
	# 方法1: 检查 VIRTUAL_ENV 环境变量
	virtual_env = os.environ.get('VIRTUAL_ENV')
	if virtual_env:
		is_in_venv = True
		return True, None
	
	# 方法2: 检查 sys.prefix 是否包含 venv 路径
	prefix = sys.prefix
	executable = sys.executable
	
	# 检查是否是系统Python（通常在 /usr, /usr/local, /opt 等）
	system_paths = ['/usr', '/usr/local', '/opt', '/Library', '/System']
	is_system_python = any(prefix.startswith(sp) for sp in system_paths)
	
	# 检查是否在项目目录的venv中
	try:
		project_root = Path(__file__).parent.absolute()
	except NameError:
		project_root = Path.cwd()
	venv_path = project_root / 'venv'
	
	if str(executable).startswith(str(venv_path)):
		is_in_venv = True
		return True, None
	
	# 检查 sys.prefix 是否在项目venv目录下
	if str(prefix).startswith(str(venv_path)):
		is_in_venv = True
		return True, None
	
	# 如果都不满足，说明不在虚拟环境中
	if not is_in_venv:
		warning_msg = f"""
{'=' * 70}
⚠️  警告: 程序未在虚拟环境中运行！
{'=' * 70}

当前Python环境信息:
  - Python可执行文件: {executable}
  - Python前缀路径: {prefix}
  - 项目根目录: {project_root}
  - 虚拟环境路径: {venv_path}

建议:
  1. 使用虚拟环境启动程序:
     source venv/bin/activate
     python main.py
  
  2. 或直接使用虚拟环境的Python:
     ./venv/bin/python main.py
  
  3. 或使用启动脚本:
     ./start.sh

注意: 在系统Python环境中运行可能导致依赖冲突或缺少必要的包！
{'=' * 70}
"""
		return False, warning_msg
	
	return True, None

# 在导入其他模块之前检查虚拟环境
_is_in_venv, _warning = check_virtual_environment()
if not _is_in_venv:
	print(_warning, file=sys.stderr)
	# 可以选择是否退出程序（这里只警告，不退出，允许继续运行）
	# sys.exit(1)

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.utils import get_logger
from backend.utils import config
from backend.api import routes
from backend.api import routes_generation
from backend.api.audit import router as audit_router
from backend.api import routes_prompt
from backend.api import routes_status
from backend.api.audit.routes_extended import router as audit_extended_router
from backend.core.asset_generator_v2 import AssetGeneratorV2

logger = get_logger(__name__)

# 如果不在虚拟环境中，记录警告日志
if not _is_in_venv:
	logger.warning("⚠️ 程序未在虚拟环境中运行，可能导致依赖问题！")

# 创建FastAPI应用
app = FastAPI(
	title="小说转漫画系统",
	description="基于Flux模型和ComfyUI的小说转漫画生成系统",
	version="2.0.0"
)

# 配置CORS
allowed_origins = config.get('security.allowed_origins', ['*'])
app.add_middleware(
	CORSMiddleware,
	allow_origins=allowed_origins,
	allow_credentials=True,
	allow_methods=["*"],
	allow_headers=["*"],
)

# 挂载静态文件
static_dir = Path("frontend/static")
if static_dir.exists():
	app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ========== 全局AssetGeneratorV2实例（Redis整合） ==========
# 在启动时创建，供API路由使用
asset_generator: AssetGeneratorV2 = None


@app.on_event("startup")
async def startup_event():
	"""启动事件"""
	global asset_generator
	
	logger.info("=" * 60)
	logger.info("小说转漫画系统启动中...")
	logger.info(f"版本: 2.0.0 (包含审核系统 + Redis整合)")
	
	# 再次检查虚拟环境（在启动时记录）
	if not _is_in_venv:
		logger.warning("⚠️ 警告: 程序未在虚拟环境中运行！")
		logger.warning(f"   Python路径: {sys.executable}")
		logger.warning(f"   建议使用: ./venv/bin/python main.py")
	
	# ========== 显示工作模式 ==========
	# 获取分析模式：如果配置为空或不存在，默认使用队列模式
	analysis_mode = config.get("analysis.default_analysis_mode") or "queue"
	streaming_mode = config.get("analysis.streaming_mode", False)
	use_redis_config = config.get("analysis.use_redis", "auto")
	
	logger.info("")
	logger.info("📋 工作模式配置:")
	logger.info(f"   分析模式: {analysis_mode.upper()}")
	
	if analysis_mode == "queue":
		logger.info("   ✅ 队列模式（Queue Mode）")
		logger.info("      - 使用Redis队列处理任务")
		logger.info("      - 支持分布式任务执行")
		logger.info("      - 支持实时进度跟踪")
		if streaming_mode:
			logger.info("      - 流式处理已启用（元素级别实时输出）")
		else:
			logger.info("      - 流式处理已禁用（批量处理）")
	elif analysis_mode == "background_task":
		logger.info("   ✅ V2模式（Background Task Mode）")
		logger.info("      - 使用后台任务处理")
		logger.info("      - 使用内存存储")
		logger.info("      - 分析完成后显示结果")
	else:
		logger.warning(f"   ⚠️  未知模式: {analysis_mode}")
	
	logger.info(f"   Redis使用: {use_redis_config}")
	logger.info("")
	
	# 初始化全局AssetGeneratorV2实例（自动使用Redis如果配置了USE_REDIS）
	try:
		workflow_dir = config.get("comfyui.workflow_dir", "data/workflow")
		comfyui_url = config.get("comfyui.url", "http://192.168.1.101:8188")
		
		asset_generator = AssetGeneratorV2(
			workflow_dir=workflow_dir,
			comfyui_url=comfyui_url
		)
		
		# 检查Redis配置
		from backend.utils.distributed_adapter import get_config
		redis_config = get_config()
		logger.info("📦 存储后端配置:")
		logger.info(f"   缓存后端: {redis_config['cache_backend']}")
		logger.info(f"   执行器后端: {redis_config['executor_backend']}")
		logger.info(f"   进度跟踪后端: {redis_config['progress_backend']}")
		
		if redis_config['use_redis']:
			logger.info(f"   ✅ Redis已启用: {redis_config['redis_url']}")
		else:
			logger.info("   ℹ️  使用内存模式")
		
		logger.info("✅ AssetGeneratorV2初始化完成")
	except Exception as e:
		logger.error(f"❌ AssetGeneratorV2初始化失败: {e}")
		raise
	
	logger.info("=" * 60)


@app.on_event("shutdown")
async def shutdown_event():
	"""关闭事件"""
	global asset_generator
	
	logger.info("小说转漫画系统正在关闭...")
	
	# 清理资源（如果需要）
	if asset_generator:
		logger.info("清理AssetGeneratorV2资源...")


# 注册API路由
app.include_router(routes.router, prefix="/api", tags=["api"])
app.include_router(routes_generation.router, prefix="/api/generation")
app.include_router(audit_router) # 审核系统路由（已包含prefix）
app.include_router(routes_prompt.router, prefix="/api", tags=["prompt"])
app.include_router(routes_status.router, prefix="/api", tags=["status"])
app.include_router(audit_extended_router) # 审核扩展路由


@app.get("/")
async def root():
	"""根路径"""
	from backend.utils.distributed_adapter import get_config
	redis_config = get_config()
	
	return {
		"message": "小说转漫画系统 API",
		"version": "2.0.0",
		"docs": "/docs",
		"status": "running",
		"features": ["小说分析", "图像生成", "审核系统", "Redis整合"],
		"redis": {
			"enabled": redis_config['use_redis'],
			"cache_backend": redis_config['cache_backend'],
			"executor_backend": redis_config['executor_backend'],
			"progress_backend": redis_config['progress_backend']
		}
	}


@app.get("/health")
async def health_check():
	"""健康检查"""
	global asset_generator
	
	health_status = {
		"status": "healthy",
		"asset_generator": "initialized" if asset_generator else "not_initialized"
	}
	
	# 检查Redis连接（如果启用）
	from backend.utils.distributed_adapter import get_config
	redis_config = get_config()
	if redis_config['use_redis']:
		try:
			from backend.utils.redis_cache import get_global_redis_cache
			cache = get_global_redis_cache(redis_url=redis_config['redis_url'] + "/1")
			cache.ping()  # 测试连接
			health_status["redis"] = "connected"
		except Exception as e:
			health_status["redis"] = f"error: {str(e)}"
			health_status["status"] = "degraded"
	
	return health_status


if __name__ == "__main__":
	import uvicorn
	
	host = config.get('server.host', '0.0.0.0')
	port = config.get('server.port', 8080)
	debug = config.get('server.debug', False)
	reload = config.get('server.reload', False)
	workers = config.get('server.workers', 1)
	
	logger.info(f"启动服务器: {host}:{port}")
	
	uvicorn.run(
		"main:app",
		host=host,
		port=port,
		reload=reload,
		workers=workers,
		log_level="info" if not debug else "debug"
	)
