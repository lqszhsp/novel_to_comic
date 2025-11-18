#!/bin/bash
# RQ Worker 启动脚本

set -e

echo "🚀 启动 RQ Worker..."

# ========== 环境变量配置 ==========
export REDIS_HOST=${REDIS_HOST:-localhost}
export REDIS_PORT=${REDIS_PORT:-6379}
export REDIS_PASSWORD=${REDIS_PASSWORD:-}

# Python环境
export PYTHONPATH="/AI2/novel_to_comic:$PYTHONPATH"

# 日志目录
LOG_DIR="/AI2/novel_to_comic/logs"
mkdir -p "$LOG_DIR"

# ========== 检查Redis连接 ==========
echo "检查Redis连接..."
if ! redis-cli -h "$REDIS_HOST" -p "$REDIS_PORT" ping > /dev/null 2>&1; then
	echo "❌ Redis连接失败: ${REDIS_HOST}:${REDIS_PORT}"
	echo "💡 提示：Redis可能在Docker中运行，尝试连接..."
	if ! docker ps | grep novel-redis > /dev/null 2>&1; then
		echo "⚠️ Redis容器未运行，尝试启动..."
		docker start novel-redis || echo "无法启动Redis容器"
	fi
fi
echo "✅ Redis连接正常"

# ========== 激活虚拟环境 ==========
cd /AI2/novel_to_comic
if [ -d "venv" ]; then
	source venv/bin/activate
	echo "✅ 虚拟环境已激活"
else
	echo "⚠️ 虚拟环境不存在，使用系统Python"
fi

# ========== 启动Worker ==========
echo "启动Worker: novel-analysis"
rq worker novel-analysis \
	--url "redis://${REDIS_HOST}:${REDIS_PORT}" \
	--name "worker-$(hostname)-$$" \
	--verbose
