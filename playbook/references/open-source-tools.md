---
type: reference
status: active
updated: 2026-12-15
---
# Open-source swaps

What was found when searching for something better than what we built ([rule](../workflows/27-source-intake.md)). Licences, stars and dates were read on GitHub on 14 Dec 2026. Only rows under Adopted were installed or run.

## Adopted
| What | Why |
|---|---|
| Rojo, git and coding agents with Studio's own MCP | Already how the games are built. |
| [isaiahagi/roblox-ai](https://github.com/isaiahagi/roblox-ai) (MIT) `game-refs/` and `visual-refs/` | Screenshots of popular games' screens to judge UI against. Look only: the art belongs to those games. Its search server was not installed. |
| The code checks Anime Pixel X already runs (StyLua, selene, luau-lsp) | Seal an Anime and Fly do not run them yet. |

| [EL4CTEO/rbx-studio-mcp](https://github.com/EL4CTEO/rbx-studio-mcp) (MIT) | Six-frame contact sheet in one call, memory and draw counts from the running game, device sizes, real input. Ours is a patched build (`scripts/rbx_studio_mcp.py`): the routes that let other code start agents or call tools are removed, and it holds no cloud key. |
| [opencv/opencv-python](https://github.com/opencv/opencv-python) (`opencv-python-headless`, Apache-2.0 / MIT wrapper, 5.5k stars, active 2026-11) | Dense Farneback optical flow (`cv2.calcOpticalFlowFarneback`) for `scripts/bar_check.py` motion trajectory & snap parity, installed isolated in scratch `bar-venv` with a zero-dependency `scipy` dense Lucas-Kanade + Wang-SSIM fallback in CI. |
| [yuzhang-zhong/roblox-style-video](https://github.com/yuzhang-zhong/roblox-style-video) (MIT, 25 stars, pushed 2026-12-15) | Adapted into `tiktok-content-machine` & `scripts/tiktok_machine.py`: positive-only Roblox R6/R15 trait locking (`2x2x1` torso, flush `1x2x1` limbs, `1x2x1` beveled block hands, `1.2x1.2x1.2` rounded barrel head, flat 2D face decals, glossy `SmoothPlastic`, zero negative tokens in positive prompts) + 9:16 safe-zone rules. Standalone comedy focus lacks real-game Studio gameplay cuts, centered game-logo outro, and OpenMotion polish, so we adapt its trait lock rather than replacing our pipeline. |
| [laSenu/roblox-in-this-town](https://github.com/laSenu/roblox-in-this-town) (MIT, 279 stars, pushed 2026-11-20) | Audited locally (`in-this-town-audit/`) and integrated into `tiktok_machine.py` & `tiktok-content-machine/SKILL.md`: full `45–60s` (`1.4–2.6s` rapid cuts) 11-beat narrative architecture (`Rule -> Mechanics -> Proof A/B -> Exception/Loophole -> Trouble @35% -> Escalation -> Idea @64% -> Twist @74% -> Punch -> Logo Wrap-Up`), readable subject by `1.5s` (best frame 0), `-14` to `-16 LUFS`, bed ducked `8–12 dB`, and bold center-pop captions with zero boxy header/footer banners. |
| [CocajolaOffical/town-story-engine](https://github.com/CocajolaOffical/town-story-engine) (MIT, 190 stars, pushed 2026-11-27) | Audited, installed isolated in scratch `town-story-venv`, and proved end-to-end (`make_video.py demo` rendered 3D Roblox R6 avatars + catalog clothes + spring bounce + `school_front`/`school_hall` + Edge TTS + Pocketsphinx + Fredoka word captions in `2m32s` on Blender 5.3.0 EEVEE with `0 problem(s)`). Adopted as default Stage-1 `--previz-engine town-story-engine` in `scripts/tiktok_machine.py` (with `Fredoka-var.ttf` SIL OFL bundled in `assets/fonts/Fredoka-var.ttf`). |
| [limyuzhevic/Vic-engine](https://github.com/limyuzhevic/Vic-engine) (MIT, 0 stars, pushed 2026-12-15) | Audited via GitHub (`bounce/render/renderer.py`, `PUSH_PLAN.md`): MIT fork of `CocajolaOffical/town-story-engine` adding GPU Cycles (`OPTIX`/`CUDA`/`HIP`) -> `BLENDER_EEVEE` auto-detection. Upstream `town-story-engine` already renders on host `Blender 5.3.0 EEVEE` cleanly; keep `Vic-engine`'s `renderer.py` Cycles-GPU selector noted if GPU Cycles is needed later. |
| [swaywm/sway](https://github.com/swaywm/sway) (MIT, 17,621 stars, pushed 2026-12-14), [emersion/grim](https://github.com/emersion/grim) (MIT, 1,003 stars, pushed 2022-03-30), & [python-xlib/python-xlib](https://github.com/python-xlib/python-xlib) (LGPL-2.1, 467 stars, pushed 2023-04-01) | Adopted host-installed packages to drive `scripts/live_play_scout.py`: headless Sway (`WLR_BACKENDS=headless`, private `XDG_RUNTIME_DIR`) + isolated `Xwayland` (`DISPLAY != :0, :99`) + `XTest` (`root.warp_pointer` + `xtest.fake_input`) + `grim -t ppm -` piped into `capped ffmpeg` + PipeWire monitor for 1080p Sober playtest + audio capture without touching desktop `:0` or Studio `:99`. |
| [hildlabs/openrig-studio](https://github.com/hildlabs/openrig-studio) (MIT, 33 stars, pushed 2026-12-12) | Scouted & verified (`node v26.14.0`, `57/57` tests PASS in `497ms`) for Workflow 28 rig animation tooling (`Part0 * C0 * T * C1^-1` solver, foot-locking, grounding, `.rbxmx` `KeyframeSequence` + Luau builder, Studio MCP bridge) — R6/R15 rigs only (still rejected for TikTok short-story video). |
| [phongdaot/MocapAnything](https://github.com/phongdaot/MocapAnything) (MIT code & `MoCapAnythingV2-weights`) | Scouted for non-human dragon/quadruped creature BVH mocap in Workflow 28: instantiates (`38.5M` params in `5.93s`) on forced CPU (`CUDA_VISIBLE_DEVICES="" HIP_VISIBLE_DEVICES=""` to avoid Strix Halo ROCm segfault); requires matching reference `.bvh` skeleton and **replacing non-commercial `briaai/RMBG-1.4`** before any commercial use. |

## Already ours
- Triangle cap, watertight check and ground origin before import: `scripts/voxel_forge_blender.py` refuses a mesh that fails.

## Rejected
| What | Reason |
|---|---|
| [onnestly/roblox-game-factory](https://github.com/onnestly/roblox-game-factory) | No licence, and its library lists copied and decompiled places of other games. Using it risks the account. |
| [paralov/app-bloxbot-ai](https://github.com/paralov/app-bloxbot-ai) (MIT) | A desktop chat app for a person to drive Studio; our agents already do that. |
| [sebattfg/ZeroScript-Free](https://github.com/sebattfg/ZeroScript-Free) (GPL-3.0) | Lets free web chatbots drive Studio; adds nothing over our agents. |
| go7studio/roblox-playtest (MIT, 0 stars) | Covers less than the player panel. |
| RMod | Archived by its author. |
| [Davissss2/MeshForge](https://github.com/Davissss2/MeshForge) | One trial on a tree came out with no leaves, worse than our own build. |
| boshyxd/robloxstudio-mcp (MIT) | Archived. |
| [Lightning-AI/torchmetrics](https://github.com/Lightning-AI/torchmetrics) (Apache-2.0, 2.5k stars), [photosynthesis-team/piq](https://github.com/photosynthesis-team/piq) (Apache-2.0, 1.6k stars), [richzhang/PerceptualSimilarity](https://github.com/richzhang/PerceptualSimilarity) (BSD-2-Clause, 4.3k stars) | Researched 2026-12-15 for `bar_check.py`: PyTorch/VGG weight downloads are heavy for CI; `scipy.ndimage` Wang-SSIM + HSV histogram cosine + `opencv-python-headless` Farneback + cold vision judge rubric covers perceptual & motion parity without large model weights. |
| [akamhy/videohash](https://github.com/akamhy/videohash) (MIT, 389 stars) & [mickaelseznec/flowpy](https://github.com/mickaelseznec/flowpy) (MIT, 20 stars) | Researched 2026-12-15: `videohash` only checks near-duplicate hash equality (not motion curves/UI/sightline), `flowpy` only reads `.flo` files without computing flow. |
| [hildlabs/openrig-studio](https://github.com/hildlabs/openrig-studio) (MIT, 33 stars, pushed 2026-12-12) | Researched 2026-12-15: rejected for vertical TikTok short-story video; adopted under rig motion tooling above for R6/R15 `.rbxmx` export and IK/foot-lock checks. |
| [patch-gg/anymove](https://github.com/patch-gg/anymove) (Apache-2.0) | Researched 2026-12-15 for Workflow 28 creature mocap: two-view orthographic AI video -> DINOv2 reader -> FK GLB pipeline for dragons/quadrupeds, but requires a 12–24 GB NVIDIA CUDA GPU + `fal.ai` key to train per-creature readers (cannot run locally on Linux Strix Halo `gfx1151`). |
| [RedditVideoMakerBot/RedditVideoMakerBot](https://github.com/RedditVideoMakerBot/RedditVideoMakerBot) (MIT, 12k+ stars) & [GabrielLaxy/TikTokAIVideoGenerator](https://github.com/GabrielLaxy/TikTokAIVideoGenerator) (CC0-1.0, 80 stars, pushed 2025-03-04) | Researched 2026-12-15: `RedditVideoMakerBot` only renders Playwright Reddit threads; `TikTokAIVideoGenerator` is stale generic AI slideshows without Roblox R6 consistency, real gameplay cuts, or OpenMotion. |
| [TerzicScript/shorts-flow](https://github.com/TerzicScript/shorts-flow) (No license, 9 stars, pushed 2026-03-19) & [KTS-o7/faceless-gen](https://github.com/KTS-o7/faceless-gen) (No license, 3 stars, pushed 2026-04-15) | Researched 2026-12-15: no open-source license (`NONE`) and generic Reddit/ComfyUI formats lacking Roblox game grounding. |
| [vinegarhq/sober](https://github.com/vinegarhq/sober) (No OSI license / proprietary mixed runtime, 1,321 stars, pushed 2026-11-26) | Researched 2026-12-15 for `scripts/live_play_scout.py`: never vendored or patched; invoked strictly as the user's installed Flatpak runtime (`org.vinegarhq.Sober`) with a pre-flight check refusing launch when a personal Sober session is running. |
| [ValveSoftware/gamescope](https://github.com/ValveSoftware/gamescope) (BSD-2-Clause / multi-license subprojects, 5,285 stars, pushed 2026-12-15) | Researched 2026-12-15 for `scripts/live_play_scout.py`: not installed on host and unnecessary because pre-installed `sway --backend headless` + `grim` already captures 1080p Vulkan/Wayland Sober frames cleanly. |
| [atx/wtype](https://github.com/atx/wtype) (MIT, 575 stars, pushed 2026-10-20) & [ReimuNotMoe/ydotool](https://github.com/ReimuNotMoe/ydotool) (AGPL-3.0, 2,407 stars, pushed 2025-12-22) | Researched 2026-12-15 for `scripts/live_play_scout.py`: `wtype` (`zwp_virtual_keyboard_v1`) events are ignored by Sober under headless Sway+Xwayland (`XTest` via `python-xlib` drives real WASD/mouse input instead); `ydotool` rejected for `AGPL-3.0` + `/dev/uinput` daemon scope. |
| [bibek0k/Roblox-Shorts-Engine](https://github.com/bibek0k/Roblox-Shorts-Engine) (Custom License v4.1 / `NOASSERTION`, 0 stars, pushed 2026-11-30) | Researched 2026-12-15 for `tiktok_machine.py`: rejected because it uses a non-OSI `"Roblox Shorts Engine — Custom License (version 4.1)"` rather than MIT/Apache-2.0, while MIT `CocajolaOffical/town-story-engine` handles 3D Blender avatars, sets, narration, and captions cleanly. |

## Worth a look later
- [S4US/Roqer](https://github.com/S4US/Roqer) (AGPL-3.0): tests with several players at once, which we lack. Study the method; keep its code out of this repo.
- [MadStudioRoblox/ProfileStore](https://github.com/MadStudioRoblox/ProfileStore) (Apache-2.0): proven save library. Untitled Anime Card Game uses it; new games should too, instead of writing save code.

## Unverified or not usable
- [isaiahagi/roblox-ai](https://github.com/isaiahagi/roblox-ai) sound effects: called CC0, but no clip names its source. Use Kenney's CC0 packs or Roblox's library until one does.
- image-to-3dlab/AssetFurnace: no such repository.
- [blendi-remade/prompt2rig](https://github.com/blendi-remade/prompt2rig) (Apache-2.0 code): runs on GVHMR, whose licence is non-commercial, so its motion cannot ship.
