# Skill: product-asset-resolution

**Loaded by:** `stages/generate`, `stages/compose`

How a brief's product resolves to real assets vs. AI generation.

## Folder + mapping convention
Each product's assets live in a folder under `assets/products/`, found one
of two ways, checked in this order:
1. **CONTEXT.md mapping file** — `src/stages/branding.py::find_product_mapping`
   scans `assets/products/*/CONTEXT.md` for a pipe-table with a
   `product_slug` column (see `assets/products/aquapure_water/CONTEXT.md`
   for a real example: one folder, two container variants — bottle/can —
   mapped across four differently-named brief SKUs). This is the primary
   path: one folder's assets are usually a brand/container line shared
   across many SKUs that don't share its name, and a brief can have SKUs
   that intentionally aren't mapped (no good local asset — falls through
   to AI, same as case 3 below; document the omission in the CONTEXT.md's
   own "Not mapped" section so it's a deliberate, visible decision).
2. **Exact slug match** — fallback if no mapping entry anywhere: a folder
   literally named `<product-slug>` (slug = `_product_slug(product.name)`,
   hyphens/lowercase/alnum only).
3. Neither → no local assets; `stage_generate` falls back further (flat-file
   reuse, then full AI hero generation).

Inside a resolved folder, found by glob pattern (not fixed filenames):
- `logos/*.png` — the brand mark.
- `branding/fonts/*.ttf` (or `.otf`) — the brand typeface.
- blank product cutout + master PSD (filenames come from the mapping
  table's `blank`/`master_psd` columns when mapped, or `*blank*.png` /
  `*master*.psd` glob when slug-matched) — the master PSD has a layer
  marking where a label may go.
- `*with_label*.png` — a ready, already-labelled product shot (used only
  if there's no blank+master pair, or the master has no usable safezone
  layer). When resolved via a mapping entry, prefer a `with_label` file
  whose name contains the mapping's own `variant` value first (e.g. "can")
  before falling back to the first `*with_label*.png` in the folder —
  don't just glob blindly, a multi-variant folder has more than one and
  alphabetical-first is not necessarily the right one.

## Trap: "safezone" layer-name matching (handle, do not rediscover)
`read_label_safezone` matches by checking `"safezone" in` the layer name
**with all whitespace stripped** — not a plain substring check. Real
master PSDs name this layer inconsistently: the bottle's is `"label
safezone"` (one word, plain substring works) but the can's is `"Label
placement safe zone"` (space between "safe" and "zone" — plain substring
silently fails, found 0% of the time, and the whole product falls through
to the wrong `with_label` fallback with no error). Always normalize
(`"".join(name.lower().split())`) before checking for "safezone".

## Resolution order (`src/stages/generate.py::stage_generate`)
1. Cached hero (+ background, if any) from a prior run — fastest path.
2. Per-product assets found (folder, via either path above) → render the
   label into the blank+safezone locally (`branding.render_label`,
   deterministic, Pillow-only, never via GenAI) **or** use
   `*with_label*.png` as-is if no usable blank+master+safezone. Either
   way, the provider is then called **once, for a background scene only**
   (`_build_background_prompt` — explicitly "no product, no text, no
   people"). This is the common case going forward — typically 90% of the
   AI cost in a run is just this one background call per product.
3. No per-product assets (or missing blank+master+safezone *and*
   with_label) → fall back to the original flat-file reuse
   (`assets/products/<slug>.*`), then to generating the whole hero photo
   via the provider — unchanged from before per-product folders existed.

## Wiring into compose (`src/stages/compose.py::build_layer_stack`)
- `background_image`, when set (case 2 above), is shown crisp — it's
  designed content. When absent (case 3), the background layer falls back
  to a blurred, darkened extension of the hero itself.
- `font_path` selects this product's own brand typeface for the copy layer
  (`branding.brand_font`); falls back to a system font when the product
  has no folder/font, rather than crashing or fetching one from the
  network (see the now-removed Google-Fonts-vendoring approach in git
  history — folder-local fonts replaced it).
- The logo layer is resolved **per product** (`product_assets.logo`), not
  once globally for the whole brief — different SKUs/brands in the same
  brief can carry different logos.

## Report shape (`generate_report`, consumed by `stages/check`)
`{"hero_path": ..., "background_path": <Path, only when case 2 fired>,
"status": "reused"|"generated", "duration_s": ...}`. `status` stays binary
— `"generated"` means at least one provider call happened this run (even
if it was only the background), so `stages/check`'s cost math
(`generated * $0.04`) keeps working unmodified.

## Validation
After editing a CONTEXT.md mapping or adding a folder:
```
python -c "
from pathlib import Path
from src.stages import branding
print(branding.load_product_assets(Path('assets'), '<slug>'))
"
```
Confirm `blank`/`master_psd`/`logo`/`font` are the paths you expect, then
`python -m src.cli run briefs/<brief>.yaml --provider mock --force` and
check the rendered label/container in `output/<campaign>/<slug>/1x1.jpg`
matches the mapping — not a different variant from the same folder.
