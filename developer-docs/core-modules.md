# 核心业务模块

## scanner.py — 文件扫描器

**位置**: `src/core/scanner.py`

继承 `QThread`，在后台递归扫描目标目录。

**关键类**: `FileScanner`

| 信号 | 参数 | 说明 |
|------|------|------|
| `progress_updated` | (count, path, percentage) | 每处理一个文件触发 |
| `scan_complete` | (ScanResult) | 扫描完成 |
| `scan_error` | (str) | 不可恢复的错误 |

**扫描流程**:
1. Phase 1: `os.walk` 收集所有路径（用于计算总数和百分比）
2. Phase 2: 逐文件调用 `python-magic` 获取 MIME，收集 stat 信息
3. 跳过 `.llm-classifier` 目录，`PermissionError` 不中断扫描

**注意**: MIME 检测优先使用 `python-magic`（基于 libmagic），Windows 上会 fallback 到 `mimetypes` 标准库。

---

## classifier.py — 分类引擎

**位置**: `src/core/classifier.py`

策略模式设计，抽象基类 `ClassificationEngine` + 三个具体实现。

### SimpleClassifier

- 纯本地，不调用 LLM
- 基于 `MIME_CATEGORY_MAP` 列表做前缀匹配
- 预定义 7 种分类：图片、音频、视频、文本、文档、压缩、其他

### LLMClassifier

- 两阶段设计
- **Phase 1**: 批量发送所有文件名+MIME → 一次 API 调用 → 返回分类+置信度
- **Phase 2**: 筛选置信度 < 0.7 的文件 → 逐个工具调用深入分析
- Phase 2 中图片走 `analyze_image` → GLM-4V，文本走 `read_file_content`

### CustomClassifier

- 用户提示词作为 system message
- 复用 LLMClassifier 的 Phase 2 逻辑处理低置信度文件

**公共函数**: `_mime_to_category(mime)` — 被 SimpleClassifier 和 Backend 的简单分配逻辑共用。

---

## assigner.py — 文件分配器

**位置**: `src/core/assigner.py`

**关键类**: `FileAssigner`

- 构造时需要 `LLMService` 实例和置信度阈值
- `assign()`: 发送文件列表+分类列表给 LLM，获取每个文件的分配
- `reassign_file()`: 手动修改单个文件的分类（标记 source="manual"）
- 低于阈值的文件标记 `needs_review=True`

**注意**: 简单模式下不走 `FileAssigner`，由 `Backend._build_simple_assignments()` 直接生成分配。

---

## applier.py — 文件执行器

**位置**: `src/core/applier.py`

**关键类**: `FileApplier`

- `generate_preview(assignments)`: 返回源→目标路径映射（不操作文件系统）
- `apply(assignments, mode)`: 逐文件执行 move/copy/symlink
- 单文件失败不中断其他文件
- 返回 `ApplyLog` 记录每个文件的操作结果和时间戳

---

## persistence.py — 持久化管理

**位置**: `src/core/persistence.py`

**关键类**: `ProjectManager`

管理 `.llm-classifier/` 目录和 4 个 JSON 状态文件。

核心方法:
- `get_current_step()`: 从后往前检查 JSON 文件存在性，判断恢复步骤
- `clear_downstream(from_step)`: 删除指定步骤及后续的 JSON 文件
- `save_*/load_*`: 各 JSON 文件的序列化/反序列化

**步骤-文件映射**:
```python
STEP_FILES = {
    1: "scan_result.json",
    2: "categories.json",
    3: "assignments.json",
    4: "apply_log.json",
}
```
