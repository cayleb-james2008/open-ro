---
type: decision
status: accepted
updated: 2026-12-11
---

# ART-004: No ChatGPT image generation for animation frames

- Date: 2026-12-11
- Accepted by Cayleb. His words: "I wanted the model to draw each fram through pixel art themselves, no chatgpt image gen". This replaces his Dec 10 default (ChatGPT baseline sheets, then touch-ups).
- Why: he wants a pixel-art model to draw every frame itself, as one motion, rather than separate image-generator drawings stitched together.
- Rules out: ChatGPT 4x3 or 4x4 sheets as the source of animation frames. ChatGPT or other image tools may still make the master still (and Claude never draws real anime characters; see ART-005).
- Enforced by: `pixel-animate-from-chatgpt` (default route at the top), `pixel-animate-local`.
