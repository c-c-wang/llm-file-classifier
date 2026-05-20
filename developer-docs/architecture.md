# 系统架构

## 技术栈

- **语言**: Python 3.10+
- **GUI框架**: PySide6 (Qt 6) + QML
- **LLM SDK**: openai (OpenAI兼容格式)
- **LLM平台**: SiliconFlow (`https://api.siliconflow.cn/v1`)
- **MIME检测**: python-magic (libmagic)

## 架构概览

```
┌──────────────────────────────────────────────┐
│                  QML 界面层                    │
│  Main.qml → ScanView / ClassifyView / ...    │
└──────────────┬───────────────────────────────┘
               │ 信号/槽 (Signal/Slot)
┌──────────────▼───────────────────────────────┐
│              Bridge 桥接层                     │
│         backend.py (Backend QObject)          │
└──┬──────┬──────┬──────┬──────┬───────────────┘
   │      │      │      │      │
┌──▼──┐┌──▼──┐┌──▼──┐┌──▼──┐┌──▼──────────────┐
│扫描 ││分类 ││分配 ││执行 ││  LLM 服务层     │
│scan ││class││assig││apply││service + tools  │
└──┬──┘└──┬──┘└──┬──┘└──┬──┘└──┬──────────────┘
   │      │      │      │      │
┌──▼──────▼──────▼──────▼──────▼──────────────┐
│           持久化层 (persistence.py)           │
│    .llm-classifier/ 目录下的 JSON 文件       │
└──────────────────────────────────────────────┘
```

## 四步工作流

系统的核心设计原则是**步骤解耦**：每个步骤只读取前一步产出的 JSON 文件，产出自己的 JSON 文件。这使得：

1. **断点续传** — 关闭应用后重开，自动恢复到上次步骤
2. **步骤独立** — 可以从任意步骤重跑，不影响已完成的前置步骤
3. **可审查** — 每步的中间结果都是人类可读的 JSON

```
扫描 ──→ scan_result.json ──→ 分类 ──→ categories.json
                                          │
                                          ▼
执行 ←── assignments.json ←── 分配 ←── categories.json
 │                                    + scan_result.json
 ▼
apply_log.json
```

## 数据流

| 步骤 | 输入 | 输出 | 需要LLM |
|------|------|------|---------|
| 扫描 | 目录路径 | scan_result.json | 否 |
| 分类 | scan_result.json | categories.json | 简单模式否，LLM/自定义模式是 |
| 分配 | scan_result + categories | assignments.json | 简单模式否，LLM模式是 |
| 执行 | assignments.json | apply_log.json + 文件操作 | 否 |

## 线程模型

- **主线程**: Qt 事件循环 + QML 渲染
- **工作线程**: FileScanner 继承 QThread 直接运行；其他耗时操作通过 `_WorkerThread` 包装
- **信号回主线程**: 所有结果通过 Qt Signal 发回主线程，保证 UI 更新安全
