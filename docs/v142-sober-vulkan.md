# v1.42.0 - Sober confined Vulkan backend

## Observed Flatpak diagnostics (read-only, org.vinegarhq.Sober 1.8.0, GNOME Platform 51)

- ICD dirs contain `lvp_icd.x86_64.json` plus intel/nouveau/radeon/virtio symlinks;
  the lavapipe JSON lives at `/usr/lib/x86_64-linux-gnu/GL/default/vulkan/icd.d/lvp_icd.x86_64.json`
  and loads `libvulkan_lvp.so` from the runtime.
- `/dev/dri/renderD128` is present and readable inside the sandbox; `card1` is not world-readable.
- No `vulkaninfo`, `weston`, `gamescope`, `cage` or `sway` inside the sandbox or on the host.
- Sober config at `~/.var/app/org.vinegarhq.Sober/config/sober/config.json` has
  `use_opengl: false`, `allow_gamepad_permission: false`, no `rendering_api` key.
- Flatpak strips inherited `VK_ICD_FILENAMES` (observed empty) while forwarding
  `LIBGL_ALWAYS_SOFTWARE`; the ICD must be passed with `flatpak run --env=...`.

## Backend selection

1. `headless-wayland` - only when a compositor binary exists and a render node exists;
   socket is `openro-sober-<pid>`, never the owner's `wayland-1`.
2. `xvfb-vulkan-hardware` - private Xvfb + Vulkan on `/dev/dri/renderD128`.
3. `xvfb-vulkan-lavapipe` - private Xvfb + the runtime lavapipe ICD via `--env=`.
GLX-only software rendering is never the backend; legacy GL flags are compatibility-only.

## Live-proof status on this host

BLOCKED: on private Xvfb, hardware RADV initialises but cannot present
(`No DRI3 support detected - required for presentation`), and lavapipe produces
the real `no supported graphics device` crash dialog. No headless compositor is
installed, and OpenGL mode needs a config.json edit (outside this change's scope).
Crash/blank captures are deleted, never saved as gameplay proof.
