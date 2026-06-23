"""
Stage: write-psd

Emits a master PSD per product-per-ratio from the named layer stack.
Each layer must be a full-canvas RGBA image (composited at offset in Pillow)
handed to pytoshop as a full-frame layer — sidesteps pytoshop's positioning bugs.

pytoshop traps handled:
- Alpha channel bug: set transparency channel (-1) explicitly; color_mode=rgb
  alone does not carry alpha.
- Positioning bug: layers are always full-canvas (top=left=0).
"""
from __future__ import annotations
from pathlib import Path

import numpy as np
from PIL import Image

import pytoshop
from pytoshop import layers as psd_layers
from pytoshop import image_data as psd_image_data
from pytoshop.enums import ColorMode


def write_psd(layer_stack: dict[str, Image.Image], out_path: Path) -> None:
    """Write a 4-layer PSD that opens with named layers in GIMP.

    layer_stack: ordered dict, keys are background / product / copy / logo.
    Each value is a full-canvas RGBA PIL image (all same W×H).
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)

    sample = next(iter(layer_stack.values()))
    width, height = sample.size

    psd = pytoshop.PsdFile(num_channels=3, height=height, width=width)
    psd.color_mode = ColorMode.rgb

    # pytoshop stores layers bottom→top in the list; reverse so background
    # (first in ordered dict) ends up at the bottom of the layer panel.
    records: list[psd_layers.LayerRecord] = []
    for name, img in reversed(list(layer_stack.items())):
        arr = np.array(img.convert("RGBA"), dtype=np.uint8)
        r_ch, g_ch, b_ch, a_ch = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]

        record = psd_layers.LayerRecord(
            top=0, left=0, bottom=height, right=width,
            name=name,
            channels={
                -1: psd_layers.ChannelImageData(image=a_ch),  # transparency — must be explicit
                 0: psd_layers.ChannelImageData(image=r_ch),
                 1: psd_layers.ChannelImageData(image=g_ch),
                 2: psd_layers.ChannelImageData(image=b_ch),
            },
        )
        records.append(record)

    psd.layer_and_mask_info.layer_info.layer_records = records

    # PSD spec requires a merged/flattened composite in image_data.
    # Build it by alpha-compositing layer_stack top-to-bottom.
    composite = Image.new("RGB", (width, height), (128, 128, 128))
    for img in layer_stack.values():
        composite = Image.alpha_composite(composite.convert("RGBA"), img).convert("RGB")
    comp_arr = np.array(composite, dtype=np.uint8)
    img_channels = np.stack([comp_arr[:, :, 0], comp_arr[:, :, 1], comp_arr[:, :, 2]], axis=0)
    psd.image_data = psd_image_data.ImageData(channels=img_channels)

    with open(out_path, "wb") as f:
        psd.write(f)
