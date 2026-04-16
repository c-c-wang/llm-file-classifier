"""LLM 文件分类系统 — 应用入口"""
import sys
import os
import logging

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from src.bridge.backend import Backend


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    app = QGuiApplication(sys.argv)
    app.setApplicationName("LLM 文件分类系统")
    app.setOrganizationName("llm-file-classifier")

    engine = QQmlApplicationEngine()

    # Create and expose the backend to QML
    backend = Backend()
    engine.rootContext().setContextProperty("backend", backend)

    # Load the main QML file
    qml_dir = os.path.join(os.path.dirname(__file__), "src", "qml")
    qml_file = os.path.join(qml_dir, "Main.qml")

    # Add QML import path so relative imports work
    engine.addImportPath(qml_dir)

    engine.load(qml_file)

    if not engine.rootObjects():
        logging.error("Failed to load QML file: %s", qml_file)
        sys.exit(1)

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
