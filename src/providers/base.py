from abc import ABC, abstractmethod
from PIL import Image


class ImageProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, size: tuple[int, int]) -> Image.Image: ...
