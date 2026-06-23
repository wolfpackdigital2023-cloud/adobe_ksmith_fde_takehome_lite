# Workspace: check

**Purpose:** Compliance checks + run report.

**Process:**
1. Brand color presence (sample output palette), logo presence (composited-layer + pixel check), prohibited-words scan against the campaign message.
2. Write `run_report.json`: reused vs generated counts, timings, est. cost per image + total, compliance flags, approval state.

**Good output:** a report a reviewer can read to see what happened, what it cost, and what flagged.
**Avoid:** silent failures — every flag is recorded.

**Validate:** `python -m src.cli check output/<campaign>/` and inspect `run_report.json`.
