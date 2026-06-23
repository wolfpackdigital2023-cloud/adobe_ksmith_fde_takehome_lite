# CLAUDE.md — Creative Automation Pipeline

**Project:** Creative Automation Pipeline — Adobe FDCT take-home. Owner: Kyle Smith / Wolfpack Digital.
**What it is:** A provider-agnostic Python pipeline that turns a campaign brief into localized social ad creatives across 3 aspect ratios, preserves editable master PSDs, and exposes a CLI + review dashboard.

Read this file first. Then read only the `CONTEXT.md` for the workspace the task belongs to. Do not read every workspace — route.

## Routing Table

| If the task is about… | Go to workspace | Read |
|---|---|---|
| Hero image generation, providers, reuse logic, local-model swap | `stages/generate/` | `CONTEXT.md` + skills `provider-interface.md`, `product-asset-resolution.md` |
| Layer stack, ratio crops, text/logo overlay, template zones | `stages/compose/` | `CONTEXT.md` + skills `element-based-compositing.md`, `psd-layering.md`, `product-asset-resolution.md` |
| Master PSD writing, pytoshop quirks, GIMP validation | `stages/write-psd/` | `CONTEXT.md` + skill `psd-layering.md` |
| Flattening PSD → deliverables, human round-trip re-export | `stages/export/` | `CONTEXT.md` |
| Compliance checks, run report, cost/metrics | `stages/check/` | `CONTEXT.md` |
| Dashboard grid, approve/reject, reject routing, SSE | `dashboard/` | `CONTEXT.md` + skill `dashboard-review.md` |
| Overall requirements, acceptance criteria, scope | (root) | `PRD.md` |

## Naming Conventions

- Stages live in `src/`: `pipeline.py` (orchestrator) calls per-stage functions named `stage_generate`, `stage_compose`, `stage_write_psd`, `stage_export`, `stage_check`.
- Providers in `src/providers/`, one file per provider, all implement `ImageProvider`.
- Outputs: `output/<campaign>/<product>/<ratio>.{jpg|png}`; PSDs: `output/<campaign>/<product>/<ratio>.psd`.
- Briefs in `briefs/`. Each product's real assets live in its own folder, `assets/products/<exact-product-slug>/` (logo, brand font, master PSD + blank cutout) — see skill `product-asset-resolution.md`; folder name must equal the slug exactly. Layout zone templates (editable in GIMP/Photoshop) in `assets/templates/<ratio>.psd`, auto-created from defaults on first compose run if missing.

## Refinement Loop (how Kyle uses this on Day 2)

To refine one part of the demo, point Claude Code at the matching workspace by name (e.g. "refine `stages/compose` — the 9:16 crop cuts the bottle"). Claude reads only that `CONTEXT.md` + skill, changes only that stage, and re-runs that stage's CLI subcommand to validate. Stages are independent, so a change to one does not force a full rebuild.
