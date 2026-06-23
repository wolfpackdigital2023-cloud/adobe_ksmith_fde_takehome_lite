# PRD — Creative Automation Pipeline (Adobe FDCT Take-Home)

**Owner:** Kyle Smith / Wolfpack Digital
**Target repo:** `wolfpackdigital2023-cloud/creative-automation-pipeline` (**must be public**)
**Build window:** Day 1 = build to working; Day 2 = refinement + demo prep
**Editor for PSD inspection:** GIMP (not Photoshop)

---

## 1. Purpose & Grading Reality

Build a working proof-of-concept that automates creative asset generation for localized social ad campaigns using GenAI. This is an Adobe Forward Deployed Creative Technologist take-home. The rubric line that governs everything: *"reflects thoughtful design choices and demonstrates a clear understanding of the code."* Optimize for **clarity, defensibility, and a working demo over feature count.** Every non-obvious decision must be justified in the README.

Deliverables required by the brief:
- A public GitHub repo with the pipeline code and a comprehensive README.
- A 2–3 minute demo video of the app running locally.

---

## 2. Scope

### In scope (must ship)
- Campaign brief input (YAML, pydantic-validated): ≥2 products, target region/market, target audience, campaign message, localized message(s).
- Asset reuse: use existing input assets when available; generate only when missing.
- GenAI image generation behind a **swappable provider interface**.
- Three aspect ratios per product: 1:1, 9:16, 16:9.
- Campaign message rendered onto final creatives (English minimum; localized = plus, included).
- Outputs saved to `output/<campaign>/<product>/<ratio>` (JPG/PNG deliverables).
- **Master PSD per creative** preserving named layers (background, product, copy, logo), validated to open with intact layers **in GIMP**.
- **Resumable CLI** with a subcommand per pipeline stage, including re-export from an edited PSD.
- **Review dashboard** (local FastAPI + single HTML page): preview grid, approve/reject, reject → structured change request → rerun from correct stage, live progress via SSE.
- Compliance: brand color presence, logo presence, prohibited-words check.
- Reporting: `run_report.json` with metrics, cost estimate, and approval state.
- README: how to run, example input/output, design decisions, assumptions/limitations, Adobe-platform productionization mapping.

### Explicitly out of scope (state in README)
- Auth, multi-user, real database, websockets beyond SSE.
- Live Firefly execution (no enterprise entitlement — ships as documented reference provider).
- Cloud storage backends (local folder is permitted by the brief; abstraction noted as productionization path).

---

## 3. Provider Abstraction (critical design requirement)

The pipeline must not care who generates pixels. **Provider is a config concern, not a code concern.**

- `ImageProvider` ABC: `generate(prompt: str, size: tuple[int,int]) -> PIL.Image`.
- Providers, selected via `.env` / `--provider`:
  - `OpenAIProvider` — **working default**, uses `gpt-image-1`.
  - `OpenAICompatibleProvider` — reads `OPENAI_BASE_URL`; unlocks local models and other OpenAI-compatible endpoints by changing the base URL + key, **no code change**.
  - `FireflyProvider` — **reference implementation** against Firefly Services v3 async API + IMS OAuth (`/v3/images/generate-async`, status polling). Clearly labeled as not executed in this PoC.
  - `MockProvider` — keyless solid-color placeholder with product name, so reviewers run with zero credentials.
- README must state the honest boundary: swap-by-key holds fully for OpenAI-compatible backends; a truly novel API shape needs a ~20-line provider class implementing the same interface.

---

## 4. Pipeline Stages (must be independently runnable)

The pipeline is five resumable stages. Each is callable from the CLI and (where relevant) the dashboard.

1. **generate** — for each product, reuse cached/input hero if present, else call provider. Generate one hero per product (largest ratio), not one per ratio.
2. **compose** — build the named layer stack (background, product, copy, logo) as full-canvas RGBA layers; crop/pad hero to each ratio; render copy + logo deterministically in Pillow.
3. **write-psd** — emit master PSD per product-per-ratio from the layer stack via pytoshop.
4. **export** — flatten PSDs (read via psd-tools) to JPG/PNG deliverables. **This is the human-round-trip stage:** runs against existing PSDs so a human can edit in GIMP and re-export.
5. **check** — compliance + report.

**Design rules to enforce and document:**
- *Generate-once-composite-many* — cheaper + cross-ratio brand consistency.
- *Deterministic text/logo overlay* — GenAI does not render copy; Pillow does. Keeps the controllable part controllable.
- *Human edits are sacred* — `run` must refuse to overwrite an existing PSD without `--force`. `export` treats the PSD as source of truth, not the brief.
- *Explicit reuse key* — product name → expected asset path/naming convention; documented, not implicit.

---

## 5. Review Dashboard

Thinnest thing that delivers the approval loop. FastAPI + one server-rendered HTML page, no build step, no React.

- Endpoints: `GET /api/creatives`, `POST /api/approve`, `POST /api/reject`, SSE progress stream.
- Grid previews every creative. Approve/reject per creative. Approval state persists to `run_report.json` (no DB).
- **Reject routing (the core intellectual content):** the reject modal asks *what kind* of change, routing to the correct stage:
  - Hero/vibe wrong → amend prompt, re-enter at **generate**.
  - Copy/layout wrong → re-enter at **compose/export** (or "edit the PSD in GIMP + re-export").
  - Ratio-specific framing → re-enter at **compose** for that one ratio only.
- Re-runs call the **same stage functions** the CLI uses, with a `from_stage` parameter.

---

## 6. PSD / GIMP Requirements

pytoshop is old and quirky. Build around known issues:
- Each layer is a **full-canvas RGBA** image (composite element at offset in Pillow first), handed to pytoshop as a full-frame layer — sidesteps positioning bugs.
- Set R/G/B/**transparency** channels explicitly (do not rely on `color_mode=3` alone for alpha).
- **Day-1 checkpoint #1:** generated PSD opens in **GIMP** showing four separate named layers in the Layers panel — not a single flattened layer.
- **Day-1 checkpoint #2:** a GIMP-saved PSD round-trips through the `export` reader (psd-tools) correctly.
- README robustness note: validated against GIMP's stricter PSD parser, so it round-trips in any editor.

---

## 7. Compliance & Reporting

- Brand color presence (sample palette of output), logo presence (asserted via composited layer + pixel check), prohibited-words scan against campaign message.
- `run_report.json`: per-run counts (`reused` vs `generated`), timings, estimated cost per image and total, compliance flags, approval state.

---

## 8. Tech Stack

- Python 3.11+ CLI (argparse), pydantic v2, Pillow, pytoshop (write), psd-tools (read), FastAPI + uvicorn, openai SDK, PyYAML.
- `.env` for keys/provider selection; `.env.example` committed; real `.env` gitignored.

---

## 9. Build Order (front-load risk)

**Day 1:** (1) core + PSD + mock provider → *validate PSD in GIMP* → (2) CLI stages → (3) OpenAI provider → (4) dashboard + reject routing.
**Day 2:** (5) Firefly reference provider → README → polished example brief (2 products, en-US + es-MX) → compliance/report polish → demo rehearsal.

Defer off Day 1 if tight: Firefly provider, README, brief polish. None block a working demo.

---

## 10. Acceptance Criteria (check every item before submission)

- [ ] Repo is **public**.
- [ ] `python -m src.cli run briefs/example.yaml` produces organized outputs keyless via mock provider.
- [ ] Same run with OpenAI provider produces real heroes.
- [ ] ≥2 products, 3 ratios each, campaign message visible, one localized locale rendered.
- [ ] Master PSD per creative opens in **GIMP** with 4 named layers.
- [ ] Edit a PSD in GIMP → `cli export` → flattened output reflects the edit.
- [ ] Dashboard grid shows all creatives; approve/reject works; reject routes to correct stage and reruns with live progress.
- [ ] Compliance flags brand color / logo / prohibited words; `run_report.json` written with metrics + cost + approvals.
- [ ] Provider swaps via `.env` (OpenAI ↔ OpenAI-compatible/local) with no code change.
- [ ] README covers run, example I/O, design decisions, assumptions/limitations, Adobe productionization (Custom Models, Workflow Builder, Content Credentials, Frame.io, App Builder, cloud storage abstraction).
