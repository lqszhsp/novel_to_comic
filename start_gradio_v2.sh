#!/bin/bash
cd /AI2/novel_to_comic
source venv/bin/activate
nohup python frontend/gradio_audit_pro_v2.py > logs/gradio_v2.log 2>&1 &
echo "Gradio v2.1 启动成功！"
sleep 3
tail -20 logs/gradio_v2.log

