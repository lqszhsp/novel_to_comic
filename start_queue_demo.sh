#!/bin/bash
# 启动队列演示应用

set -e

echo "🚀 启动队列分析演示应用..."
echo ""

# 检查环境
cd /AI2/novel_to_comic

if [ ! -d "venv" ]; then
	echo "❌ 虚拟环境不存在"
	exit 1
fi

# 激活环境
source venv/bin/activate
echo "✅ 虚拟环境已激活"

# 检查Redis
if ! docker ps | grep novel-redis > /dev/null 2>&1; then
	echo "⚠️ Redis容器未运行，尝试启动..."
	docker start novel-redis || echo "无法启动Redis"
fi
echo "✅ Redis运行中"

# 检查Worker
if ! ps aux | grep "rq worker" | grep -v grep > /dev/null 2>&1; then
	echo "⚠️ Worker未运行，请在另一个终端启动: ./start_worker.sh"
else
	echo "✅ Worker运行中"
fi

echo ""
echo "📊 启动Gradio应用..."
echo " 访问地址: http://localhost:7860"
echo ""

# 启动应用
cd frontend
python gradio_queue_demo.py
