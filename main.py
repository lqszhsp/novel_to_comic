"""
小说转漫画系统 - 主应用程序
FastAPI服务器入口
"""
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pathlib import Path

from backend.utils import get_logger
from backend.utils import config
from backend.api import routes

logger = get_logger(__name__)

# 创建FastAPI应用
app = FastAPI(
	title="小说转漫画系统",
	description="基于Flux模型和ComfyUI的小说转漫画生成系统",
	version="1.0.0"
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

# 注册API路由
app.include_router(routes.router, prefix="/api", tags=["api"])


@app.on_event("startup")
async def startup_event():
	"""启动事件"""
	logger.info("=" * 60)
	logger.info("小说转漫画系统启动中...")
	logger.info(f"配置: {config.config}")
	logger.info("=" * 60)


@app.on_event("shutdown")
async def shutdown_event():
	"""关闭事件"""
	logger.info("小说转漫画系统正在关闭...")


@app.get("/")
async def root():
	"""根路径"""
	return {
		"message": "小说转漫画系统 API",
		"version": "1.0.0",
		"docs": "/docs",
		"status": "running"
	}


@app.get("/health")
async def health_check():
	"""健康检查"""
	return {"status": "healthy"}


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
