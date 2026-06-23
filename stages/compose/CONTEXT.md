# Workspace: compose

**Purpose:** Turn a hero into a named layer stack at 3 aspect ratios, placing each element (product, copy, logo) independently via template zones instead of cropping the hero to fill the canvas.

**Process:**
1. For each ratio (1:1, 9:16, 16:9), load `product_zone`/`copy_zone`/`logo_zone` from `assets/templates/<ratio>.psd` (auto-created from defaults if missing) — see skill `element-based-compositing.md`.
2. Build 4 full-canvas RGBA layers: `background` (blurred decorative extension of the hero), `product` (the hero, contain-fit and centred inside `product_zone` — never cropped), `copy` (campaign/localized message, wrapped + shrunk to fit `copy_zone`, with contrast scrim), `logo` (brand mark, fit to `logo_zone`).
3. Render copy + logo deterministically in Pillow — never via GenAI.
4. Hand the layer stack to write-psd; also available to export for flattening.

**Good output:** product fully visible at every ratio (never cropped), legible copy that never overflows its zone, logo not colliding with product.
**Avoid:** cover-cropping the product to fill the canvas — that's what caused copy/label text to get cut off on mismatched-aspect heroes. Place each element via its own zone instead. See skills `element-based-compositing.md` and `psd-layering.md` (the latter for the full-canvas-layer pytoshop trick).

**Validate:** `python -m src.cli compose briefs/example.yaml` then open a PSD in GIMP. Also open `assets/templates/1x1.psd` to see/edit the zone rectangles.
