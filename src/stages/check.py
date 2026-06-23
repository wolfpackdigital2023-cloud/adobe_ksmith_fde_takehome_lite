"""
Stage: check

Compliance checks + run_report.json.
  - Brand color presence (sample palette of deliverable outputs)
  - Logo presence (non-empty logo layer in PSD / pixel check in JPG)
  - Prohibited-words scan against campaign message
"""
from __future__ import annotations
import json
import time
from pathlib import Path
from typing import Any

from PIL import Image


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _color_distance(c1: tuple[int, int, int], c2: tuple[int, int, int]) -> float:
    return sum((a - b) ** 2 for a, b in zip(c1, c2)) ** 0.5


def _check_brand_color(img_path: Path, brand_colors: list[str], threshold: float = 80.0) -> bool:
    if not brand_colors:
        return True
    img = Image.open(img_path).convert("RGB").resize((64, 64))
    palette = img.getcolors(maxcolors=64 * 64)
    if not palette:
        return False
    sampled = [rgb for _count, rgb in palette]
    for hex_color in brand_colors:
        target = _hex_to_rgb(hex_color)
        if any(_color_distance(target, s) < threshold for s in sampled):
            return True
    return False


def _check_logo_presence(jpg_path: Path) -> bool:
    """Open the sibling PSD's named "logo" layer and check it actually has
    non-transparent pixels, rather than just trusting the layer was
    composited correctly (PRD §7: pixel check, not file-existence heuristic).
    """
    psd_path = jpg_path.with_suffix(".psd")
    if not psd_path.exists():
        return False
    from psd_tools import PSDImage

    psd = PSDImage.open(psd_path)
    for layer in psd:
        if layer.name != "logo":
            continue
        comp = layer.composite()
        if comp is None:
            return False
        alpha = comp.convert("RGBA").getchannel("A")
        return alpha.getbbox() is not None
    return False


def _check_prohibited_words(message: str, prohibited: list[str]) -> list[str]:
    msg_lower = message.lower()
    return [w for w in prohibited if w.lower() in msg_lower]


def stage_check(
    brief: "src.models.Brief",
    output_dir: Path,
    generate_report: dict[str, dict],
    timings: dict[str, float],
    approval_state: dict[str, str] | None = None,
) -> dict[str, Any]:
    from src.models import Brief

    compliance_flags: list[dict] = []
    jpg_paths = sorted(output_dir.rglob("*.jpg"))

    for jpg_path in jpg_paths:
        flags: dict[str, Any] = {"path": str(jpg_path)}

        if brief.brand_colors:
            flags["brand_color_ok"] = _check_brand_color(jpg_path, brief.brand_colors)
        else:
            flags["brand_color_ok"] = True

        flags["logo_present"] = _check_logo_presence(jpg_path)

        bad_words = _check_prohibited_words(brief.campaign_message, brief.prohibited_words)
        flags["prohibited_words"] = bad_words
        flags["copy_compliant"] = len(bad_words) == 0

        compliance_flags.append(flags)

    reused = sum(1 for v in generate_report.values() if v["status"] == "reused")
    generated = sum(1 for v in generate_report.values() if v["status"] == "generated")
    total_gen_time = sum(v["duration_s"] for v in generate_report.values())

    # Cost estimate: gpt-image-1 ~ $0.04 per 1024×1024 image (standard quality)
    cost_per_image = 0.04
    total_cost = generated * cost_per_image

    report = {
        "campaign": brief.campaign,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "counts": {"reused": reused, "generated": generated, "total": reused + generated},
        "timings": timings,
        "cost": {
            "per_image_usd": cost_per_image,
            "generated_images": generated,
            "estimated_total_usd": round(total_cost, 4),
            "note": "gpt-image-1 standard quality estimate; Firefly pricing differs",
        },
        "compliance": compliance_flags,
        "approval_state": approval_state or {},
    }

    report_path = output_dir / "run_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    return report
