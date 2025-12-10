import os
import logging
from typing import Dict, Any, List
from .base_llm_client import BaseLLMClient


logger = logging.getLogger("LLMClient")


class ProxyClient(BaseLLMClient):
    """
    Generic OpenAI-style proxy implementation of the LLM client.

    Reads the API key from an environment variable whose name is given by
    llm_config.proxy_key_name (for example, "OPENROUTER" means os.getenv("OPENROUTER")).
    If llm_token is passed directly, that overrides the env var.
    If proxy_key_name is not set, falls back to the "PROXY" env var.
    """
    provider_name = "PROXY"

    @property
    def api_url(self) -> str:
        if not self.llm_config.api_url:
            raise ValueError("api_url must be set in LLMConfig for ProxyClient.")
        return self.llm_config.api_url

    @property
    def model(self) -> str:
        return self.llm_config.model

    def _load_token(self) -> str:
        if self.llm_token:
            return self.llm_token
        env_var_name = self.llm_config.proxy_key_name or "PROXY"
        token = os.getenv(env_var_name)
        if not token:
            raise ValueError(
                f"{env_var_name} environment variable is required for authentication with proxy API."
            )
        return token

    def _format_messages(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        request_data = {
            "model": self.model,
            "messages": messages
        }
        additional_params = self.llm_config.additional_params
        if additional_params:
            request_data.update(additional_params)
        return request_data

    def _extract_response_content(self, response_data: Dict[str, Any]) -> str:
        if not response_data.get("choices"):
            raise KeyError("Invalid response format: 'choices' missing in proxy API response.")
        choice = response_data["choices"][0]
        message = choice.get("message") or choice.get("content")
        if not message:
            raise KeyError("Invalid response format: 'message' or 'content' missing in choice.")
        content = message.get("content") if isinstance(message, dict) else message
        if not content:
            raise ValueError("Empty content extracted from proxy API response.")
        return content.strip()

    def _get_headers(self) -> Dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._load_token()}"
        }
