# Snipe for Anime Pixel

- Page / link: not published yet (no upload, no spend; owner word required)
- Plan: ~/Work/projects/snipe-for-anime-pixel/GAME-PLAN.md (v3, Signature Dodges; v2 Contest Snipe superseded)
- Genre and pacing targets: Snipe-style ranged collector. New player: first shot <60s (Snipe measured), first paid gun 63.3s (sim). Area gates are Range-gated (Range 25 and 750, plan section 3); the sim's training seconds are below. P2/P3 playtests prove real pacing.
- Core player (rule of one): a ranged collector (the Snipe audience) who likes a skill shot. Reference game Snipe For Animals; player type: collector who wants a visible chase; why: numbers go up + rare reveals; our one core mechanic: Signature Dodges (read the move, shoot the recovery for a CLEAN SHOT); the one emotion that brings them back: "one more shot at that Legendary".
- Who actually joins ("people also joined" + chat answers, date) vs. who we designed for: unknown, not launched.
- Art workflow that works (references, anchors, tools): voxel MODEL-001 from a real Pinterest character sheet (voxel_forge.py -> voxel_check exit-3 gates); quality bar Ember Warden + Glowcap; UI chrome pixel-esque, text Geist Mono. Upload target ResonanceGames 1073208210 only.
- Discord: not set up for this game yet (owner).
- Gameplay video (file, date recorded, upload status, review status): none yet.
- Shipped (date, what): nothing. P0 (preset + state + sim) is the first phase.
- Numbers (date, CTR, bounce, D1, CCU, spend): no live numbers. P0 sim numbers below (2026-12-12).
- Lessons (what failed, why, fix): the first sim pass used the previous area's income to price the next gun, which made the mid ladder look 6x slower than it is; afford time is now measured at the area where the gun is the next purchase. A fixed 4-slot pen mis-modeled the mid/endgame, where pen upgrades are a core sink; pen slots now scale by stage (4/8/12) as an OURS assumption.
- Open items / next update: P1 voxel pilot (3 models + Studio import proof), then P2 loop.

## Owner sign-offs

- 2026-12-12, forms: a unit is CHARACTER x FORM - the base form at low rarity and evolved forms at higher rarities, applied across the whole cast (owner's words in GAME-PLAN section 17). The Monarch Sung Jinwoo model is the evolved Secret form; the baseline is his early hunter look.
- 2026-12-12, in session: area names (Farmstead -> Hidden Village -> Sun Coast), the wave-1 epithet audit, and the signature dodge-move audit were approved as presented. The approved move table (own-show moves only; second moves come from the same character's kit):
| Character | Signature dodge | Kind |
| Nami | Mirage Tempo | blink + haze |
| Tony Tony Chopper | Guard Point | block |
| Roronoa Zoro | Shishi Sonson | dash slice |
| Sanji | Sky Walk | air dash |
| Rukia Kuchiki | Sode no Shirayuki | ice block |
| Gon Freecss | Zetsu | vanish/blink |
| Tanjiro Kamado | Water Wheel | spin dash |
| Monkey D. Luffy | Gear Second | steam burst dash |
| Edward Elric | Alchemy wall (clap) | block |
| Ichigo Kurosaki | Shunpo | flash-step blink |
| Izuku Midoriya | Full Cowling | dash |
| Satoru Gojo | Infinity (2nd move: Blue) | block / warp |



## Sheet generation rules (owner, 2026-12-12)

- Sheets are drawn in VOXEL style - visible cubic voxels, flat-shaded blocky render - never hand-drawn anime style. owner: "have chatgpt generate the character sheets with the characters in voxel style, no reason to make it hand drawn style like that".
- Attach the base Roblox R6 character beside the character pin: the image tool takes one reference, so the pin and the R6 base are composited side by side into one image (refs/characters/<name>/ref-composite-r6.png; R6 source refs/characters/nami/r6-base.png from Creator Store R6 Rig 9983142905). owner: "attach a reference picture of the base 3d roblox r6 character to chatgpt when initially generating the character voxel sheet".
- The generated sheet packs the three views tightly: split into views by non-background column runs and re-lay them with 48 px white gutters before voxel_forge cut, or cut reports "found 1 views".

## Pilot models, voxel style (2026-12-12, all voxel_check pass)

| Model | Studs / height | Tris | Silhouette IoU | Fingerprint |
| Nami | 6 / 96 | 1,250 | 0.960 | 5537b5692ef06198 |
| Nami | 6 / 128 | 1,634 | 0.972 | 0a723f98d074d7ff |
| Ichigo Kurosaki | 6 / 96 | 1,190 | 0.964 | dbaa5a3654863d0e |
| Sung Jinwoo (Secret titan) | 18 / 96 | 1,104 | 0.960 | d3a06e4d769f4459 |

- Cold look-grade on the Nami build: 4/10 FAIL. The silhouette matches (0.96) but the FACE is not readable at this voxel size (tiny centred eyes, flat mouth, no brows), the legs fuse in the side view and the hands are mitten blobs. Three sheet iterations (hand-drawn, big-face, voxel) all failed on the face, so the sheet route is at its limit: the next route is the documented edits file (voxel_forge edit: paint bigger eyes/brows/mouth on the face voxels) at height 128, not another sheet.
- Ichigo and Jinwoo sheets passed independent review; their builds passed the gates but have no cold look-grade yet.
- Face fix, two edit rounds at height 128 (29-op edits.json, reproducible), both cold-graded 6/10 FAIL: at ~20 voxels wide the face has too few voxels for iris + highlight + brow + mouth detail.
- Course change tested: height 192 carve with redesigned eyes (8x9, 6x6 tan iris, 2x2 highlight, 8-voxel brows). voxel_check PASS (2,148 tris, IoU 0.961, fingerprint 70353ef4e41908b8) but the cold grade was FACE 5/10 FAIL, overall 6/10: eyes now read as a face but are undersized with washed-out iris, brows are partly hidden by the fringe, the mouth is a thin line, and the taller carve adds horizontal banding on arms, legs and torso. More voxels did not fix likeness, so the face route is CLOSED after three edit rounds (6, 6, 5). Pilot Nami stays the height-128 round-2 build (art/3d/nami-face-edit); h192 is kept as evidence only. The only untried premises are a different head proportion (bigger head = more face voxels at the same budget, but it departs from the sheet) or a face decal; neither runs without the owner's word.
- Studio import proof (2026-12-12, headless on :99, research/studio-import-proof.md): the importer settings that give the right size are Scale Unit = Meter (the Stud default is wrong by the 25:7 ratio), Scale Factor 1, World Forward = Front, World Up = Top, Import Only as a Model ON, Upload to Roblox OFF (the importer defaults it ON - always uncheck), Add to Workspace ON, Set Pivot to Scene Origin ON. Nami imports at 3.66 x 6.00 x 1.83 studs with 1,634 polygons; SungJinwoo at 12.00 x 18.00 x 7.31 studs with 1,104 polygons, a single MeshPart and no glow part. Both face -Z, so the default edit camera sees their back. Polygon counts match the offline FBX exactly.
- Pilot look grades (2026-12-12, cold): Ichigo overall 7/10, face 5/10, usable as-is, side depth fine. Sung Jinwoo h96 overall 4/10, face 2/10, not usable (slab silhouette, no visible eyes, merged legs). Jinwoo h192 rebuild: voxel_check PASS, 2,684 tris, IoU 0.962, fingerprint 2c2ac5ff972bf670, glow eyes as a separate part; cold grade FACE 4/10, overall 5/10 FAIL (oversized flat eyes, laminated hair, slab from the side, heavy banding). Two carve attempts on the titan (h96 4/10, h192 5/10) fail the bar, so that lane stops. The Secret titan is wave-2 content, not launch scope (owner wave-1 scope 2026-12-12 = 12 base + 9 evolved); when it is needed the next route is a dedicated titan-proportioned sheet, not more edits on this one.
- owner(2026-12-12) wave-1 scope: 12 base forms + 9 evolved forms (21 models); evolved forms go in the earliest launch area holding their rarity (Rare Farmstead, Epic Hidden Village, Legendary Sun Coast), so areas hold 5 / 7 / 9 units. owner(2026-12-12) unit names: "create a custom name for those too, dont include there real name ever, so no deku or gon" - original custom display names everywhere, no real anime names in visible text, art stays real, ids and real names stay in data.
- owner(2026-12-12) voxel method upgrade: bigger R6-like heads, sheet regeneration allowed where needed, whole cast re-forged after a one-model proof he has seen. Failure classes found by the cold grades: hair covering the face, dot or block eyes, smudged mouths, mitten hands, side girth and slab silhouettes, horizontal colour banding, stray skin patches and speckle. Work in flight: docs/voxel-audit.md (measurements per model), scripts/voxel_batch.py (one command from sheet to checked, rendered, contact-sheeted model, with a sheet pre-check and parallel jobs), a new Nami sheet with R6 proportions.
- Voxel audit (2026-12-12, docs/voxel-audit.md, 10 models measured): torso depth/width 0.84-1.00 in 10/10 and legs above 1.0 in 9/10 (the owner's girth complaint, systemic); palette near-duplicates in 8/10; banding of 6+ changes in 6/10; no distinct brow row in 5/10; hair or hat over 40% of the head front in 4/10; hair over an eye in Sanji and the h96 Jinwoo. R6 anchors: torso 2 wide by 1 deep (0.5), legs and arms 1 by 1, head 2 by 1. New caps: torso 0.6, legs 1.0, arms 1.0, head 0.9; hair at most 40% of the head front and none over the eyes; eye at least 5% of the height wide and 4 tall with distinct brow and mouth rows.
- Voxel method, three blind-judge rounds on the Nami proof (2026-12-12): v1 5/10 (old model 7/10), v4 96 voxels 5/10 and 128 voxels 6/10 (old model 6/10). All gates pass; the judge still fails the head and hair volume (a smooth helmet instead of layered hair to the shoulders and back), the flat side profile with no neck or chin, face artefacts, ragged hands and stray voxels. The sheet-carve route (front silhouette times side silhouette plus automated passes) has plateaued, so that route is CLOSED after three loops. Course change: the code-built voxel method from the Leonix workflow (research/leonix-method.md: plan artifact, black-silhouette test, many small blocks along curves, 60/30/10 with one glow colour, one rebuildable script, four-angle self-judge loop, blind judge under 8 loops back). Proofs running on Chopper Monster Point and on Nami; owner said "absolutely dont buy his skill, we can 100% reverse engineer it" - public method only, no purchase.
- P2 gate PASS (2026-12-12, research/p2-playtest.md run 3, headless on :99): Funnel_FirstShotSeconds 11.39 s and 11.61 s on two clean runs (a third run at 101.8 s was debug-inflated and excluded). HUD present at spawn with no race errors, first target is Slot 1's Tideline Thief, reveal banner precedes the caught banner, penning and the 60 s sell rule verified, respawn rescue and respawn-on-plot verified, no game-code errors. Open item from the run: the Slot 1 mesh centre sits 3 studs south of its pivot, so aiming at the slot misses; the game must place targets by bounding-box centre.
- World props kits 1-3 (2026-12-12, art/3d/props, 976 triangles for all eight): lane segment, slot plinth, plot pad, spawn ring, pen rails (7 and 8 studs), pen post, pen pad rim with nest. Pitch 4 voxels per stud, Farmstead palette, one accent. PROPS.md carries sizes and placement.
- owner(2026-12-12) three.js: "i was saying use 3js assets. this is by no means pivoting to a web game" - three.js is for assets (preview, grading, possibly authoring); the game stays on Roblox. Viewer built at tools/voxel-viewer (full grading set in about 0.9 s against about 20 s in Blender; palette-exact colours with baked voxel AO, no idle frames).
- Proof model (2026-12-12, art/3d/nami-r6, new R6 Nami sheet, height 96): every gate passes (32.9 s end to end, 1,160 tris, IoU 0.935, head 0.3125) but the blind judge scored it 5/10 against the old h128 model's 7/10, and the owner said "new model is bertter but still super sloppy". Loop-back list: dark line across the face, small uneven eyes, no clear brows, bare forehead, oversized hand blocks, body slab-thin under a deep head, banded and speckled surface, jagged hair. Fixes in flight, rebuilt at 96 and 128.
- owner(2026-12-12) hands: "eww no fingers like that on models, gotta keep the roblox hands" - solid Roblox block hands, no fingers or grooves; the look pass fills the hand box solid whatever the sheet shows, and the gate is hands_blocked.
- Zoro and Sanji final face pass (old method, to be superseded by the re-forge): both voxel_check PASS. Zoro 1,538 tris, IoU 0.939, fingerprint 0557f03ac2137249; Sanji 1,308 tris, IoU 0.942, fingerprint a4dbd8870a44ea2b.
- Side depth, cold-confirmed 2026-12-12: the grader reads torso, abdomen, arms and skirt as too deep front-to-back against the sheet profile. Owner's standing note is to gauge this in game first, then trim with an edits carve if needed.
- owner look note 2026-12-12: voxel characters look solid but may be too wide from the SIDE (girthy). No action until they are in the game; then check the depth against the side view and trim with an edits carve if needed.

## P1 tooling picks (2026-12-12, owner-graded)

- Blender connection: official Blender Lab MCP (projects.blender.org/lab/blender_mcp, GPL-3). Installed user-level: add-on extension "mcp" in Blender + `blender-mcp` stdio server via `uv tool`, wired into the OpenCode config as MCP server "blender". Live round-trip proven on 2026-12-12 (get_objects_summary against a running Blender 5.3, server on localhost:9876).
- git-lfs 3.8.1 installed user-level (~/.local/bin, sha256 e72cf723a4a660438862282e8aecf3885fc8123e88bfcad534cf6b941a354b75); the game repo tracks *.blend/*.fbx/*.glb/*.gltf/*.vox through it.
- Voxel Lite (extensions.blender.org, GPL-3) installed as a TRIAL hand-fix front-end for props; smoke test passes on Blender 5.3 (enabled headless). It does not replace voxel_forge for characters.
- Dodge shape locked (owner, 2026-12-12): baked pose action in Blender + code-driven travel in Roblox (BindToSimulation Transform offsets + TweenService), so 12+ signature dodges ship without bespoke root-motion clips.
- Pilot models built 2026-12-12 (all voxel_check pass, 6 studs / 18-stud titan, height 96): Nami 0f5823090fbe8042 (1,440 tris, IoU 0.908), Ichigo dac9202a7e6dc2c9 (1,750, 0.958), Sung Jinwoo 21abfaa8034ce178 (1,978, 0.946). Cold look-grade FAILED all three (5/10, 6/10, 4/10): faces unreadable (eyes merge into bars), side views too thin, colours muddy, Jinwoo's glow eyes and tattered silhouette lost. Diagnosis: the sheet draws a small head on a full body, so the face gets too few voxels - a generation-method fix (chibi-ish proportions with a big clear face + edits for what the hull can't see), not a per-model patch. Next experiment: regenerate one sheet with enlarged head proportions at height 96 vs 128 and compare.
- Pipeline proof on this machine (merged voxel branch, Blender 5.3): Glowcap fingerprint cba34a075321fa67 (1,190 tris, IoU 0.973) and Ember Warden 2264a199e57409d4 (804 tris, IoU 0.919), both voxel_check exit-3 passes.
- Open: FBX export divergence (forge uses FBX_SCALE_ALL; Roblox prescribes FBX Unit Scale) until the Studio scale/facing round-trip. Roblox's Studio importer changed its metre-to-stud ratio on 2026-06-16 (20:1 -> 25:7), so the round-trip proof blocks the roster batch.
- Research records: ~/Work/projects/snipe-for-anime-pixel/research/{motion,3d-design,game-design}.md (option tables with licenses and URLs).

## P0 sim (2026-12-12, OURS-PROPOSAL, sim decides)

Script + report: ~/Work/projects/snipe-for-anime-pixel/scripts/sim_economy.py ; sim-report.json (final), sim-report-run1/2.json (earlier runs kept as evidence).
Benchmark: python3 scripts/sim_economy.py --check (exit 1 when a target misses). Seed 20261212, 100k trials per cell.

Model decisions (OURS):
- One die: 6 faces = 3 junk, 2 size-up, 1 material-up; N dice + luck rerolls the lowest die once per luck point.
- CLEAN SHOT bumps the stat that gains more, capped by the gun's max (plan section 4).
- Attempt time 3.0s (aim + shoot + 1s rechamber) + 0.5s average dodge read.
- Idle gap 1.5s between dodge cycles.
- Pen slots by stage: Farmstead 4, Hidden Village 8, Sun Coast 12 (pen upgrades bought).
- Range needed to reach a rarity: Common 0, Rare 25, Epic 100, Legendary 500, Mythic 2500, Secret 10000.
- Reading player: reaction delay after the move ends, uniform 0..read_max per rarity (0.5/0.9/1.0/1.1/1.2 for Rare..Secret).
- Stage bands: guns 1-2 Farmstead, 3-4 Hidden Village, 5-7 Sun Coast.

Gun ladder (price, dice, stage pen income $/s, seconds to afford at that stage):
| Gun | Price | Dice | Stage | Pen $/s | To afford |
| Practice Scope | free | 1 | Farmstead | 150.8 | - |
| Bandit Scope | $2K | 2 | Farmstead | 181.0 | 11s |
| Hunter Scope | $25K | 2 (+luck) | Hidden Village | 1,384.7 | 18s |
| Talon Scope | $300K | 3 | Hidden Village | 1,486.5 | 202s |
| Bushwhacker | $1.5M | 3 (+luck) | Sun Coast | 28,651.5 | 52s |
| Ridgeback | $20M | 4 | Sun Coast | 30,386.4 | 658s |
| Summit Scope | $250M | 5 (+luck) | Sun Coast | 47,087.5 | 5,309s (later-wave gun, outside the launch target) |

Price curve: ratios 12.5x, 12x, 5x, 13.3x, 12.5x; geometric growth 10.46x per tier. Published rule: each scope costs roughly 10x the last (ratios 12.5, 12, 5, 13.3, 12.5 - the Bushwhacker +luck sidegrade is the 5x step); the exact price is on the shop sign.

First paid gun: 63.3s with the FTUE training-first path (50s of dummy shots to Range 25, then sniping); 199.7s if the player never trains (upper bound). Snipe's measured first buy is 0:50 (caption), so the model matches the reference pace.

Dodge table (cycle = tell + move + recovery + 1.5s idle):
| Rarity | Tell | Move | Recovery | Cycle | Blind: clean / whiff | Reading: clean / whiff |
| Common | - | - | - | - | no dodge | no dodge |
| Rare | 0.5 | 0.9 | 1.0 | 3.9 | 25.6% / 23.1% | 100% / 0% |
| Epic | 0.45 | 0.8 | 0.8 | 3.55 | 22.5% / 22.5% | 88.9% / 0% |
| Legendary | 0.4 | 1.0 | 0.7 | 3.6 | 19.4% / 27.8% | 70% / 0% |
| Mythic | 0.35 | 1.1 | 0.6 | 3.55 | 16.9% / 31.0% | 54.5% / 0% |
| Secret | 0.3 | 1.2 | 0.5 | 3.5 | 14.3% / 34.3% | 41.7% / 0% |

CLEAN SHOT value at the Hunter Scope: +45.2% egg value on average (min across rarities).

Training: Range 25 = 50s free dummy / 5s +10 dummy; Range 750 = 1,500s free / 150s +10 dummy (first +10 dummy price $5K, OURS).

Targets (--check passes as of 2026-12-12):
| Target | Value |
| first paid gun <= 120s | 63.3s |
| launch gun gap <= 900s | 658.2s (Ridgeback) |
| Range 25 <= 240s | 5s (paid dummy) |
| Range 750 <= 600s | 150s (paid dummy) |
| reading CLEAN rate Rare >= 80% | 100% |
| reading CLEAN rate Epic >= 65% | 88.9% |
| reading CLEAN rate Legendary >= 50% | 70% |
| reading CLEAN rate Mythic >= 35% | 54.5% |
| reading CLEAN rate Secret >= 30% | 41.7% |
| blind whiff on Legendary <= 30% | 27.8% |
| CLEAN value gain >= 10% | 45.2% |

Still open (later phases decide): the 45.2% CLEAN value may be too hot for balance (P3 playtest band); Summit Scope's 88 min is a later-wave number; real player catch rates replace the 3s attempt model at P2.
