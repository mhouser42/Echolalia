import logging
import base64
from typing import Any, Dict, List, Optional

from echolalia.image.base_img_client import BaseImgClient
from echolalia.utils.config import ImgConfig

logger = logging.getLogger("ImgClient")


class ProxyImgClient(BaseImgClient):
    def __init__(self, image_config: ImgConfig, api_token: Optional[str] = None) -> None:
        super().__init__(image_config=image_config, api_token=api_token)

    def _get_headers(self) -> Dict[str, str]:
        headers: Dict[str, str] = {"Content-Type": "application/json"}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        return headers

    def _build_txt2img_payload(self, prompt: str, negative_prompt: Optional[str], overrides: Dict[str, Any]) -> Dict[str, Any]:
        full_prompt = prompt.strip() if prompt else ""
        base_style = (self.img_config.base_img_prompt or "").strip()
        if base_style:
            if full_prompt:
                full_prompt = full_prompt + "\n\n" + base_style
            else:
                full_prompt = base_style

        payload = {
            "model": self.img_config.model,
            "sd_model_checkpoint": self.img_config.sd_model_checkpoint,
            "prompt": full_prompt,
            "negative_prompt": negative_prompt or "",
            "steps": overrides.get("steps", self.img_config.steps),
            "sampler_name": overrides.get("sampler_name", self.img_config.sampler_name),
            "width": overrides.get("width", self.img_config.width),
            "height": overrides.get("height", self.img_config.height),
            "cfg_scale": overrides.get("cfg_scale", self.img_config.cfg_scale),
            "batch_size": overrides.get("batch_size", self.img_config.batch_size),
        }
        payload.update(self.img_config.additional_params or {})
        payload.update(overrides or {})
        return payload

    async def _post_txt2img(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        if not self.img_config.api_url:
            raise ValueError("ImgConfig.api_url must be set for ProxyImgClient.")
        session = await self._get_session()
        async with session.post(self.img_config.api_url, json=payload, headers=self._get_headers()) as response:
            text = await response.text()
            if response.status != 200:
                raise RuntimeError(f"Image API error {response.status}: {text}")
            try:
                return await response.json()
            except Exception as exc:
                raise RuntimeError(f"Failed to parse image API response as JSON: {text[:1000]}") from exc

    def _decode_imgs_from_response(self, data: Dict[str, Any]) -> List[bytes]:
        imgs_field = data.get("images") or data.get("image") or data.get("result")
        if not imgs_field:
            raise ValueError("No images found in txt2img response payload.")
        if isinstance(imgs_field, str):
            imgs_field = [imgs_field]
        decoded: List[bytes] = []
        for item in imgs_field:
            if not isinstance(item, str):
                raise TypeError("Image payload entries must be base64-encoded strings.")
            try:
                decoded.append(base64.b64decode(item))
            except Exception as exc:
                raise ValueError("Failed to decode base64 image data.") from exc
        return decoded

    async def generate_txt2img(
        self,
        prompt: str,
        negative_prompt: Optional[str] = None,
        **overrides: Any,
    ) -> List[bytes]:
        payload = self._build_txt2img_payload(prompt, negative_prompt, overrides)
        data = await self._post_txt2img(payload)
        return self._decode_imgs_from_response(data)
