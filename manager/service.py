#!/usr/bin/env python3
"""
MCP Manager - MCP服务管理 + FastAPI主入口
负责：服务注册、进程管理、工具调用、HTTP API
"""

import os
import json
import asyncio
from typing import List, Dict, Any, Optional
from datetime import datetime
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import uvicorn

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from fastmcp import Client
from manager.llm_handler import UnifiedLLMHandler
from manager.llm_config import LLMConfig, LLMConfigManager


# ============ MCP管理核心 ============

# MCP服务器注册表
mcp_servers: Dict[str, Dict] = {}

# stdio客户端连接（mcp库会自动管理进程）
stdio_clients: Dict[str, Dict] = {}

# 持久化配置文件路径
REGISTRY_FILE = "config/mcp_registry.json"


class MCPManager:
    """MCP服务管理器"""
    
    @staticmethod
    def save_registry():
        """保存服务注册表到文件"""
        try:
            # 只保存配置信息，不保存运行时状态
            registry = {}
            for server_id, server in mcp_servers.items():
                registry[server_id] = {
                    "name": server["name"],
                    "transport": server["transport"],
                    "description": server.get("description", ""),
                }
                
                if server["transport"] == "stdio":
                    registry[server_id]["command"] = server["command"]
                    registry[server_id]["args"] = server["args"]
                else:
                    registry[server_id]["endpoint"] = server["endpoint"]
            
            os.makedirs("config", exist_ok=True)
            with open(REGISTRY_FILE, "w", encoding="utf-8") as f:
                json.dump(registry, f, indent=2, ensure_ascii=False)
            
            print(f"Registry saved: {len(registry)} servers")
        except Exception as e:
            print(f"Failed to save registry: {e}")
    
    @staticmethod
    async def load_registry():
        """从文件加载并恢复服务"""
        if not os.path.exists(REGISTRY_FILE):
            print("No registry file found, skipping auto-restore")
            return
        
        try:
            with open(REGISTRY_FILE, "r", encoding="utf-8") as f:
                registry = json.load(f)
            
            print(f"Found {len(registry)} registered services, restoring...")
            
            for server_id, config in registry.items():
                try:
                    if config["transport"] == "stdio":
                        # 恢复 stdio 服务
                        success, error_msg = await MCPManager.start_stdio_process(
                            server_id, config["command"], config["args"]
                        )
                        if success:
                            tools = await MCPManager.discover_tools(
                                command=config["command"],
                                args=config["args"],
                                server_id=server_id
                            )
                            
                            mcp_servers[server_id] = {
                                "id": server_id,
                                "name": config["name"],
                                "transport": "stdio",
                                "command": config["command"],
                                "args": config["args"],
                                "description": config.get("description", ""),
                                "registered_at": datetime.utcnow().isoformat(),
                                "status": "active" if tools else "inactive",
                                "tools": tools
                            }
                            print(f"  ✅ Restored: {config['name']} ({len(tools)} tools)")
                        else:
                            print(f"  ❌ Failed to restore {config['name']}: {error_msg}")
                    
                    else:
                        # 恢复 SSE 服务 - 添加重试机制
                        tools = []
                        max_retries = 3
                        retry_delay = 1.0  # 秒
                        
                        for attempt in range(max_retries):
                            tools = await MCPManager.discover_tools(endpoint=config["endpoint"])
                            if tools:
                                break
                            if attempt < max_retries - 1:
                                print(f"  ⏳ {config['name']} not ready, retrying in {retry_delay}s... ({attempt + 1}/{max_retries})")
                                await asyncio.sleep(retry_delay)
                        
                        mcp_servers[server_id] = {
                            "id": server_id,
                            "name": config["name"],
                            "transport": "sse",
                            "endpoint": config["endpoint"],
                            "description": config.get("description", ""),
                            "registered_at": datetime.utcnow().isoformat(),
                            "status": "active" if tools else "inactive",
                            "tools": tools
                        }
                        
                        if tools:
                            print(f"  ✅ Restored: {config['name']} ({len(tools)} tools)")
                        else:
                            print(f"  ⚠️  Restored {config['name']} but no tools found (may need manual refresh)")
                
                except Exception as e:
                    print(f"  ❌ Failed to restore {config.get('name', server_id)}: {e}")
            
            print(f"Restoration complete: {len(mcp_servers)} services active")
        
        except Exception as e:
            print(f"Failed to load registry: {e}")
    
    @staticmethod
    async def start_stdio_process(server_id: str, command: str, args: List[str]) -> tuple[bool, str]:
        """启动stdio子进程，返回(成功状态, 错误信息)"""
        try:
            cmd_str = f"{command} {' '.join(args)}"
            print(f"Starting stdio process: {cmd_str}")
            
            # 使用mcp库的stdio_client创建transport
            server_params = StdioServerParameters(
                command=command,
                args=args or [],
                env=None
            )
            
            # stdio_client返回context manager，需要先进入
            transport_cm = stdio_client(server_params)
            transport = await transport_cm.__aenter__()
            stdio, write = transport  # 解包成读写通道
            
            # 创建ClientSession
            session_cm = ClientSession(stdio, write)
            session = await session_cm.__aenter__()
            
            # 初始化session
            await session.initialize()
            
            # 保存session和context manager（用于清理）
            stdio_clients[server_id] = {
                "session": session,
                "session_cm": session_cm,
                "transport_cm": transport_cm
            }
            
            print(f"Stdio client created for: {cmd_str}")
            return True, ""
            
        except Exception as e:
            error_msg = str(e)
            print(f"Failed to start stdio process: {error_msg}")
            return False, error_msg
    
    @staticmethod
    async def stop_stdio_process(server_id: str):
        """停止stdio子进程"""
        try:
            if server_id in stdio_clients:
                stdio_data = stdio_clients.pop(server_id)
                session_cm = stdio_data.get("session_cm")
                transport_cm = stdio_data.get("transport_cm")
                
                if session_cm:
                    try:
                        await session_cm.__aexit__(None, None, None)
                    except Exception as e:
                        print(f"Error closing session: {e}")
                
                if transport_cm:
                    try:
                        await transport_cm.__aexit__(None, None, None)
                        print(f"Stdio client closed for server: {server_id}")
                    except Exception as e:
                        print(f"Error closing transport: {e}")
                
        except Exception as e:
            print(f"Error stopping process for {server_id}: {e}")
    
    @staticmethod
    async def discover_tools(endpoint: Optional[str] = None, 
                            command: Optional[str] = None, 
                            args: Optional[List[str]] = None,
                            server_id: Optional[str] = None) -> List[Dict]:
        """发现MCP服务的工具"""
        try:
            if endpoint:
                # SSE transport
                if not endpoint.endswith('/sse'):
                    endpoint = f"{endpoint}/sse"
                
                async with Client(endpoint) as client:
                    tools = await client.list_tools()
                    return [
                        {
                            "name": tool.name,
                            "description": tool.description or "",
                            "parameters": tool.inputSchema if hasattr(tool, 'inputSchema') else {}
                        }
                        for tool in tools
                    ]
            
            elif command and server_id:
                # stdio transport
                if server_id in stdio_clients:
                    stdio_data = stdio_clients[server_id]
                    session = stdio_data["session"]
                    result = await session.list_tools()
                    return [
                        {
                            "name": tool.name,
                            "description": tool.description or "",
                            "parameters": tool.inputSchema if hasattr(tool, 'inputSchema') else {}
                        }
                        for tool in result.tools
                    ]
                else:
                    print(f"No stdio client found for server: {server_id}")
                    return []
            
        except Exception as e:
            print(f"Failed to discover tools: {e}")
        return []
    
    @staticmethod
    async def call_tool(endpoint: Optional[str] = None, 
                       tool_name: str = "", 
                       arguments: Dict = None,
                       server_id: Optional[str] = None) -> Dict:
        """调用MCP工具"""
        try:
            if endpoint:
                # SSE transport
                if not endpoint.endswith('/sse'):
                    endpoint = f"{endpoint}/sse"
                
                async with Client(endpoint) as client:
                    result = await client.call_tool(tool_name, arguments or {})
                    if result.content:
                        content_item = result.content[0]
                        if hasattr(content_item, 'text'):
                            try:
                                return json.loads(content_item.text)
                            except:
                                return {"result": content_item.text}
                        else:
                            return {"result": str(content_item)}
                    return {"result": "success"}
            
            elif server_id and server_id in stdio_clients:
                # stdio transport
                stdio_data = stdio_clients[server_id]
                session = stdio_data["session"]
                result = await session.call_tool(tool_name, arguments or {})
                if result.content:
                    content_item = result.content[0]
                    if hasattr(content_item, 'text'):
                        try:
                            return json.loads(content_item.text)
                        except:
                            return {"result": content_item.text}
                    else:
                        return {"result": str(content_item)}
                return {"result": "success"}
            
            else:
                return {"error": "No valid endpoint or server_id provided"}
                
        except Exception as e:
            return {"error": str(e)}
    
    @staticmethod
    async def cleanup_all():
        """清理所有stdio进程"""
        print("Cleaning up all stdio processes...")
        for server_id in list(stdio_clients.keys()):
            await MCPManager.stop_stdio_process(server_id)
        print("Cleanup complete")


# ============ FastAPI应用 ============

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    print("MCP Service starting up...")
    
    # 自动恢复已注册的服务
    await MCPManager.load_registry()
    
    yield
    
    print("MCP Service shutting down...")
    # 保存注册表
    MCPManager.save_registry()
    # 清理进程
    await MCPManager.cleanup_all()


app = FastAPI(title="MCP Service", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ============ 数据模型 ============

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    model: str = "qwen-max"
    messages: List[ChatMessage]
    use_tools: bool = True
    server_ids: Optional[List[str]] = None
    tool_ids: Optional[List[str]] = None
    system_prompt: Optional[str] = None

class RegisterRequest(BaseModel):
    name: str
    endpoint: Optional[str] = None
    command: Optional[str] = None
    args: Optional[List[str]] = None
    headers: Optional[Dict[str, str]] = None  # HTTP headers for SSE transport
    description: Optional[str] = None


# ============ 初始化LLM配置和处理器 ============

# 保留旧的环境变量以便向后兼容
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")

# 初始化 LLM 配置管理器
llm_config_manager = LLMConfigManager()

# 初始化统一 LLM 处理器
llm_handler = UnifiedLLMHandler(llm_config_manager, MCPManager, mcp_servers)


# ============ MCP管理路由 ============

@app.post("/register")
async def register_server(request: RegisterRequest):
    """注册MCP服务器"""
    if not request.endpoint and not request.command:
        raise HTTPException(status_code=400, detail="Either 'endpoint' or 'command' required")
    
    if request.endpoint and request.command:
        raise HTTPException(status_code=400, detail="Cannot specify both 'endpoint' and 'command'")
    
    server_id = f"{request.name}_{len(mcp_servers)}"
    
    # 检查重复
    for server in mcp_servers.values():
        if request.endpoint:
            if server["name"] == request.name and server.get("endpoint") == request.endpoint:
                return {"error": "Server already registered", "existing_server": server}
        elif request.command:
            if server["name"] == request.name and server.get("command") == request.command:
                return {"error": "Server already registered", "existing_server": server}
    
    # 处理stdio
    if request.command:
        success, error_msg = await MCPManager.start_stdio_process(server_id, request.command, request.args or [])
        if not success:
            raise HTTPException(status_code=500, detail=f"Failed to start stdio process: {error_msg}")
        
        tools = await MCPManager.discover_tools(
            command=request.command,
            args=request.args,
            server_id=server_id
        )
        
        mcp_servers[server_id] = {
            "id": server_id,
            "name": request.name,
            "transport": "stdio",
            "command": request.command,
            "args": request.args,
            "description": request.description,
            "registered_at": datetime.utcnow().isoformat(),
            "status": "active" if tools else "inactive",
            "tools": tools
        }
    
    # 处理SSE
    else:
        tools = await MCPManager.discover_tools(endpoint=request.endpoint)
        
        mcp_servers[server_id] = {
            "id": server_id,
            "name": request.name,
            "transport": "sse",
            "endpoint": request.endpoint,
            "description": request.description,
            "registered_at": datetime.utcnow().isoformat(),
            "status": "active" if tools else "inactive",
            "tools": tools
        }
    
    print(f"Registered MCP server: {mcp_servers[server_id]}")
    
    # 保存到持久化存储
    MCPManager.save_registry()
    
    return mcp_servers[server_id]


@app.get("/servers")
async def list_servers():
    """列出所有MCP服务器"""
    return {"servers": list(mcp_servers.values())}


@app.delete("/servers/{server_id}")
async def delete_server(server_id: str):
    """删除MCP服务器"""
    if server_id not in mcp_servers:
        raise HTTPException(status_code=404, detail="Server not found")
    
    deleted_server = mcp_servers.pop(server_id)
    
    if deleted_server.get("transport") == "stdio":
        await MCPManager.stop_stdio_process(server_id)
    
    # 更新持久化存储
    MCPManager.save_registry()
    
    return {"message": f"Server '{deleted_server['name']}' deleted successfully"}


@app.post("/config/import")
async def import_config(config: Dict[str, Any]):
    """
    导入MCP配置
    
    支持格式：
    {
      "mcpServers": {
        "server_name": {
          "url": "http://...",  // SSE方式
          "description": "..."
        },
        "another_server": {
          "command": "npx",     // stdio方式
          "args": ["-y", "..."],
          "description": "..."
        }
      }
    }
    """
    if "mcpServers" not in config:
        raise HTTPException(status_code=400, detail="Invalid config format")
    
    results = {"success": [], "failed": [], "skipped": []}
    mcp_servers_config = config["mcpServers"]
    
    # 支持对象和数组
    if isinstance(mcp_servers_config, list):
        servers_to_process = [(item.get("name", f"server_{i}"), item) 
                             for i, item in enumerate(mcp_servers_config)]
    elif isinstance(mcp_servers_config, dict):
        servers_to_process = list(mcp_servers_config.items())
    else:
        raise HTTPException(status_code=400, detail="mcpServers must be object or array")
    
    for server_name, server_config in servers_to_process:
        try:
            has_url = "url" in server_config
            has_command = "command" in server_config
            
            if not has_url and not has_command:
                results["skipped"].append({
                    "name": server_name,
                    "reason": "Must provide 'url' or 'command'"
                })
                continue
            
            if has_url and has_command:
                results["skipped"].append({
                    "name": server_name,
                    "reason": "Cannot specify both"
                })
                continue
            
            description = server_config.get("description", "")
            server_id = f"{server_name}_{len(mcp_servers)}"
            
            # 检查重复
            already_exists = False
            for server in mcp_servers.values():
                if server["name"] == server_name:
                    if has_url and server.get("endpoint") == server_config["url"]:
                        results["skipped"].append({"name": server_name, "reason": "Already registered"})
                        already_exists = True
                        break
                    elif has_command and server.get("command") == server_config["command"]:
                        results["skipped"].append({"name": server_name, "reason": "Already registered"})
                        already_exists = True
                        break
            
            if already_exists:
                continue
            
            # 处理stdio
            if has_command:
                command = server_config["command"]
                args = server_config.get("args", [])
                
                success, error_msg = await MCPManager.start_stdio_process(server_id, command, args)
                if not success:
                    results["failed"].append({
                        "name": server_name,
                        "error": f"Failed to start process: {error_msg}"
                    })
                    continue
                
                tools = await MCPManager.discover_tools(command=command, args=args, server_id=server_id)
                
                mcp_servers[server_id] = {
                    "id": server_id,
                    "name": server_name,
                    "transport": "stdio",
                    "command": command,
                    "args": args,
                    "description": description,
                    "registered_at": datetime.utcnow().isoformat(),
                    "status": "active" if tools else "inactive",
                    "tools": tools
                }
            
            # 处理SSE
            else:
                endpoint = server_config["url"]
                tools = await MCPManager.discover_tools(endpoint=endpoint)
                
                mcp_servers[server_id] = {
                    "id": server_id,
                    "name": server_name,
                    "transport": "sse",
                    "endpoint": endpoint,
                    "description": description,
                    "registered_at": datetime.utcnow().isoformat(),
                    "status": "active" if tools else "inactive",
                    "tools": tools
                }
            
            results["success"].append({
                "id": server_id,
                "name": server_name,
                "tools_count": len(tools)
            })
            
        except Exception as e:
            results["failed"].append({"name": server_name, "error": str(e)})
    
    # 保存到持久化存储
    if results["success"]:
        MCPManager.save_registry()
    
    return {
        "imported": len(results["success"]),
        "failed": len(results["failed"]),
        "skipped": len(results["skipped"]),
        "details": results
    }


# ============ LLM聊天路由 ============

@app.post("/chat/completions")
async def chat_completion(request: ChatRequest):
    """OpenAI兼容的聊天完成"""
    try:
        messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]
        
        # 如果没有提供 system_prompt 且启用了工具，使用默认的强化提示
        system_prompt = request.system_prompt
        if system_prompt is None and request.use_tools:
            system_prompt = """You are a helpful AI assistant with access to various tools.

IMPORTANT RULES:
1. When you need to accomplish a task, ACTUALLY CALL THE TOOLS - don't just describe what you would do
2. You can call multiple tools sequentially - call one, see the result, then decide what to do next
3. Never fabricate or simulate tool results - always make real tool calls
4. If a task requires multiple steps, call the tools one by one in the correct order
5. Wait for actual tool results before proceeding to the next step

Example workflow for "navigate to example.com and take a screenshot":
- First: Call playwright_browser_navigate with {"url": "https://example.com"}
- Wait for result
- Then: Call playwright_browser_take_screenshot with appropriate parameters
- Wait for result
- Finally: Provide summary of what was accomplished

Always prioritize ACTUALLY USING TOOLS over describing what you would do."""
        
        result = await llm_handler.chat_completion(
            messages=messages,
            use_tools=request.use_tools,
            server_ids=request.server_ids,
            tool_ids=request.tool_ids,
            system_prompt=system_prompt,
            config_id=None  # 使用当前激活的配置
        )
        
        return result
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """SSE流式聊天完成"""
    async def generate():
        try:
            messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]
            
            # 如果没有提供 system_prompt 且启用了工具，使用默认的强化提示
            system_prompt = request.system_prompt
            if system_prompt is None and request.use_tools:
                system_prompt = """You are a helpful AI assistant with access to various tools.

IMPORTANT RULES:
1. When you need to accomplish a task, ACTUALLY CALL THE TOOLS - don't just describe what you would do
2. You can call multiple tools sequentially - call one, see the result, then decide what to do next
3. Never fabricate or simulate tool results - always make real tool calls
4. If a task requires multiple steps, call the tools one by one in the correct order
5. Wait for actual tool results before proceeding to the next step

Always prioritize ACTUALLY USING TOOLS over describing what you would do."""
            
            async for chunk in llm_handler.chat_stream(
                messages=messages,
                use_tools=request.use_tools,
                server_ids=request.server_ids,
                tool_ids=request.tool_ids,
                system_prompt=system_prompt,
                config_id=None  # 使用当前激活的配置
            ):
                yield chunk
                
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'error': str(e)})}\n\n"
    
    return StreamingResponse(generate(), media_type="text/event-stream")


# ============ LLM 配置管理 API ============

@app.get("/llm/configs")
def list_llm_configs():
    """列出所有 LLM 配置"""
    configs = llm_config_manager.list_configs()
    # 隐藏 API key
    return {
        "configs": [
            {
                **config.model_dump(),
                "api_key": config.api_key[:8] + "..." if config.api_key else None
            }
            for config in configs
        ]
    }


@app.get("/llm/configs/{config_id}")
def get_llm_config(config_id: str):
    """获取指定配置"""
    config = llm_config_manager.get_config(config_id)
    if not config:
        raise HTTPException(status_code=404, detail="Config not found")
    
    # 隐藏 API key
    return {
        **config.model_dump(),
        "api_key": config.api_key[:8] + "..." if config.api_key else None
    }


@app.post("/llm/configs")
def create_llm_config(config: LLMConfig):
    """创建新配置"""
    try:
        added_config = llm_config_manager.add_config(config)
        return {
            "success": True,
            "config": added_config.model_dump()
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.put("/llm/configs/{config_id}")
def update_llm_config(config_id: str, updates: Dict[str, Any]):
    """更新配置"""
    updated_config = llm_config_manager.update_config(config_id, updates)
    if not updated_config:
        raise HTTPException(status_code=404, detail="Config not found")
    
    return {
        "success": True,
        "config": updated_config.model_dump()
    }


@app.delete("/llm/configs/{config_id}")
def delete_llm_config(config_id: str):
    """删除配置"""
    success = llm_config_manager.delete_config(config_id)
    if not success:
        raise HTTPException(status_code=404, detail="Config not found")
    
    return {"success": True, "message": "Config deleted"}


@app.post("/llm/configs/{config_id}/activate")
def activate_llm_config(config_id: str):
    """激活配置"""
    success = llm_config_manager.set_active(config_id)
    if not success:
        raise HTTPException(status_code=404, detail="Config not found")
    
    return {"success": True, "message": "Config activated"}


@app.post("/llm/configs/test")
async def test_llm_config(config: LLMConfig):
    """测试 LLM 配置连接（用于新建配置测试）"""
    try:
        provider = llm_handler.get_provider(config)
        result = await provider.test_connection(model=config.model)
        return result
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "models": None
        }


@app.post("/llm/configs/{config_id}/test")
async def test_llm_config_by_id(config_id: str):
    """测试已保存的 LLM 配置连接（使用完整 API key）"""
    try:
        # 从配置管理器获取完整配置（包含完整 API key）
        config = llm_config_manager.get_config(config_id)
        if not config:
            return {
                "success": False,
                "error": f"配置不存在: {config_id}",
                "models": None
            }
        
        provider = llm_handler.get_provider(config)
        result = await provider.test_connection(model=config.model)
        
        return result
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "models": None
        }


# ============ 健康检查 ============

@app.get("/health")
def health():
    """健康检查"""
    active_config = llm_config_manager.get_active_config()
    return {
        "service": "MCP Service",
        "servers": len(mcp_servers),
        "llm_configs": len(llm_config_manager.configs),
        "active_llm": active_config.name if active_config else None,
        "status": "healthy"
    }


# ============ 静态文件 ============

app.mount("/", StaticFiles(directory=".", html=True), name="static")


# ============ 主入口 ============

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
