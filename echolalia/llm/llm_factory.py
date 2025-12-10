from typing import Dict, Optional, Any, Type
import logging

from .base_llm_client import BaseLLMClient
from .proxy_client import ProxyClient
from .huggingface_client import HuggingFaceClient
from .mistral_client import MistralClient
from .gemini_client import GeminiClient
from ..utils.config import LLMConfig

logger = logging.getLogger("LLMFactory")


class LLMFactory:
    def __init__(self) -> None:
        raise RuntimeError("LLMFactory should not be instantiated.")

    _clients: Dict[str, Type[BaseLLMClient]] = {
        "proxy": ProxyClient,
        "huggingface": HuggingFaceClient,
        "mistral": MistralClient,
        "gemini": GeminiClient,
    }

    @classmethod
    def create_client(
        cls,
        provider: str,
        llm_config: LLMConfig,
        fear_entities: Dict[str, Any],
        llm_token: Optional[str] = None,
        mongo_db: Optional[Any] = None,
    ) -> BaseLLMClient:
        provider_lower = (provider or "").strip().lower()
        if not provider_lower:
            raise ValueError("LLM provider must be specified.")

        client_class = cls._clients.get(provider_lower)
        if client_class is None:
            available = ", ".join(sorted(cls._clients.keys()))
            raise ValueError(
                f"Unsupported LLM provider: '{provider}'. Available providers: {available}"
            )

        logger.info("Creating %s for provider '%s'", client_class.__name__, provider_lower)
        return client_class(llm_config, fear_entities, llm_token, mongo_db)

    @classmethod
    def get_available_providers(cls) -> list[str]:
        return sorted(cls._clients.keys())

    @classmethod
    def get_free_providers(cls) -> list[str]:
        return ["huggingface"]

    @classmethod
    def register_client(cls, provider: str, client_class: Type[BaseLLMClient]) -> None:
        if not provider:
            raise ValueError("Provider key must be non-empty.")

        if not issubclass(client_class, BaseLLMClient):
            raise ValueError("Client class must be a subclass of BaseLLMClient.")

        key = provider.strip().lower()
        cls._clients[key] = client_class
        logger.info("Registered %s for provider '%s'", client_class.__name__, key)


def create_llm_client(
    provider: str,
    llm_config: LLMConfig,
    fear_entities: Dict[str, Any],
    llm_token: Optional[str] = None,
    mongo_db: Optional[Any] = None,
) -> BaseLLMClient:
    return LLMFactory.create_client(provider, llm_config, fear_entities, llm_token, mongo_db)
