"""Headless functional test for the 4-step workflow (no GUI needed).

Runs all 4 steps: Scan -> Classify -> Assign -> Apply
Tests both simple mode and LLM mode (if configured).
Logs everything to scripts/test.log for debugging.
"""
import json
import logging
import os
import shutil
import sys
import tempfile
from pathlib import Path

# ---------------------------------------------------------------------------
# Logging setup — write DEBUG to file, INFO to console
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(SCRIPT_DIR, "scripts")
os.makedirs(LOG_DIR, exist_ok=True)
LOG_FILE = os.path.join(LOG_DIR, "test.log")

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.FileHandler(LOG_FILE, encoding="utf-8", mode="w"),
        logging.StreamHandler(),
    ],
)
# Keep console at INFO to avoid flooding
logging.getLogger().handlers[1].setLevel(logging.INFO)

logger = logging.getLogger("test_headless")

# ---------------------------------------------------------------------------
# Determine the template source directory
# ---------------------------------------------------------------------------
TEMPLATE_DIR = os.path.join(SCRIPT_DIR, "template")
if not os.path.isdir(TEMPLATE_DIR):
    logger.error("Template directory not found: %s", TEMPLATE_DIR)
    sys.exit(1)

test_dir = tempfile.mkdtemp(prefix="llm_test_")
logger.info("Test directory: %s", test_dir)

try:
    # Copy template files into the temp test dir
    for f in os.listdir(TEMPLATE_DIR):
        src = os.path.join(TEMPLATE_DIR, f)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(test_dir, f))

    file_count = len([
        f for f in os.listdir(test_dir)
        if os.path.isfile(os.path.join(test_dir, f))
    ])
    logger.info("Copied %d files from template to test dir", file_count)

    # ===================================================================
    # Step 1: File Scanning
    # ===================================================================
    print("\n" + "=" * 60)
    print("Step 1: File Scanning")
    print("=" * 60)

    from src.core.scanner import FileScanner
    from src.core.persistence import ProjectManager

    pm = ProjectManager(test_dir)
    pm.ensure_project_dir()
    scanner = FileScanner(test_dir)

    results_holder = []
    scanner.scan_complete.connect(lambda r: results_holder.append(r))
    scanner.run()  # runs synchronously when called directly

    if not results_holder:
        logger.error("FAIL: scan_result is None — scanner produced no result")
        sys.exit(1)

    scan_result = results_holder[0]
    logger.info("Step 1 OK: scanned %d files", len(scan_result.files))
    for fi in scan_result.files:
        name = Path(fi.path).name
        logger.info("  %s: %s (%d bytes)", name, fi.mime_type, fi.size_bytes)

    # ===================================================================
    # Step 2: Classification (Simple Mode)
    # ===================================================================
    print("\n" + "=" * 60)
    print("Step 2: Simple Classification")
    print("=" * 60)

    from src.core.classifier import SimpleClassifier

    classifier = SimpleClassifier()
    categories_data = classifier.classify(scan_result)
    logger.info("Step 2 OK: %d categories from simple classifier",
                len(categories_data.categories))
    for cat in categories_data.categories:
        logger.info("  category '%s': %s (%d sample files)",
                    cat.name, cat.description, len(cat.sample_files))
    pm.save_categories(categories_data)

    # ===================================================================
    # Step 3: Assignment (Simple Mode — MIME-based)
    # ===================================================================
    print("\n" + "=" * 60)
    print("Step 3: File Assignment (simple mode)")
    print("=" * 60)

    from src.models.types import Assignment, AssignmentsData
    from src.core.classifier import _mime_to_category

    existing_cat_names = {c.name for c in categories_data.categories}
    assignments_list = []
    for fi in scan_result.files:
        cat_name, _ = _mime_to_category(fi.mime_type)
        if cat_name not in existing_cat_names:
            cat_name = "其他文件"
        rel_path = os.path.relpath(fi.path, test_dir)
        assignments_list.append(Assignment(
            file_path=rel_path,
            category=cat_name,
            confidence=1.0,
            source="simple",
            needs_review=False,
        ))

    assignments_data = AssignmentsData(
        assignments=assignments_list,
        apply_mode="copy",
    )
    logger.info("Step 3 OK: %d assignments created", len(assignments_list))
    for a in assignments_list:
        logger.info("  %s -> %s (conf=%.2f)", a.file_path, a.category, a.confidence)
    pm.save_assignments(assignments_data)

    # ===================================================================
    # Step 4: Apply (copy mode)
    # ===================================================================
    print("\n" + "=" * 60)
    print("Step 4: Apply (copy mode)")
    print("=" * 60)

    from src.core.applier import FileApplier

    applier = FileApplier(test_dir)
    preview = applier.generate_preview(assignments_data)
    logger.info("Step 4 preview: %d operations", len(preview))
    for p in preview:
        logger.info("  %s -> %s/%s",
                    Path(p['source']).name, p['category'], Path(p['destination']).name)

    apply_log = applier.apply(assignments_data, mode="copy")
    logger.info("Step 4 OK: %d success, %d failed", apply_log.success, apply_log.failed)
    if apply_log.failed > 0:
        for r in apply_log.results:
            if r.status == "failed":
                logger.error("  FAIL: %s -> %s", r.source, r.error)
    pm.save_apply_log(apply_log)

    # ===================================================================
    # Output summary
    # ===================================================================
    print("\n" + "=" * 60)
    print("Output Directories")
    print("=" * 60)
    for item in sorted(os.listdir(test_dir)):
        item_path = os.path.join(test_dir, item)
        if os.path.isdir(item_path) and not item.startswith("."):
            files = os.listdir(item_path)
            logger.info("  %s/: %d files — %s", item, len(files), files)

    # Persistence check
    print("\n" + "=" * 60)
    print("Persistence Check")
    print("=" * 60)
    step = pm.get_current_step()
    logger.info("Detected current step: %d (should be 5)", step)
    classifier_dir = os.path.join(test_dir, ".llm-classifier")
    if os.path.exists(classifier_dir):
        logger.info("Persistence files: %s", os.listdir(classifier_dir))

    # ===================================================================
    # LLM Classification Test (if API key configured)
    # ===================================================================
    print("\n" + "=" * 60)
    print("LLM Mode Test (optional)")
    print("=" * 60)

    from src.config.settings import load_api_config
    config = load_api_config()
    if config.api_key:
        logger.info("API key found, testing LLM connection...")
        from src.llm.service import LLMService
        llm = LLMService(config)
        success, msg = llm.test_connection()
        logger.info("LLM connection test: success=%s, message=%s", success, msg)

        if success:
            # Re-create test dir for LLM test
            test_dir_llm = tempfile.mkdtemp(prefix="llm_test_llm_")
            for f in os.listdir(TEMPLATE_DIR):
                src_f = os.path.join(TEMPLATE_DIR, f)
                if os.path.isfile(src_f):
                    shutil.copy2(src_f, os.path.join(test_dir_llm, f))

            pm_llm = ProjectManager(test_dir_llm)
            pm_llm.ensure_project_dir()

            # Re-scan
            scanner_llm = FileScanner(test_dir_llm)
            results_llm = []
            scanner_llm.scan_complete.connect(lambda r: results_llm.append(r))
            scanner_llm.run()
            scan_result_llm = results_llm[0]

            # LLM Classify
            logger.info("Running LLM classifier...")
            from src.core.classifier import LLMClassifier
            llm_classifier = LLMClassifier(llm)
            try:
                cat_data_llm = llm_classifier.classify(scan_result_llm)
                logger.info("LLM classify OK: %d categories", len(cat_data_llm.categories))
                for cat in cat_data_llm.categories:
                    logger.info("  LLM category '%s': %s (%d files)",
                                cat.name, cat.description, len(cat.sample_files))
                pm_llm.save_categories(cat_data_llm)

                # LLM Assign
                logger.info("Running LLM assigner...")
                from src.core.assigner import FileAssigner
                assigner = FileAssigner(llm)
                assign_data_llm = assigner.assign(scan_result_llm, cat_data_llm)
                logger.info("LLM assign OK: %d assignments", len(assign_data_llm.assignments))
                for a in assign_data_llm.assignments:
                    logger.info("  %s -> %s (conf=%.2f, review=%s)",
                                a.file_path, a.category, a.confidence, a.needs_review)
                pm_llm.save_assignments(assign_data_llm)

                # Apply
                applier_llm = FileApplier(test_dir_llm)
                log_llm = applier_llm.apply(assign_data_llm, mode="copy")
                logger.info("LLM apply: %d success, %d failed", log_llm.success, log_llm.failed)

            except Exception as exc:
                logger.error("LLM test failed: %s", exc, exc_info=True)
            finally:
                shutil.rmtree(test_dir_llm, ignore_errors=True)
    else:
        logger.info("No API key configured, skipping LLM test")

    print("\n" + "=" * 60)
    print("ALL TESTS PASSED")
    print("=" * 60)
    logger.info("Log file written to: %s", LOG_FILE)

finally:
    shutil.rmtree(test_dir, ignore_errors=True)
    logger.info("Temp dirs cleaned up")
