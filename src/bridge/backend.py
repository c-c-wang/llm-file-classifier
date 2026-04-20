"""QML-Python bridge — Tasks 8.1-8.8.

This module exposes all core application functionality to QML through a single
QObject subclass (Backend).  Every public method that QML calls is decorated
with @Slot; every piece of data returned to QML is a JSON string or a basic
Python/Qt type (int, bool, str).
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from PySide6.QtCore import QObject, QThread, Signal, Slot, Property

from src.models.types import (
    ApiConfig,
    Assignment,
    AssignmentsData,
    CategoriesData,
    Category,
    ClassifyMode,
    ApplyMode,
    ScanResult,
    StepStatus,
)
from src.config.settings import load_api_config, save_api_config
from src.core.persistence import ProjectManager
from src.core.scanner import FileScanner
from src.core.classifier import SimpleClassifier, LLMClassifier, CustomClassifier
from src.core.assigner import FileAssigner
from src.core.applier import FileApplier
from src.llm.service import LLMService

logger = logging.getLogger(__name__)


# ── Generic background worker ────────────────────────────────────────────────


class _WorkerThread(QThread):
    """Run an arbitrary callable in a QThread and report results via signals.

    Usage::

        worker = _WorkerThread(lambda: some_blocking_call(), parent)
        worker.result_ready.connect(on_result)   # receives the return value
        worker.error.connect(on_error)            # receives str error message
        worker.start()
    """

    result_ready = Signal(object)
    error = Signal(str)

    def __init__(self, fn, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn()
            self.result_ready.emit(result)
        except Exception as exc:  # noqa: BLE001
            logger.exception("Worker thread failed: %s", exc)
            self.error.emit(str(exc))


# ── Backend QObject ──────────────────────────────────────────────────────────


class Backend(QObject):
    """Central bridge between QML and all core Python modules.

    All signals carry JSON strings (or basic types) so that QML can consume
    them directly with JSON.parse().
    """

    # ── Signals ──────────────────────────────────────────────────────────────

    # 8.2 - Scan
    scanProgressUpdated = Signal(float, str)          # percentage (0-1), current_path
    scanCompleted = Signal(int)                       # file count
    scanError = Signal(str)
    fileFound = Signal(str, str, int)                 # path, mimeType, size

    # 8.3 - Classify
    classifyProgressUpdated = Signal(float, str)      # progress (0-1), status message
    classifyCompleted = Signal()
    classifyError = Signal(str)
    categoriesUpdated = Signal(str)                   # categories JSON array

    # 8.4 - Assign
    assignmentDataReady = Signal(str, str)            # filesJson, categoryNamesJson
    assignCompleted = Signal()
    assignError = Signal(str)

    # 8.5 - Apply
    applyProgressChanged = Signal(int, int)           # current, total
    applyCompleted = Signal(str)                      # ApplyLog as JSON
    applyError = Signal(str)

    # 8.6 - Connection test
    connectionTestResult = Signal(bool, str)          # success, message

    # Step tracking
    currentStepChanged = Signal(int)

    # ── Constructor ──────────────────────────────────────────────────────────

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)

        self._project_manager: Optional[ProjectManager] = None
        self._llm_service: Optional[LLMService] = None
        self._scanner: Optional[FileScanner] = None

        self._current_step: int = 1
        self._source_dir: str = ""

        self._scan_result: Optional[ScanResult] = None
        self._categories: Optional[CategoriesData] = None
        self._assignments: Optional[AssignmentsData] = None

        # Keep strong references to active workers so they are not GC'd.
        self._active_workers: list[_WorkerThread] = []

    # ── Qt Property ──────────────────────────────────────────────────────────

    @Property(int, notify=currentStepChanged)
    def currentStep(self) -> int:  # type: ignore[override]
        return self._current_step

    # ── Internal helpers ─────────────────────────────────────────────────────

    def _set_current_step(self, step: int) -> None:
        if self._current_step != step:
            self._current_step = step
            self.currentStepChanged.emit(step)

    def _get_llm_service(self) -> Optional[LLMService]:
        """Return a cached LLMService, or build one from saved config.

        Returns None when no API key has been configured.
        """
        if self._llm_service is not None:
            return self._llm_service
        config = load_api_config()
        if not config.api_key:
            return None
        self._llm_service = LLMService(config)
        return self._llm_service

    def _start_worker(self, fn, on_done, on_error) -> _WorkerThread:
        """Create, connect, register, and start a _WorkerThread."""
        worker = _WorkerThread(fn, self)
        worker.result_ready.connect(on_done)
        worker.error.connect(on_error)

        # Clean up finished workers from the tracking list.
        def _cleanup():
            try:
                self._active_workers.remove(worker)
            except ValueError:
                pass

        worker.result_ready.connect(lambda _: _cleanup())
        worker.error.connect(lambda _: _cleanup())

        self._active_workers.append(worker)
        worker.start()
        return worker

    @staticmethod
    def _categories_to_json(data: CategoriesData) -> str:
        return json.dumps(
            {
                "mode": data.mode,
                "categories": [
                    {
                        "name": c.name,
                        "description": c.description,
                        "sample_files": c.sample_files,
                    }
                    for c in data.categories
                ],
                "created_at": data.created_at,
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _assignments_to_json(data: AssignmentsData) -> str:
        return json.dumps(
            {
                "assignments": [
                    {
                        "file_path": a.file_path,
                        "category": a.category,
                        "confidence": a.confidence,
                        "source": a.source,
                        "needs_review": a.needs_review,
                    }
                    for a in data.assignments
                ],
                "apply_mode": data.apply_mode,
                "created_at": data.created_at,
            },
            ensure_ascii=False,
        )

    # ── Task 8.2 - Scan ──────────────────────────────────────────────────────

    @Slot(str)
    def openProject(self, source_dir: str) -> None:
        """Initialise (or resume) a project rooted at *source_dir*.

        Creates the .llm-classifier/ directory if needed, loads any existing
        state from disk, and emits currentStepChanged so the UI can restore
        the correct wizard step.
        """
        self._source_dir = source_dir
        self._project_manager = ProjectManager(source_dir)
        self._project_manager.ensure_project_dir()

        # Restore whatever state already exists on disk.
        self._scan_result = self._project_manager.load_scan_result()
        self._categories = self._project_manager.load_categories()
        self._assignments = self._project_manager.load_assignments()

        # Determine which step the user should resume from.
        step = self._project_manager.get_current_step()
        self._set_current_step(step)
        logger.info("Opened project at '%s'; resuming from step %d", source_dir, step)

    @Slot(str)
    def startScan(self, source_dir: str = "") -> None:
        """Begin a background directory scan.

        If *source_dir* is given, opens the project there first.
        """
        if source_dir:
            self.openProject(source_dir)

        if not self._project_manager:
            self.scanError.emit("请先打开项目目录")
            return

        # Invalidate all downstream state.
        self._project_manager.clear_downstream(1)
        self._scan_result = None
        self._categories = None
        self._assignments = None

        # FileScanner is itself a QThread (see src/core/scanner.py).
        self._scanner = FileScanner(self._source_dir, parent=self)
        self._scanner.progress_updated.connect(self._on_scan_progress)
        self._scanner.scan_complete.connect(self._on_scan_complete)
        self._scanner.scan_error.connect(self.scanError)
        self._scanner.start()

    # Connected directly to FileScanner.progress_updated
    def _on_scan_progress(self, count: int, current_path: str, percentage: float) -> None:
        self.scanProgressUpdated.emit(percentage / 100.0, current_path)

    # Connected directly to FileScanner.scan_complete
    def _on_scan_complete(self, result: ScanResult) -> None:
        """Receive the finished ScanResult, persist it, and advance the step."""
        self._scan_result = result
        self._set_current_step(2)
        # Emit fileFound for each file so QML can populate the list
        for f in result.files:
            self.fileFound.emit(f.path, f.mime_type, f.size_bytes)
        self.scanCompleted.emit(len(result.files))

    # ── Task 8.3 - Classify ──────────────────────────────────────────────────

    @Slot(int)
    @Slot(int, str)
    def startClassify(self, mode_index: int, custom_prompt: str = "") -> None:
        """Run the selected classifier in a background thread.

        Parameters
        ----------
        mode_index:
            0=simple, 1=llm, 2=custom
        custom_prompt:
            Required (and used) only when mode_index is 2.
        """
        logger.info("startClassify called: mode_index=%d, custom_prompt=%r", mode_index, custom_prompt[:50] if custom_prompt else "")
        mode_map = {0: "simple", 1: "llm", 2: "custom"}
        mode = mode_map.get(mode_index, "simple")

        if self._scan_result is None:
            logger.warning("startClassify: scan_result is None, aborting")
            self.classifyError.emit("请先完成扫描")
            return

        # Build the appropriate classifier.
        if mode == ClassifyMode.SIMPLE.value:
            classifier = SimpleClassifier()
        elif mode == ClassifyMode.LLM.value:
            llm = self._get_llm_service()
            if llm is None:
                self.classifyError.emit("LLM服务未配置，请先在设置中填写 API Key")
                return
            classifier = LLMClassifier(llm)
        elif mode == ClassifyMode.CUSTOM.value:
            llm = self._get_llm_service()
            if llm is None:
                self.classifyError.emit("LLM服务未配置，请先在设置中填写 API Key")
                return
            classifier = CustomClassifier(llm, custom_prompt)
        else:
            self.classifyError.emit(f"未知分类模式: {mode}")
            return

        scan_result = self._scan_result
        pm = self._project_manager

        def _classify():
            result = classifier.classify(scan_result)
            pm.save_categories(result)
            return result

        def _on_done(result: CategoriesData) -> None:
            logger.info("Classify completed: mode=%s, categories=%d", mode, len(result.categories))
            self._categories = result
            pm.clear_downstream(3)
            self._assignments = None
            self._set_current_step(3)
            self._emit_categories_updated()
            # For simple mode, auto-generate assignments from sample_files
            if mode == ClassifyMode.SIMPLE.value:
                self._build_simple_assignments()
            self.classifyCompleted.emit()

        def _on_error(msg: str) -> None:
            logger.error("Classify error: %s", msg)
            self.classifyError.emit(msg)

        logger.info("Starting classify worker thread, mode=%s", mode)
        self._start_worker(_classify, _on_done, _on_error)

    # ── Task 8.4 - Assign ────────────────────────────────────────────────────

    def _build_simple_assignments(self) -> None:
        """Build assignments from MIME-based classification (no LLM needed).

        Re-applies the same MIME → category logic that SimpleClassifier uses
        so that every file gets assigned, not just the sample_files subset.
        """
        if self._categories is None or self._scan_result is None:
            return

        import os
        from datetime import datetime, timezone
        from src.core.classifier import _mime_to_category

        assignments: list[Assignment] = []
        for fi in self._scan_result.files:
            if fi.access_denied:
                continue
            cat_name, _ = _mime_to_category(fi.mime_type)
            # Ensure the assigned category exists in our category list
            existing_names = {c.name for c in self._categories.categories}
            if cat_name not in existing_names:
                cat_name = "其他文件"
            rel_path = os.path.relpath(fi.path, self._source_dir)
            assignments.append(Assignment(
                file_path=rel_path,
                category=cat_name,
                confidence=1.0,
                source="simple",
                needs_review=False,
            ))

        self._assignments = AssignmentsData(
            assignments=assignments,
            apply_mode=ApplyMode.COPY.value,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        if self._project_manager:
            self._project_manager.save_assignments(self._assignments)
        self._emit_assignment_data()
        logger.info("Auto-generated %d simple assignments", len(assignments))

    @Slot()
    def startAssign(self) -> None:
        """Use the LLM to assign every scanned file to one of the categories.

        For simple-mode categories (no LLM configured), falls back to
        building assignments from sample_files.
        """
        if self._scan_result is None:
            self.assignError.emit("请先完成扫描")
            return
        if self._categories is None:
            self.assignError.emit("请先完成分类")
            return

        llm = self._get_llm_service()
        if llm is None:
            # No LLM configured — use simple assignment
            self._build_simple_assignments()
            self._set_current_step(4)
            self.assignCompleted.emit()
            return

        assigner = FileAssigner(llm)
        scan_result = self._scan_result
        categories = self._categories
        pm = self._project_manager

        def _assign():
            result = assigner.assign(scan_result, categories)
            pm.save_assignments(result)
            return result

        def _on_done(result: AssignmentsData) -> None:
            self._assignments = result
            pm.clear_downstream(4)
            self._set_current_step(4)
            self._emit_assignment_data()
            self.assignCompleted.emit()

        def _on_error(msg: str) -> None:
            self.assignError.emit(msg)

        self._start_worker(_assign, _on_done, _on_error)

    @Slot()
    def getAssignmentData(self) -> None:
        """Emit assignmentDataReady with current assignment state for QML."""
        self._emit_assignment_data()

    @Slot()
    def reassignFiles(self) -> None:
        """Re-run file assignment using the LLM (alias for startAssign)."""
        self.startAssign()

    @Slot(int, int)
    def updateFileCategory(self, file_index: int, category_index: int) -> None:
        """Update a single file's category by index (called from QML ComboBox)."""
        if self._assignments is None or self._categories is None:
            return
        if file_index < 0 or file_index >= len(self._assignments.assignments):
            return
        if category_index < 0 or category_index >= len(self._categories.categories):
            return

        assignment = self._assignments.assignments[file_index]
        assignment.category = self._categories.categories[category_index].name
        assignment.source = "manual"
        assignment.needs_review = False
        if self._project_manager:
            self._project_manager.save_assignments(self._assignments)

    def _emit_assignment_data(self) -> None:
        """Emit the assignmentDataReady signal with structured data for QML."""
        if self._assignments is None or self._categories is None:
            self.assignmentDataReady.emit("[]", "[]")
            return

        cat_names = [c.name for c in self._categories.categories]
        cat_name_to_index = {name: i for i, name in enumerate(cat_names)}

        import os
        files_data = []
        for a in self._assignments.assignments:
            files_data.append({
                "name": os.path.basename(a.file_path),
                "path": a.file_path,
                "category": a.category,
                "category_index": cat_name_to_index.get(a.category, 0),
                "confidence": a.confidence,
                "needs_review": a.needs_review,
            })

        self.assignmentDataReady.emit(
            json.dumps(files_data, ensure_ascii=False),
            json.dumps(cat_names, ensure_ascii=False),
        )

    def _emit_categories_updated(self) -> None:
        """Emit categoriesUpdated signal with the current category list."""
        if self._categories is None:
            self.categoriesUpdated.emit("[]")
            return
        cats = [
            {
                "name": c.name,
                "description": c.description,
                "file_count": len(c.sample_files),
            }
            for c in self._categories.categories
        ]
        self.categoriesUpdated.emit(json.dumps(cats, ensure_ascii=False))

    # ── Task 8.5 - Apply ─────────────────────────────────────────────────────

    @Slot(str)
    def startApply(self, mode: str) -> None:
        """Execute the file-organisation plan in a background thread.

        Parameters
        ----------
        mode:
            One of ``"move"``, ``"copy"``, or ``"symlink"``.
        """
        if self._assignments is None:
            self.applyError.emit("请先完成文件分配")
            return

        applier = FileApplier(self._source_dir)
        # Store the chosen apply mode on the assignments so previews stay
        # consistent, but do not mutate the shared object — make a shallow copy.
        from dataclasses import replace
        assignments = replace(self._assignments, apply_mode=mode)
        pm = self._project_manager

        def _progress_cb(current: int, total: int, _msg: str) -> None:
            self.applyProgressChanged.emit(current, total)

        def _apply():
            log = applier.apply(assignments, mode=mode, progress_callback=_progress_cb)
            pm.save_apply_log(log)
            return log

        def _on_done(log) -> None:
            self._set_current_step(5)
            log_dict = {
                "applied_at": log.applied_at,
                "total": log.total,
                "success": log.success,
                "failed": log.failed,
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
            }
            self.applyCompleted.emit(json.dumps(log_dict, ensure_ascii=False))

        def _on_error(msg: str) -> None:
            self.applyError.emit(msg)

        self._start_worker(_apply, _on_done, _on_error)

    @Slot(result=str)
    def getApplyPreview(self) -> str:
        """Return a JSON array describing what *startApply* would do.

        Safe to call synchronously from QML — does not touch the filesystem.
        """
        if self._assignments is None:
            return json.dumps([], ensure_ascii=False)
        applier = FileApplier(self._source_dir)
        preview = applier.generate_preview(self._assignments)
        return json.dumps(preview, ensure_ascii=False)

    # ── Task 8.6 - Config ────────────────────────────────────────────────────

    @Slot(result=str)
    def loadConfig(self) -> str:
        """Return the current API configuration as a JSON string."""
        config = load_api_config()
        return json.dumps(
            {
                "base_url": config.base_url,
                "api_key": config.api_key,
                "text_model": config.text_model,
                "vision_model": config.vision_model,
            },
            ensure_ascii=False,
        )

    @Slot(str)
    def saveConfig(self, config_json: str) -> None:
        """Parse *config_json* and persist it to disk, then rebuild LLMService."""
        try:
            data = json.loads(config_json)
        except json.JSONDecodeError as exc:
            logger.error("saveConfig: invalid JSON — %s", exc)
            return

        config = ApiConfig(
            base_url=data.get("base_url", ""),
            api_key=data.get("api_key", ""),
            text_model=data.get("text_model", ""),
            vision_model=data.get("vision_model", ""),
        )
        save_api_config(config)

        # Rebuild the cached LLM service with the new credentials.
        if config.api_key:
            self._llm_service = LLMService(config)
        else:
            self._llm_service = None

    @Slot()
    def testConnection(self) -> None:
        """Test the LLM API connection in a background thread.

        Emits connectionTestResult(success, message) when done.
        """
        config = load_api_config()
        llm = LLMService(config)

        def _test():
            return llm.test_connection()

        def _on_done(result) -> None:
            success, message = result
            self.connectionTestResult.emit(success, message)

        def _on_error(msg: str) -> None:
            self.connectionTestResult.emit(False, msg)

        self._start_worker(_test, _on_done, _on_error)

    # ── Task 8.7 - Category editing ──────────────────────────────────────────

    @Slot(str)
    @Slot(str, str)
    def addCategory(self, name: str, description: str = "") -> None:
        """Append a new category (no-op if the name already exists)."""
        if self._categories is None:
            self._categories = CategoriesData(mode="custom", categories=[])

        existing_names = {c.name for c in self._categories.categories}
        if name in existing_names:
            return

        self._categories.categories.append(
            Category(name=name, description=description)
        )
        if self._project_manager:
            self._project_manager.save_categories(self._categories)
        self._emit_categories_updated()

    @Slot(str)
    def removeCategory(self, name: str) -> None:
        """Remove the category with *name* (and its assignments if present)."""
        if self._categories is None:
            return

        self._categories.categories = [
            c for c in self._categories.categories if c.name != name
        ]
        if self._project_manager:
            self._project_manager.save_categories(self._categories)

        if self._assignments:
            for a in self._assignments.assignments:
                if a.category == name:
                    a.category = "未分类"
                    a.needs_review = True
            if self._project_manager:
                self._project_manager.save_assignments(self._assignments)
        self._emit_categories_updated()

    @Slot(int)
    def deleteCategory(self, index: int) -> None:
        """Remove a category by index (called from QML delete button)."""
        if self._categories is None or index < 0 or index >= len(self._categories.categories):
            return
        name = self._categories.categories[index].name
        self.removeCategory(name)

    @Slot(str, str)
    @Slot(int, str)
    def renameCategory(self, old_name_or_index, new_name: str) -> None:
        """Rename a category. Accepts either name (str) or index (int)."""
        if self._categories is None:
            return

        if isinstance(old_name_or_index, int):
            if old_name_or_index < 0 or old_name_or_index >= len(self._categories.categories):
                return
            old_name = self._categories.categories[old_name_or_index].name
        else:
            old_name = old_name_or_index

        for cat in self._categories.categories:
            if cat.name == old_name:
                cat.name = new_name
                break

        if self._project_manager:
            self._project_manager.save_categories(self._categories)

        if self._assignments:
            for a in self._assignments.assignments:
                if a.category == old_name:
                    a.category = new_name
            if self._project_manager:
                self._project_manager.save_assignments(self._assignments)
        self._emit_categories_updated()

    @Slot(result=str)
    def getCategories(self) -> str:
        """Return current categories as a JSON string."""
        if self._categories is None:
            return json.dumps(
                {"mode": "", "categories": [], "created_at": ""},
                ensure_ascii=False,
            )
        return self._categories_to_json(self._categories)

    # ── Task 8.8 - Manual assignment ─────────────────────────────────────────

    @Slot(str, str)
    def reassignFile(self, file_path: str, new_category: str) -> None:
        """Manually override the category for a single file.

        If the file does not yet have an assignment record a new one is created.
        The assignment is marked ``source="manual"`` and ``needs_review=False``.
        """
        if self._assignments is None:
            return

        for a in self._assignments.assignments:
            if a.file_path == file_path:
                a.category = new_category
                a.source = "manual"
                a.needs_review = False
                break
        else:
            # File not found — add a new manual assignment.
            self._assignments.assignments.append(
                Assignment(
                    file_path=file_path,
                    category=new_category,
                    confidence=1.0,
                    source="manual",
                    needs_review=False,
                )
            )

        if self._project_manager:
            self._project_manager.save_assignments(self._assignments)

    @Slot(result=str)
    def getAssignments(self) -> str:
        """Return current assignments as a JSON string."""
        if self._assignments is None:
            return json.dumps(
                {"assignments": [], "apply_mode": "move", "created_at": ""},
                ensure_ascii=False,
            )
        return self._assignments_to_json(self._assignments)

    # ── Step / project management ─────────────────────────────────────────────

    @Slot(result=int)
    def getCurrentStep(self) -> int:
        """Return the current wizard step (1-5)."""
        return self._current_step

    @Slot(result=str)
    def getSourceDir(self) -> str:
        """Return the currently opened source directory path."""
        return self._source_dir

    @Slot(int)
    def clearDownstream(self, from_step: int) -> None:
        """Delete persisted state for *from_step* and all later steps.

        Also clears the corresponding in-memory state and emits
        currentStepChanged so the UI can rewind the wizard.
        """
        if self._project_manager:
            self._project_manager.clear_downstream(from_step)

        if from_step <= 1:
            self._scan_result = None
        if from_step <= 2:
            self._categories = None
        if from_step <= 3:
            self._assignments = None

        self._set_current_step(from_step)
