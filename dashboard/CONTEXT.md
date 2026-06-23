# Workspace: dashboard

**Purpose:** Local review UI — preview every creative, approve/reject, route rejections to the correct rerun stage.

**Process:**
1. FastAPI app + one server-rendered HTML page (no build step, no React).
2. Endpoints: `GET /api/creatives`, `POST /api/approve`, `POST /api/reject`, SSE progress stream.
3. Grid previews all creatives. Approval state persists to `run_report.json` (no DB).
4. Reject modal asks *what kind* of change and routes:
   - Hero/vibe wrong → amend prompt, rerun from `generate`.
   - Copy/layout wrong → rerun from `compose`/`export` (or edit PSD in GIMP + re-export).
   - Ratio framing wrong → rerun `compose` for that one ratio.
5. Reruns call the same stage functions as the CLI with a `from_stage` parameter; progress streams to the grid via SSE.

**Good output:** the reject → change → rerun loop visibly updates the grid live.
**Avoid:** auth, multi-user, database, websockets — out of scope. See skill `dashboard-review.md`.

**Validate:** start the app, open the grid, reject a creative, request a change, watch it rerun.
