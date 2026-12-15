---
type: reference
status: active
updated: 2026-12-14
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

## Worth a look later
- [S4US/Roqer](https://github.com/S4US/Roqer) (AGPL-3.0): tests with several players at once, which we lack. Study the method; keep its code out of this repo.
- [MadStudioRoblox/ProfileStore](https://github.com/MadStudioRoblox/ProfileStore) (Apache-2.0): proven save library. Untitled Anime Card Game uses it; new games should too, instead of writing save code.

## Unverified or not usable
- [isaiahagi/roblox-ai](https://github.com/isaiahagi/roblox-ai) sound effects: called CC0, but no clip names its source. Use Kenney's CC0 packs or Roblox's library until one does.
- image-to-3dlab/AssetFurnace: no such repository.
- [blendi-remade/prompt2rig](https://github.com/blendi-remade/prompt2rig) (Apache-2.0 code): runs on GVHMR, whose licence is non-commercial, so its motion cannot ship.
