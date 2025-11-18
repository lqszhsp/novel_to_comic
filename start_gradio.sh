#!/bin/bash
# Gradio审核界面启动脚本

cd /AI2/novel_to_comic

echo "================================="
echo "启动Gradio审核界面"
echo "================================="

# 激活虚拟环境
source venv/bin/activate

# 启动Gradio
echo "正在启动Gradio...（端口7860）"
nohup python frontend/gradio_audit.py > logs/gradio.log 2>&1 &

echo "PID: $!"
sleep 2

echo ""
echo "================================="
echo "✅ Gradio已启动"
echo "================================="
echo "📍 访问地址: http://192.168.1.101:7860"
echo "📍 本地访问: http://localhost:7860"
echo "📍 日志文件: logs/gradio.log"
echo ""
echo "💡 查看日志: tail -f logs/gradio.log"
echo "💡 停止服务: pkill -f gradio_audit.py"
echo "================================="
