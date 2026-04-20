"""Tasks 6.1-6.5 — FileAssigner: LLM-based file-to-category assignment."""
from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Callable, Optional

from src.models.types import (
    Assignment,
    AssignmentsData,
    CategoriesData,
    ScanResult,
)
from src.llm.service import LLMService
from src.core.persistence import ProjectManager

logger = logging.getLogger(__name__)


# ── JSON helper ──────────────────────────────────────────────


def _parse_json(text: str) -> dict:
    """Extract and parse a JSON object from LLM response text.

    Tries direct parse first, then strips markdown code fences, then uses a
    regex to grab the first {...} block.
    """
    text = text.strip()
    # Try direct parse
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    # Strip markdown fences (```json ... ``` or ``` ... ```)
    fenced = re.sub(r"^```(?:json)?\s*", "", text)
    fenced = re.sub(r"\s*```$", "", fenced).strip()
    try:
        return json.loads(fenced)
    except json.JSONDecodeError:
        pass
    # Grab first {...} block
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        try:
            return json.loads(m.group())
        except json.JSONDecodeError:
            pass
    raise ValueError(f"No valid JSON found in LLM response:\n{text[:500]}")


# ── FileAssigner ─────────────────────────────────────────────


class FileAssigner:
    """Use the LLM to assign every scanned file to one of the given categories."""

    def __init__(
        self,
        llm_service: LLMService,
        confidence_threshold: float = 0.7,
    ) -> None:
        self.llm = llm_service
        self.threshold = confidence_threshold

    # ── Task 6.2 ─────────────────────────────────────────────

    def assign(
        self,
        scan_result: ScanResult,
        categories: CategoriesData,
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> AssignmentsData:
        """Call the LLM to assign each file in *scan_result* to a category.

        *progress_callback* is called as ``callback(current, total, status)``
        before the LLM call and once per parsed assignment.
        """
        total = len(scan_result.files)
        if progress_callback:
            progress_callback(0, total, "Building prompt...")

        prompt = self._build_prompt(scan_result, categories)
        logger.info("Assign: built prompt for %d files, %d categories, prompt length=%d",
                    total, len(categories.categories), len(prompt))
        logger.debug("Assign prompt: %s", prompt[:1000])
        messages = [{"role": "user", "content": prompt}]

        if progress_callback:
            progress_callback(0, total, "Requesting LLM file assignment...")

        response = self.llm.chat(messages)
        raw_text: str = response.choices[0].message.content or ""
        logger.info("Assign: LLM response length=%d", len(raw_text))
        logger.debug("Assign raw response: %s", raw_text[:2000])

        parsed = _parse_json(raw_text)
        raw_list: list[dict] = parsed.get("assignments", [])
        logger.info("Assign: parsed %d assignment entries", len(raw_list))

        assignments: list[Assignment] = []
        for idx, item in enumerate(raw_list):
            file_path = item.get("file_path", "")
            category = item.get("category", "未分类")
            confidence = float(item.get("confidence", 0.0))
            needs_review = confidence < self.threshold

            assignments.append(
                Assignment(
                    file_path=file_path,
                    category=category,
                    confidence=confidence,
                    source="llm",
                    needs_review=needs_review,
                )
            )
            if progress_callback:
                progress_callback(idx + 1, total, f"已处理: {file_path}")

        return AssignmentsData(
            assignments=assignments,
            created_at=datetime.now(timezone.utc).isoformat(),
        )

    # ── Task 6.3 ─────────────────────────────────────────────

    def reassign_file(
        self,
        assignments: AssignmentsData,
        file_path: str,
        new_category: str,
    ) -> AssignmentsData:
        """Manually change one file's category in an existing AssignmentsData.

        Marks the assignment as source="manual" and clears needs_review.
        Returns the same *assignments* object (mutated in-place) for chaining.
        """
        for a in assignments.assignments:
            if a.file_path == file_path:
                a.category = new_category
                a.source = "manual"
                a.needs_review = False
                logger.debug("手动重分配: %s -> %s", file_path, new_category)
                return assignments
        logger.warning("reassign_file: 未找到文件 %s，将新建分配记录", file_path)
        assignments.assignments.append(
            Assignment(
                file_path=file_path,
                category=new_category,
                confidence=1.0,
                source="manual",
                needs_review=False,
            )
        )
        return assignments

    # ── Task 6.4 ─────────────────────────────────────────────

    def save_result(self, pm: ProjectManager, result: AssignmentsData) -> None:
        """Persist *result* to assignments.json via the ProjectManager."""
        pm.save_assignments(result)
        logger.info("分配结果已保存: %d 条记录", len(result.assignments))

    # ── Internal helpers ──────────────────────────────────────

    def _build_prompt(
        self, scan_result: ScanResult, categories: CategoriesData
    ) -> str:
        """Construct the Chinese LLM prompt."""
        cat_lines = "\n".join(
            f"  - {c.name}: {c.description}" if c.description else f"  - {c.name}"
            for c in categories.categories
        )
        file_lines = "\n".join(
            f"  - 路径: {f.path}, MIME类型: {f.mime_type}"
            for f in scan_result.files
            if not f.access_denied
        )
        return (
            "你是一个文件分类助手。请根据以下分类列表，将每个文件分配到最合适的分类中，"
            "并给出置信度分数（0.0 到 1.0）。\n\n"
            f"分类列表：\n{cat_lines}\n\n"
            f"待分类文件列表：\n{file_lines}\n\n"
            "请严格按照以下 JSON 格式返回结果，不要附加任何额外说明：\n"
            '{"assignments": [{"file_path": "...", "category": "...", "confidence": 0.9}]}\n\n'
            "注意事项：\n"
            "- category 必须完全匹配分类列表中的名称\n"
            "- confidence 反映你对该分配的把握程度\n"
            "- 每个文件必须有且仅有一条分配记录"
        )
