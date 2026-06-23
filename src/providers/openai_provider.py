import base64
import io
import os

from PIL import Image
from openai import OpenAI

from .base import ImageProvider

# gpt-image-1 only supports a fixed set of sizes; map closest ratio
_SIZE_MAP = {
    (1024, 1024): "1024x1024",
    (1024, 1536): "1024x1536",
    (1536, 1024): "1536x1024",
}


def _nearest_openai_size(size: tuple[int, int]) -> str:
    w, h = size
    ratio = w / h
    if ratio > 1.2:
        return "1536x1024"
    if ratio < 0.8:
        return "1024x1536"
    return "1024x1024"


class OpenAIProvider(ImageProvider):
    def __init__(self) -> None:
        self._client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

    def generate(self, prompt: str, size: tuple[int, int]) -> Image.Image:
        openai_size = _nearest_openai_size(size)
        response = self._client.images.generate(
            model="gpt-image-1",
            prompt=prompt,
            size=openai_size,
            n=1,
        )
        b64 = response.data[0].b64_json
        return Image.open(io.BytesIO(base64.b64decode(b64))).convert("RGBA")
