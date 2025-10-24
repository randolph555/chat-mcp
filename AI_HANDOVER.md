# 🤖 AI 交接文档 - MCP Service 项目

> **给下一个 AI**：这是项目的完整状态，可以直接开始工作

---

## 📁 项目概况

**项目名称**: MCP Service - 模型上下文协议服务  
**功能**: OpenAI 兼容的 LLM 对话 + MCP 工具集成  
**当前状态**: ✅ 运行正常，所有功能已实现

---

## 🏗️ 项目结构（已重构完成）

```
mcp-service/
├── manager/                    # 管理服务（调用者）
│   ├── service.py             # 主服务 (端口8000) ⭐
│   └── llm_chat.py            # LLM 聊天处理
│
├── servers/                    # MCP 工具服务（被调用）
│   ├── command_tools.py       # 命令和文件工具 (端口8002)
│   └── macos_tools.py         # macOS 系统工具 (端口8003)
│
├── config/
│   ├── servers.json           # SSE 服务配置
│   └── mcp_registry.json      # 持久化注册表 ⭐
│
├── log/
│   ├── manager.log
│   ├── command_tools.log
│   └── macos_tools.log
│
├── restart.sh                 # 一键启动
├── show_structure.sh          # 查看结构
└── demo_persistence.sh        # 持久化演示
```

**重要**：
- `service.py` (不是 app.py)
- `command_tools.py` (不是 file_tools.py)

---

## ⚙️ 核心配置

### 环境要求
- Python 3.10+
- Node v22.20.0 (使用 nvm)
- 端口: 8000 (manager), 8002 (command), 8003 (macos)

### 启动方式
```bash
# 一键启动所有服务
./restart.sh

# 单独启动
python3 -m manager.service          # 主服务
python3 servers/command_tools.py    # 命令工具
python3 servers/macos_tools.py      # macOS工具
```

### 查看状态
```bash
curl http://localhost:8000/health
curl http://localhost:8000/servers
./show_structure.sh
```

---

## 🔧 已实现的功能

### 1. MCP 服务管理
- ✅ 支持 stdio 传输（本地命令）
- ✅ 支持 SSE 传输（HTTP 服务）
- ✅ 自动注册、删除、查询
- ✅ 工具自动发现

### 2. 持久化和自动恢复 ⭐
- ✅ 注册后保存到 `config/mcp_registry.json`
- ✅ 重启自动恢复所有服务
- ✅ 无需重复注册

### 3. AI 自动注册 ⭐
- ✅ command_tools 中有"注册MCP服务"工具
- ✅ 用户可以直接发配置给 AI，AI 自动注册
- ✅ 支持标准格式和简化格式

### 4. LLM 聊天
- ✅ OpenAI 兼容 API
- ✅ 工具自动调用
- ✅ 流式响应

---

## 📋 当前已注册服务

```json
{
  "command_tools": {
    "transport": "sse",
    "endpoint": "http://localhost:8002/sse",
    "tools": 6,
    "功能": "命令执行、文件操作、MCP注册"
  },
  "macos_tools": {
    "transport": "sse", 
    "endpoint": "http://localhost:8003/sse",
    "tools": 23,
    "功能": "截图、消息、热榜、系统工具"
  },
  "playwright": {
    "transport": "stdio",
    "command": "npx @playwright/mcp@latest",
    "tools": 21,
    "功能": "浏览器自动化",
    "状态": "已注册到持久化，重启自动恢复"
  }
}
```

---

## 🎯 常见任务

### 注册新的 MCP 服务

**方式1: 通过 API**
```bash
curl -X POST "http://localhost:8000/config/import" \
  -H "Content-Type: application/json" \
  -d '{
    "mcpServers": {
      "服务名": {
        "command": "npx",
        "args": ["包名"],
        "description": "描述"
      }
    }
  }'
```

**方式2: 通过 AI** (推荐)
```
用户: "帮我注册这个MCP服务：{配置JSON}"
AI: 自动调用"注册MCP服务"工具完成
```

### 查看服务列表
```bash
curl http://localhost:8000/servers | python3 -m json.tool
```

### 查看持久化配置
```bash
cat config/mcp_registry.json
```

### 删除服务
```bash
curl -X DELETE "http://localhost:8000/servers/{server_id}"
```

---

## ⚠️ 重要注意事项

### 1. Node 版本
- **必须**: Node 20+ (当前 v22.20.0)
- restart.sh 已配置 `nvm use v22.20.0`
- 某些 stdio 服务需要新版本 Node

### 2. SSE 服务启动延迟
- SSE 服务启动需要 2-3 秒
- 首次注册可能显示 0 tools
- 解决：等待或重新查询

### 3. stdio vs SSE
- **stdio**: 本地命令（npx、python）
  - 优点: 直接运行 npm 包
  - 缺点: 需要管理进程
  
- **SSE**: HTTP 服务
  - 优点: 可远程、多客户端
  - 缺点: 需要独立启动

### 4. 不支持 headers
- **已决定**: 只支持 stdio，不实现 headers
- 所有服务用 stdio 方式（command + args）

---

## 🐛 已知问题和解决方案

### 问题1: SSE 服务显示 inactive
**原因**: 启动延迟，discover_tools 时服务未就绪  
**解决**: 等待 2-3 秒后重新查询或重新注册

### 问题2: stdio 服务 Connection closed
**原因**: Node 版本不兼容  
**解决**: 使用 Node 22+，restart.sh 已配置

### 问题3: NPX 下载慢
**原因**: 首次下载包  
**解决**: 
- npx 有缓存，第二次快
- 或预先安装: `npm install -g 包名`

---

## 📚 关键文档

| 文档 | 说明 |
|------|------|
| `README.md` | 项目主文档 |
| `PROJECT_STRUCTURE.md` | 详细结构说明 |
| `PERSISTENCE_GUIDE.md` | 持久化功能指南 ⭐ |
| `AUTO_REGISTER_MCP.md` | AI 自动注册说明 |
| `RESTRUCTURE_SUMMARY.md` | 重构总结 |

---

## 🔄 持久化机制（重要！）

### 工作流程
```
注册服务 → 保存到 mcp_registry.json
         ↓
重启服务 → 自动读取 → 恢复所有服务
```

### 文件位置
`config/mcp_registry.json`

### 内容示例
```json
{
  "playwright_2": {
    "name": "playwright",
    "transport": "stdio",
    "command": "npx",
    "args": ["@playwright/mcp@latest"],
    "description": "Playwright browser automation"
  }
}
```

### 关键点
- ✅ 注册后自动保存
- ✅ 删除后自动更新
- ✅ 重启自动恢复
- ✅ NPX 有缓存，不重复下载

---

## 🎨 前端集成

### 获取服务列表
```javascript
// API 方式（推荐）
fetch('http://localhost:8000/servers')
  .then(res => res.json())
  .then(data => {
    // data.servers = [{name, transport, tools, status}]
  });

// 读取配置文件
fetch('/config/mcp_registry.json')
  .then(res => res.json())
  .then(config => {
    // config = {server_id: {name, transport, ...}}
  });
```

### 显示信息
- 服务名称
- 传输方式 (stdio/sse)
- 工具数量
- 运行状态 (active/inactive)
- 命令和参数（stdio）

---

## 🚀 快速开始（给下一个 AI）

```bash
# 1. 查看项目结构
./show_structure.sh

# 2. 检查服务状态
curl http://localhost:8000/health

# 3. 查看已注册服务
curl http://localhost:8000/servers | python3 -m json.tool

# 4. 查看持久化配置
cat config/mcp_registry.json

# 5. 如果需要重启
./restart.sh

# 6. 查看日志
tail -f log/manager.log
```

---

## 💡 用户偏好

1. **简洁明了**: 2 个核心目录 (manager/ + servers/)
2. **一键操作**: restart.sh 启动所有服务
3. **自动化**: AI 可以自动注册服务
4. **持久化**: 注册一次，永久有效
5. **清晰命名**: service.py, command_tools.py

---

## 🎯 下一步可能的需求

1. **前端界面**: 显示服务列表、注册新服务
2. **服务监控**: 自动重启失败的服务
3. **日志查看**: Web 界面查看日志
4. **批量管理**: 一键启用/禁用服务
5. **统计信息**: 工具调用次数、成功率

---

## 🔑 关键代码位置

### 主服务
- `manager/service.py` - FastAPI 入口
- `manager/llm_chat.py` - LLM 处理

### 工具服务
- `servers/command_tools.py` - 命令工具
  - 重要: 包含"注册MCP服务"工具
- `servers/macos_tools.py` - 系统工具

### 持久化
- `manager/service.py` 第 43-133 行 - `save_registry()` + `load_registry()`
- `manager/service.py` 第 305-318 行 - `lifespan()` 启动加载

### 注册工具
- `servers/command_tools.py` 第 226-328 行 - `register_mcp_service()`

---

## ✅ 验证清单

给下一个 AI：执行这些命令验证系统正常

```bash
# 1. 健康检查
curl http://localhost:8000/health
# 期望: {"status": "healthy", "servers": 3}

# 2. 服务列表
curl http://localhost:8000/servers
# 期望: 至少 2-3 个服务

# 3. 持久化文件
cat config/mcp_registry.json
# 期望: JSON 格式的服务配置

# 4. 日志无错误
tail -20 log/manager.log
# 期望: 无 ERROR 字样

# 5. 进程运行
ps aux | grep -E "(manager.service|command_tools|macos_tools)"
# 期望: 3 个进程
```

---

## 📞 调试技巧

### 查看日志
```bash
tail -f log/manager.log          # 主服务
tail -f log/command_tools.log    # 命令工具
tail -f log/macos_tools.log      # 系统工具
```

### 重启单个服务
```bash
# 只重启 manager
lsof -ti:8000 | xargs kill -9
python3 -m manager.service

# 只重启工具服务
lsof -ti:8002 | xargs kill -9
python3 servers/command_tools.py
```

### 清理持久化
```bash
# 如果需要重新开始
rm config/mcp_registry.json
./restart.sh
```

---

**更新时间**: 2025-10-15 20:25  
**项目状态**: ✅ 生产就绪  
**联系**: 如有问题查看文档或日志

---

## 🆕 最新更新 (2025-10-15 20:25)

### 1. LLM 配置 MCP 工具 ✨
- 新增 `servers/llm_config_mcp.py` (端口 8004)
- 6 个工具：通过对话管理 LLM 配置
- 使用：`帮我添加配置...` / `激活 p2` / `列出所有配置`

### 2. 配置页面优化
- 修复 OpenAI provider 空值检查
- 配置卡片 3 按钮 → 4 按钮 (2x2 布局)
- 新增"🔍 测试"按钮，一键测试配置
- 添加 emoji 图标，更直观

### 3. 服务列表更新
```
- command_tools (8002): 6 工具
- macos_tools (8003): 23 工具  
- context7 (stdio): 2 工具
- llm_config (8004): 6 工具 ✨ 新增
总计: 37 工具
```

---

## 🎉 总结

这个项目是一个完整的 MCP 服务管理系统：
- ✅ 结构清晰（2个核心目录）
- ✅ 功能完整（注册、持久化、自动恢复）
- ✅ 易于使用（一键启动、AI 自动注册）
- ✅ 文档齐全（10+ 个说明文档）
- ✅ 多 LLM 支持（OpenAI/Anthropic/Google）
- ✅ 工具管理（可通过对话管理 LLM 配置）

**直接开始工作，祝顺利！** 🚀
