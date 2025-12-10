import aiohttp
from typing import Any, Dict, List, Optional
import logging
import os
from abc import ABC, abstractmethod

from echolalia.utils.config import ImgConfig

logger = logging.getLogger("ImgClient")


class BaseImgClient(ABC):
    """
    Abstract base class for txt2img image generation.
    """

    def __init__(self, image_config: ImgConfig, api_token: Optional[str] = None) -> None:
        self.img_config = image_config
        self.api_token = api_token or self._resolve_api_token()
        self.session: Optional[aiohttp.ClientSession] = None

    def _resolve_api_token(self) -> Optional[str]:
        """Resolve the API token from the environment if proxy_key_name is set."""
        if self.img_config.proxy_key_name:
            token = os.getenv(self.img_config.proxy_key_name)
            if not token:
                logger.warning(
                    "Environment variable '%s' for image API token is not set.",
                    self.img_config.proxy_key_name,
                )
            return token
        return None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self.session is None or self.session.closed:
            self.session = aiohttp.ClientSession()
        return self.session

    async def close(self) -> None:
        if self.session and not self.session.closed:
            await self.session.close()

    @abstractmethod
    async def generate_txt2img(
        self,
        prompt: str,
        negative_prompt: Optional[str] = None,
        **overrides: Any,
    ) -> List[bytes]:
        """
        Generate one or more images from a text prompt.
        Returns a list of image byte strings (e.g. PNG bytes).
        """

    async def __aenter__(self) -> "BaseImgClient":
        await self._get_session()
        return self

    async def __aexit__(self, exc_type, exc, tb) -> None:
        await self.close()
