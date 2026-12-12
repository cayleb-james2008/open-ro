---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-012: padded framing, edge-touch reruns, parallel generations

- Date: 2026-12-11
- Accepted by Cayleb (relayed update to the overnight cast run): place each start key small and centered low on a much larger padded canvas before upload so attack, skill and ultimate effects have room, plus prompt for a wide locked shot; flag any clip where non-background pixels touch the frame edge, and rerun only those. Speed: as many Flow generations in parallel as Flow allows, one seed per move, reseed only a move that breaks the framing or prompt rules (ART-011). Timeout every command; report a stall instead of waiting.
- Enforced by: `pixel_from_video.py prep --roomy` (small, low, centred; `roomy` recorded in prep.json; convert reads the same offset/scale), `edgeTouch` in every check JSON (frames within 2 px of the canvas edge), the prompt rules in ART-011, and `OPENRO_FLOW_NO_LOCK=1` for parallel Flow runs (separate tab and project per clip; the Start/End slot proof per clip is unchanged).
