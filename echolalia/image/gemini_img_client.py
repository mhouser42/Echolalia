import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from echolalia.image.base_img_client import BaseImgClient
from echolalia.utils.config import ImgConfig


logger = logging.getLogger("ImgClient")


class GeminiImgClient(BaseImgClient):
    def __init__(self, image_config: ImgConfig, api_token: Optional[str] = None) -> None:
        super().__init__(image_config=image_config, api_token=api_token)
        self._client: Optional[Any] = None

    def _load_token(self) -> str:
        if self.api_token:
            return self.api_token

        env_names: List[Optional[str]] = []
        if getattr(self.img_config, "proxy_key_name", None):
            env_names.append(self.img_config.proxy_key_name)
        env_names.extend(["GEMINI_API_KEY", "GOOGLE_API_KEY", "GEMINI"])

        for name in env_names:
            if not name:
                continue
            value = os.getenv(name)
            if value:
                return value

        raise ValueError(
            "No Gemini image API key found. Set GEMINI_API_KEY, GOOGLE_API_KEY, GEMINI, "
            "or configure img_config.proxy_key_name to point at an environment variable."
        )

    def _ensure_client_sync(self) -> None:
        if self._client is not None:
            return

        token = self._load_token()
        self._client = genai.Client(api_key=token)
        logger.info("Initialized Gemini image client")

    def _generate_images_sync(
        self,
        prompt: str,
        negative_prompt: Optional[str],
        overrides: Dict[str, Any],
    ) -> List[bytes]:
        self._ensure_client_sync()

        text_parts: List[str] = []
        if prompt and prompt.strip():
            text_parts.append(prompt.strip())
        if self.img_config.base_img_prompt:
            text_parts.append(self.img_config.base_img_prompt.strip())
        if negative_prompt:
            text_parts.append(f"Avoid: {negative_prompt.strip()}")

        full_prompt = "\n\n".join(text_parts)

        model_name = (
            (self.img_config.sd_model_checkpoint or "").strip()
            or self.img_config.additional_params.get("model")
            or "gemini-2.5-flash-image"
        )

        aspect_ratio = (
            overrides.get("aspect_ratio")
            or self.img_config.additional_params.get("aspect_ratio")
        )

        image_config = None
        if aspect_ratio:
            image_config = types.ImageConfig(aspect_ratio=aspect_ratio)

        gen_config_kwargs: Dict[str, Any] = {
            "response_modalities": ["IMAGE"],
        }
        if image_config is not None:
            gen_config_kwargs["image_config"] = image_config

        config = types.GenerateContentConfig(**gen_config_kwargs)

        response = self._client.models.generate_content(
            model=model_name,
            contents=[full_prompt],
            config=config,
        )

        images: List[bytes] = []
        parts = getattr(response, "parts", None)
        if parts:
            for part in parts:
                inline_data = getattr(part, "inline_data", None)
                if inline_data is None:
                    continue
                data = getattr(inline_data, "data", None)
                if isinstance(data, (bytes, bytearray)):
                    images.append(bytes(data))

        if not images:
            raise ValueError("No image bytes returned from Gemini image API.")

        return images

    async def generate_txt2img(
        self,
        prompt: str,
        negative_prompt: Optional[str] = None,
        **overrides: Any,
    ) -> List[bytes]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            self._generate_images_sync,
            prompt,
            negative_prompt,
            overrides,
        )
