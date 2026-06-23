import hashlib
from PIL import Image, ImageDraw, ImageFont
from .base import ImageProvider


_PALETTE = [
    (100, 149, 237),
    (60, 179, 113),
    (205, 92, 92),
    (255, 165, 0),
    (147, 112, 219),
]


class MockProvider(ImageProvider):
    """Keyless placeholder — solid colour stamped with the product name."""

    def generate(self, prompt: str, size: tuple[int, int]) -> Image.Image:
        idx = int(hashlib.md5(prompt.encode()).hexdigest(), 16) % len(_PALETTE)
        color = _PALETTE[idx]
        img = Image.new("RGBA", size, (*color, 255))
        draw = ImageDraw.Draw(img)

        label = prompt[:60]
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 28)
        except OSError:
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), label, font=font)
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x = (size[0] - w) // 2
        y = (size[1] - h) // 2
        draw.rectangle([x - 8, y - 8, x + w + 8, y + h + 8], fill=(0, 0, 0, 160))
        draw.text((x, y), label, font=font, fill=(255, 255, 255, 255))
        return img
