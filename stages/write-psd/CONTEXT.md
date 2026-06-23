# Workspace: write-psd

**Purpose:** Emit a master PSD per product-per-ratio preserving named layers, openable in GIMP.

**Process:**
1. Take the layer stack from compose.
2. For each layer, convert full-canvas RGBA → numpy; set R/G/B/transparency channels explicitly.
3. Build nested layers with names (background/product/copy/logo); write PSD via pytoshop.

**Known pytoshop traps (handle, do not rediscover):**
- RGBA channel bug — set the transparency channel explicitly; do not trust `color_mode=3` alone for alpha.
- Positioning bug — use full-canvas layers (composite at offset in Pillow first).
- Name-duplication quirk — cosmetic, ignore.

**Good output:** GIMP shows 4 separate named layers.
**Avoid:** a PSD that GIMP flattens to one layer — that means the channel/color-mode setup is wrong.

**Validate (Day-1 checkpoint #1):** open `output/.../1x1.psd` in GIMP, confirm 4 named layers in the Layers panel.
