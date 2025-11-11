# 小说分析功能使用指南

## 功能说明

小说分析功能使用LLM（大语言模型）自动分析小说文本，提取：
- **角色信息**：名称、外貌描述、角色定位、性别等
- **场景信息**：场景名称、详细描述、类型、氛围等
- **物品信息**：物品名称、描述、类型、所有者等
- **分镜规划**：自动规划漫画分镜（可选）

## 配置说明

已配置的LLM服务：
- **API地址**: https://ai.t8star.cn/v1
- **模型**: grok-4-fast-non-reasoning
- **API密钥**: 已保存在配置文件中

配置文件位置：`config/settings.yaml`

```yaml
llm:
 provider: openai
 base_url: https://ai.t8star.cn/v1
 api_key: sk-M6BZHAr3nwmGoHS2FSdnfF7ebxZSRhKyl3MCUYbTKUB8nWV3
 model: grok-4-fast-non-reasoning
 max_tokens: 4000
 temperature: 0.7
```

## API使用示例

### 1. 创建项目并上传小说

```bash
curl -X POST "http://localhost:8080/api/projects/create" \
 -H "Content-Type: application/json" \
 -d '{
 "project_name": "测试小说",
 "novel_text": "这是一个关于勇敢少年的故事...（你的小说内容）"
 }'
```

响应：
```json
{
 "project_id": "test_novel_20241111_123456_abc12345",
 "message": "项目创建成功"
}
```

### 2. 启动小说分析

```bash
curl -X POST "http://localhost:8080/api/projects/{project_id}/analyze"
```

响应：
```json
{
 "message": "分析任务已启动",
 "project_id": "test_novel_20241111_123456_abc12345",
 "status": "running"
}
```

### 3. 查看项目状态

```bash
curl "http://localhost:8080/api/projects/{project_id}/status"
```

响应：
```json
{
 "project_id": "test_novel_20241111_123456_abc12345",
 "current_stage": "analysis",
 "stages": {
 "analysis": {
 "status": "completed",
 "started_at": "2024-11-11T12:00:00",
 "completed_at": "2024-11-11T12:05:00",
 "summary": {
 "characters": 5,
 "scenes": 8,
 "items": 3,
 "panels": 12
 }
 }
 }
}
```

### 4. 获取分析结果

```bash
curl "http://localhost:8080/api/projects/{project_id}/analysis"
```

响应示例：
```json
{
 "characters": [
 {
 "name": "李明",
 "description": "一个17岁的少年，黑色短发，明亮的棕色眼睛，身材修长，穿着蓝色校服",
 "role": "主角",
 "gender": "male",
 "first_appearance": "在学校门口",
 "key_items": ["背包", "笔记本"]
 }
 ],
 "scenes": [
 {
 "name": "学校大门",
 "description": "现代化的高中校园，红色砖墙，宽阔的铁门，门口两侧种植着梧桐树",
 "type": "outdoor",
 "mood": "明亮",
 "time": "早晨"
 }
 ],
 "items": [
 {
 "name": "神秘笔记本",
 "description": "黑色封面的笔记本，边角有金色花纹，散发着微弱的光芒",
 "type": "魔法物品",
 "owner": "李明",
 "importance": "high"
 }
 ],
 "panels": [
 {
 "panel_number": 1,
 "scene": "学校大门",
 "characters": ["李明"],
 "items": ["背包"],
 "description": "清晨的阳光洒在校园门口，李明背着书包走向学校...",
 "dialogue": "新的一天开始了",
 "composition": "全景"
 }
 ],
 "analyzed_at": "2024-11-11T12:05:00",
 "text_length": 5000
}
```

## Python SDK 示例

```python
import httpx
import asyncio

async def analyze_novel_example():
 base_url = "http://localhost:8080/api"
 
 # 1. 创建项目
 async with httpx.AsyncClient() as client:
 response = await client.post(
 f"{base_url}/projects/create",
 json={
 "project_name": "我的小说",
 "novel_text": "小说内容..."
 }
 )
 project_id = response.json()["project_id"]
 print(f"项目ID: {project_id}")
 
 # 2. 启动分析
 response = await client.post(
 f"{base_url}/projects/{project_id}/analyze"
 )
 print(f"分析状态: {response.json()['status']}")
 
 # 3. 等待分析完成（轮询）
 while True:
 response = await client.get(
 f"{base_url}/projects/{project_id}/status"
 )
 status = response.json()
 
 analysis_status = status['stages']['analysis']['status']
 if analysis_status == 'completed':
 print("分析完成！")
 break
 elif analysis_status == 'failed':
 print("分析失败！")
 break
 
 await asyncio.sleep(5) # 每5秒检查一次
 
 # 4. 获取分析结果
 response = await client.get(
 f"{base_url}/projects/{project_id}/analysis"
 )
 result = response.json()
 
 print(f"\n角色数量: {len(result['characters'])}")
 print(f"场景数量: {len(result['scenes'])}")
 print(f"物品数量: {len(result['items'])}")
 print(f"分镜数量: {len(result['panels'])}")
 
 # 打印第一个角色
 if result['characters']:
 char = result['characters'][0]
 print(f"\n第一个角色:")
 print(f" 名称: {char['name']}")
 print(f" 描述: {char['description']}")

# 运行示例
asyncio.run(analyze_novel_example())
```

## 分析流程

1. **文本分块**：将长文本分割为多个小块（每块约2000字符）
2. **并行提取**：对每个块进行并行分析
 - 提取角色信息
 - 提取场景信息
 - 提取物品信息
3. **结果合并**：去重并合并所有提取结果
4. **分镜规划**：基于提取的元素规划漫画分镜
5. **结果保存**：保存为JSON文件

## 配置参数说明

### 分析配置（config/settings.yaml）

```yaml
analysis:
 min_scene_length: 100 # 最小场景长度
 max_panels_per_scene: 10 # 每场景最大分镜数
 use_ai_analysis: true # 是否使用AI分析
 chunk_size: 2000 # 文本分块大小
 max_characters: 20 # 最大角色数量
 max_items: 15 # 最大物品数量
 max_scenes: 30 # 最大场景数量
```

### LLM配置

```yaml
llm:
 base_url: "https://ai.t8star.cn/v1"
 model: "grok-4-fast-non-reasoning"
 max_tokens: 4000 # 最大输出token数
 temperature: 0.7 # 温度参数（0-1，越高越随机）
 timeout: 60 # 请求超时时间（秒）
```

## 提示词自定义

提示词配置文件：`config/prompts/analysis_prompts.yaml`

你可以修改提示词来调整分析结果：
- `extract_characters` - 角色提取提示词
- `extract_scenes` - 场景提取提示词
- `extract_items` - 物品提取提示词
- `plan_panels` - 分镜规划提示词

## 常见问题

### 1. 分析时间过长

- 检查小说长度，超长文本会分块处理
- 调整 `chunk_size` 参数
- 考虑减少 `max_characters/items/scenes`

### 2. API密钥无效

确保配置文件中的API密钥正确：
```bash
cat config/settings.yaml | grep api_key
```

### 3. 提取结果不理想

- 调整提示词（`config/prompts/analysis_prompts.yaml`）
- 修改 `temperature` 参数
- 提供更详细的小说描述

### 4. JSON解析错误

- LLM可能返回了非JSON格式
- 查看日志文件：`logs/app.log`
- 尝试降低 `temperature`（使输出更确定）

## 下一步

分析完成后，可以：

1. **生成角色图片**
```bash
curl -X POST "http://localhost:8080/api/assets/generate" \
 -H "Content-Type: application/json" \
 -d '{
 "project_id": "your_project_id",
 "asset_type": "character",
 "asset_name": "李明",
 "description": "（使用分析结果中的描述）",
 "generation_params": {"view_type": "full_body"}
 }'
```

2. **批量生成所有资源**
 - 遍历分析结果中的所有角色/场景/物品
 - 逐个调用生成API

3. **查看生成进度**
```bash
curl "http://localhost:8080/api/projects/{project_id}/status"
```

## 技术细节

- **LLM客户端**：`backend/llm/client.py`
- **分析器**：`backend/core/novel_analyzer.py`
- **提示词**：`config/prompts/analysis_prompts.yaml`
- **API路由**：`backend/api/routes.py`

---

**开发完成时间**: 2024-11-11 
**版本**: 1.1.0
