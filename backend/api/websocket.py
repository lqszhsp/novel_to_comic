# backend/api/websocket.py
from fastapi import APIRouter, WebSocket, Depends, WebSocketDisconnect
from backend.core.asset_generator_v2 import AssetGeneratorV2
from datetime import datetime

router = APIRouter()

@router.websocket("/ws/tasks/{task_id}")
async def ws_task_progress(
    websocket: WebSocket,
    task_id: str,
    generator: AssetGeneratorV2 = Depends(lambda: generator)  # 全局单例
):
    await websocket.accept()
    try:
        while True:
            task = generator.workflow_executor.get_task(task_id)
            if not task:
                await websocket.send_json({"error": "Task not found"})
                break

            data = {
                "type": "progress",
                "task_id": task_id,
                "status": task.status.value,
                "progress": task.progress or 0.0,
                "stage": task.current_stage or "等待中",
                "timestamp": datetime.utcnow().isoformat() + "Z"
            }

            if task.status == "completed" and task.result:
                data.update({
                    "type": "completed",
                    "result": {
                        "asset_id": task.result.asset_id,
                        "image_path": task.result.image_path,
                        "thumbnail_path": task.result.thumbnail_path
                    }
                })
            elif task.status == "failed":
                data.update({
                    "type": "error",
                    "error": task.error_message or "未知错误"
                })

            await websocket.send_json(data)

            if task.status in {"completed", "failed", "cancelled"}:
                break

            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"error": str(e)})