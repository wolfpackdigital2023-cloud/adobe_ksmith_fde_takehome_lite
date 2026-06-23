# Skill: element-based-compositing

**Loaded by:** `stages/compose`

How to place product, copy, and logo as independent elements instead of
force-cropping a single hero image into each aspect ratio.

## Principle
Build each creative the way a human designer would: as separate elements,
each scaled and anchored on its own terms, not as one photo blindly
cover-cropped to fill the canvas. A hero asset can be any aspect ratio —
a tall narrow packshot, a wide lifestyle shot — and must never be
destructively cropped just to fill a 1:1/9:16/16:9 frame.

## The bug this fixes
Cover-cropping (scale to fill target, crop the overflow) zooms in by
whatever factor the *most mismatched* dimension demands. A 330×1089
product shot forced to cover a 1080×1080 canvas scales ~3.3× and then
crops away everything but a sliver — cutting off label text, caps,
whatever sits near the edges. No amount of crop-anchoring fixes this; the
fix is to stop cropping the product at all.

## Template zones (assets/templates/<ratio>.psd)
One template PSD per ratio is the single source of truth for layout —
see skill `psd-layering.md` for the full-canvas-layer trick used to build
it. Three named layers, each a translucent rectangle marking a safe area:
- `product_zone` — where the product must end up, fully visible.
- `copy_zone` — where campaign/localized copy (+ scrim) renders.
- `logo_zone` — where the brand mark renders.

`src/stages/template.py` reads each zone's tight bbox (alpha-channel
`getbbox()`, pasted at the layer's real offset so a GIMP re-save with
cropped layer bounds still resolves correctly) and falls back to
`default_zones()` per-zone if a layer is missing or the template doesn't
exist yet (self-bootstraps on first compose run). A human can open the
template in GIMP/Photoshop and drag a rectangle to redefine a zone —
pytoshop can't author real Smart Objects, so this is the practical
equivalent: a designer-editable layout contract, read back at compose
time, not hardcoded margins in Python.

## Per-element placement
- **product** — `_render_product_layer`: contain-fit (scale by
  `min(zone_w/hw, zone_h/hh)`, never crop), centred in `product_zone`. The
  whole hero image (including its own studio backdrop rectangle) is placed
  as-is — see "Background removal: tried, reverted" below for why it isn't
  cut out. `default_zones()` makes `product_zone` span nearly the full
  canvas and deliberately overlap `copy_zone` — the product is meant to be
  the largest element on screen; copy composites on top of its lower
  portion.
- **copy** — `_render_copy_layer`: wrap to `copy_zone` width, shrink font
  in a loop until the wrapped block fits `copy_zone` height. Copy must
  never overflow or get clipped — shrink, don't crop. Font comes from
  `branding.brand_font(size, font_path)`, where `font_path` is this
  product's own `branding/fonts/*.ttf` (see skill
  `product-asset-resolution.md`) — falls back to a system font only when
  the product has no asset folder/font, never a network fetch.
- **logo** — `_render_logo_layer`: thumbnail to fit inside `logo_zone`,
  anchored top-right within that zone. The image is whatever the caller
  resolved via `branding.load_product_assets()` for this specific product
  (its `logos/*.png`) — resolved per product, not once globally for the
  whole brief, since different SKUs/brands in one brief can carry
  different logos.
- **background** — `_render_background_layer(source, ..., blur=...)`: if
  `build_layer_stack` was given a real `background_image` (an AI-generated
  scene with no product/text in it, from `stages/generate` — see skill
  `product-asset-resolution.md`), show it crisp (`blur=False`) — it's
  designed content. Otherwise derive an atmosphere fill from the hero
  itself: a blurred, darkened `_cover_crop` (`blur=True`). Either way this
  is never the product's own framing.

## Background removal: tried, reverted (don't redo this)
Cutting the product out from its studio backdrop (corner-sampled
chroma-key, optionally pruning disconnected blobs to drop a GenAI model's
baked-in headline text) was implemented and tested against all 4 products
in the AquaPure brief. It broke on real assets:
- Label letters whose background colour is close to the sampled backdrop
  colour got treated as disconnected islands and dropped (broke "DESK
  EDITION" and "STILL MINERAL WATER" labels).
- A multi-element shot (tote bag + separate bottle) only has one blob
  reachable from a single seed point — the other product was erased.
- Even chroma-key alone (no connected-component pruning) leaves a visible
  rectangular tint where the studio backdrop isn't perfectly uniform.
Current behaviour: place the whole hero, backdrop rectangle included, via
contain-fit. If background removal is wanted later, it needs real
segmentation (e.g. rembg/onnxruntime), not colour-distance heuristics.

## Validation
`python -m src.cli compose briefs/example.yaml` then open a PSD in GIMP:
product fully visible at every ratio, copy never clipped, logo clear of
the product. Open `assets/templates/1x1.psd` to see the zone rectangles
directly.
