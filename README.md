# 小说转漫画生成系统

基于 Flux 模型和 ComfyUI 的智能小说转漫画生成系统。

## 功能特性

- 📚 **小说上传与分析**：支持上传小说文本，自动分析角色、场景、物品
- 🎨 **智能资源生成**：基于 Flux 模型生成角色、场景、物品图片
- 🖼️ **分镜组合**：自动组合生成的资源创建漫画分镜
- 💾 **状态管理**：完整的项目状态追踪和断点续传
- 🔄 **任务队列**：异步任务处理，支持重试机制
- 🌐 **RESTful API**：完整的 HTTP API 接口

## 技术栈

- **后端框架**：FastAPI + Uvicorn
- **图像生成**：ComfyUI + Flux模型
- **数据验证**：Pydantic
- **配置管理**：PyYAML
- **日志系统**：Python logging + RotatingFileHandler

## 项目结构

```
novel_to_comic/
├── backend/ # 后端代码
│ ├── api/ # API路由
│ │ ├── __init__.py
│ │ └── routes.py # 路由定义
│ ├── comfyui/ # ComfyUI集成
│ │ ├── __init__.py
│ │ ├── client.py # ComfyUI客户端
│ │ └── workflow_builder.py # 工作流构建器
│ ├── core/ # 核心业务逻辑
│ │ ├── __init__.py
│ │ ├── state_manager.py # 状态管理
│ │ ├── project_manager.py # 项目管理
│ │ └── asset_generator.py # 资源生成
│ ├── models/ # 数据模型
│ │ ├── __init__.py
│ │ ├── state_models.py # 状态数据模型
│ │ └── api_models.py # API数据模型
│ └── utils/ # 工具模块
│ ├── __init__.py
│ ├── config_loader.py # 配置加载器
│ ├── logger.py # 日志工具
│ └── file_lock.py # 文件锁
├── config/ # 配置文件
│ ├── settings.yaml # 全局配置
│ └── prompts/ # Prompt模板
├── data/ # 数据目录
│ ├── projects/ # 项目数据
│ └── uploads/ # 上传文件
├── frontend/ # 前端（待开发）
├── logs/ # 日志文件
├── main.py # 主程序入口
├── requirements.txt # Python依赖
└── README.md # 项目说明
```

## 安装步骤

### 1. 环境要求

- Python 3.10+
- ComfyUI 服务器（需提前部署）
- 8GB+ RAM

### 2. 安装依赖

```bash
cd /AI2/novel_to_comic
pip install -r requirements.txt
```

### 3. 配置系统

编辑 `config/settings.yaml`：

```yaml
comfyui:
 url: "http://192.168.1.101:8188" # 修改为你的ComfyUI地址

llm:
 api_key: "your-api-key" # 或通过环境变量设置
```

### 4. 启动服务

```bash
python main.py
```

服务将在 `http://0.0.0.0:8080` 启动。

## API 使用示例

### 1. 创建项目

```bash
curl -X POST "http://localhost:8080/api/projects/create" \
 -H "Content-Type: application/json" \
 -d '{
 "project_name": "我的小说",
 "novel_text": "小说内容..."
 }'
```

### 2. 生成角色图片

```bash
curl -X POST "http://localhost:8080/api/assets/generate" \
 -H "Content-Type: application/json" \
 -d '{
 "project_id": "项目ID",
 "asset_type": "character",
 "asset_name": "主角",
 "description": "一个英俊的年轻剑客，黑色长发，蓝色眼睛",
 "generation_params": {
 "view_type": "full_body"
 }
 }'
```

### 3. 查询任务状态

```bash
curl "http://localhost:8080/api/tasks/{task_id}?project_id={project_id}"
```

### 4. 查看项目状态

```bash
curl "http://localhost:8080/api/projects/{project_id}/status"
```

## 环境变量

支持通过环境变量覆盖配置：

```bash
export COMFYUI_URL="http://localhost:8188"
export LLM_API_KEY="your-key"
export LOG_LEVEL="DEBUG"
```

## 开发指南

### 运行测试

```bash
pytest tests/
```

### 代码检查

```bash
pylint backend/
black backend/ --check
mypy backend/
```

### 格式化代码

```bash
black backend/
```

## 常见问题

### 1. ComfyUI连接失败

检查 ComfyUI 服务器是否运行：
```bash
curl http://192.168.1.101:8188/system_stats
```

### 2. 图片生成失败

查看日志文件：
```bash
tail -f logs/app.log
```

### 3. 内存不足

调整配置文件中的并发数：
```yaml
generation:
 max_concurrent_tasks: 1 # 降低并发数
```

## 更新日志

### v1.0.0 (2025-11-11)

- ✅ 基础框架搭建
- ✅ 项目管理功能
- ✅ 资源生成功能
- ✅ 状态管理系统
- ✅ API接口
- ⏳ 小说分析功能（待开发）
- ⏳ 分镜组合功能（待开发）
- ⏳ Web前端（待开发）

## 许可证

MIT License

## 贡献

欢迎提交 Issue 和 Pull Request！
