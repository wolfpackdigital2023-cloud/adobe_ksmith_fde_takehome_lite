# Skill: dashboard-review

**Loaded by:** `dashboard`

The approval loop is the point. Keep the framework thin; spend the effort on reject routing.

## Stack
FastAPI + uvicorn + one server-rendered HTML page. No build step, no React, no DB. Approval state lives in `run_report.json`.

## Endpoints
- `GET /api/creatives` — list creatives + current approval state for the grid.
- `POST /api/approve` — mark a creative approved.
- `POST /api/reject` — body carries the change kind + details; triggers a stage rerun.
- `GET /api/progress` (SSE) — stream rerun progress to update the grid live (mirrors the Brand Variant Engine SSE pattern).

## Reject routing (the core logic)
The reject modal asks **what kind** of change, mapping to a `from_stage`:
| Change kind | Rerun from | Detail captured |
|---|---|---|
| Hero / vibe wrong | `generate` | prompt amendment (free text) |
| Copy / layout wrong | `compose` (or GIMP + `export`) | which element, which direction |
| Ratio framing wrong | `compose` (single ratio) | which ratio |

Reruns call the **same stage functions the CLI uses**, passing `from_stage`. One pipeline, two front-ends.

## Scope guardrail (state in README)
Single-user, local, file-backed approval state. Productionization path = Frame.io review/approval with real identity + audit trail.
