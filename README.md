# Creative Automation Pipeline

A provider-agnostic Python pipeline that turns a campaign brief (YAML) into localized social ad creatives across three aspect ratios (1:1, 9:16, 16:9), preserves an editable master PSD per creative, and exposes a CLI + a local review dashboard with reject-and-rerun routing.

Built for the Adobe Forward Deployed Creative Technologist take-home. Optimized for clarity and a working, inspectable demo over feature count — every non-obvious decision below is the actual reason something is built the way it is, not boilerplate.

## Quickstart

```bash
python -m venv .venv && source .venv/bin/activate   # or: uv sync
pip install -e .
cp .env.example .env   # PROVIDER=mock needs no keys at all

# Full pipeline, zero credentials required:
python -m src.cli run briefs/example.yaml --provider mock

# Same brief, real GenAI heroes (needs OPENAI_API_KEY in .env):
python -m src.cli run briefs/example.yaml --provider openai

# Review dashboard (approve/reject + live rerun progress):
python -m src.cli dashboard
# -> http://127.0.0.1:8000
```

> `--provider` always wins over `.env`'s `PROVIDER=`. If your `.env` has `PROVIDER=openai` set (so the dashboard's reruns default to live generation), pass `--provider mock` explicitly on the CLI to force the keyless path.

Outputs land in `output/<campaign-slug>/<product-slug>/<ratio>.{jpg,psd}`, plus `output/<campaign-slug>/run_report.json`.

## Example input → output

`briefs/example.yaml` (abridged):
```yaml
campaign: "Summer Refresh 2025"
target_region: "North America"
target_audience: "Health-conscious millennials aged 25–35"
campaign_message: "Stay fresh, stay bold."
products:
  - name: "CitrusBlast Juice"
    description: "Cold-pressed orange and grapefruit juice..."
  - name: "AquaPure Water"
    description: "Premium still mineral water..."
localized_messages:
  - locale: "es-MX"
    message: "Mantente fresco, mantente audaz."
```

Produces:
```
output/summer-refresh-2025/
├── heroes/citrusblast-juice.png, aquapure-water.png      # one hero per product (generate-once)
├── citrusblast-juice/{1x1,9x16,16x9}.{psd,jpg}
├── aquapure-water/{1x1,9x16,16x9}.{psd,jpg}
├── brief.yaml                                            # snapshot of the source brief (see below)
└── run_report.json                                       # counts, timings, cost, compliance, approvals
```

Each `.psd` opens with four independently named, full-canvas layers: `background`, `product`, `copy`, `logo`.

## Pipeline stages

Five independently runnable, resumable stages (`src/pipeline.py` orchestrates; `src/stages/*.py` implement):

| Stage | What it does | CLI |
|---|---|---|
| `generate` | One hero photo per product (largest ratio), reusing cached/local assets before calling the provider | `cli generate <brief>` |
| `compose` + `write_psd` | Builds the 4-layer stack per ratio, writes the master PSD | `cli compose <brief>` |
| `export` | Flattens PSDs (via `psd-tools`) → JPG deliverables — treats the PSD as source of truth | `cli export <output-dir>` |
| `check` | Compliance checks + `run_report.json` | `cli check <brief>` |
| (all of the above) | | `cli run <brief>` |

**Generate-once, composite-many:** one hero per product is generated/reused, then reused across all three ratios. Cheaper, and guarantees cross-ratio brand consistency (the same product photo, not three independently-generated ones that might drift).

**Deterministic text/logo overlay:** GenAI never renders copy. `stages/compose` renders campaign/localized message and logo with Pillow, deterministically, against named template zones (`assets/templates/<ratio>.psd` — itself just translucent-rectangle layers, designer-editable in GIMP). This keeps the one part of the creative that must be exactly correct (the words) fully controllable and out of the model's hands.

**Human edits are sacred:** `compose` refuses to overwrite an existing PSD without `--force`. `export` only ever reads PSDs and flattens them — it never re-renders from the brief — so a human can open a PSD in GIMP, edit a layer, save, and `cli export <dir>` picks up exactly that edit.

**Per-product asset reuse, explicit reuse key:** `assets/products/<product-slug>/` (or a `CONTEXT.md` mapping table inside one folder mapping several brief SKUs to shared brand assets — see `skills/product-asset-resolution.md`) supplies logo, brand font, and either a ready labelled product shot or a blank cutout + master PSD with a "label safezone" layer that gets the brief's product name rendered into it locally. The provider is then called for *only* a background scene — typically the only AI cost per product. No local assets at all → full AI-generated hero, same as the original design.

## Provider abstraction

```python
class ImageProvider(ABC):
    def generate(self, prompt: str, size: tuple[int, int]) -> PIL.Image.Image: ...
```

| Provider | Notes |
|---|---|
| `OpenAIProvider` (`--provider openai`) | Working default, `gpt-image-1`. Live-tested in this repo (see below). |
| `OpenAICompatibleProvider` (`--provider compat`) | Same call shape, reads `OPENAI_BASE_URL` from `.env`. Points at a local model server or another OpenAI-API-compatible vendor by changing URL + key only. |
| `FireflyProvider` (`--provider firefly`) | **Reference implementation only** — documents the real Firefly Services v3 async flow (IMS OAuth → `POST /v3/images/generate-async` → poll → download). Raises `NotImplementedError` on `generate()`; no Adobe enterprise entitlement was available for this PoC. |
| `MockProvider` (`--provider mock`) | Keyless solid-color placeholder stamped with the product name — lets any reviewer run the whole pipeline with zero credentials. |

**Honest boundary:** swap-by-`.env`-key (`OPENAI_BASE_URL` + `OPENAI_API_KEY`) holds fully for any OpenAI-API-compatible backend — including most local model servers (vLLM, LiteLLM, etc.) — with **zero code change**. A genuinely different API shape (e.g. a raw Stable Diffusion server with its own payload format) needs a new ~20-line class implementing the same `ImageProvider` interface — trivial, but not literally zero code. That's the real boundary of "provider is a config concern."

**Live-tested:** the OpenAI path was exercised against the real API during this build (a hero regenerated through the dashboard's reject-routing, ~41s, `gpt-image-1`, real $ spent) — not just code-reviewed. The mock and OpenAI-compatible paths share the same call path and size-mapping logic, so they're exercised by construction whenever OpenAI is.

## PSD / GIMP

- Every layer is written as a **full-canvas RGBA image** (the element is composited at its real offset *in Pillow first*), then handed to `pytoshop` as a full-frame (`top=left=0`) layer. This sidesteps `pytoshop`'s known layer-positioning bugs entirely — there's no offset math for `pytoshop` to get wrong.
- R/G/B **and transparency** channels are set explicitly on every layer (`color_mode=rgb` alone does not carry alpha in `pytoshop` — a known trap).
- Structural validation in this environment (no GIMP binary available in the sandbox this was built in) was done via `psd-tools`, the same stricter reader the `export` stage uses: opening a freshly-written PSD shows exactly 4 named, full-canvas, **visible** pixel layers (`background`, `product`, `copy`, `logo`) — not one flattened layer. The demo video shows this opened directly in GIMP, the harder bar this was designed against.
- `export` reads PSDs with `psd-tools` and calls `.composite()`, which already respects whatever a human did in GIMP (moved/hid/edited a layer) — this is what makes the GIMP round-trip work without any special-casing in `export` itself.

## Review dashboard

FastAPI + one server-rendered HTML page (no build step, no React, no DB — approval state lives in `run_report.json`).

- `GET /api/creatives`, `POST /api/approve`, `POST /api/reject`, `GET /api/progress` (SSE).
- Grid shows every creative across every campaign in `output/`. Each creative's identity is `{campaign-slug}/{product-slug}/{ratio}` — campaign is part of the identity, not guessed, because two campaigns can independently produce a same-named product+ratio (this is exercised in this repo's own `output/` — `summer-refresh-2025` and `stay-fresh-stay-bold` both have AquaPure water products).
- **Reject routing**, scoped to just the rejected creative (not the whole campaign):

  | Reject reason | Reruns from | Scope |
  |---|---|---|
  | Hero / vibe wrong | `generate` | just that product (regenerates its hero + recomposites all 3 of its ratios) |
  | Copy / layout wrong | `compose` | just that product, all 3 ratios |
  | Ratio framing wrong | `compose` | just that product, just that one ratio |

  Each rerun calls the exact same `run_pipeline()` the CLI uses, with `target_product`/`target_ratio` filters — one pipeline, two front-ends, and a rejection never silently regenerates (or burns provider cost on) creatives nobody flagged.
- Each campaign's source brief is snapshotted to `output/<campaign>/brief.yaml` the first time it's run, so a dashboard rerun always finds the *exact* brief that produced that campaign — rather than re-matching by campaign-name slug against whatever currently happens to be sitting in `briefs/` (which silently breaks, with no error, the moment a brief file is renamed, edited, or there's more than one candidate — this was caught and fixed during this build).
- Scope guardrail: single-user, local, file-backed approval state, no auth, no real identity/audit trail. Productionization path is Frame.io's review/approval surface (see below).

## Compliance & reporting

`run_report.json` per campaign: `counts` (reused vs. generated), `timings` per stage, `cost` (estimated, `$0.04`/generated image for `gpt-image-1` standard quality), `compliance` per creative, and `approval_state`.

- **Brand color presence** — samples the deliverable JPG's color palette, checks for a near-match (Euclidean RGB distance) to any of the brief's `brand_colors`.
- **Logo presence** — opens the creative's PSD, finds the layer actually named `logo`, and checks its alpha channel has any non-transparent pixels (`getbbox() is not None`) — a real pixel check, not "did a PSD file get written." This matters in practice: it correctly flags `false` for AquaPure's "Bottle and Carrier System" SKU, which has no matching local asset folder (see `assets/products/aquapure_water/CONTEXT.md`'s deliberately-unmapped entry) and so never gets a logo composited — a real, pre-existing gap that a weaker "file exists" check was silently hiding.
- **Prohibited words** — case-insensitive scan of the brief's campaign message against `prohibited_words`.

## Design decisions worth calling out

- **Element-based compositing, not cover-crop.** Early versions cover-cropped (scale-to-fill + crop overflow) the hero into each ratio's canvas — for narrow/tall product shots this zoomed in 3×+ and sliced off whatever sat near the edges. Fixed by treating product/copy/logo as independent elements, each contain-fit (never cropped) into its own named template zone. See `skills/element-based-compositing.md`.
- **Background removal was tried and reverted.** Chroma-keying the product out of its studio backdrop broke on real assets (dropped label letters as "disconnected islands," erased one element of a multi-product shot). Current behavior places the whole hero, backdrop included, contain-fit. A correct fix needs real segmentation (e.g. `rembg`), not color-distance heuristics — documented as a "don't redo this" note rather than silently left for someone to rediscover.
- **Template zones are code-generated, not hand-authored Smart Objects.** `pytoshop` can't author real Photoshop Smart Objects (no placed/linked content support — it's an unmaintained 2018 layer-only library). A generated template PSD with named, colored zone rectangles is the practical equivalent: still a single source of truth, still editable by a human in GIMP/Photoshop by dragging a rectangle, just not a literal native Smart Object.

## Assumptions & limitations

- **Firefly is a reference implementation, not executed.** No Adobe enterprise Firefly Services entitlement was available for this PoC; `FireflyProvider.generate()` raises `NotImplementedError` by design. The integration shape (IMS OAuth, async generate + poll) is real and documented in the provider's source.
- **Out of scope, by design (per the brief):** auth, multi-user, a real database, websockets beyond the dashboard's SSE stream, and a cloud storage backend — local folders are explicitly permitted; swapping `output/` for S3/Azure Blob is a small abstraction (see productionization below), not a redesign.
- **Single global SSE queue** in the dashboard — fine for one local reviewer at a time, would need a per-session/per-client queue for concurrent reviewers.
- **Cost estimate is an estimate.** `$0.04`/image is `gpt-image-1` standard-quality list pricing at build time; Firefly's pricing model differs and isn't modeled.
- **GIMP itself wasn't installed in the sandbox this was iterated in.** PSD layer structure was validated with `psd-tools` (the same stricter reader `export` uses) rather than an actual GIMP screenshot during development; the demo video is the actual GIMP validation.

## Adobe productionization mapping

| Adobe surface | How this PoC maps to it |
|---|---|
| **Firefly Custom Models** | Swap `MockProvider`/`OpenAIProvider` for a `FireflyProvider` backed by a brand-fine-tuned custom model — same `ImageProvider` interface, zero pipeline changes. |
| **Workflow Builder** | The 5 stages (`generate → compose → write_psd → export → check`) map directly onto Workflow Builder steps, triggered by a brief landing in a watched folder/queue instead of a CLI invocation. |
| **Content Credentials (C2PA)** | Attach provenance metadata at the `export` stage, where the flattened deliverable is finalized — the natural seam, since that's the last point before a file leaves the pipeline. |
| **Frame.io** | Replaces the local dashboard's approve/reject loop with Frame.io's review/approval surface, gaining real identity, comments, and an audit trail the current file-backed `approval_state` doesn't have. |
| **App Builder** | Hosts the FastAPI app (`src/dashboard.py`) as an App Builder extension/runtime instead of a local `uvicorn` process, for multi-user access. |
| **Cloud storage** | `output/<campaign>/...` is a local-folder convention everywhere in this codebase; swapping it for S3/Azure Blob is a small storage-abstraction layer behind the same paths, not a pipeline redesign. |

## Acceptance criteria

- [x] `python -m src.cli run briefs/example.yaml --provider mock` produces organized outputs keyless.
- [x] Same run with `--provider openai` produces real heroes (live-tested).
- [x] ≥2 products, 3 ratios each, campaign message visible, localized locale included in the brief.
- [x] Master PSD per creative: 4 named, full-canvas, visible layers (validated via `psd-tools`; GIMP-validated in the demo video).
- [x] Edit a PSD in GIMP → `cli export` → flattened output reflects the edit (export reads the PSD as source of truth via `psd-tools .composite()`, which respects layer edits/visibility).
- [x] Dashboard grid shows all creatives across all campaigns; approve/reject works; reject routes to the correct stage, scoped to the rejected creative, and reruns with live SSE progress.
- [x] Compliance flags brand color / logo (real pixel check) / prohibited words; `run_report.json` written with metrics + cost + approvals.
- [x] Provider swaps via `.env` or `--provider` with no code change (mock ↔ openai ↔ compat).
- [x] This README: run instructions, example I/O, design decisions, assumptions/limitations, Adobe productionization mapping.
