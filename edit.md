# Session Decision Log

## 1. Root-cause investigation
- **Found:** the "copy cropped at top in 1:1" bug traced to `compose.py`'s cover-crop — scaling a hero to *cover* a mismatched-aspect canvas and cropping the overflow. For narrow/tall product shots this zoomed in 3×+ and sliced off whatever sat near the edges (a baked-in headline, label text).
- **Why it matters:** this made clear the fix had to be architectural (stop cropping the product), not a tuning tweak.

## 2. Template-zone system (`stages/compose`)
- **Decision:** generate `assets/templates/<ratio>.psd` via code rather than require hand-authored Photoshop Smart Objects.
  **Why:** `pytoshop` (this project's PSD writer) can't create real Smart Objects — it's an unmaintained, layer-only library. A code-generated template with named zone rectangles is the practical equivalent: still designer-editable in GIMP/Photoshop, still a single source of truth, just not a literal native Smart Object.
- **Decision:** `product_zone`, `copy_zone`, `logo_zone` read back via alpha-channel bbox, with per-zone fallback to defaults if a layer is missing/renamed.
  **Why:** resilient to a human editing the template (GIMP can crop a layer's bounds on save) and to partial corruption.

## 3. Element-based compositing (replaces cover-crop)
- **Decision:** treat product, copy, and logo as independent elements, each contain-fit (never cropped) into its own zone, instead of cover-cropping one hero image.
  **Why:** this is the actual fix for the original bug — no scale factor can destructively crop content that's never cropped in the first place.
- **Decision:** `product_zone` enlarged to span nearly the full canvas, deliberately overlapping `copy_zone`.
  **Why:** explicit user direction — "the product should always be the largest element on screen."
- **Decision:** background layer is a blurred/darkened extension of the hero, used only for atmosphere — never the source of the product's own framing.
  **Why:** keeps a designed look behind a contain-fit product without ever cropping the product itself.

## 4. Background removal — attempted, reverted
- **Tried:** corner-sampled chroma-key, then chroma-key + connected-component pruning (to also drop a baked-in duplicate headline).
- **Found:** broke real assets — label letters near the backdrop's color got dropped as "disconnected islands" (desk-edition, still-mineral-water), and a multi-element shot (bag + bottle) only keeps one blob, erasing the other (carrier-system). Even chroma-key alone left a visible rectangular tint.
- **Decision (user):** revert entirely — just fit the whole hero as-is, no background removal.
  **Why:** the artifacts were worse than the problem being solved; a correct fix needs real segmentation (rembg/onnxruntime), not color-distance heuristics. Documented as a "tried, reverted — don't redo this" note in the skill so it isn't rediscovered.

## 5. Brand fidelity
- **Decision:** copy renders in the brand's actual specified typeface (Saira SemiBold, per the brand guide), not a generic system font.
- **Decision:** logo sourced from real brand assets, not invented.
  **Why:** explicit instruction — "Only use imagery and fonts from those treatments."

## 6. Pipeline orchestration fix
- **Decision:** fixed `pipeline.py` building the copy message as `campaign_message + "\n" + localized_messages[0].message`, which duplicated identical text for the English locale.
  **Why:** caught while testing the zone changes — visibly redundant text in the same ad. Confirmed with the user before fixing since it was outside the original ask's scope.

## 7. Per-product asset architecture (after assets/products/ was reorganized)
- **Decision:** `stage_generate` now checks per-product assets first, uses whatever exists, and calls AI only for what's missing — usually just the background.
  **Why:** explicit instruction once the new folder layout (logo, branding fonts, blank cutout + master PSD per product) existed.
- **Decision:** "exact slug match only" for folder-name resolution (no fuzzy brand-prefix matching).
  **Why:** explicit choice when asked, even knowing it meant the existing `aquapure_water` folder wouldn't match any of the 4 brief SKUs by name alone.
- **Decision:** when both a ready `*_with_label.png` and a `*_blank.png` + master-PSD-safezone exist, always render our own label into the blank rather than use the pre-baked one.
  **Why:** explicit choice — gives correct per-SKU label text and avoids the baked-tagline duplication problem at the source.

## 8. CONTEXT.md mapping file
- **Decision:** added `assets/products/aquapure_water/CONTEXT.md` as an explicit slug→variant mapping table, checked *before* exact-slug-folder matching.
  **Why:** corrected the exact-slug limitation above — one folder's assets (a brand/container line) needed to serve four differently-named SKUs.
- **Decision:** mapped "750ml Glass Bottle" → bottle, "Desk Edition" → can, "Still Mineral Water" → can; left "Bottle and Carrier System" explicitly unmapped (documented, falls back to AI).
  **Why:** explicit choices when asked — the carrier system is a multi-item shot neither single-container asset represents honestly.
- **Bug found and fixed:** the can master PSD names its safezone layer `"Label placement safe zone"` (space splitting "safe"/"zone") while the bottle's is `"label safezone"` — a plain substring check only matched the bottle, so both can-mapped SKUs were silently rendering the wrong (bottle) `with_label` fallback. Fixed by normalizing whitespace before the match, and made the `with_label` fallback variant-aware so it can't pick a mismatched container again.
  **Why:** caught by actually rendering and visually inspecting output rather than trusting the resolution logic in isolation — both can SKUs showed the bottle photo until this was found.

All of this is also captured in `skills/element-based-compositing.md` and `skills/product-asset-resolution.md` (with the safezone-naming trap called out explicitly as "handle, do not rediscover"), and routed from `CLAUDE.md` and the relevant `stages/*/CONTEXT.md` files.
