#!/bin/bash
cd /AI2/novel_to_comic
source venv/bin/activate
nohup python -m uvicorn main:app --host 0.0.0.0 --port 8082 --reload > logs/fastapi.log 2>&1 &
echo "FastAPI started with PID \$!"
