#!/bin/bash
# Gradio PRO v2.0 启动脚本（整合版）

echo "🚀 启动小说转漫画审核系统 v2.0（重构版）"
echo "================================"
echo "新特性："
echo " ✅ 项目管理统一在顶部"
echo " ✅ 流程更清晰，步骤式引导"
echo " ✅ 减少80%的区域切换"
echo "================================"
echo ""

cd /AI2/novel_to_comic

# 激活虚拟环境
if [ -d "venv" ]; then
	echo "激活虚拟环境..."
	source venv/bin/activate
else
	echo "⚠️ 警告: 虚拟环境不存在"
fi

# 清除代理环境变量（避免需要 socksio）
# 如果确实需要代理，可以注释掉下面这行
unset http_proxy https_proxy HTTP_PROXY HTTPS_PROXY all_proxy ALL_PROXY 2>/dev/null

# 检查依赖
echo "检查依赖..."
pip list | grep -E "gradio|requests" || pip install gradio requests

# 停止旧进程（包括所有版本）
echo "停止旧进程..."
pkill -f gradio_audit.py
pkill -f gradio_audit_pro.py
pkill -f gradio_audit_pro_v2.py

sleep 2

# 启动 v2.0 版本
echo "启动Gradio PRO v2.0..."

# 确保使用虚拟环境的Python
if [ -f "./venv/bin/python" ]; then
	PYTHON_CMD="./venv/bin/python"
elif [ -n "$VIRTUAL_ENV" ]; then
	PYTHON_CMD="python"
else
	echo "⚠️ 警告: 未找到虚拟环境，使用系统Python"
	PYTHON_CMD="python3"
fi

# 确保日志目录存在
mkdir -p logs

# 启动服务
nohup $PYTHON_CMD frontend/gradio_audit_pro_v2.py > logs/gradio_pro_v2.log 2>&1 &

PID=$!
sleep 2

# 检查进程是否真的在运行
if ps -p $PID > /dev/null 2>&1; then
	echo ""
	echo "✅ Gradio PRO v2.0 已启动！"
	echo "================================"
	echo "PID: $PID"
	echo "Python: $PYTHON_CMD"
	echo "访问地址: http://192.168.1.101:7860"
	echo "日志文件: logs/gradio_pro_v2.log"
	echo "查看日志: tail -f logs/gradio_pro_v2.log"
	echo "================================"
else
	echo ""
	echo "❌ Gradio PRO v2.0 启动失败！"
	echo "================================"
	echo "请检查日志: tail -50 logs/gradio_pro_v2.log"
	echo "================================"
	exit 1
fi
