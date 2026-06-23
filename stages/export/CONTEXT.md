# Workspace: export

**Purpose:** Flatten PSDs to JPG/PNG deliverables. This is the human round-trip stage.

**Process:**
1. Read each PSD via psd-tools.
2. Flatten to the deliverable image; write to `output/<campaign>/<product>/<ratio>.jpg`.
3. Treat the PSD as source of truth — a human may have edited it in GIMP.

**Critical rule — human edits are sacred:** `export` reads from existing PSDs, not the brief. The `run` command must refuse to overwrite an existing PSD without `--force`.

**Good output:** edits made in GIMP appear in the flattened deliverable.
**Avoid:** regenerating or recomposing here — export only flattens.

**Validate (Day-1 checkpoint #2):** edit a PSD in GIMP (move logo / recolor headline), save, run `python -m src.cli export output/<campaign>/`, confirm the JPG reflects the edit.
