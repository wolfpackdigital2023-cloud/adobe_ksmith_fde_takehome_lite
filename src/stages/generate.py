"""
Stage: generate

For each product, in order:
1. Reuse a cached hero (+ background, if any) from a prior run.
2. Else look for a per-product asset folder (assets/products/<exact-slug>/,
   see skill product-asset-resolution.md). When its blank product + master
   PSD safezone are present, render the label locally (free, deterministic)
   and call the provider only for a background scene to sit behind it —
   typically 90% of the time, that background call is the only AI cost.
   A ready *_with_label.png is used as-is if there's no blank+master pair.
3. Else fall back to the original flat-file asset reuse, then to
   generating the whole hero photo via the provider — unchanged from
   before per-product folders existed.
One hero per product (largest ratio size) — not one per ratio.
Design rule: generate-once-composite-many keeps cost low and cross-ratio
brand consistency guaranteed.
"""
from __future__ import annotations
import re
import time
from pathlib import Path

from PIL import Image

from src.models import Brief, Product
from src.providers.base import ImageProvider
from src.stages import branding
from src.stages.compose import RATIOS


def _product_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def _existing_asset(product_name: str, assets_dir: Path) -> Path | None:
    slug = _product_slug(product_name)
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = assets_dir / f"{slug}.{ext}"
        if p.exists():
            return p
    return None


def _build_prompt(product: Product, brief: Brief) -> str:
    locale_hint = ""
    if brief.localized_messages:
        locales = ", ".join(m.locale for m in brief.localized_messages)
        locale_hint = f" Locale-friendly for {locales}."
    return (
        f"Professional advertising photo of {product.name}. "
        f"{product.description}. "
        f"Campaign: {brief.campaign_message}. "
        f"Target audience: {brief.target_audience}. "
        f"Region: {brief.target_region}.{locale_hint} "
        f"Clean background, studio lighting, high quality."
    )


def _build_background_prompt(product: Product, brief: Brief) -> str:
    locale_hint = ""
    if brief.localized_messages:
        locales = ", ".join(m.locale for m in brief.localized_messages)
        locale_hint = f" Locale-friendly for {locales}."
    return (
        f"Clean advertising background scene to sit behind {product.name}. "
        f"No product, no text, no people — just an evocative backdrop with "
        f"empty foreground space. Mood: {brief.campaign_message}. "
        f"Target audience: {brief.target_audience}. "
        f"Region: {brief.target_region}.{locale_hint} Studio or lifestyle "
        f"setting, soft lighting, high quality."
    )


def _render_local_product(assets: branding.ProductAssets, product: Product) -> Image.Image | None:
    if assets.blank and assets.master_psd:
        safezone = branding.read_label_safezone(assets.master_psd)
        if safezone:
            blank = Image.open(assets.blank).convert("RGBA")
            logo = Image.open(assets.logo).convert("RGBA") if assets.logo else None
            return branding.render_label(blank, safezone, logo, assets.font, [product.name])
    if assets.with_label:
        return Image.open(assets.with_label).convert("RGBA")
    return None


def stage_generate(
    brief: Brief,
    provider: ImageProvider,
    output_dir: Path,
    assets_dir: Path,
    *,
    force: bool = False,
    only_slugs: set[str] | None = None,
) -> dict[str, dict]:
    """
    Returns a report dict keyed by product slug:
        {"hero_path": ..., "background_path": <Path, optional>,
         "status": "reused"|"generated", "duration_s": ...}
    background_path is only set when a separate AI-generated background
    scene was produced (the per-product-asset path) — compose uses it
    instead of synthesising a backdrop from the product image itself.

    only_slugs, when given, restricts work (and forcing) to those product
    slugs — used by the dashboard's "hero wrong" reject routing so amending
    one product's prompt doesn't burn provider calls re-generating every
    other product's hero too.
    """
    largest_size = max(RATIOS.values(), key=lambda wh: wh[0] * wh[1])
    report: dict[str, dict] = {}

    for product in brief.products:
        slug = _product_slug(product.name)
        if only_slugs is not None and slug not in only_slugs:
            continue
        hero_cache = output_dir / "heroes" / f"{slug}.png"
        bg_cache = output_dir / "backgrounds" / f"{slug}.png"
        hero_cache.parent.mkdir(parents=True, exist_ok=True)

        if not force and hero_cache.exists():
            entry = {"hero_path": hero_cache, "status": "reused", "duration_s": 0.0}
            if bg_cache.exists():
                entry["background_path"] = bg_cache
            report[slug] = entry
            continue

        product_assets = branding.load_product_assets(assets_dir, slug)
        local_product_img = _render_local_product(product_assets, product) if product_assets else None

        if local_product_img is not None:
            local_product_img.save(hero_cache)
            bg_cache.parent.mkdir(parents=True, exist_ok=True)
            t0 = time.monotonic()
            prompt = _build_background_prompt(product, brief)
            bg_img = provider.generate(prompt, largest_size)
            bg_img.convert("RGBA").save(bg_cache)
            elapsed = time.monotonic() - t0
            report[slug] = {
                "hero_path": hero_cache, "background_path": bg_cache,
                "status": "generated", "duration_s": elapsed,
            }
            continue

        # No per-product asset folder (or it's missing blank+master/with_label) —
        # fall back to flat-file reuse, then full-hero generation, as before.
        existing = _existing_asset(product.name, assets_dir / "products")
        if not force and existing:
            img = Image.open(existing).convert("RGBA")
            img.save(hero_cache)
            report[slug] = {"hero_path": hero_cache, "status": "reused", "duration_s": 0.0}
            continue

        t0 = time.monotonic()
        prompt = _build_prompt(product, brief)
        img = provider.generate(prompt, largest_size)
        img.convert("RGBA").save(hero_cache)
        elapsed = time.monotonic() - t0
        report[slug] = {"hero_path": hero_cache, "status": "generated", "duration_s": elapsed}

    return report
