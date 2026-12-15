---
type: workflow
status: active
updated: 2026-12-14
---
# Movement feel: run, walk, idle, jump

Owner, 2026-12-14: "the movement from the mocap came out too realistic to the point where roblox players would
prefer there own basic running animation ... the running animation and movement feel being the same as those
reference games."

## Rules
1. **Players keep their own Roblox animations** for run, walk, idle, jump, fall and climb. Do not disable
   `Animate`, do not stop its tracks, do not drive these states from code. Write custom poses only during the
   game's own actions (flight, lifting, a landing flex) and clear them once afterwards.
2. **NPCs, units and partners play Roblox's standard R15 set** through an `Animator`:

   | State | Animation id |
   | --- | --- |
   | idle | `507766388` (second idle `507766666`) |
   | walk | `913402848` |
   | run | `913376220` |
   | jump | `507765000` |
   | fall | `507767968` |
   | climb | `507765644` |

   These are Roblox's own animations, the ones every default `Animate` script already loads; nothing to buy or
   upload. They are used under Roblox's terms like any other default character content.
   Anchored NPC parts ignore their joints: after the Animator writes `Motor6D.Transform`, set the part CFrames
   from those transforms yourself.
3. **Signature moves are snappy and exaggerated**, hand-keyed. Do not replace run, walk or idle with motion
   capture or video-derived clips, however smooth they look. Peak joint speed over mean joint speed is a quick
   screen: a move that reads as a "hit" spikes, a realistic one spreads the motion out.

## How it was checked (2026-12-14)
- A line-up of one R15 dummy per candidate set in Studio (standard R15, the classic R6-style set on R15, the
  Oldschool, Rthro, Toy, Cartoony and Ninja bundles), filmed from the side and from behind.
- Compared frame by frame with public gameplay footage of current top games. Steal a Brainrot's run shows deeply
  bent knees, the foot kicked up behind and bent elbows: the standard R15 set. The R6-style and Oldschool sets
  keep legs straight. Footage of two other top games showed the same bent knees.
- Limits: a few creators' recordings; a player with an equipped animation pack looks different; one reference's
  avatar was too small to judge.
- R6-style on R15, if a game ever wants it, is run/walk `12518152696`, idle `12521158637`, jump `12520880485`
  (from `AvatarSettingsAnimationPacksMode.StandardR6`, read in the engine).
