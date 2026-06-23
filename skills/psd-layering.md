# Skill: psd-layering

**Loaded by:** `stages/compose`, `stages/write-psd`

How to build editable master PSDs that open with named layers in GIMP (the stricter reader — if it works in GIMP it works in Photoshop).

## Principle
Build each layer as a **full-canvas RGBA image** in Pillow (element composited at its offset), then hand full-frame layers to pytoshop. This sidesteps pytoshop's positioning/anchor bugs entirely.

## Layers (per creative)
1. `background` — hero, full bleed
2. `product` — optional cutout (skip if hero already contains the product)
3. `copy` — campaign/localized message, wrapped, with a contrast scrim for legibility
4. `logo` — brand mark, transparent

## pytoshop write recipe
- Convert each full-canvas RGBA → numpy `uint8`.
- Set channels explicitly: red, green, blue, **transparency**. Do NOT rely on `color_mode=3` to carry alpha (known bug).
- Use `nested_layers.Image(name=...)` per layer; `nested_layers_to_psd(layers, color_mode=rgb)`; write to disk.
- pytoshop is unmaintained (last release 2018) — pin it, and keep the layer construction simple.

## Read-back (export stage, psd-tools)
- psd-tools reads PSDs (including GIMP-saved) and composites/flattens reliably. Use it for `export`, not pytoshop.

## Validation gates
- **#1:** generated PSD opens in GIMP showing 4 separate named layers (not flattened).
- **#2:** a GIMP-saved PSD round-trips through the psd-tools `export` reader.
