#!/bin/bash
# Gradio DEBUG版启动脚本

cd /AI2/novel_to_comic

# 激活虚拟环境
source venv/bin/activate

# 停止所有Gradio进程
echo "停止旧进程..."
pkill -f gradio_audit
sleep 2

# 清空调试日志
echo "清空调试日志..."
> logs/gradio_pro_debug.log

# 启动DEBUG版
echo "启动Gradio DEBUG版..."
nohup python frontend/gradio_audit_pro_debug.py > logs/gradio_debug_console.log 2>&1 &

PID=$!
echo "Gradio DEBUG版已启动！PID: $PID"
echo "访问地址: http://192.168.1.101:7860"
echo "调试日志: logs/gradio_pro_debug.log"
echo "控制台日志: logs/gradio_debug_console.log"
echo ""
echo "实时查看日志:"
echo " tail -f logs/gradio_pro_debug.log"
