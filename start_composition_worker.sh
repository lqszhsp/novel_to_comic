#!/bin/bash
# 启动合成worker（高优先级，轮询模式）

cd /AI2/novel_to_comic

# 确保日志目录存在
mkdir -p logs

# 启动合成worker（轮询模式，高优先级）
nohup ./venv/bin/rq worker panel-composition --url redis://localhost:6379 --name worker-composition-$(date +%s) --verbose > logs/worker_composition.log 2>&1 &

echo "✅ 合成worker已启动"
echo "   日志文件: logs/worker_composition.log"
echo "   队列: panel-composition"
echo "   优先级: 高（优先获取GPU锁）"

# 启动轮询任务（每30秒检查一次）
echo ""
echo "🔄 启动轮询任务（每30秒检查一次）..."
(
    while true; do
        ./venv/bin/python -c "
from backend.tasks import check_and_compose_panels_task
try:
    result = check_and_compose_panels_task()
    print(f'轮询结果: 检查={result.get(\"checked\", 0)}, 就绪={result.get(\"ready\", 0)}, 等待={result.get(\"waiting\", 0)}')
except Exception as e:
    print(f'轮询错误: {e}')
" 2>&1 | tee -a logs/worker_composition_polling.log
        sleep 30
    done
) &

echo "✅ 轮询任务已启动（后台运行）"
echo "   轮询日志: logs/worker_composition_polling.log"
echo "   轮询间隔: 30秒"

