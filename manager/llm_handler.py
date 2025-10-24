"""
统一 LLM 处理器
负责：厂商路由、多轮工具调用、流式处理
"""

import json
from typing import List, Dict, Any, Optional, AsyncIterator
from .llm_config import LLMConfig, LLMConfigManager
from .llm_providers import OpenAIProvider, AnthropicProvider, GoogleProvider
from .llm_providers.base import BaseLLMProvider


class UnifiedLLMHandler:
    """统一 LLM 处理器"""
    
    def __init__(self, config_manager: LLMConfigManager, mcp_manager, mcp_servers_ref):
        self.config_manager = config_manager
        self.mcp_manager = mcp_manager
        self.mcp_servers = mcp_servers_ref
        self.providers: Dict[str, BaseLLMProvider] = {}
    
    def get_provider(self, config: LLMConfig) -> BaseLLMProvider:
        """获取或创建厂商适配器"""
        # 检查缓存的 provider 是否需要更新（比较 API key 和 base_url）
        cached_provider = self.providers.get(config.id)
        if cached_provider:
            # 检查关键配置是否变化
            needs_refresh = False
            if isinstance(cached_provider, (OpenAIProvider, AnthropicProvider, GoogleProvider)):
                # 比较 API key 和 base_url
                if (getattr(cached_provider.client, 'api_key', None) != config.api_key or
                    str(getattr(cached_provider.client, 'base_url', None)) != config.base_url):
                    needs_refresh = True
            
            if not needs_refresh:
                return cached_provider
            else:
                # 清除过期的缓存
                del self.providers[config.id]
        
        # 根据厂商类型创建适配器
        if config.provider == "openai":
            provider = OpenAIProvider(
                api_key=config.api_key,
                base_url=config.base_url
            )
        elif config.provider == "anthropic":
            provider = AnthropicProvider(
                api_key=config.api_key,
                base_url=config.base_url
            )
        elif config.provider == "google":
            provider = GoogleProvider(
                api_key=config.api_key,
                base_url=config.base_url
            )
        else:
            raise ValueError(f"Unsupported provider: {config.provider}")
        
        self.providers[config.id] = provider
        return provider
    
    def clear_provider_cache(self, config_id: Optional[str] = None):
        """清除 provider 缓存"""
        if config_id:
            self.providers.pop(config_id, None)
        else:
            self.providers.clear()
    
    def _build_tool_mapping(self,
                           use_tools: bool,
                           server_ids: Optional[List[str]] = None,
                           tool_ids: Optional[List[str]] = None) -> tuple:
        """构建工具列表和映射关系（与原来的逻辑相同）"""
        tools = []
        tool_mapping = {}
        
        if not use_tools:
            return tools, tool_mapping
        
        # 精确工具选择
        if tool_ids:
            for tool_id in tool_ids:
                parts = tool_id.split(':', 1)
                if len(parts) != 2:
                    continue
                
                service_id, tool_name_to_find = parts
                server = self.mcp_servers.get(service_id)
                if not server:
                    continue
                
                for tool in server.get("tools", []):
                    if tool["name"] == tool_name_to_find:
                        full_tool_name = f"{server['name']}_{tool['name']}"
                        tools.append({
                            "type": "function",
                            "function": {
                                "name": full_tool_name,
                                "description": tool["description"],
                                "parameters": tool["parameters"]
                            }
                        })
                        tool_mapping[full_tool_name] = {
                            "server_id": server["id"],
                            "transport": server.get("transport", "sse"),
                            "endpoint": server.get("endpoint"),
                            "tool_name": tool["name"]
                        }
                        break
        
        # 服务级别选择
        elif server_ids:
            selected_servers = [self.mcp_servers[sid] for sid in server_ids if sid in self.mcp_servers]
            for server in selected_servers:
                for tool in server.get("tools", []):
                    tool_name = f"{server['name']}_{tool['name']}"
                    tools.append({
                        "type": "function",
                        "function": {
                            "name": tool_name,
                            "description": tool["description"],
                            "parameters": tool["parameters"]
                        }
                    })
                    tool_mapping[tool_name] = {
                        "server_id": server["id"],
                        "transport": server.get("transport", "sse"),
                        "endpoint": server.get("endpoint"),
                        "tool_name": tool["name"]
                    }
        
        # 默认：所有激活的服务
        else:
            selected_servers = [s for s in self.mcp_servers.values() if s.get("status") == "active"]
            for server in selected_servers:
                for tool in server.get("tools", []):
                    tool_name = f"{server['name']}_{tool['name']}"
                    tools.append({
                        "type": "function",
                        "function": {
                            "name": tool_name,
                            "description": tool["description"],
                            "parameters": tool["parameters"]
                        }
                    })
                    tool_mapping[tool_name] = {
                        "server_id": server["id"],
                        "transport": server.get("transport", "sse"),
                        "endpoint": server.get("endpoint"),
                        "tool_name": tool["name"]
                    }
        
        return tools, tool_mapping
    
    async def _execute_tool_call(self, func_name: str, arguments: Dict, tool_mapping: Dict) -> Dict:
        """执行工具调用（与原来的逻辑相同）"""
        if func_name not in tool_mapping:
            return {"error": f"Tool {func_name} not found"}
        
        mapping = tool_mapping[func_name]
        
        if mapping["transport"] == "stdio":
            return await self.mcp_manager.call_tool(
                server_id=mapping["server_id"],
                tool_name=mapping["tool_name"],
                arguments=arguments
            )
        else:
            return await self.mcp_manager.call_tool(
                endpoint=mapping["endpoint"],
                tool_name=mapping["tool_name"],
                arguments=arguments
            )
    
    async def chat_completion(
        self,
        messages: List[Dict],
        use_tools: bool = True,
        server_ids: Optional[List[str]] = None,
        tool_ids: Optional[List[str]] = None,
        system_prompt: Optional[str] = None,
        config_id: Optional[str] = None,
        max_tool_rounds: int = 10
    ) -> Dict:
        """非流式聊天完成 - 支持多轮工具调用"""
        
        # 获取配置
        if config_id:
            config = self.config_manager.get_config(config_id)
            if not config:
                raise ValueError(f"Config not found: {config_id}")
        else:
            config = self.config_manager.get_active_config()
            if not config:
                raise ValueError("No active LLM configuration found")
        
        # 获取厂商适配器
        provider = self.get_provider(config)
        
        # 准备消息
        openai_messages = []
        if system_prompt:
            openai_messages.append({"role": "system", "content": system_prompt})
        openai_messages.extend(messages)
        
        # 构建工具
        tools, tool_mapping = self._build_tool_mapping(use_tools, server_ids, tool_ids)
        
        total_usage = {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}
        
        # 多轮工具调用循环
        for round_num in range(max_tool_rounds):
            # 调用 LLM
            response = await provider.chat_completion(
                model=config.model,
                messages=openai_messages,
                tools=tools if tools else None,
                temperature=config.temperature,
                max_tokens=config.max_tokens
            )
            
            # 累积 token 使用
            total_usage["prompt_tokens"] += response["usage"]["prompt_tokens"]
            total_usage["completion_tokens"] += response["usage"]["completion_tokens"]
            total_usage["total_tokens"] += response["usage"]["total_tokens"]
            
            # 如果没有工具调用，返回结果
            if not response["tool_calls"]:
                return {
                    "choices": [{
                        "message": {
                            "role": "assistant",
                            "content": response["content"]
                        },
                        "finish_reason": response["finish_reason"]
                    }],
                    "usage": total_usage,
                    "tool_rounds": round_num
                }
            
            # 执行工具调用
            tool_results = []
            for tool_call in response["tool_calls"]:
                func_name = tool_call["function"]["name"]
                arguments = json.loads(tool_call["function"]["arguments"])
                
                result = await self._execute_tool_call(func_name, arguments, tool_mapping)
                tool_results.append({
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(result)
                })
            
            # 添加助手的工具调用消息
            openai_messages.append({
                "role": "assistant",
                "content": response["content"] or None,
                "tool_calls": response["tool_calls"]
            })
            
            # 添加工具结果消息
            for result in tool_results:
                openai_messages.append({
                    "role": "tool",
                    "tool_call_id": result["tool_call_id"],
                    "content": result["content"]
                })
        
        # 达到最大轮次
        return {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": "已达到最大工具调用轮次限制"
                },
                "finish_reason": "length"
            }],
            "usage": total_usage,
            "tool_rounds": max_tool_rounds
        }
    
    async def chat_stream(
        self,
        messages: List[Dict],
        use_tools: bool = True,
        server_ids: Optional[List[str]] = None,
        tool_ids: Optional[List[str]] = None,
        system_prompt: Optional[str] = None,
        config_id: Optional[str] = None,
        max_tool_rounds: int = 10
    ) -> AsyncIterator[str]:
        """流式聊天完成 - 支持多轮工具调用"""
        
        # 获取配置
        if config_id:
            config = self.config_manager.get_config(config_id)
            if not config:
                yield f"data: {json.dumps({'type': 'error', 'error': f'Config not found: {config_id}'})}\n\n"
                return
        else:
            config = self.config_manager.get_active_config()
            if not config:
                yield f"data: {json.dumps({'type': 'error', 'error': 'No active LLM configuration'})}\n\n"
                return
        
        # 获取厂商适配器
        provider = self.get_provider(config)
        
        # 准备消息
        openai_messages = []
        if system_prompt:
            openai_messages.append({"role": "system", "content": system_prompt})
        openai_messages.extend(messages)
        
        # 构建工具
        tools, tool_mapping = self._build_tool_mapping(use_tools, server_ids, tool_ids)
        
        yield f"data: {json.dumps({'type': 'start'})}\n\n"
        
        # 多轮工具调用循环
        for round_num in range(max_tool_rounds):
            collected_content = ""
            collected_tool_calls = []
            
            # 流式调用 LLM
            async for chunk in provider.chat_stream(
                model=config.model,
                messages=openai_messages,
                tools=tools if tools else None,
                temperature=config.temperature,
                max_tokens=config.max_tokens
            ):
                if chunk["type"] == "content":
                    collected_content += chunk["content"]
                    yield f"data: {json.dumps({'type': 'content', 'content': chunk['content']})}\n\n"
                
                elif chunk["type"] == "tool_calls":
                    collected_tool_calls = chunk["tool_calls"]
                    yield f"data: {json.dumps({'type': 'tool_start', 'tools': [tc['function']['name'] for tc in collected_tool_calls]})}\n\n"
                
                elif chunk["type"] == "error":
                    yield f"data: {json.dumps({'type': 'error', 'error': chunk['error']})}\n\n"
                    return
            
            # 如果没有工具调用，结束
            if not collected_tool_calls:
                yield f"data: {json.dumps({'type': 'done'})}\n\n"
                return
            
            # 执行工具调用
            tool_results = []
            for tool_call in collected_tool_calls:
                func_name = tool_call["function"]["name"]
                arguments = json.loads(tool_call["function"]["arguments"])
                
                yield f"data: {json.dumps({'type': 'tool_call', 'tool': func_name, 'args': arguments})}\n\n"
                
                result = await self._execute_tool_call(func_name, arguments, tool_mapping)
                tool_results.append({
                    "tool_call_id": tool_call["id"],
                    "content": json.dumps(result)
                })
                
                yield f"data: {json.dumps({'type': 'tool_result', 'tool': func_name, 'result': result})}\n\n"
            
            # 添加到对话历史
            openai_messages.append({
                "role": "assistant",
                "content": collected_content or None,
                "tool_calls": collected_tool_calls
            })
            
            for result in tool_results:
                openai_messages.append({
                    "role": "tool",
                    "tool_call_id": result["tool_call_id"],
                    "content": result["content"]
                })
        
        yield f"data: {json.dumps({'type': 'done'})}\n\n"
