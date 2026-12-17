"""Gemini 文案引擎（google-genai 官方 SDK）。"""
from __future__ import annotations

import json

from pydantic import BaseModel

from .. import theme
from .base import CopywriterError
from .llm import LLMCopywriter
from .prompt import CopySchema, build_prompt  # noqa: F401  （保留舊的匯入路徑）


class GeminiCopywriter(LLMCopywriter):
    name = "gemini"
    default_model = theme.GEMINI_MODEL

    @property
    def client(self):
        if self._client is None:
            try:
                from google import genai
                from google.genai import types
            except ImportError as e:  # pragma: no cover
                raise CopywriterError(f"未安裝 google-genai：{e}")
            self._client = genai.Client(
                api_key=self._api_key,
                http_options=types.HttpOptions(timeout=theme.LLM_TIMEOUT_SEC * 1000),
            )
        return self._client

    def _request(self, prompt: str, schema: type[BaseModel]) -> dict:
        from google.genai import types

        resp = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json", response_schema=schema, temperature=0.7),
        )
        return json.loads(resp.text)
