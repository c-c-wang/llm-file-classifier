from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional


class ClassifyMode(str, Enum):
    SIMPLE = "simple"
    LLM = "llm"
    CUSTOM = "custom"


class ApplyMode(str, Enum):
    MOVE = "move"
    COPY = "copy"
    SYMLINK = "symlink"


class StepStatus(str, Enum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


@dataclass
class FileInfo:
    path: str
    mime_type: str
    size_bytes: int
    modified_at: str
    access_denied: bool = False


@dataclass
class Category:
    name: str
    description: str = ""
    sample_files: list[str] = field(default_factory=list)


@dataclass
class Assignment:
    file_path: str
    category: str
    confidence: float = 0.0
    source: str = "llm"  # "llm" | "manual" | "simple"
    needs_review: bool = False


@dataclass
class ApplyResult:
    source: str
    destination: str
    operation: str  # "move" | "copy" | "symlink"
    status: str  # "success" | "failed" | "skipped"
    error: str = ""
    timestamp: str = ""


@dataclass
class ApiConfig:
    base_url: str = "https://api.siliconflow.cn/v1"
    api_key: str = ""
    text_model: str = "deepseek-ai/DeepSeek-V3.2"
    vision_model: str = "zai-org/GLM-4.6V"


@dataclass
class ProjectConfig:
    source_dir: str = ""
    mode: str = ClassifyMode.SIMPLE.value
    custom_prompt: str = ""
    api_config: ApiConfig = field(default_factory=ApiConfig)
    created_at: str = ""
    updated_at: str = ""


@dataclass
class ScanResult:
    source_dir: str = ""
    scanned_at: str = ""
    files: list[FileInfo] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass
class CategoriesData:
    mode: str = ""
    categories: list[Category] = field(default_factory=list)
    created_at: str = ""


@dataclass
class AssignmentsData:
    assignments: list[Assignment] = field(default_factory=list)
    apply_mode: str = ApplyMode.MOVE.value
    created_at: str = ""


@dataclass
class ApplyLog:
    results: list[ApplyResult] = field(default_factory=list)
    applied_at: str = ""
    total: int = 0
    success: int = 0
    failed: int = 0


def dataclass_to_dict(obj) -> dict:
    """Convert a dataclass instance to a JSON-serializable dict."""
    return json.loads(json.dumps(asdict(obj), ensure_ascii=False))
