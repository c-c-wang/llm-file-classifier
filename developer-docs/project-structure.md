# 项目结构

```
OS_Project/
├── main.py                    # 应用入口，初始化Qt和QML引擎
├── requirements.txt           # Python依赖：PySide6, openai, python-magic
├── TESTING.md                 # Linux/WSL 测试指南
│
├── src/                       # 源代码根目录
│   ├── __init__.py
│   │
│   ├── models/                # 数据模型
│   │   ├── __init__.py
│   │   └── types.py           # 所有dataclass定义（FileInfo, Category, Assignment等）
│   │
│   ├── config/                # 配置管理
│   │   ├── __init__.py
│   │   └── settings.py        # API配置的读写（~/.config/llm-file-classifier/）
│   │
│   ├── core/                  # 核心业务逻辑
│   │   ├── __init__.py
│   │   ├── scanner.py         # 文件扫描器（QThread子类）
│   │   ├── classifier.py      # 三种分类引擎（Simple/LLM/Custom）
│   │   ├── assigner.py        # LLM文件分配器
│   │   ├── applier.py         # 文件操作执行器（move/copy/symlink）
│   │   └── persistence.py     # 项目持久化管理（JSON文件读写）
│   │
│   ├── llm/                   # LLM服务层
│   │   ├── __init__.py
│   │   ├── service.py         # OpenAI兼容API客户端，双模型路由，重试机制
│   │   └── tools.py           # 工具定义和执行（analyze_image, read_file_content）
│   │
│   ├── bridge/                # QML-Python桥接
│   │   ├── __init__.py
│   │   └── backend.py         # Backend QObject，暴露所有功能给QML
│   │
│   └── qml/                   # QML界面文件
│       ├── Main.qml           # 主窗口：导航栏 + StackLayout
│       ├── StepButton.qml     # 步骤按钮组件（带状态指示器）
│       ├── ScanView.qml       # 步骤1：目录选择 + 扫描
│       ├── ClassifyView.qml   # 步骤2：分类模式选择 + 分类列表编辑
│       ├── AssignView.qml     # 步骤3：分配确认 + 手动调整
│       ├── ApplyView.qml      # 步骤4：执行模式选择 + 预览 + 执行
│       └── ConfigPanel.qml    # API配置弹窗
│
├── developer-docs/            # 开发者文档（本目录）
└── 报告正文.md                # 课程设计报告正文
```

## 运行时生成的文件

当用户选择一个目录扫描后，系统在该目录下创建：

```
目标目录/
├── .llm-classifier/           # 项目元数据目录
│   ├── scan_result.json       # 扫描结果（步骤1产出）
│   ├── categories.json        # 分类列表（步骤2产出）
│   ├── assignments.json       # 分配方案（步骤3产出）
│   └── apply_log.json         # 执行日志（步骤4产出）
│
├── 图片文件/                  # 分类目录（Apply后生成）
│   ├── photo1.jpg
│   └── screenshot.png
├── 文本文件/
│   └── readme.md
└── ...
```

用户配置保存在：
```
~/.config/llm-file-classifier/api_config.json
```
