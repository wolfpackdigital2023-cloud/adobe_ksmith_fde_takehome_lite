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

## 9. PRD acceptance-criteria audit (full pass against PRD §10)
- **Found:** `dashboard.py`'s `creative_id` was `{product_slug}/{ratio}` — no campaign component. With multiple campaigns coexisting in `output/` (already true in this repo: `summer-refresh-2025`, `stay-fresh-stay-bold`), `/api/approve` and `/api/reject` scanned *all* campaigns and matched on the first `product/ratio` hit, so a click could silently target the wrong campaign.
  **Why it matters:** approval state is the dashboard's whole job; a misattributed approve/reject is a correctness bug, not cosmetic.
- **Decision:** namespaced `creative_id` to `{campaign_slug}/{product_slug}/{ratio}`; `_list_creatives`/`api_approve`/`api_reject` now resolve the campaign directly from the id instead of scanning every campaign's files looking for a string match.
  **Why:** removes the ambiguity at the source rather than special-casing collision detection.

## 10. Reject routing wasn't actually scoped (PRD §5 "core intellectual content")
- **Found:** every reject — regardless of `change_kind` — called `run_pipeline(..., force=True)` with no product/ratio filter, so a "ratio framing wrong" rejection on one creative recomposited and re-exported **every** product and ratio in the campaign, and a "hero wrong" rejection regenerated **every** product's hero. PRD §5 explicitly calls for "re-enter at compose for that one ratio only."
  **Why it matters:** this would silently re-flatten/overwrite other reviewers' already-approved creatives on every single reject, and burn provider cost on products nobody flagged.
- **Decision:** added `target_product`/`target_ratio` filters threaded through `run_pipeline` → the generate loop (`stage_generate(..., only_slugs=...)`) and the compose/write_psd loop. Dashboard reject now passes the rejected creative's own product slug always, and its ratio only when `change_kind == "ratio"`.
  **Why:** matches the PRD's stated scope exactly: hero/copy rejections affect one product (all its ratios, since the hero/copy text is shared across ratios); ratio rejections affect one product *and* one ratio.
- **Verified live:** rejected `test-product-a/1x1` with `change_kind=ratio` — only that PSD's mtime changed, `test-product-a/9x16.psd` and `test-product-b/*` untouched. Rejected `test-product-b/1x1` with `change_kind=hero` — regenerated `test-product-b`'s hero (real OpenAI call, since dashboard inherits `.env`'s `PROVIDER=openai`) and recomposited all 3 of its ratios; `test-product-a` untouched throughout.

## 11. Reject reruns could silently load the wrong brief
- **Found:** while testing #10, a scoped rerun completed with no error but wrote nothing. Root cause: `_find_brief(campaign_slug)` matched by re-loading every YAML in `briefs/` and comparing `brief.slug()` to the campaign dir name; when nothing matched (brief generated from a path outside `briefs/`, or renamed/edited since), it fell back to "first yaml in `briefs/`" — a *different* brief entirely. `run_pipeline` then filtered every product in that wrong brief against `target_product` and matched none, so the rerun "succeeded" having silently done nothing.
  **Why it matters:** worse than crashing — a reviewer sees "rerun complete" with no visible failure, and (in a closer slug-collision case) it could just as easily have regenerated the *wrong campaign's* creatives instead of doing nothing.
- **Decision:** `cli.py` now snapshots the exact source brief to `output/<campaign>/brief.yaml` the first time a campaign is run (`_snapshot_brief`, called from `cmd_run`/`cmd_generate`/`cmd_compose`). `dashboard._find_brief` reads that snapshot first; the old slug-matching glob over `briefs/` is now only a fallback for campaigns that predate this fix, and it no longer guesses a brief whose slug doesn't match — it returns `None` (which `_rerun` reports as a clear error) rather than substituting an unrelated brief.
  **Why:** makes "which brief produced this campaign" an exact lookup instead of a fragile slug-matching guess that depends on `briefs/`'s contents staying frozen forever.

## 12. `logo_present` compliance flag was a file-existence check, not a pixel check
- **Found:** `_check_logo_presence` just checked `psd_path.exists()` — true for every creative this pipeline ever writes, regardless of whether the logo layer actually has any non-transparent pixels in it. PRD §7 calls for "logo presence (asserted via composited layer + pixel check)."
  **Why it matters:** it was masking a real, pre-existing gap rather than reporting it.
- **Decision:** rewrote the check to open the PSD via `psd-tools`, find the layer actually named `logo`, composite it, and check `alpha.getbbox() is not None`.
  **Why:** an actual content check, not a proxy for one.
- **Found (as a direct result of the fix):** AquaPure's "Bottle and Carrier System" SKU now correctly flags `logo_present: false` across all 3 ratios — it has no matching entry in `assets/products/aquapure_water/CONTEXT.md`'s mapping table (see §8, left deliberately unmapped), so no logo ever gets composited for it. The old check couldn't see this because a PSD still got written either way.
  **Why it matters / decision:** left as a documented, surfaced limitation (called out in the new README) rather than papered over — it's a real consequence of the deliberate "don't fake-map the carrier shot" choice in §8, not a new bug to chase down.

## 13. README.md was the wrong document
- **Found:** `README.md` at repo root was the ICM-bundle routing guide for Claude Code (layers, routing table, refinement-loop instructions) — not the PRD-required deliverable (run instructions, example I/O, design decisions, assumptions/limitations, Adobe productionization mapping). GitHub renders `README.md` on the repo's front page, so this is what a grader would see first.
  **Why it matters:** PRD §10 explicitly lists this README content as an acceptance-criteria line item.
- **Decision (confirmed with user):** moved the ICM routing-guide content verbatim to `AGENTS.md`; wrote a new `README.md` from scratch covering quickstart, example I/O, the 5 stages, provider abstraction + honest boundary, PSD/GIMP validation approach, dashboard reject-routing table, compliance/reporting, the non-obvious design decisions (including #2–#12 above), assumptions/limitations, the Adobe productionization mapping (Custom Models, Workflow Builder, Content Credentials, Frame.io, App Builder, cloud storage), and a final acceptance-criteria checklist.
  **Why:** nothing in `CLAUDE.md` or the skills referenced `README.md` by path, so the move was safe — and the deliverable doc needed to actually be the thing GitHub shows.

## 14. Live verification, not just code review
- **Decision:** ran the full mock-provider pipeline end-to-end from clean (`cli run briefs/example.yaml --provider mock`), inspected the resulting PSDs with `psd-tools` to confirm exactly 4 named, full-canvas, **visible** layers (`background`/`product`/`copy`/`logo`) — caught early that one *stale* test PSD in `output/` had 3 layers marked invisible and a smart-object-kind "product" layer, but a **freshly written** PSD from current `write_psd.py` was correct (4 visible pixel layers); the stale file was leftover from earlier manual GIMP-round-trip testing, not a regression.
- **Decision:** with user consent, exercised the real OpenAI provider live (not just read the code) via the dashboard's hero-reject path — `gpt-image-1`, ~41s, real product photo returned with the deterministic Pillow campaign-message overlay correctly composited on top.
  **Why:** PRD's grading reality line ("demonstrates a clear understanding of the code") cuts against trusting code review alone for the riskiest integration points (PSD/GIMP compatibility, live provider calls, dashboard rerun correctness) — each was actually run and the output actually inspected.

## 15. Git / public repo
- **Decision:** the working directory had never been a git repo. Initialized it, excluded `*:Zone.Identifier` (WSL/NTFS download-metadata junk files) and `.claude/settings.local.json` (local Claude Code permission config, not project content) via `.gitignore`, committed, and pushed to the pre-existing public remote `wolfpackdigital2023-cloud/adobe_ksmith_fde_takehome_lite` (confirmed `gh repo view` showed `visibility: PUBLIC` both before and after push).
  **Why:** PRD §10's first line item is "Repo is public" — this was simply not done yet.
