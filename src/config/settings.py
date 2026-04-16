from __future__ import annotations

import json
import os
from pathlib import Path

from src.models.types import ApiConfig


DEFAULT_CONFIG = ApiConfig(
    base_url="https://api.siliconflow.cn/v1",
    api_key="",
    text_model="deepseek-ai/DeepSeek-V3.2",
    vision_model="zai-org/GLM-4.6V",
)

CONFIG_FILE_NAME = "api_config.json"


def get_config_dir() -> Path:
    """Get the application config directory (~/.config/llm-file-classifier/)."""
    config_home = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    config_dir = Path(config_home) / "llm-file-classifier"
    config_dir.mkdir(parents=True, exist_ok=True)
    return config_dir


def load_api_config() -> ApiConfig:
    """Load API config from the config file. Returns default if not found."""
    config_path = get_config_dir() / CONFIG_FILE_NAME
    if not config_path.exists():
        return ApiConfig(
            base_url=DEFAULT_CONFIG.base_url,
            api_key=DEFAULT_CONFIG.api_key,
            text_model=DEFAULT_CONFIG.text_model,
            vision_model=DEFAULT_CONFIG.vision_model,
        )
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return ApiConfig(
            base_url=data.get("base_url", DEFAULT_CONFIG.base_url),
            api_key=data.get("api_key", DEFAULT_CONFIG.api_key),
            text_model=data.get("text_model", DEFAULT_CONFIG.text_model),
            vision_model=data.get("vision_model", DEFAULT_CONFIG.vision_model),
        )
    except (json.JSONDecodeError, OSError):
        return ApiConfig(
            base_url=DEFAULT_CONFIG.base_url,
            api_key=DEFAULT_CONFIG.api_key,
            text_model=DEFAULT_CONFIG.text_model,
            vision_model=DEFAULT_CONFIG.vision_model,
        )


def save_api_config(config: ApiConfig) -> None:
    """Save API config to the config file."""
    config_path = get_config_dir() / CONFIG_FILE_NAME
    data = {
        "base_url": config.base_url,
        "api_key": config.api_key,
        "text_model": config.text_model,
        "vision_model": config.vision_model,
    }
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
