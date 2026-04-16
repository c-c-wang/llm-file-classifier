"""Tool schemas and execution functions for OpenAI function-calling."""
from __future__ import annotations

import base64
import os
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.llm.service import LLMService

# ---------------------------------------------------------------------------
# Tool JSON schemas (OpenAI format)
# ---------------------------------------------------------------------------

TOOL_DEFINITIONS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "analyze_image",
            "description": (
                "Analyze an image file and return a detailed text description of its "
                "content, objects, colors, and context. Use this for image files such "
                "as .jpg, .jpeg, .png, .gif, .bmp, .webp."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Absolute path to the image file to analyze.",
                    }
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file_content",
            "description": (
                "Read and return the text content of a file. Useful for inspecting "
                "plain-text files (.txt, .md, .csv, .json, .xml, .py, .log, etc.) "
                "before classification."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "Absolute path to the text file to read.",
                    },
                    "max_chars": {
                        "type": "integer",
                        "description": (
                            "Maximum number of characters to return. "
                            "Defaults to 4096."
                        ),
                        "default": 4096,
                    },
                },
                "required": ["file_path"],
            },
        },
    },
]


# ---------------------------------------------------------------------------
# Tool implementation functions
# ---------------------------------------------------------------------------

def execute_analyze_image(file_path: str, llm_service: "LLMService") -> str:
    """Read *file_path* as base64, call the vision model, return description."""
    if not os.path.isfile(file_path):
        return f"[error] File not found: {file_path}"

    try:
        return llm_service.describe_image(file_path)
    except Exception as exc:  # noqa: BLE001
        return f"[error] Failed to analyze image '{file_path}': {exc}"


def execute_read_file_content(file_path: str, max_chars: int = 4096) -> str:
    """Read up to *max_chars* characters from a text file and return the content."""
    if not os.path.isfile(file_path):
        return f"[error] File not found: {file_path}"

    try:
        with open(file_path, "r", encoding="utf-8", errors="replace") as fh:
            content = fh.read(max_chars)
        truncated = os.path.getsize(file_path) > max_chars
        suffix = f"\n[truncated — showing first {max_chars} chars]" if truncated else ""
        return content + suffix
    except OSError as exc:
        return f"[error] Cannot read file '{file_path}': {exc}"


def execute_tool(
    tool_name: str,
    arguments: dict[str, Any],
    llm_service: "LLMService",
) -> str:
    """Dispatch *tool_name* with *arguments*, return result string."""
    if tool_name == "analyze_image":
        file_path: str = arguments.get("file_path", "")
        return execute_analyze_image(file_path, llm_service)

    if tool_name == "read_file_content":
        file_path = arguments.get("file_path", "")
        max_chars: int = int(arguments.get("max_chars", 4096))
        return execute_read_file_content(file_path, max_chars)

    return f"[error] Unknown tool: {tool_name}"
