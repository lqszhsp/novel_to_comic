# 批量资源生成使用指南

## 功能概述

批量资源生成功能可以自动生成小说分析结果中的所有角色、场景和物品图片，无需手动逐个创建。

## 完整工作流程

```
上传小说 → 分析小说 → 批量生成资源 → 查看进度 → 下载结果
```

## API使用示例

### 1. 创建项目并上传小说

```bash
curl -X POST "http://localhost:8080/api/projects/create" \
 -H "Content-Type: application/json" \
 -d '{
 "project_name": "我的武侠小说",
 "novel_text": "在江湖中，有一位名叫李逍遥的少年..."
 }'
```

响应：
```json
{
 "project_id": "my_novel_20241111_123456_abc12345",
 "message": "项目创建成功"
}
```

### 2. 分析小说

```bash
curl -X POST "http://localhost:8080/api/projects/my_novel_20241111_123456_abc12345/analyze"
```

响应：
```json
{
 "message": "分析任务已启动",
 "project_id": "my_novel_20241111_123456_abc12345",
 "status": "running"
}
```

### 3. 等待分析完成

```bash
# 轮询检查分析状态
curl "http://localhost:8080/api/projects/my_novel_20241111_123456_abc12345/status"
```

当 `stages.analysis.status` 为 `completed` 时继续下一步。

### 4. 启动批量生成

#### 方式1：使用默认配置（推荐）

```bash
curl -X POST "http://localhost:8080/api/projects/my_novel_20241111_123456_abc12345/generate-all"
```

#### 方式2：自定义配置

```bash
curl -X POST "http://localhost:8080/api/projects/my_novel_20241111_123456_abc12345/generate-all" \
 -H "Content-Type: application/json" \
 -d '{
 "generate_characters": true,
 "generate_scenes": true,
 "generate_items": true,
 "character_view_types": ["full_body", "half_body"]
 }'
```

**参数说明：**
- `generate_characters`: 是否生成角色（默认true）
- `generate_scenes`: 是否生成场景（默认true）
- `generate_items`: 是否生成物品（默认true）
- `character_view_types`: 角色视角类型列表
 - `full_body`: 全身像
 - `half_body`: 半身像
 - `side_view`: 侧面像

响应：
```json
{
 "message": "批量生成任务已创建",
 "project_id": "my_novel_20241111_123456_abc12345",
 "summary": {
 "characters": 5,
 "scenes": 8,
 "items": 3,
 "errors": 0
 },
 "details": {
 "characters": [
 {
 "name": "李逍遥",
 "view_type": "full_body",
 "task_id": "task-uuid-1"
 },
 {
 "name": "李逍遥",
 "view_type": "half_body",
 "task_id": "task-uuid-2"
 }
 ],
 "scenes": [
 {
 "name": "客栈大厅",
 "task_id": "task-uuid-3"
 }
 ],
 "items": [
 {
 "name": "青锋剑",
 "task_id": "task-uuid-4"
 }
 ],
 "errors": []
 }
}
```

### 5. 查看生成进度

```bash
curl "http://localhost:8080/api/projects/my_novel_20241111_123456_abc12345/generation-progress"
```

响应：
```json
{
 "status": "running",
 "progress": 60,
 "total": 16,
 "completed": 10,
 "failed": 1,
 "running": 2,
 "pending": 3,
 "tasks": [
 {
 "task_id": "task-uuid-1",
 "type": "character",
 "filename": "李逍遥_full_body.png",
 "status": "completed"
 },
 {
 "task_id": "task-uuid-2",
 "type": "character",
 "filename": "李逍遥_half_body.png",
 "status": "running"
 }
 ]
}
```

### 6. 查看项目完整状态

```bash
curl "http://localhost:8080/api/projects/my_novel_20241111_123456_abc12345/status"
```

## Python SDK 示例

### 完整自动化流程

```python
import httpx
import asyncio
import time

async def auto_generate_comic():
 """自动化生成漫画资源"""
 base_url = "http://localhost:8080/api"
 
 # 读取小说文本
 with open('novel.txt', 'r', encoding='utf-8') as f:
 novel_text = f.read()
 
 async with httpx.AsyncClient(timeout=300) as client:
 # 步骤1: 创建项目
 print("📚 创建项目...")
 response = await client.post(
 f"{base_url}/projects/create",
 json={
 "project_name": "我的小说",
 "novel_text": novel_text
 }
 )
 project_id = response.json()["project_id"]
 print(f"✓ 项目ID: {project_id}")
 
 # 步骤2: 分析小说
 print("\n🔍 分析小说...")
 await client.post(f"{base_url}/projects/{project_id}/analyze")
 
 # 等待分析完成
 while True:
 response = await client.get(f"{base_url}/projects/{project_id}/status")
 status = response.json()
 
 analysis_status = status['stages']['analysis']['status']
 if analysis_status == 'completed':
 summary = status['stages']['analysis'].get('summary', {})
 print(f"✓ 分析完成！")
 print(f" - 角色: {summary.get('characters', 0)}")
 print(f" - 场景: {summary.get('scenes', 0)}")
 print(f" - 物品: {summary.get('items', 0)}")
 break
 elif analysis_status == 'failed':
 print("✗ 分析失败！")
 return
 
 print(f" 状态: {analysis_status}")
 await asyncio.sleep(5)
 
 # 步骤3: 批量生成资源
 print("\n🎨 批量生成资源...")
 response = await client.post(
 f"{base_url}/projects/{project_id}/generate-all",
 json={
 "generate_characters": True,
 "generate_scenes": True,
 "generate_items": True,
 "character_view_types": ["full_body"] # 只生成全身像
 }
 )
 result = response.json()
 print(f"✓ 任务已创建")
 print(f" - 角色任务: {result['summary']['characters']}")
 print(f" - 场景任务: {result['summary']['scenes']}")
 print(f" - 物品任务: {result['summary']['items']}")
 
 # 步骤4: 监控生成进度
 print("\n📊 监控生成进度...")
 while True:
 response = await client.get(
 f"{base_url}/projects/{project_id}/generation-progress"
 )
 progress = response.json()
 
 status = progress.get('status')
 percent = progress.get('progress', 0)
 completed = progress.get('completed', 0)
 total = progress.get('total', 0)
 failed = progress.get('failed', 0)
 
 print(f"\r 进度: {percent}% ({completed}/{total}) 失败: {failed}", end='')
 
 if status == 'completed':
 print("\n✓ 全部生成完成！")
 break
 elif status == 'failed':
 print("\n✗ 生成失败！")
 break
 
 await asyncio.sleep(10)
 
 print(f"\n✨ 完成！资源保存在: data/projects/{project_id}/assets/")

# 运行
asyncio.run(auto_generate_comic())
```

### 仅生成角色

```python
import httpx
import asyncio

async def generate_characters_only(project_id: str):
 async with httpx.AsyncClient() as client:
 response = await client.post(
 f"http://localhost:8080/api/projects/{project_id}/generate-all",
 json={
 "generate_characters": True,
 "generate_scenes": False,
 "generate_items": False,
 "character_view_types": ["full_body", "half_body", "side_view"]
 }
 )
 return response.json()

result = asyncio.run(generate_characters_only("your_project_id"))
print(result)
```

## 性能优化建议

### 1. 并发控制

在 `config/settings.yaml` 中调整并发数：

```yaml
generation:
 max_concurrent_tasks: 3 # 同时生成的任务数（根据GPU性能调整）
 max_batch_size: 5 # 批量处理大小
```

### 2. 视角选择

建议策略：
- **快速预览**: 只生成 `full_body`
- **完整资源库**: 生成所有视角 `["full_body", "half_body", "side_view"]`
- **节省资源**: 重要角色生成多视角，次要角色只生成 `full_body`

### 3. 错误处理

批量生成会自动重试失败的任务（最多3次），失败的任务不会阻塞其他任务。

## 文件输出结构

```
data/projects/
└── {project_id}/
 ├── novel.txt # 原始小说
 ├── analysis_result.json # 分析结果
 ├── state.json # 项目状态
 └── assets/ # 生成的资源
 ├── characters/ # 角色图片
 │ ├── 李逍遥_full_body.png
 │ ├── 李逍遥_half_body.png
 │ └── 赵灵儿_full_body.png
 ├── scenes/ # 场景图片
 │ ├── 客栈大厅.png
 │ └── 蜀山仙境.png
 └── items/ # 物品图片
 ├── 青锋剑.png
 └── 月华珠.png
```

## 常见问题

### 1. 生成速度慢？

- 检查ComfyUI服务器状态
- 调整 `max_concurrent_tasks` 参数
- 减少视角类型

### 2. 部分任务失败？

查看失败原因：
```bash
curl "http://localhost:8080/api/projects/{project_id}/status" | jq '.stages.asset_generation.tasks[] | select(.status=="failed")'
```

手动重试：
```bash
curl -X POST "http://localhost:8080/api/assets/generate" \
 -H "Content-Type: application/json" \
 -d '{
 "project_id": "{project_id}",
 "asset_type": "character",
 "asset_name": "角色名",
 "description": "描述"
 }'
```

### 3. 内存不足？

- 降低并发数: `max_concurrent_tasks: 1`
- 分批生成（先角色，再场景，最后物品）

## 下一步

生成完成后，可以：

1. **查看生成的图片**
```bash
ls data/projects/{project_id}/assets/characters/
```

2. **开始分镜组合**（待开发功能）

3. **导出为漫画格式**（待开发功能）

---

**版本**: 1.2.0 
**更新时间**: 2024-11-11
