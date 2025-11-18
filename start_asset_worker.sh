#!/bin/bash
# 启动素材生成worker（低优先级，会检查GPU锁）

cd /AI2/novel_to_comic

# 确保日志目录存在
mkdir -p logs

# 启动素材生成worker（低优先级，会检查GPU锁）
nohup ./venv/bin/rq worker asset-generation --url redis://localhost:6379 --name worker-asset-$(date +%s) --verbose > logs/worker_asset.log 2>&1 &

echo "✅ 素材生成worker已启动"
echo "   日志文件: logs/worker_asset.log"
echo "   队列: asset-generation"
echo "   优先级: 低（合成worker优先）"

