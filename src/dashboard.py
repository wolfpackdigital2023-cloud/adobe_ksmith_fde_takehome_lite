"""
Review dashboard — FastAPI + single server-rendered HTML page.

Endpoints:
  GET  /                  — HTML grid page
  GET  /api/creatives     — list creatives + approval state
  POST /api/approve       — mark approved
  POST /api/reject        — route rejection → rerun stage
  GET  /api/progress      — SSE stream for rerun progress
  GET  /creatives/{path}  — serve deliverable images
"""
from __future__ import annotations
import asyncio
import json
import mimetypes
import os
import queue
import threading
import time
from pathlib import Path
from typing import Any, AsyncGenerator

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse, FileResponse
from pydantic import BaseModel


# ── Request / response models ─────────────────────────────────────────────────

class ApproveRequest(BaseModel):
    creative_id: str  # "{campaign_slug}/{product_slug}/{ratio}"


class RejectRequest(BaseModel):
    creative_id: str
    change_kind: str   # "hero" | "copy" | "ratio"
    details: str = ""
    prompt_amendment: str = ""  # for hero rejections


# ── SSE progress queue (one global queue for simplicity — single-user) ────────

_progress_queue: queue.Queue[str | None] = queue.Queue()


def _emit(msg: str) -> None:
    _progress_queue.put(msg)


# ── App factory ───────────────────────────────────────────────────────────────

def create_app(output_dir: Path, assets_dir: Path) -> FastAPI:
    app = FastAPI(title="Creative Automation Review Dashboard")

    def _find_campaigns() -> list[Path]:
        if not output_dir.exists():
            return []
        return [p for p in output_dir.iterdir() if p.is_dir()]

    def _load_report(campaign_dir: Path) -> dict:
        rp = campaign_dir / "run_report.json"
        if rp.exists():
            with open(rp) as f:
                return json.load(f)
        return {}

    def _save_approval(campaign_dir: Path, approval_state: dict) -> None:
        rp = campaign_dir / "run_report.json"
        if rp.exists():
            with open(rp) as f:
                report = json.load(f)
        else:
            report = {}
        report["approval_state"] = approval_state
        with open(rp, "w") as f:
            json.dump(report, f, indent=2)

    def _list_creatives() -> list[dict]:
        creatives = []
        for campaign_dir in _find_campaigns():
            report = _load_report(campaign_dir)
            approval_state = report.get("approval_state", {})
            for jpg in sorted(campaign_dir.rglob("*.jpg")):
                rel = jpg.relative_to(output_dir)
                parts = rel.parts  # campaign / product / ratio.jpg
                if len(parts) < 3:
                    continue
                ratio = parts[2].replace(".jpg", "")
                # Namespaced by campaign — two different campaigns can have
                # products/ratios that slug to the same name (e.g. both ship
                # an "aquapure-water/1x1"), so campaign must be part of the
                # identity or approve/reject could hit the wrong campaign.
                creative_id = f"{parts[0]}/{parts[1]}/{ratio}"
                creatives.append({
                    "creative_id": creative_id,
                    "campaign": parts[0],
                    "product": parts[1],
                    "ratio": ratio,
                    "image_url": f"/creatives/{rel}",
                    "approval": approval_state.get(creative_id, "pending"),
                })
        return creatives

    def _split_creative_id(creative_id: str) -> tuple[Path, str, str]:
        """campaign/product/ratio -> (campaign_dir, product_slug, ratio_name)."""
        parts = creative_id.split("/")
        if len(parts) != 3:
            raise HTTPException(400, f"Malformed creative_id {creative_id!r}")
        campaign_slug, product_slug, ratio = parts
        campaign_dir = output_dir / campaign_slug
        if not campaign_dir.is_dir():
            raise HTTPException(404, f"Creative {creative_id!r} not found")
        return campaign_dir, product_slug, ratio

    @app.get("/api/creatives")
    def api_creatives():
        return _list_creatives()

    @app.post("/api/approve")
    def api_approve(req: ApproveRequest):
        campaign_dir, _, _ = _split_creative_id(req.creative_id)
        report = _load_report(campaign_dir)
        approval_state = report.get("approval_state", {})
        approval_state[req.creative_id] = "approved"
        _save_approval(campaign_dir, approval_state)
        return {"status": "ok", "creative_id": req.creative_id}

    @app.post("/api/reject")
    def api_reject(req: RejectRequest, background_tasks=None):
        campaign_dir, product_slug, ratio = _split_creative_id(req.creative_id)

        report = _load_report(campaign_dir)
        approval_state = report.get("approval_state", {})
        approval_state[req.creative_id] = "rejected"
        _save_approval(campaign_dir, approval_state)

        # Route rejection to the correct rerun stage, scoped to just this
        # product (and, for ratio-framing rejections, just this one ratio)
        # so other approved creatives in the same campaign aren't touched.
        brief_path = _find_brief(campaign_dir)
        target_ratio = ratio if req.change_kind == "ratio" else None
        threading.Thread(
            target=_rerun,
            args=(campaign_dir, assets_dir, req, brief_path, product_slug, target_ratio),
            daemon=True,
        ).start()
        return {"status": "rerunning", "from_stage": _route(req.change_kind)}

    @app.get("/api/progress")
    async def api_progress():
        async def event_stream() -> AsyncGenerator[str, None]:
            loop = asyncio.get_event_loop()
            while True:
                try:
                    msg = await loop.run_in_executor(None, _progress_queue.get, True, 0.5)
                    if msg is None:
                        yield "data: [done]\n\n"
                        break
                    yield f"data: {msg}\n\n"
                except queue.Empty:
                    yield ": heartbeat\n\n"

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    @app.get("/creatives/{path:path}")
    def serve_creative(path: str):
        full = output_dir / path
        if not full.exists():
            raise HTTPException(404)
        return FileResponse(full)

    @app.get("/", response_class=HTMLResponse)
    def index():
        return HTMLResponse(_HTML)

    return app


# ── Reject routing ─────────────────────────────────────────────────────────────

def _route(change_kind: str) -> str:
    return {
        "hero": "generate",
        "copy": "compose",
        "ratio": "compose",
    }.get(change_kind, "compose")


def _find_brief(campaign_dir: Path) -> Path | None:
    """The exact brief that produced this campaign, snapshotted into the
    campaign's own output dir at run time (see cli._snapshot_brief). Falls
    back to matching briefs/*.yaml by slug for campaigns generated before
    this snapshot existed — but never guesses a brief whose slug doesn't
    match, since that previously caused reruns to silently no-op (every
    product in the wrong brief fails the target_product filter) or, worse,
    regenerate with the wrong campaign's products."""
    snapshot = campaign_dir / "brief.yaml"
    if snapshot.exists():
        return snapshot

    from src.models import load_brief

    briefs_dir = Path(__file__).parent.parent / "briefs"
    for yaml_path in briefs_dir.glob("*.yaml"):
        try:
            b = load_brief(yaml_path)
        except Exception:
            continue
        if b.slug() == campaign_dir.name:
            return yaml_path
    return None


def _rerun(
    campaign_dir: Path,
    assets_dir: Path,
    req: RejectRequest,
    brief_path: Path | None,
    target_product: str,
    target_ratio: str | None,
) -> None:
    from src.pipeline import run_pipeline
    from src.providers import get_provider
    from src.models import load_brief
    import os

    _emit(f"Rerun triggered for {req.creative_id} ({req.change_kind})…")

    if brief_path is None:
        _emit("ERROR: no brief found — cannot rerun")
        _progress_queue.put(None)
        return

    brief = load_brief(brief_path)
    output_dir = campaign_dir.parent

    # Apply prompt amendment for hero rejections
    if req.change_kind == "hero" and req.prompt_amendment:
        brief.campaign_message = f"{brief.campaign_message}. {req.prompt_amendment}"

    provider = get_provider(os.environ.get("PROVIDER", "mock"))
    from_stage = _route(req.change_kind)

    try:
        run_pipeline(
            brief,
            provider,
            output_dir,
            assets_dir,
            from_stage=from_stage,
            force=True,
            progress_cb=_emit,
            target_product=target_product,
            target_ratio=target_ratio,
        )
        _emit(f"Rerun complete for {req.creative_id}")
    except Exception as e:
        _emit(f"ERROR during rerun: {e}")
    finally:
        _progress_queue.put(None)


# ── Single-page HTML ───────────────────────────────────────────────────────────

_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Creative Automation — Review Dashboard</title>
<style>
  *, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: system-ui, sans-serif; background: #0f0f13; color: #e0e0e0; min-height: 100vh; }
  header { display: flex; align-items: center; gap: 16px; padding: 20px 32px;
           border-bottom: 1px solid #2a2a3a; background: #16161f; }
  header h1 { font-size: 1.25rem; font-weight: 600; color: #fff; }
  header .badge { font-size: 0.7rem; background: #2563eb; color: #fff;
                  padding: 2px 8px; border-radius: 999px; }
  #status-bar { padding: 10px 32px; background: #1a1a24; border-bottom: 1px solid #2a2a3a;
                font-size: 0.8rem; color: #888; min-height: 38px; }
  #grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
          gap: 20px; padding: 28px 32px; }
  .card { background: #1a1a24; border: 1px solid #2a2a3a; border-radius: 10px;
          overflow: hidden; transition: border-color .2s; }
  .card:hover { border-color: #4a4a6a; }
  .card img { width: 100%; aspect-ratio: auto; max-height: 200px; object-fit: contain;
              background: #111; display: block; }
  .card-body { padding: 12px 14px; }
  .card-title { font-size: 0.85rem; font-weight: 600; color: #c0c0d0; margin-bottom: 4px; }
  .card-sub { font-size: 0.72rem; color: #666; margin-bottom: 10px; }
  .badge-pill { display: inline-block; font-size: 0.68rem; padding: 2px 8px;
                border-radius: 999px; margin-right: 4px; font-weight: 600; }
  .pending  { background: #333; color: #aaa; }
  .approved { background: #064e3b; color: #34d399; }
  .rejected { background: #450a0a; color: #f87171; }
  .actions { display: flex; gap: 8px; }
  .btn { padding: 6px 14px; font-size: 0.78rem; border: none; border-radius: 6px;
         cursor: pointer; font-weight: 600; transition: opacity .15s; }
  .btn:hover { opacity: .85; }
  .btn-approve { background: #059669; color: #fff; }
  .btn-reject  { background: #dc2626; color: #fff; }
  /* Modal */
  #modal-overlay { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.7);
                   z-index: 100; align-items: center; justify-content: center; }
  #modal-overlay.open { display: flex; }
  #modal { background: #1e1e2e; border: 1px solid #3a3a5a; border-radius: 12px;
           padding: 28px; width: 440px; max-width: 95vw; }
  #modal h2 { font-size: 1rem; margin-bottom: 16px; color: #fff; }
  .form-group { margin-bottom: 14px; }
  .form-group label { display: block; font-size: 0.78rem; color: #aaa; margin-bottom: 6px; }
  .form-group select, .form-group textarea, .form-group input {
    width: 100%; background: #111; border: 1px solid #333; color: #e0e0e0;
    border-radius: 6px; padding: 8px 10px; font-size: 0.82rem; font-family: inherit; }
  .form-group textarea { height: 70px; resize: vertical; }
  .modal-actions { display: flex; gap: 10px; justify-content: flex-end; margin-top: 18px; }
  .btn-cancel { background: #333; color: #ccc; }
  .btn-submit { background: #2563eb; color: #fff; }
  #progress-log { margin: 0 32px 28px; background: #111; border: 1px solid #2a2a3a;
                  border-radius: 8px; padding: 12px 16px; font-size: 0.78rem;
                  font-family: monospace; max-height: 160px; overflow-y: auto;
                  display: none; color: #7dd3fc; }
  #progress-log.visible { display: block; }
</style>
</head>
<body>
<header>
  <h1>Creative Automation</h1>
  <span class="badge">Review Dashboard</span>
</header>
<div id="status-bar">Loading creatives…</div>
<div id="progress-log"></div>
<div id="grid"></div>

<!-- Reject modal -->
<div id="modal-overlay">
  <div id="modal">
    <h2>Reject &amp; Request Change</h2>
    <div class="form-group">
      <label>What needs to change?</label>
      <select id="change-kind">
        <option value="hero">Hero / vibe wrong → regenerate image</option>
        <option value="copy">Copy / layout wrong → recompose</option>
        <option value="ratio">Ratio framing wrong → recompose this ratio</option>
      </select>
    </div>
    <div class="form-group" id="prompt-group">
      <label>Prompt amendment (added to campaign message)</label>
      <input type="text" id="prompt-amendment" placeholder="e.g. more natural lighting, warmer tones">
    </div>
    <div class="form-group">
      <label>Additional details (optional)</label>
      <textarea id="change-details" placeholder="Describe what to fix…"></textarea>
    </div>
    <div class="modal-actions">
      <button class="btn btn-cancel" onclick="closeModal()">Cancel</button>
      <button class="btn btn-submit" onclick="submitReject()">Submit &amp; Rerun</button>
    </div>
  </div>
</div>

<script>
let _currentRejectId = null;

async function loadCreatives() {
  const r = await fetch('/api/creatives');
  const creatives = await r.json();
  const grid = document.getElementById('grid');
  const statusBar = document.getElementById('status-bar');

  const approved = creatives.filter(c => c.approval === 'approved').length;
  const rejected = creatives.filter(c => c.approval === 'rejected').length;
  statusBar.textContent =
    `${creatives.length} creatives · ${approved} approved · ${rejected} rejected · ${creatives.length - approved - rejected} pending`;

  grid.innerHTML = '';
  creatives.forEach(c => {
    const div = document.createElement('div');
    div.className = 'card';
    div.id = `card-${c.creative_id.replace(/\\//g, '-')}`;
    div.innerHTML = `
      <img src="${c.image_url}" alt="${c.creative_id}" loading="lazy">
      <div class="card-body">
        <div class="card-title">${c.product} · ${c.ratio}</div>
        <div class="card-sub">${c.campaign}</div>
        <div class="card-sub">
          <span class="badge-pill ${c.approval}">${c.approval}</span>
        </div>
        <div class="actions">
          <button class="btn btn-approve" onclick="approve('${c.creative_id}')">Approve</button>
          <button class="btn btn-reject"  onclick="openReject('${c.creative_id}')">Reject…</button>
        </div>
      </div>`;
    grid.appendChild(div);
  });
}

async function approve(creativeId) {
  await fetch('/api/approve', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({creative_id: creativeId}),
  });
  loadCreatives();
}

function openReject(creativeId) {
  _currentRejectId = creativeId;
  document.getElementById('modal-overlay').classList.add('open');
  document.getElementById('change-details').value = '';
  document.getElementById('prompt-amendment').value = '';
}

function closeModal() {
  document.getElementById('modal-overlay').classList.remove('open');
  _currentRejectId = null;
}

async function submitReject() {
  const changeKind = document.getElementById('change-kind').value;
  const details = document.getElementById('change-details').value;
  const amendment = document.getElementById('prompt-amendment').value;
  closeModal();

  const log = document.getElementById('progress-log');
  log.classList.add('visible');
  log.textContent = '';

  // Start SSE listener before POST so we don't miss early messages
  const evtSource = new EventSource('/api/progress');
  evtSource.onmessage = (e) => {
    if (e.data === '[done]') { evtSource.close(); loadCreatives(); return; }
    log.textContent += e.data + '\\n';
    log.scrollTop = log.scrollHeight;
  };

  await fetch('/api/reject', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      creative_id: _currentRejectId,
      change_kind: changeKind,
      details: details,
      prompt_amendment: amendment,
    }),
  });
}

// Close modal on overlay click
document.getElementById('modal-overlay').addEventListener('click', (e) => {
  if (e.target === e.currentTarget) closeModal();
});

// Show/hide prompt amendment field based on change kind
document.getElementById('change-kind').addEventListener('change', (e) => {
  document.getElementById('prompt-group').style.display =
    e.target.value === 'hero' ? 'block' : 'none';
});

loadCreatives();
</script>
</body>
</html>
"""
