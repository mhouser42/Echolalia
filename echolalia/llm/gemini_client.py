import logging
import os
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from .base_llm_client import BaseLLMClient


logger = logging.getLogger("LLMClient")


class GeminiClient(BaseLLMClient):
    provider_name = "gemini"

    def __init__(
        self,
        llm_config,
        fear_entities: Dict[str, Any],
        llm_token: Optional[str] = None,
        mongo_db: Optional[Any] = None,
    ) -> None:
        super().__init__(llm_config, fear_entities, llm_token, mongo_db)
        self._client: Optional[Any] = None

    @property
    def api_url(self) -> str:
        return ""

    @property
    def model(self) -> str:
        if self.llm_config.model:
            return self.llm_config.model
        return "gemini-2.5-flash"

    def _load_token(self) -> str:
        if self.llm_token:
            return self.llm_token

        env_names: List[str] = []
        if getattr(self.llm_config, "proxy_key_name", None):
            env_names.append(self.llm_config.proxy_key_name)

        env_names.extend(["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI"])

        for name in env_names:
            if not name:
                continue
            value = os.getenv(name)
            if value:
                return value

        raise ValueError(
            "No Gemini API key found. Set GEMINI_API_KEY, GOOGLE_API_KEY, GEMINI, "
            "or configure llm_config.proxy_key_name to point at an environment variable."
        )

    async def initialize(self) -> None:
        if self._client is not None:
            return

        token = self._load_token()
        self._client = genai.Client(api_key=token)
        logger.info("Initialized Gemini client with model: %s", self.model)

    def _format_messages(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        system_parts: List[str] = []
        transcript_lines: List[str] = []

        if self.llm_config.base_system_prompt:
            system_parts.append(self.llm_config.base_system_prompt)

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if not content:
                continue

            if role == "system":
                system_parts.append(content)
            elif role == "assistant":
                transcript_lines.append(f"Assistant: {content}")
            else:
                transcript_lines.append(f"User: {content}")

        contents = "\n".join(transcript_lines).strip()
        system_instruction = "\n\n".join(system_parts).strip() if system_parts else None

        return {
            "contents": contents,
            "system_instruction": system_instruction,
        }

    def _extract_response_content(self, response_data: Any) -> str:
        if response_data is None:
            raise ValueError("Empty response received from Gemini API.")

        text = getattr(response_data, "text", None)
        if isinstance(text, str) and text.strip():
            return text.strip()

        parts = getattr(response_data, "parts", None)
        if parts:
            collected: List[str] = []
            for part in parts:
                part_text = getattr(part, "text", None)
                if isinstance(part_text, str) and part_text.strip():
                    collected.append(part_text.strip())
            if collected:
                return "\n".join(collected).strip()

        return str(response_data)

    def _get_headers(self) -> Dict[str, str]:
        return {}

    async def _make_api_call(
        self,
        messages: List[Dict[str, str]],
        temperature_offset: float = 0.0,
        timeout: int = 300,
    ) -> str:
        if not self._client:
            raise RuntimeError("Gemini client not initialized. Call initialize() first.")

        packed = self._format_messages(messages)
        contents_text: str = packed.get("contents", "")
        system_instruction: Optional[str] = packed.get("system_instruction")

        extra_params: Dict[str, Any] = self.llm_config.additional_params or {}
        config_kwargs: Dict[str, Any] = {
            "temperature": self.temperature + temperature_offset,
            "top_p": self.top_p,
            "max_output_tokens": self.max_tokens,
            "system_instruction": system_instruction,
        }
        if "top_k" in extra_params:
            config_kwargs["top_k"] = extra_params["top_k"]

        config = types.GenerateContentConfig(**config_kwargs)

        response = self._client.models.generate_content(
            model=self.model,
            contents=[contents_text] if contents_text else [],
            config=config,
        )

        text = self._extract_response_content(response)
        return self._strip_think_content(text)

