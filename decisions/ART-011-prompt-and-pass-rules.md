---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-011: Omni prompt rules and the pass rule (effects, hit, acceptance)

- Date: 2026-12-11
- Accepted by Cayleb (relayed after grading Finger Bearer's attack): attack, skill and ultimate get visible effects, but only the character's own moves from their show (no borrowed moves like a cursed spirit firing a Kamehameha beam); frame wide enough with padding that every effect stays fully on screen; hit is the character recoiling only, with nothing entering the frame.
- Pass rule: a clip passes when the start matches the key, it is clearly the same character, and nothing is cut off at the frame edge. Size and foot drift are reported, not failures. Cayleb's eye is the final grade.
- Supersedes ART-010's 1.1x / 2 px thresholds as acceptance criteria. The ART-010 camera lock in convert stays (it undoes Omni's zoom and replants feet before snapping); its body-size and foot-shift numbers are now report metrics alongside the sheet.
- Enforced by: the Omni route prompt template in pixel-animate-local (effects clause, wide framing, hit clause), and grading from the contact sheet + check JSON (start-key match and edge clipping from the checker; same-character from the reviewer and Cayleb).
