from __future__ import annotations

import mimetypes
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QThread, Signal

from src.models.types import FileInfo, ScanResult
from src.core.persistence import ProjectManager

# Try to import python-magic; fall back gracefully on Windows dev machines.
try:
    import magic as _magic

    _MAGIC_AVAILABLE = True
except ImportError:
    _MAGIC_AVAILABLE = False


# ── MIME detection helper ────────────────────────────────────────────────────

def _detect_mime(path: str) -> str:
    """Return the MIME type of *path*.

    Uses python-magic when available; falls back to the stdlib ``mimetypes``
    module otherwise (useful on Windows during development).
    """
    if _MAGIC_AVAILABLE:
        try:
            return _magic.from_file(path, mime=True) or "application/octet-stream"
        except Exception:
            pass  # fall through to mimetypes
    mime, _ = mimetypes.guess_type(path)
    return mime or "application/octet-stream"


# ── FileScanner ──────────────────────────────────────────────────────────────

class FileScanner(QThread):
    """Background thread that recursively scans *source_dir* and emits results.

    Signals
    -------
    progress_updated(count, current_path, percentage)
        Emitted after each file is processed.  ``percentage`` is 0.0-100.0;
        it is estimated from the total discovered during an initial walk when
        possible, or reported as 0.0 when the total is unknown.
    scan_complete(ScanResult)
        Emitted once when scanning finishes successfully.
    scan_error(str)
        Emitted if an unrecoverable error occurs (e.g. source_dir missing).
    """

    progress_updated = Signal(int, str, float)
    scan_complete = Signal(object)   # ScanResult
    scan_error = Signal(str)

    def __init__(
        self,
        source_dir: str,
        *,
        include_extensions: Optional[list[str]] = None,
        exclude_extensions: Optional[list[str]] = None,
        include_mimes: Optional[list[str]] = None,
        exclude_mimes: Optional[list[str]] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)

        self.source_dir = source_dir

        # Normalise extensions to lower-case with leading dot.
        self.include_extensions: Optional[frozenset[str]] = (
            frozenset(self._normalise_ext(e) for e in include_extensions)
            if include_extensions
            else None
        )
        self.exclude_extensions: frozenset[str] = (
            frozenset(self._normalise_ext(e) for e in exclude_extensions)
            if exclude_extensions
            else frozenset()
        )

        # MIME sets (kept as-is; callers use standard MIME strings).
        self.include_mimes: Optional[frozenset[str]] = (
            frozenset(include_mimes) if include_mimes else None
        )
        self.exclude_mimes: frozenset[str] = (
            frozenset(exclude_mimes) if exclude_mimes else frozenset()
        )

        self._abort = False

    # ── Public API ───────────────────────────────────────────────────────────

    def abort(self) -> None:
        """Request the scan to stop at the next opportunity."""
        self._abort = True

    # ── QThread entry point ──────────────────────────────────────────────────

    def run(self) -> None:
        source = Path(self.source_dir)
        if not source.is_dir():
            self.scan_error.emit(
                f"Source directory does not exist or is not a directory: {self.source_dir}"
            )
            return

        import logging
        logger = logging.getLogger(__name__)
        logger.info("Scanner: starting scan of '%s'", self.source_dir)

        files: list[FileInfo] = []
        errors: list[str] = []

        # --- Phase 1: collect all candidate paths for accurate percentages ---
        all_paths: list[Path] = []
        try:
            for root, dirs, filenames in os.walk(source, followlinks=False):
                # Skip the project metadata directory so we never index it.
                dirs[:] = [
                    d for d in dirs if not d.startswith(".llm-classifier")
                ]
                for filename in filenames:
                    all_paths.append(Path(root) / filename)
        except PermissionError as exc:
            errors.append(str(exc))

        total = len(all_paths)
        logger.info("Scanner: found %d candidate files in '%s'", total, self.source_dir)

        # --- Phase 2: process each path ---------
        for idx, file_path in enumerate(all_paths, start=1):
            if self._abort:
                break

            path_str = str(file_path)

            # --- Gather stat (may raise PermissionError) --------------------
            try:
                stat = file_path.stat()
            except PermissionError:
                errors.append(path_str)
                files.append(
                    FileInfo(
                        path=path_str,
                        mime_type="application/octet-stream",
                        size_bytes=0,
                        modified_at=_now_iso(),
                        access_denied=True,
                    )
                )
                percentage = (idx / total * 100.0) if total else 0.0
                self.progress_updated.emit(idx, path_str, percentage)
                continue
            except OSError as exc:
                errors.append(f"{path_str}: {exc}")
                continue

            size_bytes = stat.st_size
            modified_at = datetime.fromtimestamp(
                stat.st_mtime, tz=timezone.utc
            ).isoformat()

            # --- MIME detection ---------------------------------------------
            try:
                mime_type = _detect_mime(path_str)
            except PermissionError:
                errors.append(path_str)
                files.append(
                    FileInfo(
                        path=path_str,
                        mime_type="application/octet-stream",
                        size_bytes=size_bytes,
                        modified_at=modified_at,
                        access_denied=True,
                    )
                )
                percentage = (idx / total * 100.0) if total else 0.0
                self.progress_updated.emit(idx, path_str, percentage)
                continue

            # --- Filter by extension ----------------------------------------
            ext = file_path.suffix.lower()
            if self.include_extensions is not None:
                if ext not in self.include_extensions:
                    percentage = (idx / total * 100.0) if total else 0.0
                    self.progress_updated.emit(idx, path_str, percentage)
                    continue
            if ext in self.exclude_extensions:
                percentage = (idx / total * 100.0) if total else 0.0
                self.progress_updated.emit(idx, path_str, percentage)
                continue

            # --- Filter by MIME type ----------------------------------------
            if self.include_mimes is not None:
                if not self._mime_matches_any(mime_type, self.include_mimes):
                    percentage = (idx / total * 100.0) if total else 0.0
                    self.progress_updated.emit(idx, path_str, percentage)
                    continue
            if self._mime_matches_any(mime_type, self.exclude_mimes):
                percentage = (idx / total * 100.0) if total else 0.0
                self.progress_updated.emit(idx, path_str, percentage)
                continue

            # --- Accept file ------------------------------------------------
            files.append(
                FileInfo(
                    path=path_str,
                    mime_type=mime_type,
                    size_bytes=size_bytes,
                    modified_at=modified_at,
                    access_denied=False,
                )
            )

            percentage = (idx / total * 100.0) if total else 0.0
            self.progress_updated.emit(len(files), path_str, percentage)

        # --- Build and persist ScanResult -----------------------------------
        result = ScanResult(
            source_dir=self.source_dir,
            scanned_at=_now_iso(),
            files=files,
            errors=errors,
        )
        logger.info("Scanner: completed. %d files accepted, %d errors", len(files), len(errors))
        for fi in files:
            logger.debug("  scanned: %s [%s] %d bytes", fi.path, fi.mime_type, fi.size_bytes)

        try:
            pm = ProjectManager(self.source_dir)
            pm.save_scan_result(result)
        except OSError as exc:
            # Non-fatal: emit the result anyway, but record the save failure.
            self.scan_error.emit(f"Failed to persist scan result: {exc}")

        self.scan_complete.emit(result)

    # ── Internal helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _normalise_ext(ext: str) -> str:
        ext = ext.lower().strip()
        return ext if ext.startswith(".") else f".{ext}"

    @staticmethod
    def _mime_matches_any(mime_type: str, mime_set: frozenset[str]) -> bool:
        """Return True if *mime_type* matches any entry in *mime_set*.

        Supports wildcard prefixes such as ``"image/*"`` to match all image
        MIME types.
        """
        for pattern in mime_set:
            if pattern.endswith("/*"):
                if mime_type.startswith(pattern[:-1]):
                    return True
            elif mime_type == pattern:
                return True
        return False


# ── Timestamp helper ─────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
