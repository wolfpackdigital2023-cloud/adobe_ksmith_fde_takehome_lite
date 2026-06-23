"""
Pipeline orchestrator.

Calls stage functions in order: generate → compose → write_psd → export → check.
Each stage is independently callable from the CLI and the dashboard. The
from_stage parameter makes it resumable — rejections re-enter at the correct
stage without rerunning expensive upstream work.
"""
from __future__ import annotations
import re
import time
from pathlib import Path
from typing import Callable, Generator

from src.models import Brief
from src.providers.base import ImageProvider
from src.stages import branding
from src.stages.generate import stage_generate, _product_slug
from src.stages.compose import build_layer_stack, RATIOS
from src.stages.write_psd import write_psd
from src.stages.export import stage_export
from src.stages.check import stage_check


STAGE_ORDER = ["generate", "compose", "write_psd", "export", "check"]


def run_pipeline(
    brief: Brief,
    provider: ImageProvider,
    output_dir: Path,
    assets_dir: Path,
    *,
    from_stage: str = "generate",
    force: bool = False,
    progress_cb: Callable[[str], None] | None = None,
    target_product: str | None = None,
    target_ratio: str | None = None,
) -> dict:
    """
    Run pipeline from from_stage onward. Returns the run report dict.
    progress_cb(message) is called at each milestone for SSE streaming.

    target_product / target_ratio scope generate + compose/write_psd to a
    single product (and, if given, a single ratio) — used by the dashboard's
    reject routing so a rejection on one creative reruns only that creative,
    not the whole campaign (PRD §5: "ratio-specific framing -> re-enter at
    compose for that one ratio only"). Export and check still run over the
    whole campaign directory since they're cheap, idempotent, and need to
    reflect the campaign as a whole.
    """
    def emit(msg: str) -> None:
        if progress_cb:
            progress_cb(msg)

    campaign_out = output_dir / brief.slug()
    campaign_out.mkdir(parents=True, exist_ok=True)

    timings: dict[str, float] = {}
    generate_report: dict[str, dict] = {}

    stage_idx = STAGE_ORDER.index(from_stage) if from_stage in STAGE_ORDER else 0

    # ── generate ──────────────────────────────────────────────────────────────
    if stage_idx <= STAGE_ORDER.index("generate"):
        emit("Generating hero images…")
        t0 = time.monotonic()
        only_slugs = {target_product} if target_product else None
        generate_report = stage_generate(
            brief, provider, campaign_out, assets_dir, force=force, only_slugs=only_slugs,
        )
        timings["generate"] = time.monotonic() - t0
        for slug, info in generate_report.items():
            emit(f"  {slug}: {info['status']} ({info['duration_s']:.1f}s)")

    # ── compose + write_psd ───────────────────────────────────────────────────
    if stage_idx <= STAGE_ORDER.index("compose"):
        emit("Compositing layers and writing PSDs…")
        t0 = time.monotonic()

        for product in brief.products:
            slug = _product_slug(product.name)
            if target_product is not None and slug != target_product:
                continue
            hero_path = campaign_out / "heroes" / f"{slug}.png"
            background_path = campaign_out / "backgrounds" / f"{slug}.png"

            from PIL import Image
            hero = Image.open(hero_path).convert("RGBA") if hero_path.exists() else None
            if hero is None:
                emit(f"  WARNING: no hero found for {slug}, skipping")
                continue
            background_image = Image.open(background_path).convert("RGBA") if background_path.exists() else None

            product_assets = branding.load_product_assets(assets_dir, slug)
            logo_image = Image.open(product_assets.logo).convert("RGBA") if product_assets and product_assets.logo else None
            font_path = product_assets.font if product_assets else None

            product_out = campaign_out / slug
            product_out.mkdir(parents=True, exist_ok=True)

            # English (brief.campaign_message) is always rendered — the brief's
            # minimum requirement is "English at least, localized is a plus".
            # Each localized_messages entry renders as an *additional*,
            # locale-suffixed creative (e.g. 1x1.es-MX.psd) rather than replacing
            # English — previously the first localized_messages entry silently
            # overrode English whenever any locale was present, picked by
            # whatever order it happened to appear in the brief's YAML.
            message_variants: list[tuple[str, str]] = [("", brief.campaign_message)]
            for loc in brief.localized_messages:
                if loc.message == brief.campaign_message:
                    continue  # identical text already covered by the English variant
                message_variants.append((f".{loc.locale}", loc.message))

            for ratio_name, (w, h) in RATIOS.items():
                if target_ratio is not None and ratio_name != target_ratio:
                    continue

                for suffix, message in message_variants:
                    psd_path = product_out / f"{ratio_name}{suffix}.psd"

                    # Refuse to overwrite an existing PSD unless --force
                    if psd_path.exists() and not force:
                        emit(f"  Skipping {slug}/{ratio_name}{suffix}.psd (exists; use --force to overwrite)")
                        continue

                    layers = build_layer_stack(
                        hero, w, h, message, logo_image,
                        ratio_name=ratio_name, templates_dir=assets_dir / "templates",
                        background_image=background_image, font_path=font_path,
                    )
                    write_psd(layers, psd_path)
                    emit(f"  Wrote {slug}/{ratio_name}{suffix}.psd")

        timings["compose_write_psd"] = time.monotonic() - t0

    # ── export ────────────────────────────────────────────────────────────────
    if stage_idx <= STAGE_ORDER.index("export"):
        emit("Exporting PSDs to JPGs…")
        t0 = time.monotonic()
        written = stage_export(campaign_out)
        timings["export"] = time.monotonic() - t0
        emit(f"  Exported {len(written)} creatives")

    # ── check ─────────────────────────────────────────────────────────────────
    if stage_idx <= STAGE_ORDER.index("check"):
        emit("Running compliance checks…")
        t0 = time.monotonic()
        report_path = campaign_out / "run_report.json"
        existing_approvals: dict[str, str] = {}
        if report_path.exists():
            import json
            with open(report_path) as f:
                existing = json.load(f)
            existing_approvals = existing.get("approval_state", {})

        report = stage_check(brief, campaign_out, generate_report, timings, existing_approvals)
        timings["check"] = time.monotonic() - t0
        emit("  Report written to run_report.json")
        return report

    return {}
