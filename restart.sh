#!/bin/bash
# 小说转漫画系统 - 重启脚本
# 包含：重启后端API、重启前端Gradio、显示工作模式

cd /AI2/novel_to_comic

echo "======================================"
echo "🔄 重启小说转漫画系统"
echo "======================================"

# ========== 显示当前工作模式 ==========
echo ""
echo "📋 当前工作模式配置:"
if [ -f "config/settings.yaml" ]; then
	# 从配置文件读取工作模式
	ANALYSIS_MODE=$(grep -E "^\s*default_analysis_mode:" config/settings.yaml | sed 's/.*default_analysis_mode:\s*\(.*\)/\1/' | tr -d ' "')
	STREAMING_MODE=$(grep -E "^\s*streaming_mode:" config/settings.yaml | sed 's/.*streaming_mode:\s*\(.*\)/\1/' | tr -d ' "')
	USE_REDIS=$(grep -E "^\s*use_redis:" config/settings.yaml | sed 's/.*use_redis:\s*\(.*\)/\1/' | tr -d ' "')
	
	if [ -z "$ANALYSIS_MODE" ]; then
		ANALYSIS_MODE="queue"
	fi
	if [ -z "$STREAMING_MODE" ]; then
		STREAMING_MODE="false"
	fi
	if [ -z "$USE_REDIS" ]; then
		USE_REDIS="auto"
	fi
	
	echo "   分析模式: ${ANALYSIS_MODE^^}"
	if [ "$ANALYSIS_MODE" = "queue" ]; then
		echo "   ✅ 队列模式（Queue Mode）"
		echo "      - 使用Redis队列处理任务"
		echo "      - 支持分布式任务执行"
		echo "      - 支持实时进度跟踪"
		if [ "$STREAMING_MODE" = "true" ]; then
			echo "      - 流式处理已启用（元素级别实时输出）"
		else
			echo "      - 流式处理已禁用（批量处理）"
		fi
	elif [ "$ANALYSIS_MODE" = "background_task" ]; then
		echo "   ✅ V2模式（Background Task Mode）"
		echo "      - 使用后台任务处理"
		echo "      - 使用内存存储"
		echo "      - 分析完成后显示结果"
	fi
	echo "   Redis使用: $USE_REDIS"
else
	echo "   ⚠️  配置文件不存在，使用默认配置"
fi
echo ""

# 1. 停止服务
echo "📌 停止旧服务..."
./stop.sh

# 停止前端Gradio服务（如果stop.sh没有包含）
echo "📌 停止前端Gradio服务..."
pkill -f "gradio_audit_pro_v2.py" 2>/dev/null
pkill -f "gradio_audit_pro.py" 2>/dev/null
pkill -f "gradio_audit.py" 2>/dev/null
sleep 2
echo " ✅ 旧服务已停止"
echo ""

# 2. 启动后端API服务
echo "📌 启动后端API服务..."
./start.sh

# 等待后端服务启动
echo ""
echo "📌 等待后端服务就绪..."
for i in {1..15}; do
	sleep 1
	if curl -s http://localhost:8081/api/generation/health > /dev/null 2>&1; then
		echo " ✅ 后端服务已就绪"
		break
	fi
	if [ $i -eq 15 ]; then
		echo " ⚠️  警告: 后端服务启动可能失败，请检查日志"
	fi
done
echo ""

# 3. 启动前端Gradio服务
echo "📌 启动前端Gradio服务..."
if [ -f "./start_gradio_pro.sh" ]; then
	# 使用bash执行，确保脚本正确运行
	bash ./start_gradio_pro.sh
	
	# 等待前端启动并检查进程
	sleep 3
	FRONTEND_PID=$(pgrep -f "gradio_audit_pro_v2.py" | head -1)
	if [ -n "$FRONTEND_PID" ]; then
		echo " ✅ 前端服务已启动 (PID: $FRONTEND_PID)"
		echo "    访问地址: http://192.168.1.101:7860"
		echo "    日志文件: logs/gradio_pro_v2.log"
	else
		echo " ⚠️  警告: 前端服务可能未成功启动，请检查日志"
		echo "    日志文件: logs/gradio_pro_v2.log"
	fi
else
	echo " ⚠️  警告: start_gradio_pro.sh 不存在，手动启动前端..."
	cd /AI2/novel_to_comic
	if [ -d "venv" ]; then
		nohup ./venv/bin/python frontend/gradio_audit_pro_v2.py > logs/gradio.log 2>&1 &
		FRONTEND_PID=$!
		sleep 2
		if ps -p $FRONTEND_PID > /dev/null 2>&1; then
			echo " ✅ 前端服务已启动 (PID: $FRONTEND_PID)"
			echo "    访问地址: http://192.168.1.101:7860"
			echo "    日志文件: logs/gradio.log"
		else
			echo " ❌ 前端服务启动失败，请检查日志: logs/gradio.log"
		fi
	else
		echo " ❌ 虚拟环境不存在，无法启动前端"
	fi
fi

echo ""
echo "======================================"
echo "✅ 系统重启完成"
echo "======================================"
echo "📍 后端API: http://localhost:8081"
echo "📍 前端界面: http://192.168.1.101:7860"
echo "📍 后端日志: logs/server.log"
echo "📍 前端日志: logs/gradio.log"
echo ""
echo "💡 查看后端日志: tail -f logs/server.log"
echo "💡 查看前端日志: tail -f logs/gradio_pro_v2.log"
echo "💡 查看工作模式: 查看 logs/server.log 中的'工作模式配置'部分"
echo ""
echo "🔍 检查服务状态:"
echo "  - 后端: curl http://localhost:8081/api/generation/health"
echo "  - 前端: curl http://192.168.1.101:7860"
echo "  - 进程: ps aux | grep -E 'gradio|main.py'"
echo "======================================"
