from typing import Optional, Type
import logging

from echolalia.image.base_img_client import BaseImgClient
from echolalia.image.proxy_img_client import ProxyImgClient
from echolalia.image.mistral_img_client import MistralImgClient
from echolalia.image.gemini_img_client import GeminiImgClient
from echolalia.utils.config import ImgConfig

logger = logging.getLogger("ImgFactory")


class ImgFactory:
    _clients = {
        "proxy": ProxyImgClient,
        "mistral": MistralImgClient,
        "gemini": GeminiImgClient,
    }

    @classmethod
    def create_client(
        cls,
        provider: str,
        image_config: ImgConfig,
        api_token: Optional[str] = None,
    ) -> BaseImgClient:
        provider_key = (provider or "").strip().lower()
        if not provider_key:
            raise ValueError("Image provider must be specified.")

        client_class: Type[BaseImgClient] = cls._clients.get(provider_key)
        if client_class is None:
            available = ", ".join(sorted(cls._clients.keys()))
            raise ValueError(
                f"Unsupported image provider: '{provider}'. Available providers: {available}"
            )

        logger.info("Creating image client %s for provider '%s'", client_class.__name__, provider_key)
        return client_class(image_config=image_config, api_token=api_token)

    @classmethod
    def register_client(cls, provider: str, client_class: Type[BaseImgClient]) -> None:
        key = (provider or "").strip().lower()
        if not key:
            raise ValueError("Provider key must be non-empty.")
        if not issubclass(client_class, BaseImgClient):
            raise TypeError("client_class must be a subclass of BaseImgClient.")
        cls._clients[key] = client_class
        logger.info("Registered image client %s for provider '%s'", client_class.__name__, key)


def create_img_client(
    provider: str,
    img_config: ImgConfig,
    api_token: Optional[str] = None,
) -> BaseImgClient:
    return ImgFactory.create_client(provider, img_config, api_token)
