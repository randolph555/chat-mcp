"""
OpenAI / OpenAI-compatible 适配器
支持：OpenAI、Azure OpenAI、通义千问等兼容接口
"""

import json
from typing import List, Dict, Any, AsyncIterator, Optional
from openai import AsyncOpenAI
from .base import BaseLLMProvider


class OpenAIProvider(BaseLLMProvider):
    """OpenAI 适配器"""
    
    def __init__(self, api_key: str, base_url: Optional[str] = None, **kwargs):
        super().__init__(api_key, base_url, **kwargs)
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url or "https://api.openai.com/v1"
        )
    
    async def chat_completion(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> Dict:
        """非流式聊天完成"""
        request_params = {
            "model": model,
            "messages": messages,
            **kwargs
        }
        
        if tools:
            request_params["tools"] = tools
            request_params["tool_choice"] = "auto"
        
        try:
            response = await self.client.chat.completions.create(**request_params)
            choice = response.choices[0]
            
            # 统一格式
            result = {
                "content": choice.message.content or "",
                "tool_calls": None,
                "finish_reason": choice.finish_reason,
                "usage": {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens
                }
            }
            
            # 处理工具调用
            if choice.message.tool_calls:
                result["tool_calls"] = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments
                        }
                    }
                    for tc in choice.message.tool_calls
                ]
            
            return result
        
        except Exception as e:
            raise Exception(f"OpenAI API Error: {str(e)}")
    
    async def chat_stream(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> AsyncIterator[Dict]:
        """流式聊天完成"""
        request_params = {
            "model": model,
            "messages": messages,
            "stream": True,
            **kwargs
        }
        
        if tools:
            request_params["tools"] = tools
            request_params["tool_choice"] = "auto"
        
        try:
            stream = await self.client.chat.completions.create(**request_params)
            
            tool_calls = []
            
            async for chunk in stream:
                if not chunk.choices:
                    continue
                
                delta = chunk.choices[0].delta
                
                # 内容流
                if delta.content:
                    yield {
                        "type": "content",
                        "content": delta.content
                    }
                
                # 工具调用
                if delta.tool_calls:
                    for tc in delta.tool_calls:
                        if len(tool_calls) <= tc.index:
                            tool_calls.append({
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""}
                            })
                        
                        if tc.id:
                            tool_calls[tc.index]["id"] = tc.id
                        if tc.function.name:
                            tool_calls[tc.index]["function"]["name"] = tc.function.name
                        if tc.function.arguments:
                            tool_calls[tc.index]["function"]["arguments"] += tc.function.arguments
            
            # 如果有工具调用，返回
            if tool_calls:
                yield {
                    "type": "tool_calls",
                    "tool_calls": tool_calls
                }
            
            yield {"type": "done"}
        
        except Exception as e:
            yield {
                "type": "error",
                "error": str(e)
            }
    
    async def test_connection(self, model: Optional[str] = None) -> Dict[str, Any]:
        """测试连接"""
        try:
            # 先尝试列出模型（标准 OpenAI API）
            try:
                models = await self.client.models.list()
                model_ids = [m.id for m in models.data] if models.data else []
                
                return {
                    "success": True,
                    "error": None,
                    "models": model_ids[:20] if model_ids else None
                }
            except Exception as list_error:
                # 如果列出模型失败（某些兼容接口不支持），尝试发送测试消息
                try:
                    # 使用配置中的模型名，或回退到通用模型名
                    test_model = model or "gpt-3.5-turbo"
                    response = await self.client.chat.completions.create(
                        model=test_model,
                        messages=[{"role": "user", "content": "Hi"}],
                        max_tokens=5
                    )
                    
                    return {
                        "success": True,
                        "error": None,
                        "models": None  # 无法获取模型列表，但连接成功
                    }
                except Exception as test_error:
                    # 两种方法都失败，返回错误
                    return {
                        "success": False,
                        "error": f"连接测试失败: {str(test_error)}",
                        "models": None
                    }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "models": None
            }
