"""
LLM 厂商适配器基类
定义统一的接口
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any, AsyncIterator, Optional


class BaseLLMProvider(ABC):
    """LLM 厂商适配器基类"""
    
    def __init__(self, api_key: str, base_url: Optional[str] = None, **kwargs):
        self.api_key = api_key
        self.base_url = base_url
        self.extra_params = kwargs
    
    @abstractmethod
    async def chat_completion(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> Dict:
        """
        非流式聊天完成
        
        Args:
            model: 模型名称
            messages: 消息列表
            tools: 工具列表（OpenAI function calling 格式）
            **kwargs: 其他参数（temperature, max_tokens 等）
        
        Returns:
            统一格式的响应：
            {
                "content": str,
                "tool_calls": List[Dict] or None,
                "finish_reason": str,
                "usage": {
                    "prompt_tokens": int,
                    "completion_tokens": int,
                    "total_tokens": int
                }
            }
        """
        pass
    
    @abstractmethod
    async def chat_stream(
        self,
        model: str,
        messages: List[Dict],
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> AsyncIterator[Dict]:
        """
        流式聊天完成
        
        Args:
            model: 模型名称
            messages: 消息列表
            tools: 工具列表
            **kwargs: 其他参数
        
        Yields:
            流式响应，格式：
            {
                "type": "content" | "tool_call" | "done" | "error",
                "content": str (type=content 时),
                "tool_calls": List[Dict] (type=tool_call 时),
                "error": str (type=error 时)
            }
        """
        pass
    
    @abstractmethod
    async def test_connection(self, model: Optional[str] = None) -> Dict[str, Any]:
        """
        测试连接
        
        Args:
            model: 用于测试的模型名称（可选）
        
        Returns:
            {
                "success": bool,
                "error": str or None,
                "models": List[str] or None  # 可用模型列表
            }
        """
        pass
    
    def format_tool_call(self, tool_call: Dict) -> Dict:
        """
        格式化工具调用为统一格式
        
        Args:
            tool_call: 厂商特定的工具调用格式
        
        Returns:
            统一格式：
            {
                "id": str,
                "type": "function",
                "function": {
                    "name": str,
                    "arguments": str  # JSON string
                }
            }
        """
        return tool_call
    
    def format_tool_result(self, tool_call_id: str, result: Any) -> Dict:
        """
        格式化工具结果为统一格式
        
        Args:
            tool_call_id: 工具调用 ID
            result: 工具执行结果
        
        Returns:
            统一格式：
            {
                "role": "tool",
                "tool_call_id": str,
                "content": str
            }
        """
        import json
        return {
            "role": "tool",
            "tool_call_id": tool_call_id,
            "content": json.dumps(result) if not isinstance(result, str) else result
        }
