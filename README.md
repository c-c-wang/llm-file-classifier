# LLM File Classifier

基于大语言模型的 Linux 智能文件分类系统。使用 PySide6 + QML 构建图形界面，通过 DeepSeek 和 GLM-4V 模型实现文件的语义级智能分类。

## 功能特性

- **三种分类模式**
  - 简单模式：基于 MIME 类型本地快速分类，无需联网
  - LLM 模式：大模型语义分类，自动识别文件用途和内容
  - 自定义模式：用自然语言描述分类策略
- **四步解耦工作流**：扫描 → 分类 → 分配 → 执行，每步独立，支持断点续传
- **智能图片分类**：通过 GLM-4V 视觉模型识别图片内容，区分动漫、截图、照片等
- **可编辑分类**：分类完成后可手动增删改分类，调整文件分配
- **多种操作模式**：支持移动、复制、符号链接三种文件整理方式
- **暗色主题界面**：现代化 QML 界面设计

## 快速开始

### 环境要求

- Python 3.10+
- Linux (Ubuntu 22.04+ 推荐)
- libmagic

### 安装

```bash
# 安装系统依赖
sudo apt install libmagic1

# 安装 Python 依赖
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### 运行

```bash
python main.py
```

### 配置 API（仅 LLM/自定义模式需要）

点击界面右上角齿轮图标，填写：
- API URL：OpenAI 兼容端点
- API Key：你的密钥
- 文本模型：如 `deepseek-ai/DeepSeek-V3`
- 视觉模型：如 `THUDM/glm-4v-flash`

简单模式无需配置 API 即可使用。

## 项目结构

```
├── main.py                 # 应用入口
├── src/
│   ├── models/types.py     # 数据模型定义
│   ├── config/settings.py  # API 配置管理
│   ├── core/
│   │   ├── scanner.py      # 文件扫描（QThread）
│   │   ├── classifier.py   # 三种分类引擎
│   │   ├── assigner.py     # 文件分配
│   │   ├── applier.py      # 文件操作执行
│   │   └── persistence.py  # JSON 持久化
│   ├── llm/
│   │   ├── service.py      # LLM API 客户端
│   │   └── tools.py        # 工具调用定义
│   ├── bridge/backend.py   # QML-Python 桥接
│   └── qml/                # QML 界面文件
└── developer-docs/         # 开发者文档
```

详细文档见 [developer-docs/](developer-docs/README.md)。

## 界面截图

### 简单模式

| 分类设置 | 分配确认 | 执行预览 |
|:---:|:---:|:---:|
| ![简单分类](docs/images/step2-simple-classify.png) | ![简单分配](docs/images/step3-simple-assign.png) | ![复制预览](docs/images/step4-simple-preview.png) |

### LLM 模式

| 分类结果 | 编辑分类名 | 分配结果 |
|:---:|:---:|:---:|
| ![LLM分类](docs/images/step2-llm-classify.png) | ![编辑分类](docs/images/step2-llm-edit-category.png) | ![LLM分配](docs/images/step3-llm-assign.png) |

| 移动确认 | 执行完成 |
|:---:|:---:|
| ![确认对话框](docs/images/step4-llm-move-confirm.png) | ![完成+文件夹](docs/images/desktop-move-done.png) |

## 技术栈

| 组件 | 技术 |
|------|------|
| GUI | PySide6 + QML |
| LLM | OpenAI 兼容 API (SiliconFlow) |
| 文本模型 | DeepSeek-V3 |
| 视觉模型 | GLM-4V |
| MIME 检测 | python-magic |

## 工作流程

```
选择目录 → 扫描文件 → 选择分类模式 → 查看/编辑分类
    → 确认文件分配 → 选择操作方式 → 执行整理
```

每个步骤的结果保存为 JSON 文件，关闭应用后重新打开会自动恢复到上次进度。

## License

MIT
