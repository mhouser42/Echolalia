import asyncio
import logging
import os
from typing import Any, Dict, List, Optional

from mistralai import Mistral
from mistralai.models import ToolFileChunk

from echolalia.image.base_img_client import BaseImgClient
from echolalia.utils.config import ImgConfig

logger = logging.getLogger("ImgClient")


class MistralImgClient(BaseImgClient):
    def __init__(self, image_config: ImgConfig, api_token: Optional[str] = None) -> None:
        super().__init__(image_config=image_config, api_token=api_token)

        api_key = self.api_token
        if not api_key:
            env_name = self.img_config.proxy_key_name or "MISTRAL_API_KEY"
            api_key = os.getenv(env_name)

        if not api_key:
            raise ValueError("No API key found for MistralImgClient.")

        self._client = Mistral(api_key=api_key)
        self._agent_id: Optional[str] = self.img_config.additional_params.get("agent_id")

    def _create_agent_sync(self) -> str:
        model_name = (
            self.img_config.model
            or self.img_config.additional_params.get("model")
            or "mistral-medium-2505"
        )

        completion_args: Dict[str, Any] = {}
        if "temperature" in self.img_config.additional_params:
            completion_args["temperature"] = self.img_config.additional_params["temperature"]
        if "top_p" in self.img_config.additional_params:
            completion_args["top_p"] = self.img_config.additional_params["top_p"]
        if "top_k" in self.img_config.additional_params:
            completion_args["top_k"] = self.img_config.additional_params["top_k"]

        agent = self._client.beta.agents.create(
            model=model_name,
            name="Image Generation Agent",
            description="Agent used to generate images for Echolalia.",
            instructions="Use the image_generation tool to create actual image files when asked to generate an image.",
            tools=[{"type": "image_generation"}],
            completion_args=completion_args or None,
        )
        logger.info(f"Created Mistral image agent {agent.id} with model {model_name}")
        return agent.id

    def _generate_images_sync(
        self,
        prompt: str,
        negative_prompt: Optional[str],
        overrides: Dict[str, Any],
    ) -> List[bytes]:
        if self._agent_id is None:
            self._agent_id = self._create_agent_sync()

        base_instruction = (
            "Generate a single detailed horror illustration as a PNG image using the image_generation tool. "
            "Do not respond with a textual description of the scene; instead, call the image_generation tool "
            "and return the image file."
        )

        if negative_prompt:
            base_instruction += f" Avoid the following elements: {negative_prompt}."

        base_style = (self.img_config.base_img_prompt or "").strip()

        desc_parts: List[str] = []
        if prompt and prompt.strip():
            desc_parts.append(prompt.strip())
        if base_style:
            desc_parts.append(f"Style hints:\n{base_style}")

        description_text = "\n\n".join(desc_parts) if desc_parts else ""

        input_text = f"{base_instruction}"
        if description_text:
            input_text = f"{base_instruction}\n\nDescription:\n{description_text}"

        logger.info("Requesting Mistral img for agent %s", self._agent_id)
        response = self._client.beta.conversations.start(
            agent_id=self._agent_id,
            inputs=input_text,
        )

        images: List[bytes] = []

        outputs = getattr(response, "outputs", None) or []
        if not outputs:
            logger.warning("Mistral img: no outputs returned from conversations.start")
            return images

        content = outputs[-1].content
        logger.debug("Mistral img: last output has %d content chunks", len(content))

        for chunk in content:
            if isinstance(chunk, ToolFileChunk):
                logger.info("Mistral img: found ToolFileChunk %s, downloading file", chunk.file_id)
                file_bytes = self._client.files.download(file_id=chunk.file_id).read()
                images.append(file_bytes)
            else:
                logger.debug("Mistral img: non-file chunk type=%s", getattr(chunk, "type", None))

        logger.info("Mistral img: downloaded %d images", len(images))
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
