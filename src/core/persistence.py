from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.models.types import (
    ApiConfig,
    ApplyLog,
    ApplyResult,
    Assignment,
    AssignmentsData,
    CategoriesData,
    Category,
    FileInfo,
    ProjectConfig,
    ScanResult,
    StepStatus,
)

PROJECT_DIR_NAME = ".llm-classifier"

STEP_FILES = {
    1: "scan_result.json",
    2: "categories.json",
    3: "assignments.json",
    4: "apply_log.json",
}


class ProjectManager:
    """Manages the .llm-classifier/ project directory and all JSON state files."""

    def __init__(self, source_dir: str):
        self.source_dir = Path(source_dir)
        self.project_dir = self.source_dir / PROJECT_DIR_NAME

    def ensure_project_dir(self) -> None:
        self.project_dir.mkdir(parents=True, exist_ok=True)

    def _file_path(self, filename: str) -> Path:
        return self.project_dir / filename

    # ── project.json ────────────────────────────────────────

    def load_project_config(self) -> Optional[ProjectConfig]:
        path = self._file_path("project.json")
        if not path.exists():
            return None
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            api_data = data.get("api_config", {})
            return ProjectConfig(
                source_dir=data.get("source_dir", ""),
                mode=data.get("mode", "simple"),
                custom_prompt=data.get("custom_prompt", ""),
                api_config=ApiConfig(
                    base_url=api_data.get("base_url", ""),
                    api_key="",  # Never store API key in project.json
                    text_model=api_data.get("text_model", ""),
                    vision_model=api_data.get("vision_model", ""),
                ),
                created_at=data.get("created_at", ""),
                updated_at=data.get("updated_at", ""),
            )
        except (json.JSONDecodeError, OSError):
            return None

    def save_project_config(self, config: ProjectConfig) -> None:
        self.ensure_project_dir()
        now = _now_iso()
        if not config.created_at:
            config.created_at = now
        config.updated_at = now
        config.source_dir = str(self.source_dir)

        data = {
            "source_dir": config.source_dir,
            "mode": config.mode,
            "custom_prompt": config.custom_prompt,
            "api_config": {
                "base_url": config.api_config.base_url,
                "text_model": config.api_config.text_model,
                "vision_model": config.api_config.vision_model,
                # api_key intentionally omitted
            },
            "created_at": config.created_at,
            "updated_at": config.updated_at,
        }
        _write_json(self._file_path("project.json"), data)

    # ── scan_result.json ────────────────────────────────────

    def load_scan_result(self) -> Optional[ScanResult]:
        path = self._file_path("scan_result.json")
        if not path.exists():
            return None
        try:
            data = _read_json(path)
            files = [
                FileInfo(
                    path=f["path"],
                    mime_type=f["mime_type"],
                    size_bytes=f["size_bytes"],
                    modified_at=f["modified_at"],
                    access_denied=f.get("access_denied", False),
                )
                for f in data.get("files", [])
            ]
            return ScanResult(
                source_dir=data.get("source_dir", ""),
                scanned_at=data.get("scanned_at", ""),
                files=files,
                errors=data.get("errors", []),
            )
        except (json.JSONDecodeError, OSError, KeyError):
            return None

    def save_scan_result(self, result: ScanResult) -> None:
        self.ensure_project_dir()
        data = {
            "source_dir": result.source_dir,
            "scanned_at": result.scanned_at or _now_iso(),
            "files": [
                {
                    "path": f.path,
                    "mime_type": f.mime_type,
                    "size_bytes": f.size_bytes,
                    "modified_at": f.modified_at,
                    "access_denied": f.access_denied,
                }
                for f in result.files
            ],
            "errors": result.errors,
        }
        _write_json(self._file_path("scan_result.json"), data)

    # ── categories.json ─────────────────────────────────────

    def load_categories(self) -> Optional[CategoriesData]:
        path = self._file_path("categories.json")
        if not path.exists():
            return None
        try:
            data = _read_json(path)
            categories = [
                Category(
                    name=c["name"],
                    description=c.get("description", ""),
                    sample_files=c.get("sample_files", []),
                )
                for c in data.get("categories", [])
            ]
            return CategoriesData(
                mode=data.get("mode", ""),
                categories=categories,
                created_at=data.get("created_at", ""),
            )
        except (json.JSONDecodeError, OSError, KeyError):
            return None

    def save_categories(self, categories_data: CategoriesData) -> None:
        self.ensure_project_dir()
        data = {
            "mode": categories_data.mode,
            "categories": [
                {
                    "name": c.name,
                    "description": c.description,
                    "sample_files": c.sample_files,
                }
                for c in categories_data.categories
            ],
            "created_at": categories_data.created_at or _now_iso(),
        }
        _write_json(self._file_path("categories.json"), data)

    # ── assignments.json ────────────────────────────────────

    def load_assignments(self) -> Optional[AssignmentsData]:
        path = self._file_path("assignments.json")
        if not path.exists():
            return None
        try:
            data = _read_json(path)
            assignments = [
                Assignment(
                    file_path=a["file_path"],
                    category=a["category"],
                    confidence=a.get("confidence", 0.0),
                    source=a.get("source", "llm"),
                    needs_review=a.get("needs_review", False),
                )
                for a in data.get("assignments", [])
            ]
            return AssignmentsData(
                assignments=assignments,
                apply_mode=data.get("apply_mode", "move"),
                created_at=data.get("created_at", ""),
            )
        except (json.JSONDecodeError, OSError, KeyError):
            return None

    def save_assignments(self, assignments_data: AssignmentsData) -> None:
        self.ensure_project_dir()
        data = {
            "assignments": [
                {
                    "file_path": a.file_path,
                    "category": a.category,
                    "confidence": a.confidence,
                    "source": a.source,
                    "needs_review": a.needs_review,
                }
                for a in assignments_data.assignments
            ],
            "apply_mode": assignments_data.apply_mode,
            "created_at": assignments_data.created_at or _now_iso(),
        }
        _write_json(self._file_path("assignments.json"), data)

    # ── apply_log.json ──────────────────────────────────────

    def load_apply_log(self) -> Optional[ApplyLog]:
        path = self._file_path("apply_log.json")
        if not path.exists():
            return None
        try:
            data = _read_json(path)
            results = [
                ApplyResult(
                    source=r["source"],
                    destination=r["destination"],
                    operation=r["operation"],
                    status=r["status"],
                    error=r.get("error", ""),
                    timestamp=r.get("timestamp", ""),
                )
                for r in data.get("results", [])
            ]
            return ApplyLog(
                results=results,
                applied_at=data.get("applied_at", ""),
                total=data.get("total", 0),
                success=data.get("success", 0),
                failed=data.get("failed", 0),
            )
        except (json.JSONDecodeError, OSError, KeyError):
            return None

    def save_apply_log(self, log: ApplyLog) -> None:
        self.ensure_project_dir()
        data = {
            "results": [
                {
                    "source": r.source,
                    "destination": r.destination,
                    "operation": r.operation,
                    "status": r.status,
                    "error": r.error,
                    "timestamp": r.timestamp,
                }
                for r in log.results
            ],
            "applied_at": log.applied_at or _now_iso(),
            "total": log.total,
            "success": log.success,
            "failed": log.failed,
        }
        _write_json(self._file_path("apply_log.json"), data)

    # ── Resume & step management ────────────────────────────

    def get_current_step(self) -> int:
        """Detect which step the user is at based on existing JSON files.
        Returns 1-4 for the next step to execute, or 5 if all done.
        """
        for step_num in range(1, 5):
            filename = STEP_FILES[step_num]
            if not self._file_path(filename).exists():
                return step_num
        return 5  # All steps completed

    def clear_downstream(self, from_step: int) -> None:
        """Clear JSON files for the given step and all subsequent steps."""
        for step_num in range(from_step, 5):
            filename = STEP_FILES[step_num]
            path = self._file_path(filename)
            if path.exists():
                path.unlink()


# ── Helpers ─────────────────────────────────────────────────


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _read_json(path: Path) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: dict) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
