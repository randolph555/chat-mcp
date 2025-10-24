#!/usr/bin/env python3
"""
LLM 配置管理 MCP 服务
提供工具来添加、激活、管理 LLM 配置
"""

import httpx
from fastmcp import FastMCP

# 创建 MCP 服务器
mcp = FastMCP("LLM Config Manager")

# Manager 服务的 API 地址
MANAGER_API = "http://localhost:8000"


@mcp.tool()
async def add_llm_config(
    name: str,
    provider: str,
    model: str,
    api_key: str,
    base_url: str = ""
) -> dict:
    """
    ➕ 添加 LLM 配置
    
    添加一个新的 LLM 配置到系统中。
    
    Args:
        name: 配置名称，例如 "p1", "GPT-4", "Claude 3.5"
        provider: LLM 厂商，可选值：
            - openai: OpenAI 或兼容接口（如通义千问、DeepSeek等）
            - anthropic: Anthropic (Claude)
            - google: Google (Gemini)
        model: 模型名称，例如：
            - openai: gpt-4, gpt-3.5-turbo, qwen-max, deepseek-chat
            - anthropic: claude-3-5-sonnet-20241022, claude-3-opus-20240229
            - google: gemini-1.5-pro, gemini-1.5-flash
        api_key: API 密钥，例如 sk-xxxxx
        base_url: API 端点 URL（可选），例如：
            - OpenAI: https://api.openai.com/v1
            - 通义千问: https://dashscope.aliyuncs.com/compatible-mode/v1
            - 自定义: https://your-proxy.com/v1
    
    Returns:
        包含添加结果的字典
    
    Examples:
        - add_llm_config("p1", "openai", "claude-sonnet-4.5", "sk-xxx", "https://veloera.henryyang.net/v1")
        - add_llm_config("GPT-4", "openai", "gpt-4", "sk-xxx", "https://api.openai.com/v1")
        - add_llm_config("Claude", "anthropic", "claude-3-5-sonnet-20241022", "sk-ant-xxx")
    """
    try:
        # 自动生成配置 ID
        config_id = name.lower().replace(' ', '_').replace('-', '_')
        
        # 构建配置数据
        config_data = {
            "id": config_id,
            "name": name,
            "provider": provider.lower(),
            "model": model,
            "api_key": api_key,
            "base_url": base_url if base_url else None,
            "is_active": False,
            "temperature": 0.7,
            "max_tokens": None
        }
        
        # 调用 Manager API
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{MANAGER_API}/llm/configs",
                json=config_data,
                timeout=10.0
            )
            
            if response.status_code == 200:
                result = response.json()
                return {
                    "success": True,
                    "message": f"✅ 成功添加配置 '{name}'",
                    "config_id": config_id,
                    "details": result
                }
            else:
                error_detail = response.json().get("detail", "未知错误")
                return {
                    "success": False,
                    "message": f"❌ 添加失败: {error_detail}",
                    "error": error_detail
                }
    
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 操作失败: {str(e)}",
            "error": str(e)
        }


@mcp.tool()
async def activate_llm(config_name: str) -> dict:
    """
    ✅ 激活/切换 LLM 配置
    
    将指定的 LLM 配置设置为当前使用的模型。
    
    Args:
        config_name: 配置名称或 ID，例如 "p1", "GPT-4"
    
    Returns:
        包含激活结果的字典
    
    Examples:
        - activate_llm("p1")  # 激活名为 p1 的配置
        - activate_llm("GPT-4")  # 激活名为 GPT-4 的配置
    """
    try:
        # 先获取所有配置
        async with httpx.AsyncClient() as client:
            list_response = await client.get(
                f"{MANAGER_API}/llm/configs",
                timeout=10.0
            )
            
            if list_response.status_code != 200:
                return {
                    "success": False,
                    "message": "❌ 无法获取配置列表",
                    "error": "API 请求失败"
                }
            
            configs = list_response.json().get("configs", [])
            
            # 查找匹配的配置
            config_id = None
            config_full_name = None
            
            for config in configs:
                # 匹配名称或 ID
                if (config["name"].lower() == config_name.lower() or 
                    config["id"].lower() == config_name.lower()):
                    config_id = config["id"]
                    config_full_name = config["name"]
                    break
            
            if not config_id:
                available = ", ".join([c["name"] for c in configs])
                return {
                    "success": False,
                    "message": f"❌ 未找到配置 '{config_name}'",
                    "available_configs": available
                }
            
            # 激活配置
            activate_response = await client.post(
                f"{MANAGER_API}/llm/configs/{config_id}/activate",
                timeout=10.0
            )
            
            if activate_response.status_code == 200:
                return {
                    "success": True,
                    "message": f"✅ 已激活配置 '{config_full_name}'",
                    "active_config": config_full_name,
                    "config_id": config_id
                }
            else:
                return {
                    "success": False,
                    "message": f"❌ 激活失败",
                    "error": activate_response.text
                }
    
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 操作失败: {str(e)}",
            "error": str(e)
        }


@mcp.tool()
async def list_llm_configs() -> dict:
    """
    📋 列出所有 LLM 配置
    
    显示系统中所有已配置的 LLM 模型。
    
    Returns:
        包含所有配置的字典
    
    Examples:
        - list_llm_configs()
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{MANAGER_API}/llm/configs",
                timeout=10.0
            )
            
            if response.status_code == 200:
                data = response.json()
                configs = data.get("configs", [])
                
                if not configs:
                    return {
                        "success": True,
                        "message": "📭 暂无配置",
                        "configs": []
                    }
                
                # 格式化配置列表
                formatted_configs = []
                active_config = None
                
                for config in configs:
                    formatted = {
                        "name": config["name"],
                        "id": config["id"],
                        "provider": config["provider"],
                        "model": config["model"],
                        "is_active": config["is_active"],
                        "base_url": config.get("base_url", "默认")
                    }
                    formatted_configs.append(formatted)
                    
                    if config["is_active"]:
                        active_config = config["name"]
                
                return {
                    "success": True,
                    "message": f"📋 共 {len(configs)} 个配置",
                    "active_config": active_config,
                    "configs": formatted_configs
                }
            else:
                return {
                    "success": False,
                    "message": "❌ 获取配置列表失败",
                    "error": response.text
                }
    
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 操作失败: {str(e)}",
            "error": str(e)
        }


@mcp.tool()
async def get_active_llm() -> dict:
    """
    🎯 获取当前激活的 LLM 配置
    
    显示当前正在使用的 LLM 模型。
    
    Returns:
        包含当前激活配置信息的字典
    
    Examples:
        - get_active_llm()
    """
    try:
        async with httpx.AsyncClient() as client:
            response = await client.get(
                f"{MANAGER_API}/llm/configs",
                timeout=10.0
            )
            
            if response.status_code == 200:
                data = response.json()
                configs = data.get("configs", [])
                
                for config in configs:
                    if config["is_active"]:
                        return {
                            "success": True,
                            "message": f"🎯 当前使用: {config['name']}",
                            "active_config": {
                                "name": config["name"],
                                "provider": config["provider"],
                                "model": config["model"],
                                "base_url": config.get("base_url", "默认")
                            }
                        }
                
                return {
                    "success": True,
                    "message": "⚠️ 没有激活的配置",
                    "active_config": None
                }
            else:
                return {
                    "success": False,
                    "message": "❌ 获取信息失败",
                    "error": response.text
                }
    
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 操作失败: {str(e)}",
            "error": str(e)
        }


@mcp.tool()
async def delete_llm_config(config_name: str) -> dict:
    """
    🗑️ 删除 LLM 配置
    
    从系统中删除指定的 LLM 配置。
    
    Args:
        config_name: 配置名称或 ID
    
    Returns:
        包含删除结果的字典
    
    Examples:
        - delete_llm_config("p1")
    """
    try:
        # 先获取配置列表找到 ID
        async with httpx.AsyncClient() as client:
            list_response = await client.get(
                f"{MANAGER_API}/llm/configs",
                timeout=10.0
            )
            
            if list_response.status_code != 200:
                return {
                    "success": False,
                    "message": "❌ 无法获取配置列表"
                }
            
            configs = list_response.json().get("configs", [])
            config_id = None
            
            for config in configs:
                if (config["name"].lower() == config_name.lower() or 
                    config["id"].lower() == config_name.lower()):
                    config_id = config["id"]
                    break
            
            if not config_id:
                return {
                    "success": False,
                    "message": f"❌ 未找到配置 '{config_name}'"
                }
            
            # 删除配置
            delete_response = await client.delete(
                f"{MANAGER_API}/llm/configs/{config_id}",
                timeout=10.0
            )
            
            if delete_response.status_code == 200:
                return {
                    "success": True,
                    "message": f"✅ 已删除配置 '{config_name}'"
                }
            else:
                return {
                    "success": False,
                    "message": f"❌ 删除失败",
                    "error": delete_response.text
                }
    
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 操作失败: {str(e)}",
            "error": str(e)
        }


@mcp.tool()
async def test_llm_config(
    provider: str,
    model: str,
    api_key: str,
    base_url: str = ""
) -> dict:
    """
    🔍 测试 LLM 配置连接
    
    在保存前测试配置是否有效。
    
    Args:
        provider: LLM 厂商 (openai/anthropic/google)
        model: 模型名称
        api_key: API 密钥
        base_url: API 端点 URL（可选）
    
    Returns:
        包含测试结果的字典
    
    Examples:
        - test_llm_config("openai", "gpt-4", "sk-xxx", "https://api.openai.com/v1")
    """
    try:
        test_data = {
            "id": "test",
            "name": "测试配置",
            "provider": provider.lower(),
            "model": model,
            "api_key": api_key,
            "base_url": base_url if base_url else None,
            "temperature": 0.7,
            "max_tokens": None
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{MANAGER_API}/llm/configs/test",
                json=test_data,
                timeout=30.0
            )
            
            if response.status_code == 200:
                result = response.json()
                if result.get("success"):
                    models_info = ""
                    if result.get("models"):
                        models_info = f" (检测到 {len(result['models'])} 个模型)"
                    
                    return {
                        "success": True,
                        "message": f"✅ 连接成功{models_info}",
                        "models": result.get("models")
                    }
                else:
                    return {
                        "success": False,
                        "message": f"❌ 连接失败: {result.get('error', '未知错误')}",
                        "error": result.get("error")
                    }
            else:
                return {
                    "success": False,
                    "message": "❌ 测试失败",
                    "error": response.text
                }
    
    except Exception as e:
        return {
            "success": False,
            "message": f"❌ 测试失败: {str(e)}",
            "error": str(e)
        }


if __name__ == "__main__":
    # 运行服务器
    mcp.run(transport="sse", port=8004)
