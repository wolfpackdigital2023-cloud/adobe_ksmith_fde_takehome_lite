"""
Stage: export

Flattens PSDs to JPG/PNG deliverables. Treats PSD as source of truth —
a human may have edited it in GIMP. Does NOT recompose or regenerate.

Human-round-trip guarantee: run `cli export <output-dir>` after GIMP edits
to produce updated deliverables that reflect those edits.
"""
from __future__ import annotations
from pathlib import Path

from PIL import Image
from psd_tools import PSDImage


def stage_export(output_dir: Path) -> list[Path]:
    """Flatten all PSDs under output_dir → JPG siblings. Returns list of written paths."""
    written: list[Path] = []
    for psd_path in sorted(output_dir.rglob("*.psd")):
        jpg_path = psd_path.with_suffix(".jpg")
        psd = PSDImage.open(psd_path)
        composite = psd.composite()
        if composite is None:
            continue
        composite.convert("RGB").save(jpg_path, "JPEG", quality=92)
        written.append(jpg_path)
    return written
