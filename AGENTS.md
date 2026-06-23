# How to use this ICM bundle (read me first, Claude Code)

This is the planning + routing layer for building the Creative Automation Pipeline. It implements the ICM three-layer architecture so the build is modular and each part can be refined independently later.

## Layers
- **Layer 1 — `CLAUDE.md`**: the map. Routing table + naming conventions. Read first, every task.
- **Layer 2 — `stages/*/CONTEXT.md` and `dashboard/CONTEXT.md`**: the rooms. Read only the one for the task at hand.
- **Layer 3 — `skills/*.md`**: the tools. Loaded only by the workspaces that reference them.

## For the initial build
1. Read `PRD.md` (full requirements + acceptance criteria) — it sits at the repo root, not in this bundle.
2. Read `CLAUDE.md` for routing.
3. Build in the order in PRD §9, validating PRD §10 acceptance criteria as you go.
4. The two riskiest gates are the GIMP PSD checks (write-psd §Validate, export §Validate) — do them first.

## For Day-2 refinement (the agentic loop Kyle wants)
To refine one part of the demo, name the workspace: e.g. "refine `stages/compose` — the 9:16 crop cuts the bottle." Claude Code then:
- reads only `stages/compose/CONTEXT.md` + `skills/psd-layering.md`,
- changes only the compose stage,
- re-runs `python -m src.cli compose ...` to validate.

Because stages are independent and resumable, refining one never forces a full rebuild — which is the whole point of routing the work this way.
