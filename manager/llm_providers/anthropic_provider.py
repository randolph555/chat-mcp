"""
Anthropic (Claude) 适配器
支持：Claude 3.5 Sonnet, Claude 3 Opus 等
"""

import json
from typing import List, Dict, Any, AsyncIterator, Optional
from .base import BaseLLMProvider


class AnthropicProvider(BaseLLMProvider):
    """Anthropic (Claude) 适配器"""
    
    def __init__(self, api_key: str, base_url: Optional[str] = None, **kwargs):
        super().__init__(api_key, base_url, **kwargs)
        
        # 懒加载 anthropic 库
        try:
            from anthropic import AsyncAnthropic
            self.client = AsyncAnthropic(
                api_key=api_key,
                base_url=base_url or "https://api.anthropic.com"
            )
            self.available = True
        except ImportError:
            self.available = False
            print("Warning: anthropic library not installed. Run: pip install anthropic")
    
    def _convert_tools_to_anthropic(self, tools: List[Dict]) -> List[Dict]:
        """将 OpenAI 格式的工具转换为 Anthropic 格式"""
        anthropic_tools = []
        for tool in tools:
            if tool["type"] == "function":
                func = tool["function"]
                anthropic_tools.append({
                    "name": func["name"],
                    "description": func.get("description", ""),
                    "input_schema": func.get("parameters", {})
                })
        return anthropic_tools
    
    def _extract_system_message(self, messages: List[Dict]) -> tuple[Optional[str], List[Dict]]:
        """提取 system 消息（Claude 要求单独传递）"""
        system = None
        filtered_messages = []
        
        for msg in messages:
            if msg["role"] == "system":
                system = msg["content"]
            else:
                filtered_messages.append(msg)
        
        return system, filtered_messages
    
    async def chat_completion(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> Dict:
        """非流式聊天完成"""
        if not self.available:
            raise Exception("Anthropic library not installed")
        
        system, filtered_messages = self._extract_system_message(messages)
        
        request_params = {
            "model": model,
            "messages": filtered_messages,
            "max_tokens": kwargs.get("max_tokens", 4096),
        }
        
        if system:
            request_params["system"] = system
        
        if tools:
            request_params["tools"] = self._convert_tools_to_anthropic(tools)
        
        # 移除不支持的参数
        for key in ["temperature", "top_p"]:
            if key in kwargs:
                request_params[key] = kwargs[key]
        
        try:
            response = await self.client.messages.create(**request_params)
            
            # 统一格式
            result = {
                "content": "",
                "tool_calls": None,
                "finish_reason": response.stop_reason,
                "usage": {
                    "prompt_tokens": response.usage.input_tokens,
                    "completion_tokens": response.usage.output_tokens,
                    "total_tokens": response.usage.input_tokens + response.usage.output_tokens
                }
            }
            
            # 处理响应内容
            for block in response.content:
                if block.type == "text":
                    result["content"] += block.text
                elif block.type == "tool_use":
                    if result["tool_calls"] is None:
                        result["tool_calls"] = []
                    
                    result["tool_calls"].append({
                        "id": block.id,
                        "type": "function",
                        "function": {
                            "name": block.name,
                            "arguments": json.dumps(block.input)
                        }
                    })
            
            return result
        
        except Exception as e:
            raise Exception(f"Anthropic API Error: {str(e)}")
    
    async def chat_stream(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> AsyncIterator[Dict]:
        """流式聊天完成"""
        if not self.available:
            yield {
                "type": "error",
                "error": "Anthropic library not installed"
            }
            return
        
        system, filtered_messages = self._extract_system_message(messages)
        
        request_params = {
            "model": model,
            "messages": filtered_messages,
            "max_tokens": kwargs.get("max_tokens", 4096),
            "stream": True
        }
        
        if system:
            request_params["system"] = system
        
        if tools:
            request_params["tools"] = self._convert_tools_to_anthropic(tools)
        
        for key in ["temperature", "top_p"]:
            if key in kwargs:
                request_params[key] = kwargs[key]
        
        try:
            stream = await self.client.messages.create(**request_params)
            
            tool_calls = {}
            
            async for event in stream:
                if event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        yield {
                            "type": "content",
                            "content": event.delta.text
                        }
                    elif event.delta.type == "input_json_delta":
                        # 工具调用参数增量
                        pass
                
                elif event.type == "content_block_start":
                    if event.content_block.type == "tool_use":
                        tool_calls[event.index] = {
                            "id": event.content_block.id,
                            "type": "function",
                            "function": {
                                "name": event.content_block.name,
                                "arguments": ""
                            }
                        }
            
            # 返回工具调用
            if tool_calls:
                yield {
                    "type": "tool_calls",
                    "tool_calls": list(tool_calls.values())
                }
            
            yield {"type": "done"}
        
        except Exception as e:
            yield {
                "type": "error",
                "error": str(e)
            }
    
    async def test_connection(self, model: Optional[str] = None) -> Dict[str, Any]:
        """测试连接"""
        if not self.available:
            return {
                "success": False,
                "error": "anthropic library not installed. Run: pip install anthropic",
                "models": None
            }
        
        try:
            # Claude 支持的模型列表
            models = [
                "claude-3-5-sonnet-20241022",
                "claude-3-5-sonnet-20240620",
                "claude-3-opus-20240229",
                "claude-3-sonnet-20240229",
                "claude-3-haiku-20240307"
            ]
            
            # 简单测试：发送一个小请求（使用配置的模型或默认模型）
            test_model = model or "claude-3-haiku-20240307"
            await self.client.messages.create(
                model=test_model,
                max_tokens=10,
                messages=[{"role": "user", "content": "Hi"}]
            )
            
            return {
                "success": True,
                "error": None,
                "models": models
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "models": None
            }
