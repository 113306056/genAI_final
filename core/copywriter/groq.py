"""Groq 文案引擎（groq 官方 Python SDK，OpenAI 相容格式）。

用 JSON Schema 結構化輸出（strict）；免費額度可用。模型名稱集中在 theme.GROQ_MODEL。
"""
from __future__ import annotations

import json

from pydantic import BaseModel

from .. import theme
from .base import CopywriterError
from .llm import LLMCopywriter

SYSTEM = "你是資料分析社團的 IG 輪播文案編輯。只輸出符合 schema 的 JSON，不要任何其他文字。"


class GroqCopywriter(LLMCopywriter):
    name = "groq"
    default_model = theme.GROQ_MODEL

    @property
    def client(self):
        if self._client is None:
            try:
                from groq import Groq
            except ImportError as e:  # pragma: no cover
                raise CopywriterError(f"未安裝 groq：{e}")
            # 重試由 LLMCopywriter 處理，這裡關掉 SDK 內建重試
            self._client = Groq(api_key=self._api_key, timeout=theme.LLM_TIMEOUT_SEC, max_retries=0)
        return self._client

    def _request(self, prompt: str, schema: type[BaseModel]) -> dict:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "carousel_copy", "strict": True, "schema": schema.model_json_schema()},
            },
            temperature=0.7,
            max_completion_tokens=2000,
            reasoning_effort="low",  # gpt-oss 是推理模型；低推理量省 token、速度快
        )
        return json.loads(resp.choices[0].message.content)
