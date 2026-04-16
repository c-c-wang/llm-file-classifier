"""Tasks 7.1-7.5 — FileApplier: move/copy/symlink files into category folders."""
from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional

from src.models.types import ApplyLog, ApplyResult, AssignmentsData
from src.core.persistence import ProjectManager

logger = logging.getLogger(__name__)


class FileApplier:
    """Execute the file-organisation plan described by an AssignmentsData."""

    def __init__(self, source_dir: str) -> None:
        self.source_dir = Path(source_dir)

    # ── Task 7.2 ─────────────────────────────────────────────

    def generate_preview(self, assignments: AssignmentsData) -> list[dict]:
        """Return a preview list without touching the filesystem.

        Each entry contains:
          source       -- absolute path of the original file
          destination  -- absolute path after the operation
          operation    -- the apply_mode stored in assignments ("move"/"copy"/"symlink")
          category     -- target category name
        """
        operation = assignments.apply_mode
        preview: list[dict] = []
        for a in assignments.assignments:
            src = self.source_dir / a.file_path
            filename = Path(a.file_path).name
            dst = self.source_dir / a.category / filename
            preview.append(
                {
                    "source": str(src),
                    "destination": str(dst),
                    "operation": operation,
                    "category": a.category,
                }
            )
        return preview

    # ── Task 7.3 ─────────────────────────────────────────────

    def apply(
        self,
        assignments: AssignmentsData,
        mode: str = "move",
        progress_callback: Optional[Callable[[int, int, str], None]] = None,
    ) -> ApplyLog:
        """Execute the file operations described by *assignments*.

        Parameters
        ----------
        assignments:
            The assignment plan to execute.
        mode:
            Override the operation type ("move", "copy", or "symlink").
            Defaults to "move".
        progress_callback:
            Called as ``callback(current, total, status_message)`` before each
            file operation.

        Returns
        -------
        ApplyLog
            Summary with per-file ApplyResult entries and aggregate counters.
        """
        items = assignments.assignments
        total = len(items)
        results: list[ApplyResult] = []
        success_count = 0
        failed_count = 0

        for idx, a in enumerate(items):
            src = self.source_dir / a.file_path
            filename = Path(a.file_path).name
            target_dir = self.source_dir / a.category
            dst = target_dir / filename
            timestamp = datetime.now(timezone.utc).isoformat()

            if progress_callback:
                progress_callback(idx, total, f"处理文件: {a.file_path}")

            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                _execute_operation(src, dst, mode)
                results.append(
                    ApplyResult(
                        source=str(src),
                        destination=str(dst),
                        operation=mode,
                        status="success",
                        error="",
                        timestamp=timestamp,
                    )
                )
                success_count += 1
                logger.debug("[%s] %s -> %s", mode, src, dst)
            except Exception as exc:  # noqa: BLE001 — keep going on any error
                error_msg = str(exc)
                results.append(
                    ApplyResult(
                        source=str(src),
                        destination=str(dst),
                        operation=mode,
                        status="failed",
                        error=error_msg,
                        timestamp=timestamp,
                    )
                )
                failed_count += 1
                logger.warning("操作失败 [%s] %s: %s", mode, src, error_msg)

        if progress_callback:
            progress_callback(total, total, "文件操作完成")

        return ApplyLog(
            results=results,
            applied_at=datetime.now(timezone.utc).isoformat(),
            total=total,
            success=success_count,
            failed=failed_count,
        )

    # ── Task 7.4 ─────────────────────────────────────────────

    def save_result(self, pm: ProjectManager, log: ApplyLog) -> None:
        """Persist *log* to apply_log.json via the ProjectManager."""
        pm.save_apply_log(log)
        logger.info(
            "应用日志已保存: 总计=%d 成功=%d 失败=%d",
            log.total,
            log.success,
            log.failed,
        )


# ── Internal helpers ──────────────────────────────────────────


def _execute_operation(src: Path, dst: Path, mode: str) -> None:
    """Perform a single move/copy/symlink, raising on failure."""
    if not src.exists():
        raise FileNotFoundError(f"源文件不存在: {src}")

    if mode == "move":
        shutil.move(str(src), str(dst))
    elif mode == "copy":
        if src.is_dir():
            shutil.copytree(str(src), str(dst))
        else:
            shutil.copy2(str(src), str(dst))
    elif mode == "symlink":
        dst.symlink_to(src.resolve())
    else:
        raise ValueError(f"不支持的操作模式: {mode!r}")
