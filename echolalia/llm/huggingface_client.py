import logging
import os
from typing import Dict, Any, List

from huggingface_hub import InferenceClient

from .base_llm_client import BaseLLMClient


logger = logging.getLogger("LLMClient")


class HuggingFaceClient(BaseLLMClient):
    """
    Hugging Face Inference API implementation using official SDK.
    """
    provider_name = "HUGGINGFACE"

    def __init__(self, llm_config, fear_entities: Dict[str, Any], llm_token: str = None, mongo_db=None):
        super().__init__(llm_config, fear_entities, llm_token, mongo_db)
        self._client: InferenceClient | None = None

    @property
    def api_url(self) -> str:
        """
        Not used with official SDK.
        """
        return ""

    @property
    def model(self) -> str:
        """
        Model name for Hugging Face service.
        """
        return self.llm_config.model

    def _load_token(self) -> str:
        token = self.llm_token or os.getenv("HUGGINGFACE")
        if not token:
            raise ValueError("HUGGINGFACE environment variable or token is required for authentication.")
        return token

    async def initialize(self) -> None:
        """
        Initialize the Hugging Face client.
        """
        if not self._client:
            token = self._load_token()
            self._client = InferenceClient(
                model=self.model,
                token=token,
            )
            logger.info(f"Initialized Hugging Face client with model: {self.model}")

    def _format_messages(self, messages: List[Dict[str, str]]) -> str:
        """
        Format messages for text generation style prompts.
        """
        input_text = ""
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                input_text += f"System: {content}\n"
            elif role == "user":
                input_text += f"Human: {content}\n"
            elif role == "assistant":
                input_text += f"Assistant: {content}\n"
        input_text += "Assistant:"
        return input_text

    def _to_chat_messages(self, messages: List[Dict[str, str]]) -> List[Dict[str, str]]:
        """
        Convert internal messages into Hugging Face chat-completion format.
        """
        chat_messages: List[Dict[str, str]] = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if not content:
                continue
            chat_messages.append({"role": role, "content": content})
        return chat_messages

    def _extract_response_content(self, response: Any) -> str:
        """
        Extract content from Hugging Face response for either text or chat.
        """
        if response is None:
            raise ValueError("Empty response received from Hugging Face API.")

        if isinstance(response, str):
            return response.strip()

        choices = None
        if hasattr(response, "choices"):
            choices = response.choices
        elif isinstance(response, dict) and "choices" in response:
            choices = response["choices"]

        if not choices:
            raise ValueError(f"Unexpected response type from Hugging Face API: {type(response)}")

        first_choice = choices[0]

        message = None
        if hasattr(first_choice, "message"):
            message = first_choice.message
        elif isinstance(first_choice, dict):
            message = first_choice.get("message")

        content = None
        if message is not None:
            if isinstance(message, dict):
                content = message.get("content")
            else:
                content = getattr(message, "content", None)
        else:
            if isinstance(first_choice, dict):
                content = first_choice.get("content")
            else:
                content = getattr(first_choice, "content", None)

        if not content:
            raise ValueError("No content field found in Hugging Face chat completion response.")

        return str(content).strip()

    def _get_headers(self) -> Dict[str, str]:
        """
        Not used with official SDK.
        """
        return {}

    async def _make_api_call(
        self,
        messages: List[Dict[str, str]],
        temperature_offset: float = 0.0,
        timeout: int = 300,
    ) -> str:
        """
        Make API call using official Hugging Face SDK.

        Preference order:
        1. chat_completion for conversational models.
        2. text_generation as a fallback for pure text-generation models.
        """
        if not self._client:
            raise RuntimeError("HuggingFace client not initialized. Call initialize() first.")

        additional_params = self.llm_config.additional_params or {}
        base_temperature = self.temperature + temperature_offset

        generation_kwargs: Dict[str, Any] = {
            "max_new_tokens": self.max_tokens,
            "temperature": base_temperature,
            "top_p": self.top_p,
            "do_sample": True,
        }
        if isinstance(additional_params, dict) and "parameters" in additional_params:
            generation_kwargs.update(additional_params["parameters"])

        try:
            chat_messages = self._to_chat_messages(messages)
            chat_kwargs: Dict[str, Any] = {
                "model": self.model,
                "messages": chat_messages,
                "max_tokens": self.max_tokens,
                "temperature": base_temperature,
                "top_p": self.top_p,
            }
            if isinstance(additional_params, dict) and "parameters" in additional_params:
                chat_kwargs.update(additional_params["parameters"])

            completion = self._client.chat_completion(**chat_kwargs)
            return self._extract_response_content(completion)

        except Exception as e:
            msg = str(e)
            logger.error(f"Hugging Face chat_completion error: {msg}")

            if "Supported task: text-generation" in msg or "not supported for task conversational" in msg:
                try:
                    input_text = self._format_messages(messages)
                    tg_kwargs = {
                        **generation_kwargs,
                        "return_full_text": False,
                    }
                    response = self._client.text_generation(
                        prompt=input_text,
                        **tg_kwargs,
                    )
                    return self._extract_response_content(response)

                except Exception as e2:
                    logger.error(f"Hugging Face text_generation error: {str(e2)}")
                    if "loading" in str(e2).lower():
                        raise Exception("Model is loading. Please wait a few minutes and try again.")
                    raise Exception(f"Hugging Face API Error: {str(e2)}")

            if "loading" in msg.lower():
                raise Exception("Model is loading. Please wait a few minutes and try again.")
            raise Exception(f"Hugging Face API Error: {msg}")
