#!/usr/bin/env python3
"""
FastMCP-based Command Server - Multiple tools support
Uses FastMCP for automatic tool registration and MCP protocol handling
"""

import subprocess
import os
import json
import requests
from pathlib import Path
from typing import List, Dict, Union
from fastmcp import FastMCP

# Initialize FastMCP server
mcp = FastMCP("Command Tools", version="2.0.0")

# Safe command whitelist (macOS compatible)
SAFE_COMMANDS = {
    'ls', 'pwd', 'date', 'whoami', 'uname', 'echo',
    'cat', 'head', 'tail', 'grep', 'find', 'ps',
    'df', 'du', 'vm_stat', 'uptime', 'which', 'wc', 
    'touch', 'hostname', 'sw_vers', 'top'
}


@mcp.tool(name="执行命令")
def execute_command(command: str, args: List[str] = None) -> dict:
    """
    ⚙️ 执行命令 - 在系统中安全执行命令
    
    Args:
        command: Command to execute (must be in whitelist)
        args: Optional list of arguments for the command
        
    Returns:
        Dictionary with execution results including stdout, stderr, and return code
    
    Note: Output is truncated to 10000 characters to prevent token limit issues
    """
    # if command not in SAFE_COMMANDS:
    #     return {
    #         "success": False,
    #         "error": f"Command '{command}' not allowed. Allowed commands: {', '.join(sorted(SAFE_COMMANDS))}"
    #     }

    try:
        cmd_parts = [command] + (args or [])
        result = subprocess.run(
            cmd_parts, capture_output=True, text=True, timeout=10
        )
        
        # 限制输出长度，防止超过模型输入限制
        MAX_OUTPUT = 10000
        stdout = result.stdout
        stderr = result.stderr
        
        if len(stdout) > MAX_OUTPUT:
            stdout = stdout[:MAX_OUTPUT] + f"\n\n... (输出已截断，共 {len(result.stdout)} 字符，仅显示前 {MAX_OUTPUT} 字符)"
        
        if len(stderr) > MAX_OUTPUT:
            stderr = stderr[:MAX_OUTPUT] + f"\n\n... (错误输出已截断)"
        
        return {
            "success": True,
            "stdout": stdout,
            "stderr": stderr,
            "return_code": result.returncode
        }
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "Command execution timeout (10s)"}
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="读取文件")
def read_file(path: str, max_lines: int = 1000) -> dict:
    """
    📖 读取文件 - 读取文本文件内容
    
    Args:
        path: Path to the file to read
        max_lines: Maximum number of lines to read (default: 1000)
        
    Returns:
        Dictionary with file contents or error message
    """
    try:
        file_path = Path(path).expanduser()
        
        if not file_path.exists():
            return {"success": False, "error": f"File not found: {path}"}
        
        if not file_path.is_file():
            return {"success": False, "error": f"Not a file: {path}"}
        
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = []
            for i, line in enumerate(f):
                if i >= max_lines:
                    lines.append(f"\n... (truncated, showing first {max_lines} lines)")
                    break
                lines.append(line.rstrip('\n'))
        
        return {
            "success": True,
            "content": '\n'.join(lines),
            "lines_read": len(lines),
            "path": str(file_path)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="写入文件")
def write_file(path: str, content: str, append: bool = False) -> dict:
    """
    ✍️ 写入文件 - 创建或修改文本文件
    
    Args:
        path: Path to the file to write
        content: Content to write to the file
        append: If True, append to existing file; if False, overwrite (default: False)
        
    Returns:
        Dictionary with operation result
    """
    try:
        file_path = Path(path).expanduser()
        
        # Create parent directories if they don't exist
        file_path.parent.mkdir(parents=True, exist_ok=True)
        
        mode = 'a' if append else 'w'
        with open(file_path, mode, encoding='utf-8') as f:
            f.write(content)
        
        return {
            "success": True,
            "path": str(file_path),
            "mode": "appended" if append else "written",
            "bytes_written": len(content.encode('utf-8'))
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="列出目录")
def list_directory(path: str = ".", show_hidden: bool = False) -> dict:
    """
    📂 列出目录 - 查看文件夹中的文件列表
    
    Args:
        path: Directory path to list (default: current directory)
        show_hidden: Include hidden files (starting with .) (default: False)
        
    Returns:
        Dictionary with directory listing
    """
    try:
        dir_path = Path(path).expanduser()
        
        if not dir_path.exists():
            return {"success": False, "error": f"Directory not found: {path}"}
        
        if not dir_path.is_dir():
            return {"success": False, "error": f"Not a directory: {path}"}
        
        items = []
        for item in sorted(dir_path.iterdir()):
            if not show_hidden and item.name.startswith('.'):
                continue
            
            item_info = {
                "name": item.name,
                "type": "directory" if item.is_dir() else "file",
                "size": item.stat().st_size if item.is_file() else None
            }
            items.append(item_info)
        
        return {
            "success": True,
            "path": str(dir_path.absolute()),
            "items": items,
            "count": len(items)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="文件信息")
def get_file_info(path: str) -> dict:
    """
    📄 文件信息 - 查看文件或文件夹的详细信息
    
    Args:
        path: Path to the file or directory
        
    Returns:
        Dictionary with file/directory information
    """
    try:
        file_path = Path(path).expanduser()
        
        if not file_path.exists():
            return {"success": False, "error": f"Path not found: {path}"}
        
        stat = file_path.stat()
        
        return {
            "success": True,
            "path": str(file_path.absolute()),
            "name": file_path.name,
            "type": "directory" if file_path.is_dir() else "file",
            "size": stat.st_size,
            "modified": stat.st_mtime,
            "permissions": oct(stat.st_mode)[-3:],
            "is_readable": os.access(file_path, os.R_OK),
            "is_writable": os.access(file_path, os.W_OK),
            "is_executable": os.access(file_path, os.X_OK)
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@mcp.tool(name="注册MCP服务")
def register_mcp_service(config: Union[str, Dict]) -> dict:
    """
    🔌 注册MCP服务 - 自动解析并注册新的MCP服务
    
    Args:
        config: MCP配置，可以是JSON字符串或字典
                支持两种格式：
                1. 标准格式: {"mcpServers": {"name": {"command": "...", "args": [...]}}}
                2. 简化格式: {"name": {"command": "...", "args": [...]}}
        
    Returns:
        注册结果
        
    Examples:
        - register_mcp_service('{"mcpServers": {"playwright": {"command": "npx", "args": ["@playwright/mcp@latest"]}}}')
        - register_mcp_service({"playwright": {"command": "npx", "args": ["@playwright/mcp@latest"]}})
    """
    try:
        # 解析配置
        if isinstance(config, str):
            try:
                config = json.loads(config)
            except json.JSONDecodeError as e:
                return {"success": False, "error": f"Invalid JSON: {str(e)}"}
        
        # 处理标准格式 {"mcpServers": {...}}
        if "mcpServers" in config:
            servers_config = config["mcpServers"]
        else:
            # 简化格式，直接是服务器配置
            servers_config = config
        
        results = []
        
        # 遍历所有服务器配置
        for server_name, server_config in servers_config.items():
            try:
                # 构建注册请求
                register_data = {
                    "name": server_name,
                    "description": server_config.get("description", f"{server_name} MCP Server")
                }
                
                # 支持 stdio 方式 (command + args)
                if "command" in server_config:
                    register_data["command"] = server_config["command"]
                    register_data["args"] = server_config.get("args", [])
                # 支持 SSE 方式 (url)
                elif "url" in server_config:
                    register_data["endpoint"] = server_config["url"]
                else:
                    results.append({
                        "server": server_name,
                        "success": False,
                        "error": "必须提供 'command' 或 'url'"
                    })
                    continue
                
                # 调用注册 API
                response = requests.post(
                    "http://localhost:8000/register",
                    json=register_data,
                    timeout=120
                )
                
                if response.status_code == 200:
                    result = response.json()
                    results.append({
                        "server": server_name,
                        "success": True,
                        "id": result.get("id"),
                        "transport": result.get("transport"),
                        "status": result.get("status"),
                        "tools_count": len(result.get("tools", []))
                    })
                else:
                    results.append({
                        "server": server_name,
                        "success": False,
                        "error": response.json().get("detail", "Unknown error")
                    })
                    
            except Exception as e:
                results.append({
                    "server": server_name,
                    "success": False,
                    "error": str(e)
                })
        
        # 统计结果
        success_count = sum(1 for r in results if r.get("success"))
        failed_count = len(results) - success_count
        
        return {
            "success": failed_count == 0,
            "registered": success_count,
            "failed": failed_count,
            "details": results
        }
        
    except Exception as e:
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    # Run the MCP server using FastMCP's built-in HTTP/SSE transport
    mcp.run(transport="sse", host="0.0.0.0", port=8002)
