import os

from openai import OpenAI

from .openai_provider import OpenAIProvider, _nearest_openai_size
from PIL import Image
import base64
import io


class OpenAICompatibleProvider(OpenAIProvider):
    """OpenAI-compatible endpoint (local models, other vendors).

    Point at any OpenAI-API-compatible server by setting OPENAI_BASE_URL
    and OPENAI_API_KEY in .env — no code change required.
    """

    def __init__(self) -> None:
        self._client = OpenAI(
            api_key=os.environ.get("OPENAI_API_KEY", "sk-placeholder"),
            base_url=os.environ.get("OPENAI_BASE_URL"),
        )
