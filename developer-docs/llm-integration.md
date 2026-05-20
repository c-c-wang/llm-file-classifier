# LLM 集成

## 概述

系统通过 OpenAI 兼容 API 与 SiliconFlow 平台通信，使用两个模型协作完成分类任务。

## 双模型架构

| 模型 | 用途 | 调用场景 |
|------|------|----------|
| DeepSeek-V3 (文本模型) | 文件分类、语义分析 | Phase 1 批量分类、Phase 2 深度分析、文件分配 |
| GLM-4V (视觉模型) | 图片内容描述 | Phase 2 中通过工具调用触发 |

**协作方式**: DeepSeek 负责所有分类决策。当它需要了解图片内容时，通过工具调用让 GLM-4V 描述图片，然后根据描述进行分类。

## service.py — LLM 服务

**位置**: `src/llm/service.py`

### 关键方法

- `chat(messages, model, tools, stream)`: 通用聊天接口
- `chat_stream(messages)`: 流式输出（逐 token 返回）
- `chat_with_tools(messages, tools)`: 工具调用循环
- `describe_image(image_path)`: 图片描述（Base64 编码 → GLM-4V）
- `test_connection()`: 连接测试

### 重试机制

```
_RETRY_MAX = 3
_RETRY_INITIAL_DELAY = 1.0s
_RETRY_FACTOR = 2.0
可重试状态码: {429, 500, 502, 503, 504}
```

即: 1s → 2s → 4s，超过 3 次抛出异常。

### 工具调用循环

```
用户消息 → DeepSeek
         ← 返回 tool_calls (如 analyze_image)
         → 执行工具，结果追加到 conversation
         → 再次发送给 DeepSeek
         ← 返回最终文本答案
```

## tools.py — 工具定义

**位置**: `src/llm/tools.py`

### analyze_image

- **用途**: 调用 GLM-4V 描述图片内容
- **参数**: `file_path` (图片路径)
- **实现**: 读取图片 → Base64 编码 → 调用 `llm_service.describe_image()`

### read_file_content

- **用途**: 读取文本文件内容供 DeepSeek 分析
- **参数**: `file_path` (文件路径)
- **实现**: 读取前 8KB 内容，UTF-8 解码

### 工具 JSON Schema

工具定义遵循 OpenAI function calling 格式:

```python
TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "analyze_image",
            "description": "分析图片内容，返回详细描述",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {"type": "string", "description": "图片文件路径"}
                },
                "required": ["file_path"]
            }
        }
    },
    ...
]
```

## API 配置

默认配置 (`~/.config/llm-file-classifier/api_config.json`):

```json
{
    "base_url": "https://api.siliconflow.cn/v1",
    "api_key": "",
    "text_model": "deepseek-ai/DeepSeek-V3",
    "vision_model": "THUDM/glm-4v-flash"
}
```

如果要切换到其他 OpenAI 兼容平台，只需修改 `base_url` 和模型名称。
