# QML 界面

## 概述

界面使用 QML (Qt Meta Language) 编写，采用暗色主题。所有数据通过 `backend` 上下文属性与 Python 交互。

## 组件清单

| 文件 | 功能 | 对应步骤 |
|------|------|----------|
| Main.qml | 主窗口、导航栏、步骤状态管理 | 全局 |
| StepButton.qml | 可复用的步骤导航按钮 | 全局 |
| ScanView.qml | 目录选择、扫描进度、文件列表 | 步骤 1 |
| ClassifyView.qml | 模式选择、自定义提示词、分类编辑 | 步骤 2 |
| AssignView.qml | 分配表格、手动调整、置信度显示 | 步骤 3 |
| ApplyView.qml | 操作模式、预览、执行、日志 | 步骤 4 |
| ConfigPanel.qml | API 配置弹窗 | 全局 |

## 信号槽通信

QML 通过 `Connections { target: backend }` 监听 Python 信号:

```
Python (Backend)                    QML
─────────────────                   ────
scanProgressUpdated(float, str)  →  更新进度条
scanCompleted(int)               →  显示文件列表
fileFound(str, str, int)         →  追加文件到列表
classifyCompleted()              →  启用"下一步"
categoriesUpdated(str)           →  更新分类列表
assignmentDataReady(str, str)    →  填充分配表格
applyCompleted(str)              →  显示执行结果
connectionTestResult(bool, str)  →  显示连接状态
```

QML 通过调用 `backend.xxx()` 触发 Python 操作:

```
QML                                 Python (Backend @Slot)
────                                ──────────────────────
backend.startScan(dir)           →  启动扫描线程
backend.startClassify(mode, prompt) → 启动分类
backend.startAssign()            →  启动分配
backend.startApply(mode)         →  启动执行
backend.getApplyPreview()        →  获取预览 (同步返回)
backend.addCategory(name, desc)  →  添加分类
backend.deleteCategory(index)    →  删除分类
backend.updateFileCategory(i, j) →  修改文件分类
backend.saveConfig(json)         →  保存API配置
backend.testConnection()         →  测试API连接
```

## 步骤状态管理

Main.qml 维护 `stepStatuses` 数组:

```javascript
property var stepStatuses: ["in_progress", "not_started", "not_started", "not_started"]
```

状态值: `"not_started"` | `"in_progress"` | `"completed"`

导航规则:
- 只能前进到已完成步骤的下一步
- 可以回退到任意已完成的步骤
- 回退时弹出确认对话框（会清除下游数据）

## 颜色主题

```
背景:     #1e1f26 (深灰蓝)
面板:     #252630 (稍浅)
卡片:     #2d2e3b
强调色:   #5b8cff (蓝色)
主文字:   #e8e9f0
次文字:   #8a8da8
分割线:   #373848
成功:     #4caf84 (绿色)
危险:     #e05555 (红色)
```
