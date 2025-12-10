import logging
from typing import Dict, Any, List, Optional
from mistralai import Mistral
from mistralai.models import UserMessage, SystemMessage, AssistantMessage
from .base_llm_client import BaseLLMClient
import os


logger = logging.getLogger('LLMClient')


class MistralClient(BaseLLMClient):
    """
    Mistral AI implementation using official SDK v1.
    """

    provider_name = "MISTRAL"

    def __init__(
        self,
        llm_config,
        fear_entities: Dict[str, Any],
        llm_token: Optional[str] = None,
        mongo_db=None
    ):
        super().__init__(llm_config, fear_entities, llm_token, mongo_db)
        self._client: Optional[Mistral] = None

    @property
    def api_url(self) -> str:
        """Not used with official SDK."""
        return ""

    @property
    def model(self) -> str:
        """Model name for Mistral service."""
        return self.llm_config.model

    def _load_token(self) -> str:
        token = self.llm_token or os.getenv('MISTRAL')
        if not token:
            raise ValueError("MISTRAL environment variable or token is required for authentication.")
        return token

    async def initialize(self) -> None:
        """Initialize the Mistral client."""
        if not self._client:
            token = self._load_token()
            self._client = Mistral(api_key=token)
            logger.info(f"Initialized Mistral client with model: {self.model}")

    def _format_messages(self, messages: List[Dict[str, str]]) -> List[Any]:
        """Format messages using new SDK v1 message classes."""
        formatted: List[Any] = []
        for msg in messages:
            role = msg.get('role', 'user')
            content = msg.get('content', '')
            if role == 'system':
                formatted.append(SystemMessage(content=content))
            elif role == 'assistant':
                formatted.append(AssistantMessage(content=content))
            else:
                formatted.append(UserMessage(content=content))
        return formatted

    def _extract_response_content(self, response) -> str:
        """Extract content from Mistral response."""
        if not response or not response.choices:
            raise ValueError("Invalid or empty response from Mistral API.")
        return response.choices[0].message.content.strip()

    async def _make_api_call(
        self,
        messages: List[Dict[str, str]],
        temperature_offset: float = 0.0,
        timeout: int = 300
    ) -> str:
        """Make API call using official Mistral SDK v1."""
        if not self._client:
            raise RuntimeError("Mistral client not initialized. Call initialize() first.")

        try:
            formatted = self._format_messages(messages)
            chat_kwargs = {
                'model': self.model,
                'messages': formatted,
                'temperature': self.temperature + temperature_offset,
                'top_p': self.top_p,
                'max_tokens': self.max_tokens,
                'stream': False,
            }
            additional_params = self.llm_config.additional_params or {}
            if isinstance(additional_params, dict):
                chat_kwargs.update(additional_params)
            response = self._client.chat.complete(**chat_kwargs)
            return self._extract_response_content(response)
        except Exception as e:
            logger.error(f"Mistral API error: {e}")
            if "invalid_api_key" in str(e).lower():
                raise Exception("Invalid Mistral API key. Please check your MISTRAL token.")
            raise

    def _get_headers(self) -> Dict[str, str]:
        """Not used with official SDK."""
        return {}