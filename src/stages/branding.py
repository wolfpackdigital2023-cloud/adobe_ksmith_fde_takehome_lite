"""
Stage: generate (per-product brand assets)

Each product's assets live in a folder under assets/products/, found one
of two ways:
  1. A CONTEXT.md mapping file in some folder lists this product's slug
     explicitly (see e.g. assets/products/aquapure_water/CONTEXT.md) —
     lets one folder's assets (a brand/container line) serve many brief
     SKUs that don't share its name, and lets it offer different
     blank/master variants (e.g. bottle vs can) per SKU.
  2. No mapping entry anywhere — fall back to a folder whose name equals
     the product's slug exactly.

Either way the folder may contain:
  - logos/*.png            — the brand mark
  - branding/fonts/*.ttf    — the brand typeface
  - *_blank.png + *_master.psd — a blank product cutout plus a master PSD
    whose "label safezone" layer marks where a label may be composited
  - *_with_label.png       — a ready, already-labelled product shot

A product resolved by neither path has no local assets at all;
stage_generate falls back to generating the whole hero via the provider.
"""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

_FALLBACK_FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")

Bbox = tuple[int, int, int, int]


@dataclass
class ProductAssets:
    folder: Path
    blank: Path | None
    master_psd: Path | None
    with_label: Path | None
    logo: Path | None
    font: Path | None


def product_folder(assets_dir: Path, slug: str) -> Path | None:
    folder = assets_dir / "products" / slug
    return folder if folder.is_dir() else None


def _find_one(folder: Path, *patterns: str) -> Path | None:
    for pattern in patterns:
        matches = sorted(folder.glob(pattern))
        if matches:
            return matches[0]
    return None


def _parse_mapping_table(context_md: Path) -> dict[str, dict[str, str]]:
    """Parse the pipe-table in a per-product CONTEXT.md into
    {product_slug: {column: cell, ...}}. No markdown library — just a
    plain pipe-row scan, skipping the header separator row."""
    rows = [
        line.strip() for line in context_md.read_text().splitlines()
        if line.strip().startswith("|") and line.strip().endswith("|")
    ]
    if not rows:
        return {}
    header = [c.strip() for c in rows[0].strip("|").split("|")]
    mapping: dict[str, dict[str, str]] = {}
    for row in rows[1:]:
        cells = [c.strip() for c in row.strip("|").split("|")]
        if all(set(c) <= {"-", " "} for c in cells):
            continue  # header separator row, e.g. |---|---|
        record = dict(zip(header, cells))
        slug = record.get("product_slug")
        if slug:
            mapping[slug] = record
    return mapping


def find_product_mapping(assets_dir: Path, slug: str) -> ProductAssets | None:
    """Scan assets/products/*/CONTEXT.md for an explicit mapping entry for
    this slug — takes precedence over exact-folder-name matching, since
    one folder's assets can be shared across many brief SKUs that don't
    slug-match its name (see assets/products/aquapure_water/CONTEXT.md)."""
    products_root = assets_dir / "products"
    if not products_root.is_dir():
        return None
    for context_md in sorted(products_root.glob("*/CONTEXT.md")):
        folder = context_md.parent
        record = _parse_mapping_table(context_md).get(slug)
        if record is None:
            continue
        blank = folder / record["blank"] if record.get("blank") else None
        master_psd = folder / record["master_psd"] if record.get("master_psd") else None
        variant = record.get("variant", "")
        with_label = (
            _find_one(folder, f"*{variant}*with_label*.png", f"*{variant}*with-label*.png")
            if variant else None
        ) or _find_one(folder, "*with_label*.png", "*with-label*.png")
        return ProductAssets(
            folder=folder,
            blank=blank if blank and blank.exists() else None,
            master_psd=master_psd if master_psd and master_psd.exists() else None,
            with_label=with_label,
            logo=_find_one(folder, "logos/*.png"),
            font=_find_one(folder, "branding/fonts/*.ttf", "branding/fonts/*.otf"),
        )
    return None


def load_product_assets(assets_dir: Path, slug: str) -> ProductAssets | None:
    mapped = find_product_mapping(assets_dir, slug)
    if mapped is not None:
        return mapped

    folder = product_folder(assets_dir, slug)
    if folder is None:
        return None
    return ProductAssets(
        folder=folder,
        blank=_find_one(folder, "*blank*.png"),
        master_psd=_find_one(folder, "*master*.psd"),
        with_label=_find_one(folder, "*with_label*.png", "*with-label*.png"),
        logo=_find_one(folder, "logos/*.png"),
        font=_find_one(folder, "branding/fonts/*.ttf", "branding/fonts/*.otf"),
    )


def brand_font(size: int, font_path: Path | None, variation: str = "SemiBold") -> ImageFont.FreeTypeFont:
    """Render in this product's own brand font when we have one (from its
    asset folder); otherwise fall back to a plain system font rather than
    crash or silently fetch one from the network."""
    path = font_path if font_path is not None else _FALLBACK_FONT
    font = ImageFont.truetype(str(path), size)
    if font_path is not None:
        try:
            font.set_variation_by_name(variation)
        except (OSError, ValueError):
            pass  # static (non-variable) font — use as supplied
    return font


def read_label_safezone(master_psd_path: Path) -> Bbox | None:
    """Bounds (in the blank product image's own pixel space) of where a
    label may be composited, read from the master PSD's "label safezone"
    layer. Master PSDs authored outside this pipeline use normal layer
    bounds (unlike our own write_psd output, which always reports
    full-canvas bounds by construction — see skill psd-layering.md) so the
    plain layer.bbox is already the tight box we want."""
    from psd_tools import PSDImage

    psd = PSDImage.open(master_psd_path)
    for layer in psd:
        if "safezone" in "".join(layer.name.lower().split()):
            return layer.bbox
    return None


def render_label(
    blank: Image.Image,
    safezone: Bbox,
    logo: Image.Image | None,
    font_path: Path | None,
    lines: list[str],
) -> Image.Image:
    """Composite the brand logo and this SKU's own label text into the
    blank product's safezone — deterministic, Pillow-only, never via
    GenAI. Returns the finished product image, same size as `blank`."""
    product = blank.convert("RGBA").copy()
    draw = ImageDraw.Draw(product)
    zx0, zy0, zx1, zy1 = safezone
    zone_w, zone_h = zx1 - zx0, zy1 - zy0

    y = zy0 + int(zone_h * 0.08)
    if logo is not None:
        logo_copy = logo.convert("RGBA").copy()
        logo_copy.thumbnail((max(1, int(zone_w * 0.6)), max(1, int(zone_h * 0.28))), Image.LANCZOS)
        x = zx0 + (zone_w - logo_copy.width) // 2
        product.alpha_composite(logo_copy, (x, y))
        y += logo_copy.height + int(zone_h * 0.06)

    font_size = max(10, zone_h // 8)
    for line in lines:
        font = brand_font(font_size, font_path)
        while draw.textbbox((0, 0), line, font=font)[2] > zone_w and font_size > 8:
            font_size -= 1
            font = brand_font(font_size, font_path)
        bbox = draw.textbbox((0, 0), line, font=font)
        x = zx0 + (zone_w - (bbox[2] - bbox[0])) // 2
        draw.text((x, y), line, font=font, fill=(20, 40, 70, 255))
        y += (bbox[3] - bbox[1]) + int(zone_h * 0.04)

    return product
