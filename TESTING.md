# LLM 文件分类系统 — Linux 测试指南

## 环境准备

### 1. 安装 Python 依赖

```bash
# 确保 Python 3.10+
python3 --version

# 安装系统依赖 (Ubuntu/Debian)
sudo apt-get update
sudo apt-get install -y python3-pip python3-venv libmagic1

# 创建虚拟环境
cd /path/to/OS_Project
python3 -m venv venv
source venv/bin/activate

# 安装项目依赖
pip install -r requirements.txt
```

### 2. 配置 API

首次运行前，可以手动创建配置文件，也可以在应用内的设置面板中配置：

```bash
mkdir -p ~/.config/llm-file-classifier
cat > ~/.config/llm-file-classifier/api_config.json << 'EOF'
{
  "base_url": "https://api.siliconflow.cn/v1",
  "api_key": "YOUR_API_KEY_HERE",
  "text_model": "deepseek-ai/DeepSeek-V3.2",
  "vision_model": "zai-org/GLM-4.6V"
}
EOF
```

## 运行应用

```bash
cd /path/to/OS_Project
source venv/bin/activate
python main.py
```

## 测试流程

### 测试 1: 简单模式（不需要 LLM）

1. 点击"选择目录"，选择一个包含多种类型文件的目录
2. 点击"开始扫描"，观察进度条和文件列表
3. 点击"下一步"进入分类设置
4. 选择"简单模式"
5. 点击"开始分类"，应该瞬间完成（纯 MIME 检测）
6. 查看生成的分类列表（文本文件、图片文件等）
7. 尝试编辑分类：添加、删除、重命名
8. 点击"下一步"进入分配确认
9. 查看文件分配表（简单模式下不需要 LLM）
10. 点击"下一步"进入执行操作
11. 选择"复制"模式（安全，不移动原文件）
12. 点击"刷新预览"查看操作预览
13. 点击"执行"并确认

### 测试 2: LLM 模式

1. 先确保 API 配置正确（点击设置齿轮图标）
2. 点击"测试连接"验证 API 可用
3. 重新扫描或使用已有扫描结果
4. 选择"LLM 模式"
5. 点击"开始分类"，等待 LLM 返回结果
6. 观察分类结果（应该比简单模式更智能）
7. 继续到分配步骤，检查置信度分数

### 测试 3: 自定义模式

1. 选择"自定义模式"
2. 输入自定义提示词，例如：
   - "按项目类型分类：前端、后端、文档、配置"
   - "按重要程度分类：重要、一般、可忽略"
3. 点击"开始分类"
4. 验证 LLM 是否按照自定义提示词进行分类

### 测试 4: 断点续传

1. 完成扫描和分类步骤
2. 关闭应用（Ctrl+C 或关闭窗口）
3. 检查目标目录下的 `.llm-classifier/` 目录：
   ```bash
   ls -la /path/to/scanned-dir/.llm-classifier/
   # 应该看到 project.json, scan_result.json, categories.json
   ```
4. 重新运行 `python main.py`
5. 选择相同目录，应该自动恢复到上次的步骤

## 常见问题

### PySide6 无法在 WSL 中显示 GUI
```bash
# 需要 X11 转发或使用 WSLg
# WSLg (Windows 11) 应该自动工作
# 如果不行，尝试：
export DISPLAY=:0
```

### python-magic 报错
```bash
# 确保安装了 libmagic
sudo apt-get install libmagic1
```

### QML 文件找不到
```bash
# 确保从项目根目录运行
cd /path/to/OS_Project
python main.py
```
