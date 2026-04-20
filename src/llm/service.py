"""LLM service layer — wraps the OpenAI-compatible SiliconFlow API."""
from __future__ import annotations

import base64
import json
import logging
import os
import time
from typing import Generator, Iterator

from openai import OpenAI, APIStatusError, APIConnectionError

from src.models.types import ApiConfig
from src.llm.tools import TOOL_DEFINITIONS, execute_tool

logger = logging.getLogger(__name__)

_RETRY_MAX = 3
_RETRY_INITIAL_DELAY = 1.0   # seconds
_RETRY_FACTOR = 2.0
_RETRYABLE_HTTP = {429, 500, 502, 503, 504}


class LLMService:
    """High-level interface to the SiliconFlow / OpenAI-compatible API."""

    def __init__(self, config: ApiConfig) -> None:
        self.config = config
        # Both text and vision share the same endpoint; we keep one client but
        # select the right model per call.  A second alias is kept for clarity.
        self._client = OpenAI(
            base_url=config.base_url,
            api_key=config.api_key,
        )
        # Convenience aliases
        self._text_model = config.text_model
        self._vision_model = config.vision_model

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _call_with_retry(self, fn, *args, **kwargs):
        """Call *fn* with exponential-backoff retry for transient errors."""
        delay = _RETRY_INITIAL_DELAY
        last_exc: Exception | None = None
        for attempt in range(1, _RETRY_MAX + 1):
            try:
                return fn(*args, **kwargs)
            except APIStatusError as exc:
                if exc.status_code in _RETRYABLE_HTTP:
                    last_exc = exc
                    logger.warning(
                        "HTTP %s on attempt %d/%d — retrying in %.1fs",
                        exc.status_code, attempt, _RETRY_MAX, delay,
                    )
                    time.sleep(delay)
                    delay *= _RETRY_FACTOR
                else:
                    raise
            except APIConnectionError as exc:
                last_exc = exc
                logger.warning(
                    "Connection error on attempt %d/%d — retrying in %.1fs",
                    attempt, _RETRY_MAX, delay,
                )
                time.sleep(delay)
                delay *= _RETRY_FACTOR
        raise last_exc  # type: ignore[misc]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        tools: list[dict] | None = None,
        stream: bool = False,
    ):
        """Generic chat completion.

        Returns the full ``ChatCompletion`` object (or a stream when
        *stream=True*).  Callers that need streaming should use
        :meth:`chat_stream` instead.
        """
        model = model or self._text_model
        kwargs: dict = {
            "model": model,
            "messages": messages,
        }
        if tools:
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
        if stream:
            kwargs["stream"] = True

        # Log the outgoing request
        logger.info("LLM chat request: model=%s, messages=%d, tools=%s, stream=%s",
                     model, len(messages), bool(tools), stream)
        for i, msg in enumerate(messages):
            role = msg.get("role", "unknown")
            content = msg.get("content", "")
            if isinstance(content, str):
                logger.debug("  message[%d] role=%s content(%d chars): %s",
                             i, role, len(content), content[:500])
            else:
                logger.debug("  message[%d] role=%s content=<structured>", i, role)

        def _make_call():
            return self._client.chat.completions.create(**kwargs)

        result = self._call_with_retry(_make_call)

        # Log the response
        if not stream and result.choices:
            resp_msg = result.choices[0].message
            resp_content = resp_msg.content or ""
            tool_calls = resp_msg.tool_calls
            logger.info("LLM chat response: content_length=%d, tool_calls=%s",
                        len(resp_content), bool(tool_calls))
            logger.debug("LLM response content: %s", resp_content[:1000])
            if tool_calls:
                for tc in tool_calls:
                    logger.debug("  tool_call: name=%s args=%s",
                                 tc.function.name, tc.function.arguments[:200])

        return result

    def chat_stream(
        self,
        messages: list[dict],
        model: str | None = None,
    ) -> Iterator[str]:
        """Yield text chunks from a streaming completion."""
        model = model or self._text_model
        stream = self._client.chat.completions.create(
            model=model,
            messages=messages,
            stream=True,
        )
        for chunk in stream:
            delta = chunk.choices[0].delta if chunk.choices else None
            if delta and delta.content:
                yield delta.content

    def chat_with_tools(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> str:
        """Agentic tool-calling loop.

        Sends *messages* to the model.  If the model requests tool calls,
        executes them, appends results, and re-sends — repeating until the
        model returns a plain text answer.

        Returns the final assistant text content.
        """
        tools = tools if tools is not None else TOOL_DEFINITIONS
        conversation = list(messages)
        iteration = 0

        while True:
            iteration += 1
            logger.info("chat_with_tools iteration %d, conversation length=%d",
                        iteration, len(conversation))
            response = self.chat(conversation, tools=tools)
            choice = response.choices[0]
            message = choice.message

            # No tool calls — we have the final answer.
            if not message.tool_calls:
                final = message.content or ""
                logger.info("chat_with_tools completed after %d iterations, "
                            "final response length=%d", iteration, len(final))
                logger.debug("chat_with_tools final response: %s", final[:1000])
                return final

            # Append the assistant message (with tool_calls) to history.
            conversation.append(message)  # type: ignore[arg-type]

            # Execute each requested tool and append a tool result message.
            for tool_call in message.tool_calls:
                try:
                    arguments = json.loads(tool_call.function.arguments)
                except json.JSONDecodeError:
                    arguments = {}

                logger.info("Executing tool '%s' with args: %s",
                            tool_call.function.name,
                            json.dumps(arguments, ensure_ascii=False)[:300])
                result = execute_tool(
                    tool_call.function.name,
                    arguments,
                    self,
                )
                logger.info(
                    "Tool '%s' returned %d chars", tool_call.function.name, len(result)
                )
                logger.debug("Tool '%s' result: %s",
                             tool_call.function.name, result[:500])
                conversation.append(
                    {
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": result,
                    }
                )

    def describe_image(self, image_path: str) -> str:
        """Call the vision model to get a text description of *image_path*."""
        if not os.path.isfile(image_path):
            raise FileNotFoundError(f"Image not found: {image_path}")

        ext = os.path.splitext(image_path)[1].lstrip(".").lower() or "jpeg"
        # Normalise common aliases
        ext = {"jpg": "jpeg"}.get(ext, ext)

        with open(image_path, "rb") as fh:
            b64data = base64.b64encode(fh.read()).decode()

        prompt = (
            "Describe this image in detail. Note the main objects, "
            "scene type, colors, text (if any), and any other relevant content "
            "that would help classify this file."
        )
        vision_message = {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:image/{ext};base64,{b64data}"
                    },
                },
            ],
        }

        def _call():
            return self._client.chat.completions.create(
                model=self._vision_model,
                messages=[vision_message],
            )

        response = self._call_with_retry(_call)
        return response.choices[0].message.content or ""

    def test_connection(self) -> tuple[bool, str]:
        """Send a minimal test message.

        Returns ``(True, success_message)`` on success or
        ``(False, error_message)`` on failure.
        """
        logger.info("Testing LLM connection: base_url=%s, model=%s",
                    self.config.base_url, self._text_model)
        try:
            response = self.chat(
                messages=[{"role": "user", "content": "Hi"}],
                model=self._text_model,
            )
            reply = response.choices[0].message.content or "(empty)"
            logger.info("Connection test succeeded, reply length=%d", len(reply))
            return True, f"连接成功 ✓ 模型回复: {reply[:40]}"
        except Exception as exc:  # noqa: BLE001
            logger.error("Connection test failed: %s", exc)
            return False, f"Connection failed: {exc}"
