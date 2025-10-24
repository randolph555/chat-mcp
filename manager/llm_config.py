"""
LLM 配置管理
负责：配置持久化、验证、管理
"""

import os
import json
from typing import Dict, List, Optional
from datetime import datetime
from pydantic import BaseModel, Field


class LLMConfig(BaseModel):
    """LLM 配置"""
    id: str
    name: str  # 显示名称，如 "GPT-4"、"Claude 3.5"
    provider: str  # 厂商：openai, anthropic, google
    model: str  # 模型名称
    api_key: str
    base_url: Optional[str] = None
    is_active: bool = True  # 是否为当前使用的模型
    max_tokens: Optional[int] = None
    temperature: Optional[float] = 0.7
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    updated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class LLMConfigManager:
    """LLM 配置管理器"""
    
    CONFIG_FILE = "config/llm_configs.json"
    
    def __init__(self):
        self.configs: Dict[str, LLMConfig] = {}
        self.load_configs()
    
    def load_configs(self):
        """从文件加载配置"""
        if not os.path.exists(self.CONFIG_FILE):
            # 创建默认配置
            self._create_default_config()
            return
        
        try:
            with open(self.CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            
            for config_id, config_data in data.items():
                self.configs[config_id] = LLMConfig(**config_data)
            
            print(f"Loaded {len(self.configs)} LLM configs")
        except Exception as e:
            print(f"Failed to load LLM configs: {e}")
            self._create_default_config()
    
    def save_configs(self):
        """保存配置到文件"""
        try:
            os.makedirs("config", exist_ok=True)
            data = {
                config_id: config.model_dump()
                for config_id, config in self.configs.items()
            }
            
            with open(self.CONFIG_FILE, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            
            print(f"Saved {len(self.configs)} LLM configs")
        except Exception as e:
            print(f"Failed to save LLM configs: {e}")
    
    def _create_default_config(self):
        """创建默认配置"""
        # 从环境变量读取默认配置
        default_key = os.getenv("OPENAI_API_KEY", "")
        default_base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
        
        if default_key:
            default_config = LLMConfig(
                id="default",
                name="默认模型",
                provider="openai",
                model="gpt-3.5-turbo",
                api_key=default_key,
                base_url=default_base_url,
                is_active=True
            )
            self.configs["default"] = default_config
            self.save_configs()
    
    def add_config(self, config: LLMConfig) -> LLMConfig:
        """添加配置"""
        # 如果设置为 active，先将其他配置设为 inactive
        if config.is_active:
            for cfg in self.configs.values():
                cfg.is_active = False
        
        self.configs[config.id] = config
        self.save_configs()
        return config
    
    def update_config(self, config_id: str, updates: Dict) -> Optional[LLMConfig]:
        """更新配置"""
        if config_id not in self.configs:
            return None
        
        config = self.configs[config_id]
        
        # 如果要设置为 active，先将其他配置设为 inactive
        if updates.get("is_active"):
            for cfg in self.configs.values():
                if cfg.id != config_id:
                    cfg.is_active = False
        
        # 更新字段
        for key, value in updates.items():
            if hasattr(config, key):
                setattr(config, key, value)
        
        config.updated_at = datetime.utcnow().isoformat()
        self.save_configs()
        return config
    
    def delete_config(self, config_id: str) -> bool:
        """删除配置"""
        if config_id not in self.configs:
            return False
        
        # 如果删除的是 active 配置，激活第一个其他配置
        was_active = self.configs[config_id].is_active
        del self.configs[config_id]
        
        if was_active and self.configs:
            first_config = next(iter(self.configs.values()))
            first_config.is_active = True
        
        self.save_configs()
        return True
    
    def get_config(self, config_id: str) -> Optional[LLMConfig]:
        """获取配置"""
        return self.configs.get(config_id)
    
    def get_active_config(self) -> Optional[LLMConfig]:
        """获取当前激活的配置"""
        for config in self.configs.values():
            if config.is_active:
                return config
        
        # 如果没有激活的，激活第一个
        if self.configs:
            first_config = next(iter(self.configs.values()))
            first_config.is_active = True
            self.save_configs()
            return first_config
        
        return None
    
    def list_configs(self) -> List[LLMConfig]:
        """列出所有配置"""
        return list(self.configs.values())
    
    def set_active(self, config_id: str) -> bool:
        """设置激活的配置"""
        if config_id not in self.configs:
            return False
        
        for cfg in self.configs.values():
            cfg.is_active = (cfg.id == config_id)
        
        self.save_configs()
        return True
