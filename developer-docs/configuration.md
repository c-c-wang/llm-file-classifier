# 配置与部署

## 环境要求

- Python 3.10+
- Linux (推荐 Ubuntu 22.04+)
- libmagic (`sudo apt install libmagic1`)

## 安装

```bash
git clone <repo-url>
cd OS_Project
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## 运行

```bash
python main.py
```

首次运行需要在界面右上角齿轮图标中配置 API（仅 LLM/自定义模式需要）。

## API 配置

配置文件位置: `~/.config/llm-file-classifier/api_config.json`

| 字段 | 说明 | 默认值 |
|------|------|--------|
| base_url | API 端点 | `https://api.siliconflow.cn/v1` |
| api_key | API 密钥 | 空 |
| text_model | 文本分类模型 | `deepseek-ai/DeepSeek-V3` |
| vision_model | 图片描述模型 | `THUDM/glm-4v-flash` |

支持任何 OpenAI 兼容 API，如 OpenAI 官方、Ollama 本地部署等。

## 简单模式（无需 API）

简单模式完全本地运行，不需要配置 API。它基于 MIME 类型进行分类，适用于快速整理文件类型明确的目录。

## 持久化目录

系统在用户选择的目标目录下创建 `.llm-classifier/` 子目录存放状态文件。该目录可以安全删除（等同于重置项目）。

API 密钥**不会**写入项目目录，始终保存在用户配置目录中。

## 依赖说明

| 包 | 版本 | 用途 |
|----|------|------|
| PySide6 | >=6.6.0 | Qt 6 Python 绑定 + QML 引擎 |
| openai | >=1.0.0 | OpenAI 兼容 API SDK |
| python-magic | >=0.4.27 | MIME 类型检测（基于 libmagic） |
