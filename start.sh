#!/bin/bash
# 小说转漫画系统启动脚本

echo "========================================"
echo " 小说转漫画系统启动脚本"
echo "========================================"
echo ""

# 检查Python版本
if ! command -v python3 &> /dev/null; then
 echo "❌ 错误: 未找到 python3"
 exit 1
fi

PYTHON_VERSION=$(python3 --version 2>&1 | awk '{print $2}')
echo "✓ Python版本: $PYTHON_VERSION"

# 检查虚拟环境
if [ ! -d "venv" ]; then
 echo "⚠️ 未找到虚拟环境，正在创建..."
 python3 -m venv venv
 echo "✓ 虚拟环境创建完成"
fi

# 激活虚拟环境
echo "✓ 激活虚拟环境"
source venv/bin/activate

# 检查依赖
if [ ! -f "venv/.deps_installed" ]; then
 echo "⚠️ 正在安装依赖..."
 pip install -r requirements.txt
 touch venv/.deps_installed
 echo "✓ 依赖安装完成"
else
 echo "✓ 依赖已安装"
fi

# 创建必要的目录
echo "✓ 检查目录结构"
mkdir -p data/projects data/uploads data/temp logs

# 检查配置文件
if [ ! -f "config/settings.yaml" ]; then
 echo "❌ 错误: 未找到配置文件 config/settings.yaml"
 exit 1
fi
echo "✓ 配置文件存在"

# 启动服务
echo ""
echo "========================================"
echo " 启动服务器..."
echo "========================================"
echo ""

python main.py
