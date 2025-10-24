#!/bin/bash

# 加载 nvm
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"

# 使用 Node v22
nvm use v22.20.0 > /dev/null 2>&1

echo "🔄 停止已存在的服务..."
lsof -ti:8000 | xargs kill -9 2>/dev/null
lsof -ti:8002 | xargs kill -9 2>/dev/null
lsof -ti:8003 | xargs kill -9 2>/dev/null

echo "🚀 启动MCP服务..."
# 主服务（MCP管理 + LLM聊天）
nohup python3 -m manager.service > log/manager.log 2>&1 &
echo "   - MCP Manager (主服务): http://localhost:8000"

# MCP工具服务
python3 servers/command_tools.py > log/command_tools.log 2>&1 &
echo "   - 命令工具服务: http://localhost:8002"

python3 servers/macos_tools.py > log/macos_tools.log 2>&1 &
echo "   - macOS工具服务: http://localhost:8003"

# 等待服务启动
echo "⏳ 等待服务启动..."
sleep 3

# 注册配置
echo "📝 注册MCP工具配置..."
curl -s -X POST http://localhost:8000/config/import \
  -H "Content-Type: application/json" \
  -d '{
    "mcpServers": {
      "command_tools": {
        "url": "http://localhost:8002/sse",
        "description": "命令执行和文件操作"
      },
      "macos_tools": {
        "url": "http://localhost:8003/sse",
        "description": "macOS系统增强工具：消息发送、截图、热榜抓取等"
      }
    }
  }' | python3 -m json.tool

echo -e "\n✅ 服务已启动并注册完成！"
echo -e "\n📊 服务状态："
curl -s http://localhost:8000/health | python3 -m json.tool

echo -e "\n📚 查看日志："
echo "   tail -f log/manager.log"
echo "   tail -f log/command_tools.log"
echo "   tail -f log/macos_tools.log"
