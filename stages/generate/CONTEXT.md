# Workspace: generate

**Purpose:** Produce one product image + background per product. Reuse real per-product assets if present; generate via the configured provider only for whatever's missing — typically just the background.

**Process:**
1. Load + validate brief (pydantic). For each product, compute the slug: `_product_slug(product.name)`.
2. Check for a cached hero (+ background) from a prior run — fastest path, `reused`.
3. Else look for `assets/products/<exact-slug>/` (folder name must equal the slug exactly — see skill `product-asset-resolution.md`). If found, render the label into its blank+master-PSD-safezone locally (free, deterministic) and call the provider **once for a background scene only**.
4. Else fall back to the original flat-file reuse (`assets/products/<slug>.*`), then to generating the whole hero photo via the provider — unchanged from before per-product folders existed.
5. Cache hero (and background, if generated) to the output asset store; record `reused`/`generated` for the report.

**Provider rule:** provider is chosen by `.env`/`--provider`, never by editing code. See skill `provider-interface.md`.

**Good output:** one product image per product, consistent enough to place in compose's `product_zone` at all 3 ratios; a background generated only when no real one exists locally.
**Avoid:** generating per-ratio (wastes cost, breaks consistency); putting product or text in the *background* GenAI prompt (it's meant to be empty backdrop only); putting text in any GenAI prompt at all (copy/labels are rendered later, deterministically).

**Validate:** `python -m src.cli generate briefs/example.yaml --provider mock` then `--provider openai`. To exercise the asset-folder path, put a folder at `assets/products/<slug-of-a-brief-product>/` per skill `product-asset-resolution.md` and confirm `output/<campaign>/heroes/<slug>.png` is the locally-rendered label, not a placeholder.
