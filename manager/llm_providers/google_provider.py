"""
Google (Gemini) 适配器
支持：Gemini 1.5 Pro, Gemini 1.5 Flash 等
"""

import json
from typing import List, Dict, Any, AsyncIterator, Optional
from .base import BaseLLMProvider


class GoogleProvider(BaseLLMProvider):
    """Google (Gemini) 适配器"""
    
    def __init__(self, api_key: str, base_url: Optional[str] = None, **kwargs):
        super().__init__(api_key, base_url, **kwargs)
        
        # 懒加载 google-generativeai 库
        try:
            import google.generativeai as genai
            genai.configure(api_key=api_key)
            self.genai = genai
            self.available = True
        except ImportError:
            self.available = False
            print("Warning: google-generativeai library not installed. Run: pip install google-generativeai")
    
    def _convert_messages_to_gemini(self, messages: List[Dict]) -> tuple[Optional[str], List[Dict]]:
        """将 OpenAI 格式消息转换为 Gemini 格式"""
        system_instruction = None
        gemini_messages = []
        
        for msg in messages:
            role = msg["role"]
            content = msg["content"]
            
            if role == "system":
                system_instruction = content
            elif role == "user":
                gemini_messages.append({
                    "role": "user",
                    "parts": [content]
                })
            elif role == "assistant":
                gemini_messages.append({
                    "role": "model",
                    "parts": [content]
                })
        
        return system_instruction, gemini_messages
    
    def _convert_tools_to_gemini(self, tools: List[Dict]) -> List[Dict]:
        """将 OpenAI 格式工具转换为 Gemini 格式"""
        gemini_tools = []
        for tool in tools:
            if tool["type"] == "function":
                func = tool["function"]
                gemini_tools.append({
                    "function_declarations": [{
                        "name": func["name"],
                        "description": func.get("description", ""),
                        "parameters": func.get("parameters", {})
                    }]
                })
        return gemini_tools
    
    async def chat_completion(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> Dict:
        """非流式聊天完成"""
        if not self.available:
            raise Exception("google-generativeai library not installed")
        
        system_instruction, gemini_messages = self._convert_messages_to_gemini(messages)
        
        try:
            # 创建模型
            generation_config = {
                "temperature": kwargs.get("temperature", 0.7),
                "max_output_tokens": kwargs.get("max_tokens", 2048)
            }
            
            model_params = {
                "model_name": model,
                "generation_config": generation_config
            }
            
            if system_instruction:
                model_params["system_instruction"] = system_instruction
            
            if tools:
                model_params["tools"] = self._convert_tools_to_gemini(tools)
            
            genai_model = self.genai.GenerativeModel(**model_params)
            
            # 生成回复
            response = await genai_model.generate_content_async(
                gemini_messages[-1]["parts"]  # 发送最后一条用户消息
            )
            
            # 统一格式
            result = {
                "content": response.text if hasattr(response, "text") else "",
                "tool_calls": None,
                "finish_reason": "stop",
                "usage": {
                    "prompt_tokens": 0,  # Gemini 不提供详细 token 统计
                    "completion_tokens": 0,
                    "total_tokens": 0
                }
            }
            
            # 处理工具调用（如果有）
            if hasattr(response, "candidates") and response.candidates:
                candidate = response.candidates[0]
                if hasattr(candidate, "content") and hasattr(candidate.content, "parts"):
                    tool_calls = []
                    for part in candidate.content.parts:
                        if hasattr(part, "function_call"):
                            fc = part.function_call
                            tool_calls.append({
                                "id": f"call_{len(tool_calls)}",
                                "type": "function",
                                "function": {
                                    "name": fc.name,
                                    "arguments": json.dumps(dict(fc.args))
                                }
                            })
                    if tool_calls:
                        result["tool_calls"] = tool_calls
            
            return result
        
        except Exception as e:
            raise Exception(f"Google API Error: {str(e)}")
    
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
                "error": "google-generativeai library not installed"
            }
            return
        
        system_instruction, gemini_messages = self._convert_messages_to_gemini(messages)
        
        try:
            generation_config = {
                "temperature": kwargs.get("temperature", 0.7),
                "max_output_tokens": kwargs.get("max_tokens", 2048)
            }
            
            model_params = {
                "model_name": model,
                "generation_config": generation_config
            }
            
            if system_instruction:
                model_params["system_instruction"] = system_instruction
            
            if tools:
                model_params["tools"] = self._convert_tools_to_gemini(tools)
            
            genai_model = self.genai.GenerativeModel(**model_params)
            
            # 流式生成
            response = await genai_model.generate_content_async(
                gemini_messages[-1]["parts"],
                stream=True
            )
            
            async for chunk in response:
                if hasattr(chunk, "text"):
                    yield {
                        "type": "content",
                        "content": chunk.text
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
                "error": "google-generativeai library not installed. Run: pip install google-generativeai",
                "models": None
            }
        
        try:
            # Gemini 支持的模型列表
            models = [
                "gemini-1.5-pro",
                "gemini-1.5-pro-latest",
                "gemini-1.5-flash",
                "gemini-1.5-flash-latest",
                "gemini-1.0-pro"
            ]
            
            # 简单测试（使用配置的模型或默认模型）
            test_model_name = model or "gemini-1.5-flash"
            test_model = self.genai.GenerativeModel(test_model_name)
            await test_model.generate_content_async("Hi")
            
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
