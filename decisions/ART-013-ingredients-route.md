# ART-013: Ingredients route for Omni clips (start and end poses)

- Date: 2026-12-11
- Accepted by Cayleb: switch Omni clips from Frames mode to Ingredients mode. For each move, give the character's start and end poses from its 4x3 sheet as ingredients (padded as in ART-012), and prompt the move going from the first pose to the second, wide locked shot, effects fully on screen.
- Test first: Finger Bearer's attack only, sent side by side with the old Frames clip; switching the rest of the roster waits for Cayleb's look.
- Keeps: ART-011 prompt rules (own-move effects only, hit recoil-only), ART-011 pass rule (start match + clearly same character + nothing cut off; size/foot drift reported), padded `--roomy` prep, slot/ingredient attachment through the pickers the script drives (never a plain upload as a fake frame), timeouts on every command, credit cap as set for the run.
- Enforced by: `flow_omni_video.py --mode ingredients --ingredient <start> --ingredient <end>` with `prep --roomy` ingredient frames, convert with `--start-key` on the start pose, grading from contact sheet + check JSON.
