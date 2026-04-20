"""文件分类引擎 — 支持简单模式、LLM模式和自定义提示词模式。"""
from __future__ import annotations

import json
import logging
import os
import re
from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import datetime, timezone
from typing import Callable, Optional

from src.models.types import Category, CategoriesData, FileInfo, ScanResult
from src.llm.service import LLMService
from src.llm.tools import TOOL_DEFINITIONS, execute_tool
from src.core.persistence import ProjectManager

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def parse_llm_json(text: str) -> dict:
    """从LLM响应中提取JSON对象。

    支持被 ```json ... ``` 或 ``` ... ``` 包裹的情况，也支持裸JSON。
    """
    # 去掉 markdown 代码块包裹
    match = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", text)
    if match:
        text = match.group(1)

    # 尝试直接解析
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 最后尝试找到第一个 { ... } 块
        brace_match = re.search(r"\{[\s\S]*\}", text)
        if brace_match:
            return json.loads(brace_match.group())
        raise


# ---------------------------------------------------------------------------
# Base class
# ---------------------------------------------------------------------------

class ClassificationEngine(ABC):
    """分类引擎抽象基类。"""

    @abstractmethod
    def classify(self, scan_result: ScanResult) -> CategoriesData:
        """对扫描结果进行分类，返回 CategoriesData。"""

    def save_result(self, pm: ProjectManager, result: CategoriesData) -> None:
        """将分类结果保存到 categories.json。"""
        pm.save_categories(result)


# ---------------------------------------------------------------------------
# Simple classifier (纯本地，无LLM)
# ---------------------------------------------------------------------------

# MIME前缀 → 类别名称（精确匹配优先，再前缀匹配）
MIME_CATEGORY_MAP: list[tuple[str, str, str]] = [
    # (mime前缀或全名, 类别名, 描述)
    ("image/",                      "图片文件",   "图像、照片及图形文件"),
    ("audio/",                      "音频文件",   "音乐、录音及音频文件"),
    ("video/",                      "视频文件",   "视频、电影及录像文件"),
    ("text/",                       "文本文件",   "纯文本、代码及标记语言文件"),
    ("application/pdf",             "文档文件",   "PDF及Office文档"),
    ("application/msword",          "文档文件",   "PDF及Office文档"),
    ("application/vnd.ms-",         "文档文件",   "PDF及Office文档"),
    ("application/vnd.openxmlformats", "文档文件", "PDF及Office文档"),
    ("application/vnd.oasis",       "文档文件",   "PDF及Office文档"),
    ("application/zip",             "压缩文件",   "压缩打包文件"),
    ("application/x-zip",           "压缩文件",   "压缩打包文件"),
    ("application/x-rar",           "压缩文件",   "压缩打包文件"),
    ("application/x-7z",            "压缩文件",   "压缩打包文件"),
    ("application/gzip",            "压缩文件",   "压缩打包文件"),
    ("application/x-gzip",         "压缩文件",   "压缩打包文件"),
    ("application/x-tar",           "压缩文件",   "压缩打包文件"),
    ("application/x-bzip",         "压缩文件",   "压缩打包文件"),
    ("application/x-xz",           "压缩文件",   "压缩打包文件"),
]

_DEFAULT_CATEGORY = ("其他文件", "未能识别类型的文件")


def _mime_to_category(mime: str) -> tuple[str, str]:
    """根据MIME类型返回(类别名, 描述)。"""
    for prefix, name, desc in MIME_CATEGORY_MAP:
        if mime.startswith(prefix):
            return name, desc
    return _DEFAULT_CATEGORY


class SimpleClassifier(ClassificationEngine):
    """基于MIME类型的本地分类器，无需LLM调用。"""

    def classify(self, scan_result: ScanResult) -> CategoriesData:
        # category_name → {"desc": str, "files": list[str]}
        buckets: dict[str, dict] = {}

        for fi in scan_result.files:
            if fi.access_denied:
                continue
            cat_name, cat_desc = _mime_to_category(fi.mime_type)
            if cat_name not in buckets:
                buckets[cat_name] = {"desc": cat_desc, "files": []}
            buckets[cat_name]["files"].append(fi.path)

        categories: list[Category] = []
        for name, info in buckets.items():
            sample = info["files"][:5]
            categories.append(Category(
                name=name,
                description=info["desc"],
                sample_files=sample,
            ))

        # 按文件数量降序排列
        categories.sort(key=lambda c: len(c.sample_files), reverse=True)

        return CategoriesData(
            mode="simple",
            categories=categories,
            created_at=datetime.now(timezone.utc).isoformat(),
        )


# ---------------------------------------------------------------------------
# LLM classifier
# ---------------------------------------------------------------------------

_PHASE1_SYSTEM = """\
你是一个专业的文件分类助手。用户会给你提供一批文件的路径和MIME类型，\
请你将它们归纳成若干有意义的类别，并对每个文件给出分类结果和置信度。

请严格以如下JSON格式返回，不要输出其他任何内容：
{
  "categories": [
    {"name": "类别名称", "description": "类别简要说明"}
  ],
  "files": [
    {"path": "文件路径", "category": "类别名称", "confidence": 0.95}
  ]
}

要求：
- 类别名称应简洁、有意义（中文）
- confidence 取值范围 0.0~1.0
- 每个文件必须分配到某个类别
- 不要包含 markdown 代码块，直接输出 JSON
"""

_PHASE1_USER_TMPL = """\
请对以下 {count} 个文件进行分类：

{file_list}
"""

_PHASE2_SYSTEM = """\
你是一个专业的文件分类助手。有几个文件由于信息不足，置信度较低，需要进一步分析。\
你可以使用工具读取文件内容或分析图片，然后返回修正后的分类结果。

最终以如下JSON格式返回（不要包含 markdown 代码块）：
{
  "files": [
    {"path": "文件路径", "category": "类别名称", "confidence": 0.9}
  ]
}
"""


class LLMClassifier(ClassificationEngine):
    """两阶段LLM分类器。

    阶段一：批量发送所有文件信息，获取初始分类和置信度。
    阶段二：对置信度低于阈值的文件，使用工具调用进行深入分析。
    """

    def __init__(
        self,
        llm_service: LLMService,
        confidence_threshold: float = 0.7,
        progress_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.llm = llm_service
        self.confidence_threshold = confidence_threshold
        self._progress = progress_callback or (lambda msg: logger.info(msg))

    def _emit(self, msg: str) -> None:
        try:
            self._progress(msg)
        except Exception:  # noqa: BLE001
            pass

    # -- Phase helpers -------------------------------------------------------

    def _build_file_list(self, files: list[FileInfo]) -> str:
        lines = []
        for fi in files:
            name = os.path.basename(fi.path)
            lines.append(f"- {fi.path}  [{fi.mime_type}]")
        return "\n".join(lines)

    def _phase1(self, files: list[FileInfo]) -> tuple[list[Category], dict[str, dict]]:
        """Batch classify, return (categories, file_results).
        file_results: {path -> {"category": str, "confidence": float}}
        """
        self._emit(f"Phase 1: analyzing {len(files)} files...")
        logger.info("Phase1 starting with %d files", len(files))

        file_list = self._build_file_list(files)
        user_msg = _PHASE1_USER_TMPL.format(count=len(files), file_list=file_list)
        logger.debug("Phase1 user prompt (%d chars): %s", len(user_msg), user_msg[:500])

        messages = [
            {"role": "system", "content": _PHASE1_SYSTEM},
            {"role": "user", "content": user_msg},
        ]

        response = self.llm.chat(messages)
        raw = response.choices[0].message.content or ""
        logger.info("Phase1 raw response length: %d chars", len(raw))
        logger.debug("Phase1 raw response: %s", raw[:2000])

        try:
            data = parse_llm_json(raw)
            logger.info("Phase1 JSON parsed OK: %d categories, %d file entries",
                        len(data.get('categories', [])), len(data.get('files', [])))
        except (json.JSONDecodeError, ValueError) as exc:
            logger.warning("Phase1 JSON parse failed: %s\nRaw response: %s", exc, raw[:500])
            data = {}

        # Parse categories
        categories: list[Category] = []
        cat_desc_map: dict[str, str] = {}
        for c in data.get("categories", []):
            name = c.get("name", "").strip()
            desc = c.get("description", "").strip()
            if name:
                categories.append(Category(name=name, description=desc))
                cat_desc_map[name] = desc

        # Parse file assignments
        file_results: dict[str, dict] = {}
        for f in data.get("files", []):
            path = f.get("path", "").strip()
            cat = f.get("category", "").strip()
            conf = float(f.get("confidence", 0.5))
            if path:
                file_results[path] = {"category": cat, "confidence": conf}

        # Fill in missing files
        assigned_paths = set(file_results.keys())
        missing_count = 0
        for fi in files:
            if fi.path not in assigned_paths:
                file_results[fi.path] = {"category": "其他文件", "confidence": 0.0}
                missing_count += 1
        if missing_count:
            logger.warning("Phase1: %d files not in LLM response, assigned to default", missing_count)

        logger.info("Phase1 completed: %d categories, %d file results",
                    len(categories), len(file_results))
        return categories, file_results

    def _phase2(
        self,
        low_conf_files: list[FileInfo],
        file_results: dict[str, dict],
        categories: list[Category],
    ) -> None:
        """Deep-analyze low-confidence files using tools, update file_results in-place."""
        if not low_conf_files:
            logger.info("Phase2: no low-confidence files, skipping")
            return

        self._emit(f"Phase 2: deep-analyzing {len(low_conf_files)} low-confidence files...")
        logger.info("Phase2 starting with %d low-confidence files", len(low_conf_files))

        cat_names = [c.name for c in categories]
        cat_list_str = "、".join(cat_names) if cat_names else "（由你决定）"

        for fi in low_conf_files:
            self._emit(f"  深入分析: {os.path.basename(fi.path)}")
            user_content = (
                f"请深入分析以下文件并给出准确分类。\n"
                f"文件路径: {fi.path}\n"
                f"MIME类型: {fi.mime_type}\n"
                f"当前可用类别: {cat_list_str}\n\n"
                f"请使用工具读取文件内容或分析图片，然后返回JSON分类结果。"
            )
            messages = [
                {"role": "system", "content": _PHASE2_SYSTEM},
                {"role": "user", "content": user_content},
            ]
            try:
                raw = self.llm.chat_with_tools(messages, tools=TOOL_DEFINITIONS)
                data = parse_llm_json(raw)
                for f in data.get("files", []):
                    path = f.get("path", "").strip()
                    cat = f.get("category", "").strip()
                    conf = float(f.get("confidence", 0.5))
                    if path and cat:
                        file_results[path] = {"category": cat, "confidence": conf}
                        # 若LLM提出了新类别，动态添加
                        existing = {c.name for c in categories}
                        if cat not in existing:
                            categories.append(Category(name=cat, description=""))
            except Exception as exc:  # noqa: BLE001
                logger.warning("Phase2分析文件 '%s' 失败: %s", fi.path, exc)

    # -- Main ----------------------------------------------------------------

    def classify(self, scan_result: ScanResult) -> CategoriesData:
        accessible = [f for f in scan_result.files if not f.access_denied]

        if not accessible:
            return CategoriesData(
                mode="llm",
                categories=[],
                created_at=datetime.now(timezone.utc).isoformat(),
            )

        # 阶段一
        categories, file_results = self._phase1(accessible)

        # 阶段二：低置信度文件
        low_conf = [
            fi for fi in accessible
            if file_results.get(fi.path, {}).get("confidence", 0.0) < self.confidence_threshold
        ]
        self._phase2(low_conf, file_results, categories)

        # 构建 sample_files
        cat_samples: dict[str, list[str]] = defaultdict(list)
        for path, info in file_results.items():
            cat = info["category"]
            if len(cat_samples[cat]) < 5:
                cat_samples[cat].append(path)

        # 确保所有出现的类别都在 categories 列表里
        existing_names = {c.name for c in categories}
        for cat_name in cat_samples:
            if cat_name not in existing_names:
                categories.append(Category(name=cat_name, description=""))
                existing_names.add(cat_name)

        for cat in categories:
            cat.sample_files = cat_samples.get(cat.name, [])

        # 去掉空类别（没有任何文件）
        categories = [c for c in categories if c.sample_files or c.name in existing_names]

        self._emit(f"分类完成，共 {len(categories)} 个类别。")

        return CategoriesData(
            mode="llm",
            categories=categories,
            created_at=datetime.now(timezone.utc).isoformat(),
        )


# ---------------------------------------------------------------------------
# Custom classifier
# ---------------------------------------------------------------------------

class CustomClassifier(ClassificationEngine):
    """使用用户自定义提示词的分类器。

    以用户提示词作为系统消息，其余逻辑与 LLMClassifier 相同。
    """

    def __init__(
        self,
        llm_service: LLMService,
        custom_prompt: str,
        confidence_threshold: float = 0.7,
        progress_callback: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.llm = llm_service
        self.custom_prompt = custom_prompt.strip()
        self.confidence_threshold = confidence_threshold
        self._progress = progress_callback or (lambda msg: logger.info(msg))

    def _emit(self, msg: str) -> None:
        try:
            self._progress(msg)
        except Exception:  # noqa: BLE001
            pass

    def classify(self, scan_result: ScanResult) -> CategoriesData:
        accessible = [f for f in scan_result.files if not f.access_denied]

        if not accessible:
            return CategoriesData(
                mode="custom",
                categories=[],
                created_at=datetime.now(timezone.utc).isoformat(),
            )

        self._emit(f"自定义分类：正在分析 {len(accessible)} 个文件...")

        # 构建文件列表字符串
        file_lines = "\n".join(
            f"- {fi.path}  [{fi.mime_type}]" for fi in accessible
        )
        user_msg = (
            f"请对以下 {len(accessible)} 个文件进行分类：\n\n{file_lines}\n\n"
            "请以如下JSON格式返回，不要输出其他内容：\n"
            '{"categories": [{"name": "...", "description": "..."}], '
            '"files": [{"path": "...", "category": "...", "confidence": 0.9}]}'
        )

        # 系统消息 = 用户自定义提示词 + 格式要求补充
        system_msg = (
            self.custom_prompt
            + "\n\n请严格以JSON格式返回分类结果，不要包含 markdown 代码块，直接输出 JSON。"
        )

        messages = [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ]

        try:
            response = self.llm.chat(messages)
            raw = response.choices[0].message.content or ""
            data = parse_llm_json(raw)
        except Exception as exc:  # noqa: BLE001
            logger.warning("自定义分类JSON解析失败: %s", exc)
            data = {}

        # 解析类别
        categories: list[Category] = []
        existing_names: set[str] = set()
        for c in data.get("categories", []):
            name = c.get("name", "").strip()
            desc = c.get("description", "").strip()
            if name and name not in existing_names:
                categories.append(Category(name=name, description=desc))
                existing_names.add(name)

        # 解析文件分配，收集低置信度文件
        file_results: dict[str, dict] = {}
        for f in data.get("files", []):
            path = f.get("path", "").strip()
            cat = f.get("category", "").strip()
            conf = float(f.get("confidence", 0.5))
            if path:
                file_results[path] = {"category": cat, "confidence": conf}
                if cat and cat not in existing_names:
                    categories.append(Category(name=cat, description=""))
                    existing_names.add(cat)

        # 补充未分配文件
        for fi in accessible:
            if fi.path not in file_results:
                file_results[fi.path] = {"category": "其他文件", "confidence": 0.0}

        # 低置信度：复用 LLMClassifier 的 Phase2 逻辑
        low_conf = [
            fi for fi in accessible
            if file_results.get(fi.path, {}).get("confidence", 0.0) < self.confidence_threshold
        ]
        if low_conf:
            _inner = LLMClassifier(self.llm, self.confidence_threshold, self._progress)
            _inner._phase2(low_conf, file_results, categories)  # noqa: SLF001

        # 构建 sample_files
        cat_samples: dict[str, list[str]] = defaultdict(list)
        for path, info in file_results.items():
            cat = info["category"]
            if len(cat_samples[cat]) < 5:
                cat_samples[cat].append(path)

        for cat_name in cat_samples:
            if cat_name not in existing_names:
                categories.append(Category(name=cat_name, description=""))
                existing_names.add(cat_name)

        for cat in categories:
            cat.sample_files = cat_samples.get(cat.name, [])

        categories = [c for c in categories if c.sample_files]

        self._emit(f"自定义分类完成，共 {len(categories)} 个类别。")

        return CategoriesData(
            mode="custom",
            categories=categories,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
