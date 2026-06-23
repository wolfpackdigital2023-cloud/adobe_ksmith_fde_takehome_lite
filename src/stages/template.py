"""
Stage: compose (template zones)

A template PSD per ratio (assets/templates/<ratio>.psd) is the single source
of truth for where copy, product, and logo belong on the canvas. Each zone is
a full-canvas RGBA layer (same pytoshop full-canvas trick as the output PSDs,
see skill psd-layering.md) with an opaque rectangle marking its bounds — the
bounds are read back as the tight bbox of that rectangle, not the layer's
nominal top/left/bottom/right (which pytoshop always reports as 0,0,W,H).

pytoshop can't author real Photoshop Smart Objects (no support for placed/
linked content), so these are plain named layers a human can still open in
GIMP/Photoshop and drag to redefine — compose reads back whatever rectangle
is there. If a template file is missing, one is generated on the fly from
the defaults below so the pipeline is self-bootstrapping.

Validate: open assets/templates/1x1.psd in GIMP — 3 labeled, colored zone
rectangles (product_zone / copy_zone / logo_zone), each a separate layer.
"""
from __future__ import annotations
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from src.stages.write_psd import write_psd

Bbox = tuple[int, int, int, int]

ZONE_NAMES = ["product_zone", "copy_zone", "logo_zone"]

_ZONE_STYLE: dict[str, tuple[tuple[int, int, int, int], tuple[int, int, int, int]]] = {
    # name: (fill rgba, outline rgba)
    "product_zone": ((66, 133, 244, 70), (66, 133, 244, 255)),
    "copy_zone": ((52, 168, 83, 70), (52, 168, 83, 255)),
    "logo_zone": ((251, 188, 5, 90), (251, 188, 5, 255)),
}


def default_zones(canvas_w: int, canvas_h: int) -> dict[str, Bbox]:
    """Fallback zone layout, used to seed a fresh template and as a per-zone
    fallback if a human deletes/renames a layer in the template PSD."""
    logo_margin = 24
    logo_w = min(200, int(canvas_w * 0.22))
    logo_h = min(80, int(canvas_h * 0.10))
    logo_zone = (
        canvas_w - logo_w - logo_margin, logo_margin,
        canvas_w - logo_margin, logo_margin + logo_h,
    )

    copy_margin_x = 60
    copy_bottom_gap = int(canvas_h * 0.04)
    copy_h = int(canvas_h * 0.26)
    copy_zone = (
        copy_margin_x, canvas_h - copy_bottom_gap - copy_h,
        canvas_w - copy_margin_x, canvas_h - copy_bottom_gap,
    )

    # Product is the largest element on screen — its zone spans nearly the
    # full canvas (just clear of the logo down to near the bottom edge) and
    # deliberately overlaps copy_zone. The copy layer composites on top, so
    # the scrim+text still read clearly over the lower portion of the product.
    product_margin_x = int(canvas_w * 0.05)
    product_gap = 16
    product_top = logo_zone[3] + product_gap
    product_bottom = int(canvas_h * 0.96)
    product_zone = (product_margin_x, product_top, canvas_w - product_margin_x, product_bottom)

    return {"product_zone": product_zone, "copy_zone": copy_zone, "logo_zone": logo_zone}


def _label_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _zone_layer_image(canvas_w: int, canvas_h: int, bbox: Bbox, name: str) -> Image.Image:
    fill, outline = _ZONE_STYLE[name]
    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle(bbox, fill=fill, outline=outline, width=3)

    font = _label_font(28)
    tw = draw.textlength(name, font=font)
    cx = (bbox[0] + bbox[2]) // 2
    cy = (bbox[1] + bbox[3]) // 2
    draw.text((cx - tw / 2, cy - 14), name, font=font, fill=outline)
    return img


def create_template_psd(canvas_w: int, canvas_h: int, zones: dict[str, Bbox], path: Path) -> None:
    layers = {name: _zone_layer_image(canvas_w, canvas_h, zones[name], name) for name in ZONE_NAMES}
    write_psd(layers, path)


def _read_zones_from_psd(path: Path, canvas_w: int, canvas_h: int) -> dict[str, Bbox]:
    from psd_tools import PSDImage

    psd = PSDImage.open(path)
    found: dict[str, Bbox] = {}
    for layer in psd:
        if layer.name not in ZONE_NAMES:
            continue
        comp = layer.composite()
        if comp is None:
            continue
        # Layer may have been re-saved by GIMP with bounds cropped to content
        # (not full-canvas) — paste at its real offset to recover global bbox.
        canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
        canvas.paste(comp.convert("RGBA"), layer.offset)
        bbox = canvas.getchannel("A").getbbox()
        if bbox:
            found[layer.name] = bbox
    return found


def load_zones(ratio_name: str, canvas_w: int, canvas_h: int, templates_dir: Path) -> dict[str, Bbox]:
    """Read product_zone / copy_zone / logo_zone bounds for this ratio,
    bootstrapping assets/templates/<ratio>.psd from defaults if missing."""
    defaults = default_zones(canvas_w, canvas_h)
    path = templates_dir / f"{ratio_name}.psd"

    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        create_template_psd(canvas_w, canvas_h, defaults, path)
        return defaults

    found = _read_zones_from_psd(path, canvas_w, canvas_h)
    return {name: found.get(name, defaults[name]) for name in ZONE_NAMES}
