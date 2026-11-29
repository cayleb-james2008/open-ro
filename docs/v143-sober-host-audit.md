# v1.43.0 - Sober host compositor audit (evidence-only)

## Ground truth probed on this host

Installed and observed: `/usr/bin/hyprland`, `/usr/bin/Xwayland`, `/usr/bin/Xvfb`,
`/usr/bin/xvfb-run`. Not installed: `weston`, `gamescope`, `cage`, `sway`,
`kwin_wayland`, `mutter`. There is **no headless Wayland compositor binary** on this
Arch/Omarchy host. `hyprland` is the owner live session compositor; `Xwayland` and
`Xvfb` are X servers, not headless compositors. None is ever adopted.

Owner session (`DISPLAY=:0`, `WAYLAND_DISPLAY=wayland-1`) and the stale Xvfb `:99`/`:98`
instances are never adopted. Private runs stay on a private display in the 90-199
range with `WAYLAND_DISPLAY` stripped and `GDK_BACKEND=x11` / `SDL_VIDEODRIVER=x11`.

Flatpak `org.vinegarhq.Sober` 1.8.0 permissions include `wayland`, `fallback-x11`,
`pulseaudio`, `devices=dri`, `features=devel`; `/dev/dri/renderD128` is present.
Flatpak strips inherited `VK_ICD_FILENAMES`, so the ICD must be passed as
`flatpak run --env=VK_ICD_FILENAMES=...`. Sober config has `use_opengl=false` and no
`rendering_api` key. No `vulkaninfo` binary exists.

## Why a live gameplay frame is BLOCKED

From `docs/v142-sober-vulkan.md`: on a private Xvfb, hardware RADV initialises but
cannot present (`No DRI3 support detected - required for presentation`); the
lavapipe ICD produces the real `no supported graphics device` crash dialog. With no
headless compositor installed there is no DRI3-capable private presentation path.
Changing Sober to OpenGL mode would require a config.json edit outside this change.
Do not retry broken lavapipe/GL flag combinations.

Live-proof status: **BLOCKED - no gameplay frame can be proven on this host.**

## Structured diagnostic (src/sober_runner.rs)

`diagnose_host_compositor(present_binaries)` is pure and injectable; it never reads
the owner session. It returns `HostCompositorDiagnostic` with:

- `present`: probed binaries actually found (hyprland, Xwayland, Xvfb, xvfb-run).
- `absent_compositors`: weston, cage, sway, gamescope.
- `missing_headless_compositor: true` for the audited host.
- `blocked: Some("missing_host_compositor")`.
- `install_hint: Some("sudo pacman -S cage")`.
- `evidence`: exact DRI3, lavapipe, flatpak-env and private-socket findings.
- `live_proof: false` always.

The result is attached to `SoberBackend` and `SoberPlan` and published through
`SoberPlan::to_json()` (`missing_host_compositor`, `blocked`, `install_hint`,
`host_compositor`, `live_proof`). `select_sober_backend_with_present` and
`plan_sober_spawn_with_probes` are the injectable entry points; the legacy
`select_sober_backend` / `plan_sober_spawn_with_env` signatures keep their exact
backend names and delegate to them.

Owner install hint (one line): `sudo pacman -S cage`. After installation OpenRO
will use a private socket `openro-sober-<pid>` - never `wayland-1`.

## Fail-closed guarantees

- `gameplay_frame_guard` rejects a PNG with a crash-dialog signature or without
  visible content; `capture_screenshot_when_visible` deletes every rejected frame.
- `screenshot_with_timeout` rechecks fresh crash log lines after capture and deletes
  the frame if a fatal graphics line appeared.
- The exact-PID ledger (launcher, Xvfb, compositor, Sober, descendants) and muted,
  private-display rules are unchanged; no process patterns are used.

## Verification

`cargo test --test v143_sober_diagnostics` with `CARGO_TARGET_DIR` set to the
swarm target dir. All v143 assertions are deterministic and host-independent.
