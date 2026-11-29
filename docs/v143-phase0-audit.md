# OpenRO v1.43.0 — Phase 0 Empirical Capability Audit (2026-11-28)

Evidence-only. All probes were read-only from /home/cayleb. No secrets were read (env var names only). No external service received private data.

## 3D engine / GPU
- lspci: AMD Strix Halo, Radeon 8060S Graphics (rev c1).
- VRAM: /sys/class/drm/card1/device/mem_info_vram_total = 68719476736 bytes (64 GiB unified).
- ROCm: ROCk module loaded, runtime 1.18, agent AMD RYZEN AI MAX+ 395 w/ Radeon 8060S.
- PyTorch: torch 2.13.0+cu130, torch.cuda.is_available() == False (CUDA wheel, cannot drive AMD GPU). vulkaninfo not installed; clinfo empty.
- System Python 3.14: no trimesh/diffusers/transformers/huggingface_hub/rembg/numpy/PIL/cv2/open3d/pytorch3d. Blender 5.2.2 LTS at /usr/bin/blender (bundled Python has numpy/bpy).
- HF cache: only stabilityai/TripoSR and facebook/dino-vitb16 — the already-rejected 2024 CPU TripoSR path.
- Credentials: env has only NVIDIA_NIM_API_KEY and BIFROST_API_KEY (names only). No HF/Tripo/Meshy/Rodin key.
- Chrome CDP 127.0.0.1:9222: Chrome 155, tabs are Gemini/YouTube/Open-Kal/MetaMask — no logged-in 3D service.
- Work/AGENTS.md: external-provider integrations disabled unless owner explicitly authorizes route + data.

Verdict: No local ROCm-PyTorch SOTA 3D backend and no authorized cloud Image-to-3D route is usable right now. True sculpted neural 3D is BLOCKED. Forge must fail closed with a capability diagnostic, never substitute sticker boxes. Exact owner unlock: install ROCm PyTorch + download one named SOTA model (Hunyuan3D-2mini or TRELLIS) under /home/cayleb/Work/scratch/ with network access, OR explicitly authorize one cloud provider route for the private reference art.

## Studio MCP wedge / verify-device
- Host session: DISPLAY=:0, WAYLAND_DISPLAY=wayland-1 (owner live Hyprland) — never adopt.
- Stale Xvfb: :99 1920x1080, :98 1280x720 — never adopt for agent runs.
- Available: Xvfb, Xwayland, hyprland, xvfb-run.
- Studio launch/attach: src/studio_embed.rs; routes src/server.rs ~2688-2705.
- verify-device: src/playtest.rs ~5925-6400; screenshot save ~883. Known defect: JPEG 633x637 / 917x637 mislabeled as target profiles.

## Sober compositor / Flatpak Vulkan
- Installed: hyprland, Xwayland, Xvfb, xvfb-run. NOT installed: weston, gamescope, cage, sway, kwin_wayland, mutter.
- org.vinegarhq.Sober 1.8.0: shared=ipc;network, sockets=fallback-x11;pulseaudio;wayland, devices=dri, features=devel. Vinegar 1.9.4 user also installed.
- v1.42.0 observed (docs/v142-sober-vulkan.md): private Xvfb hardware RADV cannot present ("No DRI3 support detected - required for presentation"); lavapipe gives "no supported graphics device" crash. Flatpak strips inherited VK_ICD_FILENAMES; ICD must be passed via flatpak run --env=.

Verdict: Live Sober gameplay capture BLOCKED — no headless Wayland compositor and no DRI3 presentation on Xvfb. Do not retry broken lavapipe/GL flags. Exact owner unlock (one line): sudo pacman -S cage (then a private socket, never wayland-1, is used).
