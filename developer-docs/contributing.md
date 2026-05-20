# 开发指南

## 开发环境搭建

### 前置条件

- Python 3.10+
- Linux (Ubuntu 22.04+ 推荐) 或 WSL2
- Git

### 搭建步骤

```bash
# 克隆仓库
git clone https://github.com/Sonder9999/llm-file-classifier.git
cd llm-file-classifier

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 安装系统依赖 (Ubuntu/Debian)
sudo apt install libmagic1
```

### 运行应用

```bash
python main.py
```

## 项目架构速览

```
QML 界面层 ←→ Bridge 桥接层 ←→ 核心业务层 ←→ 持久化层
                              ↕
                         LLM 服务层
```

详细架构说明见 [architecture.md](architecture.md)。

## 关键开发约定

### 1. 线程安全

- 耗时操作（文件扫描、LLM 调用）**必须**在工作线程执行
- 通过 Qt Signal 将结果发回主线程更新 UI
- `FileScanner` 继承 `QThread`，其他操作使用 `_WorkerThread` 包装

### 2. QML-Python 通信

- Python → QML：通过 Signal（定义在 `Backend` 类中）
- QML → Python：通过 `@Slot` 装饰器暴露的方法
- 所有传递给 QML 的复杂数据使用 JSON 字符串

### 3. 步骤解耦

- 每个步骤只读取前一步的 JSON 产出
- 新增步骤时，在 `persistence.py` 的 `STEP_FILES` 中注册
- `clear_downstream()` 会自动清理下游文件

### 4. LLM 工具调用

- 工具定义在 `src/llm/tools.py`
- 新增工具需要：定义 JSON Schema + 实现执行函数
- 工具调用循环在 `service.py` 的 `chat_with_tools()` 中处理

## 添加新的分类引擎

1. 在 `src/core/classifier.py` 中继承 `ClassificationEngine`
2. 实现 `classify(files, scan_result)` 方法
3. 返回 `dict[str, Category]` 格式的分类结果
4. 在 `Backend.startClassify()` 中添加新模式分支

## 添加新的文件操作模式

1. 在 `src/core/applier.py` 的 `apply()` 方法中添加新模式
2. 在 `ApplyView.qml` 的操作模式选择中添加按钮
3. 在 `Backend.startApply()` 中传递新模式参数

## 调试技巧

### QML 调试

```bash
# 启用 QML 调试输出
QT_LOGGING_RULES="qt.qml.*=true" python main.py
```

### LLM 调试

```bash
# 查看 API 请求/响应日志
# 在 src/llm/service.py 中 logging 已设为 DEBUG 级别
python main.py 2>&1 | tee debug.log
```

### 无头测试

```bash
# 在无 GUI 环境下测试核心逻辑
python test_headless.py
```

## 提交规范

提交信息格式：

```
<type>: <description>

[optional body]
```

类型：
- `feat`: 新功能
- `fix`: 修复 bug
- `docs`: 文档变更
- `refactor`: 重构（不影响功能）
- `test`: 测试相关
- `chore`: 构建/工具变更
