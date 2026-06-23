"""
Stage: compose

Turns a hero into a named layer stack at 3 aspect ratios. Each element
(product, copy, logo) is composited independently and placed via the
zones read from assets/templates/<ratio>.psd — see skill
element-based-compositing.md. Pillow handles all compositing; text/logo are
rendered deterministically here (never via GenAI). Each layer is a
full-canvas RGBA image, as required by write_psd to sidestep pytoshop's
positioning bugs.
"""
from __future__ import annotations
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from src.stages import branding, template


RATIOS: dict[str, tuple[int, int]] = {
    "1x1":  (1080, 1080),
    "9x16": (1080, 1920),
    "16x9": (1920, 1080),
}


def _cover_crop(hero: Image.Image, target_w: int, target_h: int) -> Image.Image:
    """Scale to cover (target_w × target_h) and centre-crop. Used only for the
    decorative blurred backdrop, where an aggressive crop is fine because the
    detail gets blurred away — the product itself is never run through this."""
    hero = hero.convert("RGBA")
    src_w, src_h = hero.size
    scale = max(target_w / src_w, target_h / src_h)
    new_w = int(src_w * scale)
    new_h = int(src_h * scale)
    hero = hero.resize((new_w, new_h), Image.LANCZOS)
    left = (new_w - target_w) // 2
    top = (new_h - target_h) // 2
    return hero.crop((left, top, left + target_w, top + target_h))


def _render_background_layer(source: Image.Image, canvas_w: int, canvas_h: int, *, blur: bool) -> Image.Image:
    """Fill behind the product. When a real AI-generated background scene is
    available (blur=False), show it crisp — it's designed content, not a
    fallback. Otherwise (blur=True) derive an atmosphere fill from the hero
    itself: a blurred, darkened extension. Never the source of the
    product's own framing either way."""
    backdrop = _cover_crop(source, canvas_w, canvas_h)
    if blur:
        backdrop = backdrop.filter(ImageFilter.GaussianBlur(40))
    overlay = Image.new("RGBA", backdrop.size, (0, 0, 0, 60 if blur else 40))
    return Image.alpha_composite(backdrop, overlay)


def _render_product_layer(hero: Image.Image, canvas_w: int, canvas_h: int, product_zone: template.Bbox) -> Image.Image:
    """Place the hero as its own element, scaled to fit entirely inside
    product_zone (never cropped) and centred within it — independent of
    whatever the copy and logo layers are doing in their own zones. No
    background removal: chroma-keying was tried and produced visible
    artifacts (partial backdrop tint left behind on real assets whose studio
    background isn't perfectly uniform). Just fit the whole hero as-is."""
    layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    zx0, zy0, zx1, zy1 = product_zone
    zone_w, zone_h = zx1 - zx0, zy1 - zy0

    hero = hero.convert("RGBA")
    hw, hh = hero.size
    scale = min(zone_w / hw, zone_h / hh)
    new_w, new_h = max(1, int(hw * scale)), max(1, int(hh * scale))
    resized = hero.resize((new_w, new_h), Image.LANCZOS)

    x = zx0 + (zone_w - new_w) // 2
    y = zy0 + (zone_h - new_h) // 2
    layer.alpha_composite(resized, (x, y))
    return layer


def _wrap_text(text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, max_w: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    dummy = Image.new("RGBA", (1, 1))
    draw = ImageDraw.Draw(dummy)
    for word in words:
        candidate = f"{current} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_w:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def _render_copy_layer(
    canvas_w: int, canvas_h: int, message: str, copy_zone: template.Bbox, font_path: Path | None
) -> Image.Image:
    layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)

    zx0, zy0, zx1, zy1 = copy_zone
    zone_w, zone_h = zx1 - zx0, zy1 - zy0

    # Semi-transparent gradient scrim, full-width, spanning the copy zone band
    for y in range(zone_h):
        alpha = int(200 * (y / zone_h))
        draw.rectangle([0, zy0 + y, canvas_w, zy0 + y + 1], fill=(0, 0, 0, alpha))

    font_size = max(24, canvas_w // 22)
    font = branding.brand_font(font_size, font_path)
    lines = _wrap_text(message, font, zone_w)
    line_h = font_size + 8
    total_h = len(lines) * line_h

    # Copy must fit inside its zone — shrink rather than crop/overflow.
    while total_h > zone_h and font_size > 14:
        font_size -= 2
        font = branding.brand_font(font_size, font_path)
        lines = _wrap_text(message, font, zone_w)
        line_h = font_size + 8
        total_h = len(lines) * line_h

    text_y = zy0 + (zone_h - total_h) // 2
    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        text_w = bbox[2] - bbox[0]
        x = zx0 + (zone_w - text_w) // 2
        draw.text((x + 2, text_y + 2), line, font=font, fill=(0, 0, 0, 180))
        draw.text((x, text_y), line, font=font, fill=(255, 255, 255, 255))
        text_y += line_h

    return layer


def _render_logo_layer(canvas_w: int, canvas_h: int, logo_image: Image.Image | None, logo_zone: template.Bbox) -> Image.Image:
    layer = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    if logo_image is None:
        return layer

    zx0, zy0, zx1, zy1 = logo_zone
    logo = logo_image.convert("RGBA").copy()
    logo.thumbnail((zx1 - zx0, zy1 - zy0), Image.LANCZOS)
    lw, lh = logo.size
    x = zx1 - lw  # right-align within the zone
    y = zy0       # top-align within the zone
    layer.paste(logo, (x, y), logo)
    return layer


def build_layer_stack(
    hero: Image.Image,
    canvas_w: int,
    canvas_h: int,
    message: str,
    logo_image: Image.Image | None = None,
    *,
    ratio_name: str = "",
    templates_dir: Path | None = None,
    background_image: Image.Image | None = None,
    font_path: Path | None = None,
) -> dict[str, Image.Image]:
    """Return ordered dict: background, product, copy, logo (all full-canvas RGBA).

    ratio_name + templates_dir select assets/templates/<ratio_name>.psd, the
    editable template that defines product_zone/copy_zone/logo_zone for this
    canvas. Falls back to built-in defaults if no template_dir is given.

    background_image, when given (an AI-generated scene with no product/text
    in it — see stages/generate), is used crisp instead of a blurred
    extension of the product photo itself. font_path selects this product's
    own brand typeface (assets/products/<slug>/branding/fonts/); falls back
    to a system font when not given.
    """
    if templates_dir is not None and ratio_name:
        zones = template.load_zones(ratio_name, canvas_w, canvas_h, templates_dir)
    else:
        zones = template.default_zones(canvas_w, canvas_h)

    if background_image is not None:
        background = _render_background_layer(background_image, canvas_w, canvas_h, blur=False)
    else:
        background = _render_background_layer(hero, canvas_w, canvas_h, blur=True)
    product = _render_product_layer(hero, canvas_w, canvas_h, zones["product_zone"])
    copy_layer = _render_copy_layer(canvas_w, canvas_h, message, zones["copy_zone"], font_path)
    logo_layer = _render_logo_layer(canvas_w, canvas_h, logo_image, zones["logo_zone"])

    return {
        "background": background,
        "product": product,
        "copy": copy_layer,
        "logo": logo_layer,
    }
