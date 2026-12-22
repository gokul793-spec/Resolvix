"""Gemini client wrapper for schema-validated model responses."""

import json
import logging
import os
from typing import TypeVar

from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)
ModelT = TypeVar("ModelT", bound=BaseModel)


class GeminiService:
    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is required to process complaints.")

        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._model = model or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

    async def generate(
        self,
        response_model: type[ModelT],
        prompt: str,
        *,
        temperature: float = 0.2,
    ) -> ModelT:
        if not 0.0 <= temperature <= 2.0:
            raise ValueError("temperature must be between 0 and 2.")

        from google.genai import types

        response = await self._client.aio.models.generate_content(
            model=self._model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=response_model,
                temperature=temperature,
            ),
        )
        parsed = response.parsed
        if isinstance(parsed, response_model):
            return parsed

        try:
            if parsed is not None:
                return response_model.model_validate(parsed)
            if response.text:
                return response_model.model_validate_json(response.text)
        except (ValidationError, json.JSONDecodeError):
            logger.exception("Gemini returned an invalid %s response", response_model.__name__)
            raise

        raise ValueError(f"Gemini returned an empty {response_model.__name__} response.")
