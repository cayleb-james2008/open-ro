//! First-class **Sober** runner: a headless/embedded Roblox client for agent runs.
//!
//! Invariants enforced here:
//!
//! 1. **Never the owner's desktop.** Sober runs on a private Xvfb display allocated
//!    through [`crate::studio_confinement`] (default `:99`, private range 90-199).
//! 2. **Never the owner's Wayland compositor.** A headless-Wayland (cage) run
//!    removes the owner's `WAYLAND_DISPLAY` and `DISPLAY` and pins SDL/GTK to
//!    `wayland` against cage's private socket. The X11 path stays only for plans
//!    with no headless compositor, where it is the private Xvfb display.
//! 3. **Never a re-auth.** `DBUS_SESSION_BUS_ADDRESS`, `HOME`, `PATH` and
//!    `XDG_RUNTIME_DIR` are carried into the child so Sober's keyring reads the
//!    existing Roblox login.
//! 4. **Muted by default.** Audio is routed into the `openro_studio_null` sink. An
//!    audible run requires an explicit owner unmute request; there is no other path.
//! 5. **Zero orphans.** Every spawned PID (launcher, headless compositor, Xvfb) is
//!    recorded. `stop` signals exactly those PIDs (`SIGTERM`, bounded wait, then
//!    `SIGKILL`) and reaps them, so `/proc/<pid>` is empty afterwards.
//! 6. **A real GPU frame, not a crash dialog.** Sober needs a Vulkan ICD: the plan
//!    selects a private headless compositor when one exists, otherwise Xvfb with
//!    hardware Vulkan or the Flatpak runtime's lavapipe ICD. `LIBGL_ALWAYS_SOFTWARE`
//!    alone never counts. A crash dialog or blank root is never accepted as gameplay.
//!    Selecting a backend is *not* proof: with no headless compositor the plan is
//!    `blocked: missing_host_compositor` with `live_proof=false`, and carries the
//!    exact install hint plus the DRI3/lavapipe findings as structured data.
//!
//! The desktop app renders the Sober viewport from the same private display, so the
//! owner never sees a window pop up over their own desktop.

use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use std::collections::{BTreeMap, HashMap};
use std::path::{Path, PathBuf};
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

/// Flatpak application id of Sober.
pub const SOBER_FLATPAK_APP: &str = "org.vinegarhq.Sober";

/// Default private geometry for a Sober run.
pub const DEFAULT_SOBER_GEOMETRY: &str = "1280x720x24";

/// Project-relative folder where Sober screenshots and logs are written.
pub const SOBER_ARTIFACT_DIR: &str = "ops/sober";

/// Lavapipe ICD **inside the Sober Flatpak runtime** (not a host path).
/// Observed at /usr/lib/x86_64-linux-gnu/GL/vulkan/icd.d/lvp_icd.x86_64.json.
pub const SOBER_LAVAPIPE_ICD: &str =
    "/usr/lib/x86_64-linux-gnu/GL/vulkan/icd.d/lvp_icd.x86_64.json";

/// Private headless-compositor socket prefix. Never the owner's `wayland-1`.
pub const SOBER_WAYLAND_PREFIX: &str = "openro-sober-";

/// Headless Wayland compositor binaries probed on the host, in probe order.
/// `cage` is first on purpose: it is the installed headless compositor on this
/// host and its `WLR_BACKENDS=headless` path never maps an owner output.
pub const HEADLESS_COMPOSITOR_CANDIDATES: [&str; 4] = ["cage", "weston", "sway", "gamescope"];

/// Binaries observed present on the audited Arch/Omarchy host. None is usable as a
/// private headless compositor: hyprland is the owner's live session compositor and
/// Xwayland/Xvfb are X servers.
pub const OBSERVED_HOST_BINARIES: [&str; 4] = ["hyprland", "Xwayland", "Xvfb", "xvfb-run"];

/// Every binary the host probe checks (observed set first, then compositor candidates).
pub const SOBER_PROBE_BINARIES: [&str; 8] = [
    "hyprland", "Xwayland", "Xvfb", "xvfb-run", "weston", "cage", "sway", "gamescope",
];

/// Machine-readable block reason when no headless compositor binary is installed.
pub const SOBER_BLOCK_MISSING_COMPOSITOR: &str = "missing_host_compositor";

/// Exact one-line owner install hint for this Arch/Omarchy host.
pub const SOBER_COMPOSITOR_INSTALL_HINT: &str = "sudo pacman -S cage";

/// Verified 2026-11-28 with a read-only `flatpak run --command=ls org.vinegarhq.Sober
/// /usr/lib/x86_64-linux-gnu/GL/vulkan/icd.d/lvp_icd.x86_64.json` (exit 0, valid ICD JSON):
/// lavapipe is available inside the Sober runtime, not missing on this host.
pub const SOBER_ICD_AVAILABLE_IN_SANDBOX: bool = true;

/// The only place this agent may launch for a live proof.
pub const LIVE_PROOF_PLACE_ID: &str = "94903384555095";

/// Name of the Sober log folder inside the flatpak home.
const SOBER_LOG_SUBDIR: &str = ".var/app/org.vinegarhq.Sober/data/sober/sober_logs";
/// Name of the Roblox client log folder inside the flatpak home.
const SOBER_CLIENT_LOG_SUBDIR: &str = ".var/app/org.vinegarhq.Sober/data/sober/appData/logs";

// ------------------------------------------------------------------ plan (pure)

/// The environment + arguments that keep a Sober child inside the OpenRO app.
///
/// Every field is plain data so the plan can be inspected, logged and unit-tested
/// without touching the host.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub struct SoberPlan {
    /// The display the child runs on (always a private Xvfb display).
    pub display: String,
    /// True when the display is private to OpenRO (never the owner's desktop).
    pub private_display: bool,
    /// True when OpenRO has to start the Xvfb server for this display.
    pub spawn_xvfb: bool,
    /// Xvfb screen geometry (`WxHxD`).
    pub geometry: String,
    /// Environment overrides applied to the child.
    pub env: BTreeMap<String, String>,
    /// Environment variables removed from the child.
    pub removed_env: Vec<String>,
    /// Effective audio mode (`muted` or `unmuted`).
    pub audio_mode: String,
    /// True when the run is silent.
    pub muted: bool,
    /// Confined graphics backend: `headless-wayland`, `xvfb-vulkan-hardware` or
    /// `xvfb-vulkan-lavapipe`.
    pub backend: String,
    /// Optional headless compositor binary (only when `backend` is `headless-wayland`).
    pub compositor_binary: Option<String>,
    /// Private Wayland socket, never the owner's compositor socket.
    pub wayland_display: Option<String>,
    /// Vulkan ICD to hand to the Flatpak sandbox through `--env=`.
    pub vulkan_icd: Option<String>,
    /// True when no headless compositor binary was found on the host.
    pub missing_host_compositor: bool,
    /// Machine-readable block reason; Some when blocked.
    pub blocked: Option<String>,
    /// Exact one-line owner install hint when blocked.
    pub install_hint: Option<String>,
    /// Structured host-compositor evidence behind the block decision.
    pub host_compositor: HostCompositorDiagnostic,
    /// Always false: a plan never proves a rendered gameplay frame.
    pub live_proof: bool,
    /// Human-readable record of every decision the plan made.
    pub notes: Vec<String>,
}

impl SoberPlan {
    pub fn to_json(&self) -> Value {
        json!({
            "display": self.display,
            "private_display": self.private_display,
            "spawn_xvfb": self.spawn_xvfb,
            "geometry": self.geometry,
            "env": self.env,
            "removed_env": self.removed_env,
            "audio_mode": self.audio_mode,
            "muted": self.muted,
            "backend": self.backend,
            "graphics_backend": self.backend,
            "reason_codes": graphics_reason_codes(
                self.blocked.as_deref(),
                SOBER_ICD_AVAILABLE_IN_SANDBOX,
            ),
            "owner_install_hint": self.install_hint,
            "compositor_binary": self.compositor_binary,
            "wayland_display": self.wayland_display,
            "vulkan_icd": self.vulkan_icd,
            "missing_host_compositor": self.missing_host_compositor,
            "blocked": self.blocked,
            "install_hint": self.install_hint,
            "host_compositor": self.host_compositor,
            "live_proof": self.live_proof,
            "notes": self.notes,
        })
    }

    /// Apply the plan to a child command.
    pub fn apply(&self, cmd: &mut Command) {
        for key in &self.removed_env {
            cmd.env_remove(key);
        }
        for (k, v) in &self.env {
            cmd.env(k, v);
        }
    }
}

/// True when a hardware GPU render node is present on this host.
pub fn gpu_available() -> bool {
    std::fs::read_dir("/dev/dri")
        .map(|entries| {
            entries.flatten().any(|e| {
                e.file_name()
                    .to_string_lossy()
                    .starts_with("renderD")
            })
        })
        .unwrap_or(false)
}

/// Structured, host-independent evidence for the compositor probe.
///
/// Built by diagnose_host_compositor from an *injected* binary list, so the
/// conclusion is deterministic and never depends on the owner live session.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct HostCompositorDiagnostic {
    /// Probe binaries that were found, in probe order.
    pub present: Vec<String>,
    /// Headless compositor binaries that were probed but not found.
    pub absent_compositors: Vec<String>,
    /// The first headless compositor found, if any.
    pub compositor_binary: Option<String>,
    /// True when no headless Wayland compositor binary exists.
    pub missing_headless_compositor: bool,
    /// Some(missing_host_compositor) when blocked, None otherwise.
    pub blocked: Option<String>,
    /// Exact one-line owner install hint; Some only when blocked.
    pub install_hint: Option<String>,
    /// Observed findings (DRI3, lavapipe, flatpak, private socket) explaining the block.
    pub evidence: Vec<String>,
    /// Always false: a host probe never proves a rendered gameplay frame.
    pub live_proof: bool,
}

/// Diagnose the host compositor from an injected list of binaries on PATH.
///
/// This is pure: tests pass the audited binary list instead of probing the owner
/// session. Only HEADLESS_COMPOSITOR_CANDIDATES count as usable compositors;
/// hyprland/Xwayland/Xvfb are reported as observed but never promoted to a backend.
pub fn diagnose_host_compositor(present: &[&str]) -> HostCompositorDiagnostic {
    let found_in = |names: &[&str]| -> Vec<String> {
        names
            .iter()
            .filter(|name| present.iter().any(|p| *p == **name))
            .map(|name| name.to_string())
            .collect()
    };
    let present_binaries = found_in(&SOBER_PROBE_BINARIES);
    let installed = found_in(&HEADLESS_COMPOSITOR_CANDIDATES);
    let absent: Vec<String> = HEADLESS_COMPOSITOR_CANDIDATES
        .iter()
        .filter(|name| !present.iter().any(|p| *p == **name))
        .map(|name| name.to_string())
        .collect();
    let missing = installed.is_empty();
    let compositor_binary = installed.first().cloned();
    let mut evidence: Vec<String> = Vec::new();
    if missing {
        if !present_binaries.is_empty() {
            evidence.push(format!(
                "observed present binaries: {} (hyprland is the owner session compositor; Xwayland/Xvfb are X servers, not headless Wayland compositors)",
                present_binaries.join(", ")
            ));
        }
        evidence.push(format!("headless compositor binaries absent: {}", absent.join(", ")));
        evidence.push(
            "private Xvfb: hardware RADV initialises but cannot present ('No DRI3 support detected - required for presentation')".to_string(),
        );
        evidence.push(
            "lavapipe ICD produces the real 'no supported graphics device' crash dialog; it is not a proof frame".to_string(),
        );
        evidence.push(
            "Flatpak strips inherited VK_ICD_FILENAMES; an ICD must be passed with flatpak run --env=".to_string(),
        );
        evidence.push(format!("a private socket '{SOBER_WAYLAND_PREFIX}<pid>' will be used; the owner's wayland-1 is never adopted"));
        evidence.push(format!("blocked: {SOBER_BLOCK_MISSING_COMPOSITOR}; no gameplay frame can be proven on this host (live_proof=false)"));
    } else {
        evidence.push(format!("headless compositor {} found; private socket '{SOBER_WAYLAND_PREFIX}<pid>' will be used, never the owner's wayland-1", compositor_binary.as_deref().unwrap_or_default()));
        evidence.push("backend selection is not a gameplay frame; live_proof=false".to_string());
    }
    HostCompositorDiagnostic {
        present: present_binaries,
        absent_compositors: absent,
        compositor_binary,
        missing_headless_compositor: missing,
        blocked: missing.then(|| SOBER_BLOCK_MISSING_COMPOSITOR.to_string()),
        install_hint: missing.then(|| SOBER_COMPOSITOR_INSTALL_HINT.to_string()),
        evidence,
        live_proof: false,
    }
}

/// Machine-readable reason codes for a graphics decision. Pure: the sandbox ICD
/// check is injected so tests can exercise the unavailable branch without Flatpak.
pub fn graphics_reason_codes(
    blocked: Option<&str>,
    icd_available_in_sandbox: bool,
) -> Vec<String> {
    let mut codes = Vec::new();
    if let Some(code) = blocked {
        codes.push(code.to_string());
    }
    if !icd_available_in_sandbox {
        codes.push("vulkan_icd_unavailable_in_sandbox".to_string());
    }
    codes
}

/// The confined graphics backend chosen for one run.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize)]
pub struct SoberBackend {
    pub name: String,
    pub compositor_binary: Option<String>,
    pub wayland_display: Option<String>,
    pub vulkan_icd: Option<String>,
    pub notes: Vec<String>,
    /// True when no headless compositor binary was found on the host.
    pub missing_host_compositor: bool,
    /// Machine-readable block reason; Some when blocked.
    pub blocked: Option<String>,
    /// Exact one-line owner install hint when blocked.
    pub install_hint: Option<String>,
    /// Structured host evidence behind the block decision.
    pub host_compositor: HostCompositorDiagnostic,
    /// Always false: selecting a backend never proves a rendered frame.
    pub live_proof: bool,
}

/// Choose a Vulkan-backed confined renderer from an injected binary list.
///
/// A real headless compositor is preferred when one is installed *and* a render
/// node exists, with a private socket. Without one, Xvfb is selected only as a
/// candidate - never as proof of a rendered frame. When no compositor exists the
/// result is blocked with the exact host evidence and install hint.
pub fn select_sober_backend_with_present(gpu_ok: bool, present: &[&str], pid: u32) -> SoberBackend {
    let diag = diagnose_host_compositor(present);
    let compositor = diag.compositor_binary.as_deref().filter(|_| gpu_ok);
    let mut backend = if let Some(binary) = compositor {
        let socket = format!("{SOBER_WAYLAND_PREFIX}{pid}");
        SoberBackend {
            name: "headless-wayland".to_string(),
            compositor_binary: Some(binary.to_string()),
            wayland_display: Some(socket.clone()),
            vulkan_icd: None,
            notes: vec![format!(
                "private headless compositor '{binary}' on WAYLAND_DISPLAY={socket}; \
                 /dev/dri/renderD128 is passed through and the owner's socket is never adopted"
            )],
            ..Default::default()
        }
    } else if gpu_ok {
        SoberBackend {
            name: "xvfb-vulkan-hardware".to_string(),
            notes: vec![
                "private Xvfb + Vulkan on /dev/dri/renderD128; use_opengl=false stays in force"
                    .to_string(),
            ],
            ..Default::default()
        }
    } else {
        SoberBackend {
            name: "xvfb-vulkan-lavapipe".to_string(),
            vulkan_icd: Some(SOBER_LAVAPIPE_ICD.to_string()),
            notes: vec![
                "no render node; private Xvfb + Vulkan lavapipe ICD from the Flatpak runtime; \
                 GLX-only software rendering is not sufficient"
                    .to_string(),
            ],
            ..Default::default()
        }
    };
    backend.missing_host_compositor = diag.missing_headless_compositor;
    backend.blocked = diag.blocked.clone();
    backend.install_hint = diag.install_hint.clone();
    backend.host_compositor = diag.clone();
    backend.live_proof = false;
    backend.notes.extend(diag.evidence);
    backend
}

/// Backward-compatible entry point: the legacy signature keeps its exact backend
/// names while attaching the structured host diagnostic.
pub fn select_sober_backend(gpu_ok: bool, compositor: Option<&str>, pid: u32) -> SoberBackend {
    let mut present: Vec<&str> = OBSERVED_HOST_BINARIES.to_vec();
    if let Some(binary) = compositor {
        present.push(binary);
    }
    select_sober_backend_with_present(gpu_ok, &present, pid)
}

/// Build the Sober launch plan for `display`.
///
/// `audio_mode` is the requested mode (`muted` / `unmuted`); an audible run also needs
/// `unmute_requested`, so no agent path can make noise without an explicit request.
pub fn plan_sober_spawn(display: &str, audio_mode: &str, unmute_requested: bool) -> SoberPlan {
    let parent: BTreeMap<String, String> = std::env::vars().collect();
    plan_sober_spawn_with_env(&parent, display, audio_mode, unmute_requested, gpu_available())
}

/// Same as plan_sober_spawn but with an explicit parent environment and GPU probe
/// result, so the plan can be tested without touching the owner session.
pub fn plan_sober_spawn_with_env(
    parent: &BTreeMap<String, String>,
    display: &str,
    audio_mode: &str,
    unmute_requested: bool,
    gpu_ok: bool,
) -> SoberPlan {
    let present: Vec<&str> = SOBER_PROBE_BINARIES
        .iter()
        .copied()
        .filter(|binary| which(binary).is_some())
        .collect();
    plan_sober_spawn_with_probes(parent, display, audio_mode, unmute_requested, gpu_ok, &present)
}

/// Fully injectable plan builder: the compositor binary list is supplied by the
/// caller, so diagnostics are deterministic and never read the host PATH.
pub fn plan_sober_spawn_with_probes(
    parent: &BTreeMap<String, String>,
    display: &str,
    audio_mode: &str,
    unmute_requested: bool,
    gpu_ok: bool,
    present_binaries: &[&str],
) -> SoberPlan {
    let mut notes: Vec<String> = Vec::new();

    // 1. A private display, never the owner's desktop.
    let requested = crate::studio_confinement::normalize_display(display);
    let chosen = if crate::studio_confinement::is_host_display(&requested) {
        notes.push(format!(
            "refusing to launch Sober on the owner's desktop display {requested}; using a private display"
        ));
        crate::studio_confinement::allocate_private_display(
            crate::studio_confinement::DEFAULT_PRIVATE_DISPLAY,
        )
    } else {
        crate::studio_confinement::allocate_private_display(&requested)
    };
    let chosen = if crate::studio_confinement::is_host_display(&chosen) {
        let fallback = crate::studio_confinement::normalize_display(
            crate::studio_confinement::DEFAULT_PRIVATE_DISPLAY,
        );
        notes.push(format!(
            "private display allocation fell back to the host display; using {fallback}"
        ));
        fallback
    } else {
        chosen
    };

    // A headless Wayland compositor flips SDL/GTK to Wayland: the Sober Flatpak
    // sandbox has no X11, so forcing SDL_VIDEODRIVER=x11 there is the observed
    // "SDL_INIT_VIDEO failed: x11 not available" root cause.
    let headless_wayland = gpu_ok
        && present_binaries
            .iter()
            .any(|binary| HEADLESS_COMPOSITOR_CANDIDATES.contains(binary));

    // 2. Base confinement from the shared studio helper (Wayland stripped, GDK forced).
    let base = crate::studio_confinement::plan_studio_spawn(&chosen);
    notes.extend(base.notes.clone());
    let mut env = base.env.clone();
    let mut removed_env = base.removed_env.clone();
    env.insert(
        "SDL_VIDEODRIVER".to_string(),
        if headless_wayland { "wayland" } else { "x11" }.to_string(),
    );


    // 3. Keep the owner's session identity so the keyring/login survives.
    for key in [
        "DBUS_SESSION_BUS_ADDRESS",
        "HOME",
        "PATH",
        "XDG_RUNTIME_DIR",
    ] {
        if let Some(value) = parent.get(key) {
            if !value.is_empty() {
                env.insert(key.to_string(), value.clone());
            }
        }
    }

    // 4. Confined Vulkan backend (never GLX-only software rendering).
    let mut backend = select_sober_backend_with_present(gpu_ok, present_binaries, std::process::id());
    if backend.name == "headless-wayland" {
        // One process can start several Sober runs; a PID-only socket name makes
        // their private runtime dirs collide. Make each plan's socket unique.
        static SOBER_RUN_SEQ: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
        if let Some(socket) = backend.wayland_display.take() {
            let seq = SOBER_RUN_SEQ.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
            backend.wayland_display = Some(format!("{socket}-{seq}"));
        }
    }
    notes.extend(backend.notes.clone());
    if let Some(socket) = &backend.wayland_display {
        // The owner's WAYLAND_DISPLAY was stripped above; this socket is ours alone.
        env.insert("WAYLAND_DISPLAY".to_string(), socket.clone());
        if headless_wayland {
            // No X11 server exists in this sandbox: clear DISPLAY so SDL cannot
            // fall back to a missing X server, and pin the launcher's runtime
            // dir to the private dir that holds cage's socket. Flatpak resolves
            // --socket=wayland against this dir, never against the owner's.
            env.remove("DISPLAY");
            if !removed_env.iter().any(|key| key == "DISPLAY") {
                removed_env.push("DISPLAY".to_string());
            }
            env.insert("GDK_BACKEND".to_string(), "wayland".to_string());
            env.insert("SDL_VIDEODRIVER".to_string(), "wayland".to_string());
            notes.push(
                "Wayland-native cage backend: DISPLAY is unset and SDL/GDK are pinned to \
                 wayland; the private XDG_RUNTIME_DIR exposes only cage's socket to Flatpak"
                    .to_string(),
            );
        }
    }
    if let Some(icd) = &backend.vulkan_icd {
        env.insert("VK_ICD_FILENAMES".to_string(), icd.clone());
        // Kept only for the v1.40 plan contract. Rendering uses the Vulkan ICD;
        // these GL flags are not the backend and never replace it.
        env.insert("LIBGL_ALWAYS_SOFTWARE".to_string(), "1".to_string());
        env.insert("GALLIUM_DRIVER".to_string(), "llvmpipe".to_string());
        notes.push(
            "legacy GLX software flags are compatibility-only; the renderer is the Vulkan lavapipe ICD"
                .to_string(),
        );
    }

    // 5. Audio: muted unless the owner explicitly asked for sound.
    let requested_mode = crate::studio_audio::AudioMode::parse(audio_mode);
    let muted = match (requested_mode, unmute_requested) {
        (Some(crate::studio_audio::AudioMode::Unmuted), true) => false,
        (Some(crate::studio_audio::AudioMode::Unmuted), false) => {
            notes.push(
                "an audible run was requested but no explicit unmute request was made; staying muted"
                    .to_string(),
            );
            true
        }
        (None, _) => {
            if !audio_mode.trim().is_empty() {
                notes.push(format!(
                    "unknown audio mode '{audio_mode}'; using the muted default"
                ));
            }
            true
        }
        _ => true,
    };

    if muted {
        for (k, v) in crate::studio_audio::muted_env(crate::studio_audio::AudioMode::Muted) {
            env.insert(k, v);
        }
        notes.push(format!(
            "audio routed to the silent sink '{}' (agent runs are muted by default)",
            crate::studio_audio::NULL_SINK_NAME
        ));
    } else {
        // An audible run must not inherit a null-sink redirect from the parent
        // or from the shared Studio confinement plan.
        env.remove("PULSE_SINK");
        if !removed_env.iter().any(|k| k == "PULSE_SINK") {
            removed_env.push("PULSE_SINK".to_string());
        }
        notes.push(format!(
            "audio is NOT routed to the silent sink '{}'; this run is audible because the owner explicitly requested sound",
            crate::studio_audio::NULL_SINK_NAME
        ));
    }

    SoberPlan {
        display: base.display,
        private_display: base.private_display,
        spawn_xvfb: base.spawn_xvfb,
        geometry: DEFAULT_SOBER_GEOMETRY.to_string(),
        env,
        removed_env,
        audio_mode: if muted { "muted" } else { "unmuted" }.to_string(),
        muted,
        backend: backend.name,
        compositor_binary: backend.compositor_binary,
        wayland_display: backend.wayland_display,
        vulkan_icd: backend.vulkan_icd,
        missing_host_compositor: backend.missing_host_compositor,
        blocked: backend.blocked.clone(),
        install_hint: backend.install_hint.clone(),
        host_compositor: backend.host_compositor.clone(),
        live_proof: backend.live_proof,
        notes,
    }
}

// ------------------------------------------------------------------- lifecycle

/// Every PID the runner owns for one session.
#[derive(Clone, Debug, Default, Serialize)]
pub struct SoberPids {
    /// The process OpenRO spawned (the flatpak/Sober launcher).
    pub child: Option<u32>,
    /// The private Xvfb server.
    pub xvfb: Option<u32>,
    /// A private headless compositor, when that backend was selected.
    pub compositor: Option<u32>,
    /// The Sober application process itself.
    pub sober: Option<u32>,
}

/// A live Sober run.
#[derive(Clone, Debug, Serialize)]
pub struct SoberSession {
    pub project: String,
    pub display: String,
    pub private_display: bool,
    pub geometry: String,
    pub audio_mode: String,
    pub muted: bool,
    pub pids: SoberPids,
    pub started_at: String,
    pub last_screenshot: Option<String>,
    pub notes: Vec<String>,
}

/// Status of a Sober run (the `status` route payload).
#[derive(Clone, Debug, Serialize)]
pub struct SoberStatus {
    pub running: bool,
    pub audio_mode: String,
    pub muted: bool,
    pub display: String,
    pub private_display: bool,
    pub pids: SoberPids,
    pub started_at: Option<String>,
    pub last_screenshot: Option<String>,
}

/// One PID that was stopped.
#[derive(Clone, Debug, Serialize)]
pub struct StoppedPid {
    pub pid: u32,
    pub role: String,
    pub signal: String,
    pub gone: bool,
}

/// The teardown report of one run.
#[derive(Clone, Debug, Serialize)]
pub struct SoberTeardown {
    pub stopped: Vec<StoppedPid>,
    pub all_gone: bool,
    pub notes: Vec<String>,
}

/// Request to start a Sober run.
#[derive(Clone, Debug, Default)]
pub struct SoberStartRequest {
    pub project: String,
    pub display: Option<String>,
    pub geometry: Option<String>,
    pub audio_mode: Option<String>,
    /// Explicit owner request for an audible run.
    pub unmute_requested: bool,
    pub place_id: Option<String>,
    /// Historical API name; now requests software Vulkan (lavapipe ICD), never GL-only.
    pub force_software_gl: bool,
}

impl SoberStartRequest {
    pub fn new(project: &str) -> Self {
        SoberStartRequest {
            project: project.to_string(),
            ..Default::default()
        }
    }
}

/// A captured frame of the confined Sober display.
#[derive(Clone, Debug, Serialize)]
pub struct SoberScreenshot {
    pub path: String,
    pub abs_path: String,
    pub width: u32,
    pub height: u32,
    pub tool: String,
    pub display: String,
}

struct SoberRun {
    session: SoberSession,
    child: Option<Child>,
    xvfb: Option<Child>,
    compositor: Option<Child>,
    log_sizes: HashMap<PathBuf, u64>,
    /// Private Wayland socket name, only for a headless-wayland run.
    wayland_socket: Option<String>,
    /// Private XDG_RUNTIME_DIR holding that socket, only for headless-wayland.
    wayland_runtime_dir: Option<PathBuf>,
}

/// Owns every live Sober run.
pub struct SoberManager {
    runs: HashMap<String, SoberRun>,
    command_override: Option<(String, Vec<String>)>,
}

impl Default for SoberManager {
    fn default() -> Self {
        Self::new()
    }
}

impl SoberManager {
    pub fn new() -> Self {
        SoberManager {
            runs: HashMap::new(),
            command_override: None,
        }
    }

    /// Override the Sober launch command (used by tests and by owners who run a
    /// patched Sober build). `None` restores the real flatpak launch.
    pub fn set_command_override(&mut self, command: Option<(String, Vec<String>)>) {
        self.command_override = command;
    }

    pub fn is_running(&self, project: &str) -> bool {
        self.runs.contains_key(project)
    }

    /// Status of a project (an idle, muted, private display when nothing is running).
    pub fn status(&self, project: &str) -> SoberStatus {
        match self.runs.get(project) {
            Some(run) => SoberStatus {
                running: true,
                audio_mode: run.session.audio_mode.clone(),
                muted: run.session.muted,
                display: run.session.display.clone(),
                private_display: run.session.private_display,
                pids: run.session.pids.clone(),
                started_at: Some(run.session.started_at.clone()),
                last_screenshot: run.session.last_screenshot.clone(),
            },
            None => SoberStatus {
                running: false,
                audio_mode: crate::studio_audio::DEFAULT_AUDIO_MODE.to_string(),
                muted: true,
                display: crate::studio_confinement::DEFAULT_PRIVATE_DISPLAY.to_string(),
                private_display: true,
                pids: SoberPids::default(),
                started_at: None,
                last_screenshot: None,
            },
        }
    }

    /// Start a Sober run on a private display.
    pub fn start(&mut self, req: &SoberStartRequest) -> Result<SoberSession, String> {
        if self.runs.contains_key(&req.project) {
            return Err(format!(
                "a Sober run is already active for project '{}'",
                req.project
            ));
        }

        let display = req
            .display
            .as_deref()
            .map(crate::studio_confinement::normalize_display)
            .filter(|d| !d.is_empty())
            .unwrap_or_else(|| {
                crate::studio_confinement::normalize_display(
                    crate::studio_confinement::DEFAULT_PRIVATE_DISPLAY,
                )
            });
        let audio_mode = req
            .audio_mode
            .as_deref()
            .unwrap_or(crate::studio_audio::DEFAULT_AUDIO_MODE);
        let mut plan = plan_sober_spawn(&display, audio_mode, req.unmute_requested);
        if req.force_software_gl {
            // Historical name: this now means software Vulkan, never a GLX-only path.
            force_lavapipe_vulkan(&mut plan);
        }
        if let Some(geometry) = req.geometry.as_deref().map(str::trim).filter(|g| !g.is_empty()) {
            if is_valid_geometry(geometry) {
                plan.geometry = geometry.to_string();
            }
        }
        if !plan.private_display {
            return Err("refusing to run Sober on a display that is not private".to_string());
        }
        // v1.45.0: fail closed on a blocked graphics plan BEFORE any child is
        // spawned: a stale lavapipe plan would hit "no supported graphics
        // device" and leave orphaned PIDs to tear down.
        if let Some(err) = blocked_plan_error(&plan) {
            return Err(err);
        }
        // Pre-flight: report pre-existing Sober processes this manager does not
        // track. Exact PIDs/identifiers only; no process is signalled or killed.
        let tracked: Vec<u32> = self
            .runs
            .values()
            .flat_map(|run| {
                [
                    run.session.pids.child,
                    run.session.pids.xvfb,
                    run.session.pids.compositor,
                    run.session.pids.sober,
                ]
            })
            .flatten()
            .collect();
        if let Some(existing) = untracked_sober_instances(&tracked) {
            plan.notes.push(format!(
                "existing_sober_instance: untracked PIDs {:?} with identifiers {:?} were already running; no PID was signalled",
                existing.pids, existing.identifiers
            ));
        }

        // 1. The private X server.
        let mut xvfb: Option<Child> = None;
        if plan.spawn_xvfb {
            let child = crate::studio_confinement::spawn_xvfb(&plan.display, &plan.geometry)?;
            xvfb = Some(child);
            if !wait_for_x11(&plan.display, Duration::from_secs(6)) {
                stop_child(&mut xvfb);
                return Err(format!(
                    "the private X server on {} did not come up",
                    plan.display
                ));
            }
        }

        // 2. A private headless compositor, only if one was actually found.
        let mut compositor: Option<Child> = None;
        let mut wayland_socket: Option<String> = None;
        let mut wayland_runtime_dir: Option<PathBuf> = None;
        if plan.backend == "headless-wayland" {
            let binary = plan.compositor_binary.as_deref().unwrap_or("cage");
            let socket = plan.wayland_display.as_deref().unwrap_or_default();
            let started = (|| -> Result<(Child, PathBuf), String> {
                let base = std::env::var_os("XDG_RUNTIME_DIR").ok_or_else(|| {
                    "XDG_RUNTIME_DIR is not set; a private Wayland socket cannot be created"
                        .to_string()
                })?;
                let runtime_dir = private_wayland_runtime_dir(&PathBuf::from(base), socket)?;
                prepare_wayland_runtime(&runtime_dir, socket)?;
                let mut child = Some(spawn_headless_compositor(binary, socket, &runtime_dir)?);
                if !wait_for_wayland_socket(&runtime_dir, Duration::from_secs(6)) {
                    stop_child(&mut child);
                    let _ = cleanup_wayland_runtime(&runtime_dir, socket);
                    return Err(format!("the private Wayland socket {socket} did not come up"));
                }
                Ok((
                    child.expect("the compositor child was just spawned"),
                    runtime_dir,
                ))
            })();
            match started {
                Ok((child, runtime_dir)) => {
                    compositor = Some(child);
                    wayland_socket = Some(socket.to_string());
                    wayland_runtime_dir = Some(runtime_dir);
                    plan.notes.push(format!(
                        "private headless compositor {binary} on {socket}; flatpak receives --socket=wayland and --device=dri; DBUS_SESSION_BUS_ADDRESS is preserved for libsecret"
                    ));
                }
                Err(e) => {
                    stop_child(&mut xvfb);
                    return Err(e);
                }
            }
        }

        // 3. The Sober client.
        let (program, args) = self.sober_command(req.place_id.as_deref(), &plan);
        let mut cmd = crate::spawn::host(&program);
        cmd.args(&args);
        plan.apply(&mut cmd);
        if let Some(dir) = &wayland_runtime_dir {
            // Flatpak resolves --socket=wayland against these host-side values:
            // cage's private socket and runtime dir only, never the owner's.
            for (key, value) in wayland_launcher_env(&plan) {
                cmd.env(key, value);
            }
            // The runtime dir actually created for this run is authoritative.
            cmd.env("XDG_RUNTIME_DIR", dir);
            if let Some(socket) = &wayland_socket {
                cmd.env("WAYLAND_DISPLAY", socket);
            }
            cmd.env_remove("DISPLAY");
        }
        cmd.stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        let child = match cmd.spawn() {
            Ok(c) => c,
            Err(e) => {
                stop_child(&mut xvfb);
                stop_child(&mut compositor);
                return Err(format!("could not start Sober ({program}): {e}"));
            }
        };
        let child_pid = child.id();
        let log_sizes = sober_log_baseline();

        // 4. Find the Sober application process under the launcher.
        let sober_pid = wait_for_sober_pid(child_pid, Duration::from_secs(4));

        // 5. Enforce the audio policy (silent sink + muted streams).
        let mode = if plan.muted {
            crate::studio_audio::AudioMode::Muted
        } else {
            crate::studio_audio::AudioMode::Unmuted
        };
        let policy = crate::studio_audio::apply_mode(mode, &["sober", "roblox", "wine"]);
        plan.notes.extend(policy.notes.clone());

        let session = SoberSession {
            project: req.project.clone(),
            display: plan.display.clone(),
            private_display: plan.private_display,
            geometry: plan.geometry.clone(),
            audio_mode: plan.audio_mode.clone(),
            muted: plan.muted,
            pids: SoberPids {
                child: Some(child_pid),
                xvfb: xvfb.as_ref().map(|c| c.id()),
                compositor: compositor.as_ref().map(|c| c.id()),
                sober: sober_pid,
            },
            started_at: iso_utc_now(),
            last_screenshot: None,
            notes: plan.notes.clone(),
        };
        self.runs.insert(
            req.project.clone(),
            SoberRun {
                session: session.clone(),
                child: Some(child),
                xvfb,
                compositor,
                log_sizes,
                wayland_socket,
                wayland_runtime_dir,
            },
        );
        Ok(session)
    }

    /// Stop a run by exact PID and report every PID that was stopped.
    pub fn stop(&mut self, project: &str) -> Result<SoberTeardown, String> {
        let Some(mut run) = self.runs.remove(project) else {
            return Err(format!("no Sober run is active for project '{project}'"));
        };
        let mut stopped: Vec<StoppedPid> = Vec::new();
        let mut notes: Vec<String> = Vec::new();

        // The launcher may have left children behind; collect them before they are
        // reparented, so nothing is orphaned.
        let mut descendants = descendant_pids(run.session.pids.child.unwrap_or(0));
        if let Some(pid) = run.session.pids.compositor {
            descendants.extend(descendant_pids(pid));
        }

        // The Sober app first (it can flush its own state), then the compositor,
        // the launcher, any descendants, and finally Xvfb.
        if let Some(pid) = run.session.pids.sober {
            stopped.push(signal_pid(pid, "sober"));
        }
        if let Some(pid) = run.session.pids.compositor {
            stopped.push(signal_pid(pid, "compositor"));
        }
        if let Some(pid) = run.session.pids.child {
            stopped.push(signal_pid(pid, "child"));
        }
        for pid in descendants {
            if pid_alive(pid) && !stopped.iter().any(|s| s.pid == pid) {
                stopped.push(signal_pid(pid, "descendant"));
            }
        }
        if let Some(pid) = run.session.pids.xvfb {
            stopped.push(signal_pid(pid, "xvfb"));
        }

        // Reap the children OpenRO owns so no zombie is left behind.
        if let Some(child) = run.child.as_mut() {
            let _ = child.wait();
        }
        if let Some(xvfb) = run.xvfb.as_mut() {
            let _ = xvfb.wait();
        }
        if let Some(compositor) = run.compositor.as_mut() {
            let _ = compositor.wait();
        }

        // Confirm every recorded PID left /proc.
        let deadline = Instant::now() + Duration::from_secs(4);
        loop {
            let mut all_gone = true;
            for entry in stopped.iter_mut() {
                entry.gone = !pid_alive(entry.pid);
                if !entry.gone {
                    all_gone = false;
                }
            }
            if all_gone || Instant::now() >= deadline {
                for entry in &stopped {
                    if !entry.gone {
                        notes.push(format!(
                            "PID {} ({}) could not be confirmed gone",
                            entry.pid, entry.role
                        ));
                    }
                }
                let all_gone = stopped.iter().all(|s| s.gone);
                // Remove only this run's private Wayland alias and runtime dir.
                if let (Some(socket), Some(dir)) = (&run.wayland_socket, &run.wayland_runtime_dir) {
                    let _ = cleanup_wayland_runtime(dir, socket);
                }
                // The silent sink is session state: unload it with the last run.
                // Only exact module ids are used here, never a process pattern.
                if all_gone && self.runs.is_empty() {
                    match unload_null_sink() {
                        Ok(true) => notes.push(format!(
                            "unloaded the silent sink '{}'",
                            crate::studio_audio::NULL_SINK_NAME
                        )),
                        Ok(false) => notes.push(format!(
                            "the silent sink '{}' was not loaded",
                            crate::studio_audio::NULL_SINK_NAME
                        )),
                        Err(e) => notes.push(format!(
                            "could not unload the silent sink '{}': {e}",
                            crate::studio_audio::NULL_SINK_NAME
                        )),
                    }
                }
                return Ok(SoberTeardown {
                    stopped,
                    all_gone,
                    notes,
                });
            }
            std::thread::sleep(Duration::from_millis(100));
        }
    }

    /// Capture the confined display into a PNG with a caller-set timeout.
    pub fn screenshot_with_timeout(
        &mut self,
        project: &str,
        out_path: &Path,
        timeout: Duration,
    ) -> Result<SoberScreenshot, String> {
        let Some(run) = self.runs.get(project) else {
            return Err(format!("no Sober run is active for project '{project}'"));
        };
        let display = run.session.display.clone();
        let geometry = run.session.geometry.clone();
        let wayland = run
            .wayland_socket
            .clone()
            .zip(run.wayland_runtime_dir.clone());
        if let Some(reason) = graphics_crash_since(&run.log_sizes) {
            return Err(format!("Sober crashed before capture: {reason}"));
        }
        let shot = if let Some((socket, runtime_dir)) = wayland {
            capture_wayland_frame_when_visible(&socket, &runtime_dir, out_path, timeout)?
        } else {
            capture_screenshot_when_visible(&display, &geometry, out_path, timeout)?
        };
        // A fatal graphics line written during capture invalidates the frame too.
        if let Some(reason) = graphics_crash_since(&run.log_sizes) {
            let _ = std::fs::remove_file(out_path);
            return Err(format!("Sober crashed during capture: {reason}"));
        }
        if let Some(run) = self.runs.get_mut(project) {
            run.session.last_screenshot = Some(shot.path.clone());
        }
        Ok(shot)
    }

    /// Capture with the standard bounded wait used by the API route.
    pub fn screenshot(&mut self, project: &str, out_path: &Path) -> Result<SoberScreenshot, String> {
        self.screenshot_with_timeout(project, out_path, Duration::from_secs(15))
    }

    /// Structured analysis of the Sober / Roblox client logs.
    pub fn logs(&self) -> SoberLogReport {
        read_sober_logs()
    }

    /// The Sober launch command (flatpak by default).
    fn sober_command(&self, place_id: Option<&str>, plan: &SoberPlan) -> (String, Vec<String>) {
        if let Some((program, args)) = &self.command_override {
            return (program.clone(), args.clone());
        }
        ("flatpak".to_string(), sober_launch_args(place_id, plan))
    }
}

/// A numeric-only place id; anything else cannot name a Roblox place.
pub fn valid_place_id(place_id: &str) -> bool {
    !place_id.is_empty() && place_id.bytes().all(|b| b.is_ascii_digit())
}

/// Assert the exact target before any live launch. Off-limits ids are rejected by
/// literal, not by prefix, so no other universe or place can be joined by accident.
pub fn assert_live_target(place_id: &str) -> Result<String, String> {
    let id = place_id.trim();
    match id {
        LIVE_PROOF_PLACE_ID => Ok(id.to_string()),
        "10771116814" | "112916648108736" => Err(format!(
            "off-limits target {id} refused before launch"
        )),
        other if valid_place_id(other) => Err(format!(
            "place {other} is not the approved live-proof target {LIVE_PROOF_PLACE_ID}"
        )),
        other => Err(format!("invalid place id '{other}'")),
    }
}

/// Explicit owner request for software Vulkan. The old GL-only fallback is removed.
pub fn force_lavapipe_vulkan(plan: &mut SoberPlan) {
    plan.env.remove("LIBGL_ALWAYS_SOFTWARE");
    plan.env.remove("GALLIUM_DRIVER");
    plan.env.insert("VK_ICD_FILENAMES".to_string(), SOBER_LAVAPIPE_ICD.to_string());
    plan.backend = "xvfb-vulkan-lavapipe".to_string();
    plan.vulkan_icd = Some(SOBER_LAVAPIPE_ICD.to_string());
    plan.notes.push(
        "software Vulkan requested: lavapipe ICD supplied to the Flatpak sandbox, no GL-only path"
            .to_string(),
    );
}

impl Drop for SoberManager {
    fn drop(&mut self) {
        let projects: Vec<String> = self.runs.keys().cloned().collect();
        for project in projects {
            let _ = self.stop(&project);
        }
    }
}

/// Flatpak strips inherited environment variables it does not know about - observed
/// directly: `VK_ICD_FILENAMES` arrived empty while `LIBGL_ALWAYS_SOFTWARE` arrived
/// intact. These keys are re-applied as `--env=KEY=VALUE` on the launcher command.
pub fn flatpak_env_args(plan: &SoberPlan) -> Vec<String> {
    [
        "DISPLAY",
        "WAYLAND_DISPLAY",
        "GDK_BACKEND",
        "SDL_VIDEODRIVER",
        "VK_ICD_FILENAMES",
        "PULSE_SINK",
        // libsecret reads the existing Roblox login from this bus. Flatpak must
        // receive it explicitly, not rely on inheritance of an unknown key.
        "DBUS_SESSION_BUS_ADDRESS",
    ]
    .iter()
    .filter_map(|key| {
        plan.env
            .get(*key)
            .map(|value| format!("--env={key}={value}"))
    })
    .collect()
}

// --------------------------------------------------------- headless cage launch

/// Sandbox flags for the `flatpak run` command of a headless-Wayland run.
/// `--socket=wayland` exposes the *private* compositor socket and `--device=dri`
/// passes the render node through; neither is granted to the legacy Xvfb path.
pub fn flatpak_sandbox_args(plan: &SoberPlan) -> Vec<String> {
    if plan.backend != "headless-wayland" {
        return Vec::new();
    }
    vec!["--socket=wayland".to_string(), "--device=dri".to_string()]
}

/// Host-side environment applied to the `flatpak run` launcher so that
/// `--socket=wayland` resolves against cage's private socket and runtime dir.
/// The owner's `wayland-1` and any `DISPLAY` are never passed. Fail-closed:
/// an invalid/foreign socket yields an empty override set.
pub fn wayland_launcher_env(plan: &SoberPlan) -> BTreeMap<String, String> {
    let mut env = BTreeMap::new();
    if plan.backend != "headless-wayland" {
        return env;
    }
    let Some(socket) = plan.wayland_display.as_deref() else {
        return env;
    };
    if !valid_private_socket(socket) {
        return env;
    }
    env.insert("WAYLAND_DISPLAY".to_string(), socket.to_string());
    if let Some(base) = plan.env.get("XDG_RUNTIME_DIR") {
        let base = Path::new(base);
        let dir = if base.file_name().and_then(|n| n.to_str()) == Some(socket) {
            Some(base.to_path_buf())
        } else {
            private_wayland_runtime_dir(base, socket).ok()
        };
        if let Some(dir) = dir {
            env.insert("XDG_RUNTIME_DIR".to_string(), dir.display().to_string());
        }
    }
    env
}

/// The complete `flatpak run` argv (program excluded) for a plan. Public so a
/// test can assert the exact command, not just a substring of it.
pub fn sober_launch_args(place_id: Option<&str>, plan: &SoberPlan) -> Vec<String> {
    let mut args = vec!["run".to_string()];
    args.extend(flatpak_sandbox_args(plan));
    // Flatpak strips inherited VK_ICD_FILENAMES / WAYLAND_DISPLAY / PULSE_SINK
    // (observed); every confinement key is re-applied with explicit --env=.
    args.extend(flatpak_env_args(plan));
    args.push(SOBER_FLATPAK_APP.to_string());
    if let Some(place) = place_id.map(str::trim).filter(|p| valid_place_id(p)) {
        args.push(roblox_game_url(place));
    }
    args
}

/// True only for `openro-sober-<digits>`: a socket name this runner owns.
pub fn valid_private_socket(socket: &str) -> bool {
    let Some(rest) = socket.strip_prefix(SOBER_WAYLAND_PREFIX) else {
        return false;
    };
    let all_digits = |s: &str| !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit());
    if all_digits(rest) {
        return true;
    }
    // v1.44.0: multiple runs in one process append a unique -<seq> suffix.
    let mut parts = rest.splitn(2, '-');
    all_digits(parts.next().unwrap_or_default()) && all_digits(parts.next().unwrap_or_default())
}

/// The private XDG_RUNTIME_DIR of one headless run. It is a dedicated child of
/// the caller's runtime dir, so the owner's `wayland-1` is never reachable.
pub fn private_wayland_runtime_dir(base: &Path, socket: &str) -> Result<PathBuf, String> {
    if !valid_private_socket(socket) {
        return Err(format!("refusing a non-private Wayland socket '{socket}'"));
    }
    Ok(base.join(socket))
}

/// Exact environment for a private headless `cage` compositor.
///
/// Cage 0.3.1 creates its socket with `wl_display_add_socket_auto` (always
/// `wayland-N` inside XDG_RUNTIME_DIR), so the private name must be exposed by a
/// symlink, not by a `--socket` flag (which cage rejects as an invalid option).
pub fn cage_headless_env(
    socket: &str,
    runtime_dir: &Path,
) -> Result<BTreeMap<String, String>, String> {
    if !valid_private_socket(socket) {
        return Err(format!("refusing a non-private Wayland socket '{socket}'"));
    }
    let mut env = BTreeMap::new();
    env.insert("WLR_BACKENDS".to_string(), "headless".to_string());
    env.insert("WLR_LIBINPUT_NO_DEVICES".to_string(), "1".to_string());
    env.insert("WAYLAND_DISPLAY".to_string(), socket.to_string());
    env.insert(
        "XDG_RUNTIME_DIR".to_string(),
        runtime_dir.display().to_string(),
    );
    Ok(env)
}

/// The exact compositor launch: program, argv and env, built from pure data.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct CompositorLaunch {
    pub program: String,
    pub args: Vec<String>,
    pub env: BTreeMap<String, String>,
}

/// Build a private headless-compositor launch. Cage is preferred and gets no
/// `--socket` flag; other compositors keep their native socket arguments.
pub fn headless_compositor_launch(
    binary: &str,
    socket: &str,
    runtime_dir: &Path,
) -> Result<CompositorLaunch, String> {
    if !valid_private_socket(socket) {
        return Err(format!("refusing a non-private Wayland socket '{socket}'"));
    }
    let env = if binary.contains("cage") {
        cage_headless_env(socket, runtime_dir)?
    } else {
        let mut env = BTreeMap::new();
        env.insert("WAYLAND_DISPLAY".to_string(), socket.to_string());
        env.insert(
            "XDG_RUNTIME_DIR".to_string(),
            runtime_dir.display().to_string(),
        );
        env
    };
    let args = if binary.contains("cage") {
        // Cage 0.3.1: `--socket` is an invalid option; the socket lives at
        // XDG_RUNTIME_DIR/wayland-0 and is aliased to our private name.
        Vec::new()
    } else if binary.contains("weston") {
        vec![
            "--backend=headless".to_string(),
            "--socket".to_string(),
            socket.to_string(),
        ]
    } else if binary.contains("gamescope") {
        vec!["--wayland-display".to_string(), socket.to_string()]
    } else {
        vec!["--socket".to_string(), socket.to_string()]
    };
    Ok(CompositorLaunch {
        program: binary.to_string(),
        args,
        env,
    })
}

/// Create the private runtime dir and alias `openro-sober-<pid>` to the socket
/// cage will create (`wayland-0`). The symlink is created before spawn so there
/// is no race with a client connecting.
#[cfg(unix)]
fn prepare_wayland_runtime(runtime_dir: &Path, socket: &str) -> Result<(), String> {
    if !valid_private_socket(socket) {
        return Err(format!("refusing a non-private Wayland socket '{socket}'"));
    }
    std::fs::create_dir_all(runtime_dir)
        .map_err(|e| format!("create private Wayland runtime dir: {e}"))?;
    {
        use std::os::unix::fs::PermissionsExt;
        std::fs::set_permissions(runtime_dir, std::fs::Permissions::from_mode(0o700))
            .map_err(|e| format!("chmod private Wayland runtime dir: {e}"))?;
    }
    let alias = runtime_dir.join(socket);
    if alias.symlink_metadata().is_ok() {
        let _ = std::fs::remove_file(&alias);
    }
    std::os::unix::fs::symlink("wayland-0", &alias)
        .map_err(|e| format!("create private Wayland socket alias: {e}"))?;
    Ok(())
}

#[cfg(not(unix))]
fn prepare_wayland_runtime(_runtime_dir: &Path, _socket: &str) -> Result<(), String> {
    Err("private headless Wayland compositors are only supported on Unix".to_string())
}

/// Remove only the alias and runtime dir this run created.
fn cleanup_wayland_runtime(runtime_dir: &Path, socket: &str) -> Result<(), String> {
    if !valid_private_socket(socket) {
        return Err(format!("refusing a non-private Wayland socket '{socket}'"));
    }
    let _ = std::fs::remove_file(runtime_dir.join(socket));
    // Guard on the exact private dir name: only this run's runtime dir may go.
    // Cage leaves wayland-0 and its lock behind after exit, so a plain
    // remove_dir would fail and strand the dir.
    if runtime_dir.file_name().and_then(|n| n.to_str()) == Some(socket) {
        let _ = std::fs::remove_dir_all(runtime_dir);
    }
    Ok(())
}

/// Wait for cage's `wayland-0` inside the *private* runtime dir.
fn wait_for_wayland_socket(runtime_dir: &Path, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    let socket = runtime_dir.join("wayland-0");
    while Instant::now() < deadline {
        if socket.exists() {
            return true;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    false
}

/// The Roblox join deep link Sober registers as an `x-scheme-handler`.
///
/// A `https://www.roblox.com/games/<id>` link is not a join deep link: the live
/// 1.40.0 run logged `couldn't enter game from URI; will load into app instead`
/// and reported `place_id: 0`. The official `roblox://experiences/start`
/// URI enters the requested place.
pub fn roblox_game_url(place_id: &str) -> String {
    format!("roblox://experiences/start?placeId={place_id}")
}

/// True when `geometry` looks like `WxHxD`.
pub fn is_valid_geometry(geometry: &str) -> bool {
    let parts: Vec<&str> = geometry.split('x').collect();
    parts.len() == 3
        && parts
            .iter()
            .all(|p| !p.is_empty() && p.bytes().all(|b| b.is_ascii_digit()))
}

/// True when a PID is still present in `/proc`.
pub fn pid_alive(pid: u32) -> bool {
    Path::new(&format!("/proc/{pid}")).exists()
}

/// Tear down the OpenRO silent sink with ownership checks.
///
/// Only the exact module index this process created may be unloaded; a sink
/// that already existed before OpenRO ran is reused and left in place. No
/// process-pattern matching is involved.
pub fn unload_null_sink() -> Result<bool, String> {
    // Ownership-checked: studio_audio tracks the exact module index OpenRO
    // created (via ensure_null_sink). A pre-existing owner sink is reused and
    // NEVER unloaded, and no process-pattern matching is involved.
    Ok(crate::studio_audio::drop_null_sink(
        crate::studio_audio::NULL_SINK_NAME,
    ))
}

/// Start a private headless compositor. Its PID is owned by the Sober run and is
/// stopped by exact PID in `stop`; no process pattern is ever used.
fn spawn_headless_compositor(
    binary: &str,
    socket: &str,
    runtime_dir: &Path,
) -> Result<Child, String> {
    let launch = headless_compositor_launch(binary, socket, runtime_dir)?;
    let mut cmd = crate::spawn::host(&launch.program);
    cmd.args(&launch.args);
    for (key, value) in &launch.env {
        cmd.env(key, value);
    }
    cmd.stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    cmd.spawn()
        .map_err(|e| format!("failed to spawn headless compositor {binary}: {e}"))
}

/// Signal one PID: `SIGTERM`, a bounded wait, then `SIGKILL`.
///
/// A reaped-but-not-yet-waited process (a zombie) counts as stopped here; the final
/// zero-orphan check looks at `/proc` after the children have been reaped.
fn signal_pid(pid: u32, role: &str) -> StoppedPid {
    if !pid_alive(pid) {
        return StoppedPid {
            pid,
            role: role.to_string(),
            signal: "none".to_string(),
            gone: true,
        };
    }
    let _ = crate::spawn::host("kill")
        .args(["-TERM", &pid.to_string()])
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
    let deadline = Instant::now() + Duration::from_secs(4);
    while Instant::now() < deadline && pid_running(pid) {
        std::thread::sleep(Duration::from_millis(100));
    }
    let signal = if pid_running(pid) {
        let _ = crate::spawn::host("kill")
            .args(["-KILL", &pid.to_string()])
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status();
        "SIGKILL".to_string()
    } else {
        "SIGTERM".to_string()
    };
    let deadline = Instant::now() + Duration::from_secs(3);
    while Instant::now() < deadline && pid_running(pid) {
        std::thread::sleep(Duration::from_millis(100));
    }
    StoppedPid {
        pid,
        role: role.to_string(),
        signal,
        gone: !pid_alive(pid),
    }
}

/// True when the PID is still executing (a zombie that is waiting to be reaped is not).
pub fn pid_running(pid: u32) -> bool {
    let Ok(text) = std::fs::read_to_string(format!("/proc/{pid}/stat")) else {
        return false;
    };
    // The state letter follows the (possibly space-containing) comm field.
    let Some(close) = text.rfind(')') else {
        return false;
    };
    let state = text[close + 1..].trim_start().chars().next().unwrap_or('?');
    state != 'Z' && state != 'X'
}

/// Kill and reap a child OpenRO spawned.
fn stop_child(child: &mut Option<Child>) {
    if let Some(c) = child.as_mut() {
        let _ = c.kill();
        let _ = c.wait();
    }
    *child = None;
}

/// Every descendant PID of `pid` (read from `/proc`), breadth first.
pub fn descendant_pids(pid: u32) -> Vec<u32> {
    let mut found = Vec::new();
    let mut queue = vec![pid];
    let mut seen = vec![pid];
    while let Some(current) = queue.pop() {
        let Ok(tasks) = std::fs::read_dir(format!("/proc/{current}/task")) else {
            continue;
        };
        for task in tasks.flatten() {
            let Ok(children) = std::fs::read_to_string(task.path().join("children")) else {
                continue;
            };
            for token in children.split_whitespace() {
                let Ok(child_pid) = token.parse::<u32>() else {
                    continue;
                };
                if seen.contains(&child_pid) {
                    continue;
                }
                seen.push(child_pid);
                found.push(child_pid);
                queue.push(child_pid);
            }
        }
    }
    found
}

/// Wait for the Sober application process to appear under `root_pid`.
fn wait_for_sober_pid(root_pid: u32, timeout: Duration) -> Option<u32> {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        for pid in descendant_pids(root_pid) {
            let Ok(cmdline) = std::fs::read_to_string(format!("/proc/{pid}/cmdline")) else {
                continue;
            };
            let cmdline = cmdline.replace('\0', " ").to_ascii_lowercase();
            if cmdline.contains("sober") || cmdline.contains("org.vinegarhq.sober") {
                return Some(pid);
            }
        }
        std::thread::sleep(Duration::from_millis(150));
    }
    None
}

/// Wait until the X11 socket for `display` appears.
fn wait_for_x11(display: &str, timeout: Duration) -> bool {
    let deadline = Instant::now() + timeout;
    while Instant::now() < deadline {
        if crate::studio_confinement::x11_socket_exists(display) {
            return true;
        }
        std::thread::sleep(Duration::from_millis(120));
    }
    false
}

// ------------------------------------------------------------------ screenshots

/// Capture the root window of `display` into `out_path` as a PNG.
///
/// `ffmpeg -f x11grab` is preferred: the private display is pinned both in the
/// input string and in the child's `DISPLAY`, so a capture can never reach the
/// owner's desktop. ImageMagick `import` is the fallback. Neither tool reads the
/// host display.
pub fn capture_screenshot(
    display: &str,
    geometry: &str,
    out_path: &Path,
) -> Result<SoberScreenshot, String> {
    if let Some(parent) = out_path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let (width, height) = geometry_size(geometry);
    let tool = if which("ffmpeg").is_some() {
        "ffmpeg"
    } else if which("import").is_some() {
        "import"
    } else {
        return Err(
            "no screenshot tool found (install ffmpeg or ImageMagick's 'import')".to_string(),
        );
    };
    let result = if tool == "ffmpeg" {
        crate::spawn::host("ffmpeg")
            .args(["-y", "-f", "x11grab"])
            .arg("-video_size")
            .arg(format!("{width}x{height}"))
            .arg("-i")
            .arg(display)
            .args(["-frames:v", "1"])
            .arg(out_path)
            .env("DISPLAY", display)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
    } else {
        crate::spawn::host("import")
            .args(["-display", display, "-window", "root"])
            .arg(out_path)
            .env("DISPLAY", display)
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .status()
    };
    match result {
        Ok(status) if status.success() => {}
        Ok(status) => return Err(format!("{tool} failed to capture {display}: {status}")),
        Err(e) => return Err(format!("{tool} could not be started: {e}")),
    }
    let bytes = std::fs::read(out_path).map_err(|e| format!("could not read the capture: {e}"))?;
    let (w, h) = png_size(&bytes).ok_or_else(|| "the capture is not a readable PNG".to_string())?;
    Ok(SoberScreenshot {
        path: out_path.display().to_string(),
        abs_path: out_path.display().to_string(),
        width: w,
        height: h,
        tool: tool.to_string(),
        display: display.to_string(),
    })
}

/// True when a PNG has a lit pixel and at least two distinct pixel colours.
///
/// A freshly started Xvfb root is one flat black frame; accepting that as a
/// playtest frame is the screenshot-timing bug this guard closes.
pub fn png_has_visible_content(bytes: &[u8]) -> bool {
    let Ok((w, h, rgba)) = crate::png_io::decode_rgba(bytes) else {
        return false;
    };
    if w == 0 || h == 0 {
        return false;
    }
    // The X cursor alone paints a handful of white pixels on a blank Xvfb root.
    // Require at least 0.2% lit pixels as well as more than one colour.
    let min_lit = std::cmp::max(32usize, (w as usize * h as usize) / 500);
    let mut first: Option<[u8; 3]> = None;
    let mut distinct = false;
    let mut lit = 0usize;
    for px in rgba.iter() {
        let rgb = [px[0], px[1], px[2]];
        if rgb[0] > 16 || rgb[1] > 16 || rgb[2] > 16 {
            lit += 1;
        }
        if let Some(base) = first {
            if base != rgb {
                distinct = true;
            }
        } else {
            first = Some(rgb);
        }
    }
    lit >= min_lit && distinct
}

/// Detect the Sober GUI crash dialog from its pixel signature.
///
/// The saved v1.41 crash frame is a uniform grey panel (54,54,58) with white text
/// covering ~45% of an otherwise black 1280x720 root. A gameplay frame has neither
/// the flat panel nor the black half. Signature-only: no OCR binary is required.
pub fn detect_crash_dialog(bytes: &[u8]) -> Option<String> {
    let Ok((w, h, rgba)) = crate::png_io::decode_rgba(bytes) else {
        return None;
    };
    if w == 0 || h == 0 {
        return None;
    }
    let mut panel = 0usize;
    let mut black = 0usize;
    let mut white = 0usize;
    for px in rgba.iter() {
        let (r, g, b) = (px[0], px[1], px[2]);
        if (40..=90).contains(&r)
            && (40..=90).contains(&g)
            && (44..=98).contains(&b)
            && r.abs_diff(g) <= 5
            && b.abs_diff(g) <= 10
        {
            panel += 1;
        }
        if r <= 16 && g <= 16 && b <= 16 {
            black += 1;
        }
        if r >= 200 && g >= 200 && b >= 200 {
            white += 1;
        }
    }
    let total = w as f64 * h as f64;
    if panel as f64 / total > 0.20
        && black as f64 / total > 0.20
        && white as f64 / total > 0.002
    {
        Some(
            "grey crash panel with white text over a black root (no supported graphics device)"
                .to_string(),
        )
    } else {
        None
    }
}

/// Recognize the fatal graphics strings written by Sober / Roblox.
pub fn crash_marker_in_text(text: &str) -> Option<String> {
    let lower = text.to_ascii_lowercase();
    [
        "couldn't find a supported graphics device",
        "could not find a supported graphics device",
        "no supported graphics device",
        "trying to show gui error dialog",
    ]
    .iter()
    .find(|marker| lower.contains(**marker))
    .map(|marker| marker.to_string())
}

/// Detect a graphics crash written after `baseline` was captured at run start.
///
/// Only bytes appended since the run started are examined, so an older crash in
/// `latest.log` cannot poison a new run.
pub fn graphics_crash_since(baseline: &HashMap<PathBuf, u64>) -> Option<String> {
    for path in sober_log_paths() {
        let Ok(bytes) = std::fs::read(&path) else {
            continue;
        };
        let offset = baseline.get(&path).copied().unwrap_or(0) as usize;
        if offset >= bytes.len() {
            continue;
        }
        if let Some(marker) = crash_marker_in_text(&String::from_utf8_lossy(&bytes[offset..])) {
            return Some(format!("{}: {marker}", path.display()));
        }
    }
    None
}

/// The sizes of the Sober logs at this instant, used as a crash-detection baseline.
pub fn sober_log_baseline() -> HashMap<PathBuf, u64> {
    sober_log_paths()
        .into_iter()
        .filter_map(|path| {
            let size = path.metadata().ok()?.len();
            Some((path, size))
        })
        .collect()
}

/// Fail-closed frame gate: a PNG counts as gameplay only when it has visible
/// content *and* does not carry the crash-dialog signature.
pub fn gameplay_frame_guard(bytes: &[u8]) -> Result<(), String> {
    if let Some(reason) = detect_crash_dialog(bytes) {
        return Err(format!("crash dialog is not gameplay: {reason}"));
    }
    if !png_has_visible_content(bytes) {
        return Err("blank frame is not gameplay".to_string());
    }
    Ok(())
}

/// Capture until the private display shows real content, or time out.
///
/// The one-shot capture in v1.40.0 returned a valid PNG of a blank Xvfb root,
/// so the API reported success with an all-black frame.
pub fn capture_screenshot_when_visible(
    display: &str,
    geometry: &str,
    out_path: &Path,
    timeout: Duration,
) -> Result<SoberScreenshot, String> {
    let deadline = Instant::now() + timeout;
    loop {
        let shot = capture_screenshot(display, geometry, out_path)?;
        let bytes =
            std::fs::read(out_path).map_err(|e| format!("could not read the capture: {e}"))?;
        if let Some(reason) = detect_crash_dialog(&bytes) {
            let _ = std::fs::remove_file(out_path);
            return Err(format!(
                "Sober crash dialog on {display} is not gameplay: {reason}"
            ));
        }
        match gameplay_frame_guard(&bytes) {
            Ok(()) => return Ok(shot),
            Err(_) => {
                // Fail-closed: a rejected frame is never left on disk as proof.
                let _ = std::fs::remove_file(out_path);
                if Instant::now() >= deadline {
                    return Err(format!(
                        "the private display {display} stayed blank ({}x{}); no playtest frame was ready",
                        shot.width, shot.height
                    ));
                }
                std::thread::sleep(Duration::from_millis(400));
            }
        }
    }
}

// --------------------------------------------------- private Wayland capture

/// Prefix marking an immediate, non-retryable crash rejection from the
/// private-Wayland capture path.
const WAYLAND_CRASH_SENTINEL: &str = "crash-dialog:";

/// Plausible output dimensions for a compositor frame (guards against a stub).
pub fn valid_frame_dimensions(width: u32, height: u32) -> bool {
    (64..=16_384).contains(&width) && (64..=16_384).contains(&height)
}

/// Capture a lossless frame from a private headless Wayland compositor with grim.
/// Both the socket name and the runtime dir are private to this run; the owner's
/// wayland-1 is never passed. Fails closed on a bad PNG, blank frame, implausible
/// size or crash dialog.
pub fn capture_wayland_screenshot(
    socket: &str,
    runtime_dir: &Path,
    out_path: &Path,
) -> Result<SoberScreenshot, String> {
    if !valid_private_socket(socket) {
        return Err(format!("refusing a non-private Wayland socket '{socket}'"));
    }
    if which("grim").is_none() {
        return Err("no Wayland screenshot tool found (install grim)".to_string());
    }
    if let Some(parent) = out_path.parent() {
        let _ = std::fs::create_dir_all(parent);
    }
    let status = crate::spawn::host("grim")
        .arg(out_path)
        .env("WAYLAND_DISPLAY", socket)
        .env("XDG_RUNTIME_DIR", runtime_dir)
        .stdin(Stdio::null())
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map_err(|e| format!("grim could not be started: {e}"))?;
    if !status.success() {
        let _ = std::fs::remove_file(out_path);
        return Err(format!("grim failed to capture {socket}: {status}"));
    }
    let bytes = std::fs::read(out_path).map_err(|e| format!("could not read the capture: {e}"))?;
    let (width, height) =
        png_size(&bytes).ok_or_else(|| "the grim capture is not a readable PNG".to_string())?;
    if !valid_frame_dimensions(width, height) {
        let _ = std::fs::remove_file(out_path);
        return Err(format!(
            "implausible frame dimensions {width}x{height} on {socket}"
        ));
    }
    if let Some(reason) = detect_crash_dialog(&bytes) {
        let _ = std::fs::remove_file(out_path);
        return Err(format!("{WAYLAND_CRASH_SENTINEL} {reason}"));
    }
    if let Err(reason) = gameplay_frame_guard(&bytes) {
        let _ = std::fs::remove_file(out_path);
        return Err(format!(
            "the private Wayland frame {socket} is not gameplay: {reason}"
        ));
    }
    Ok(SoberScreenshot {
        path: out_path.display().to_string(),
        abs_path: out_path.display().to_string(),
        width,
        height,
        tool: "grim".to_string(),
        display: socket.to_string(),
    })
}

/// Retry grim until a real gameplay frame appears, or fail closed at the
/// deadline. A crash dialog is never retried: it is an immediate failure.
pub fn capture_wayland_frame_when_visible(
    socket: &str,
    runtime_dir: &Path,
    out_path: &Path,
    timeout: Duration,
) -> Result<SoberScreenshot, String> {
    let deadline = Instant::now() + timeout;
    loop {
        match capture_wayland_screenshot(socket, runtime_dir, out_path) {
            Ok(shot) => return Ok(shot),
            Err(reason) if reason.starts_with(WAYLAND_CRASH_SENTINEL) => return Err(reason),
            Err(reason) => {
                if Instant::now() >= deadline {
                    return Err(format!(
                        "no gameplay frame on private Wayland {socket}: {reason}"
                    ));
                }
                std::thread::sleep(Duration::from_millis(400));
            }
        }
    }
}

/// Read the width/height out of a PNG header.
pub fn png_size(bytes: &[u8]) -> Option<(u32, u32)> {
    if bytes.len() < 24 || &bytes[0..8] != b"\x89PNG\r\n\x1a\n" {
        return None;
    }
    let width = u32::from_be_bytes([bytes[16], bytes[17], bytes[18], bytes[19]]);
    let height = u32::from_be_bytes([bytes[20], bytes[21], bytes[22], bytes[23]]);
    Some((width, height))
}

/// The pixel size of a `WxHxD` geometry string.
pub fn geometry_size(geometry: &str) -> (u32, u32) {
    let parts: Vec<&str> = geometry.split('x').collect();
    let width = parts.first().and_then(|p| p.parse().ok()).unwrap_or(1280);
    let height = parts.get(1).and_then(|p| p.parse().ok()).unwrap_or(720);
    (width, height)
}

fn which(bin: &str) -> Option<PathBuf> {
    let path = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path) {
        let p = dir.join(bin);
        if p.is_file() {
            return Some(p);
        }
    }
    None
}

// ------------------------------------------------------------------- log parsing

/// Hydration counters parsed out of the Roblox client log.
#[derive(Clone, Debug, Default, Serialize)]
pub struct HydrationReport {
    /// The raw hydration lines that were found.
    pub stats: String,
    /// How many props the client hydrated.
    pub props_hydrated: u32,
    /// How many placeholders the client kept.
    pub placeholder_kept: u32,
}

/// Structured Sober / Roblox client log analysis.
#[derive(Clone, Debug, Default, Serialize)]
pub struct SoberLogReport {
    /// Fatal Luau / script errors.
    pub fatal_luau_errors: Vec<String>,
    /// Asset load failures.
    pub asset_load_errors: Vec<String>,
    /// UI hydration counters.
    pub hydration: HydrationReport,
    /// Every other client error.
    pub client_errors: Vec<String>,
    /// True when a fatal graphics-device crash was logged.
    pub graphics_crash: bool,
    /// Pre-existing untracked Sober instance (report-only, never a graphics crash).
    pub existing_sober_instance: Option<ExistingSoberInstance>,
    /// The lines that triggered `graphics_crash`.
    pub crash_lines: Vec<String>,
    /// The tail of the log (raw text).
    pub raw_tail: String,
    /// The log files that were read.
    pub sources: Vec<String>,
}

impl SoberLogReport {
    pub fn to_json(&self) -> Value {
        json!({
            "fatal_luau_errors": self.fatal_luau_errors,
            "asset_load_errors": self.asset_load_errors,
            "hydration": {
                "stats": self.hydration.stats,
                "props_hydrated": self.hydration.props_hydrated,
                "placeholder_kept": self.hydration.placeholder_kept,
            },
            "client_errors": self.client_errors,
            "graphics_crash": self.graphics_crash,
            "existing_sober_instance": self.existing_sober_instance.as_ref().map(|d| d.to_json()),
            "crash_lines": self.crash_lines,
            "raw_tail": self.raw_tail,
            "sources": self.sources,
        })
    }
}

/// The Sober log folder on this host.
pub fn sober_log_dir() -> PathBuf {
    std::env::var_os("HOME")
        .map(PathBuf::from)
        .unwrap_or_default()
        .join(SOBER_LOG_SUBDIR)
}

/// The Roblox client log folder on this host.
pub fn sober_client_log_dir() -> PathBuf {
    std::env::var_os("HOME")
        .map(PathBuf::from)
        .unwrap_or_default()
        .join(SOBER_CLIENT_LOG_SUBDIR)
}

/// The log files the runner reads: the Sober log plus the newest Roblox client log.
pub fn sober_log_paths() -> Vec<PathBuf> {
    let mut paths = Vec::new();
    let latest = sober_log_dir().join("latest.log");
    if latest.is_file() {
        paths.push(latest);
    }
    let client_dir = sober_client_log_dir();
    if let Ok(entries) = std::fs::read_dir(&client_dir) {
        let mut files: Vec<(std::time::SystemTime, PathBuf)> = entries
            .flatten()
            .filter(|e| e.path().is_file())
            .filter_map(|e| {
                let modified = e.metadata().ok()?.modified().ok()?;
                Some((modified, e.path()))
            })
            .collect();
        files.sort_by(|a, b| b.0.cmp(&a.0));
        if let Some((_, path)) = files.into_iter().next() {
            paths.push(path);
        }
    }
    paths
}

// --------------------------------------- pre-existing untracked Sober instances

/// A Sober instance OpenRO did not track. Detection is report-only: no PID in
/// this diagnostic is ever signalled or killed.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct ExistingSoberInstance {
    /// Exact PIDs named by the diagnostic (never killed).
    pub pids: Vec<u32>,
    /// Exact identifiers named by the diagnostic.
    pub identifiers: Vec<String>,
    /// The raw lines that produced the diagnostic.
    pub lines: Vec<String>,
}

impl ExistingSoberInstance {
    pub fn to_json(&self) -> Value {
        json!({ "pids": self.pids, "identifiers": self.identifiers, "lines": self.lines })
    }

    fn merge_line(&mut self, line: &str) {
        if !self.lines.iter().any(|l| l == line) {
            self.lines.push(line.to_string());
        }
        for pid in pids_in_text(line) {
            if !self.pids.contains(&pid) {
                self.pids.push(pid);
            }
        }
        for id in sober_identifiers_in_text(line) {
            if !self.identifiers.contains(&id) {
                self.identifiers.push(id);
            }
        }
    }
}

/// True when a line reports an already-running / pre-existing Sober instance.
pub fn existing_sober_instance_marker(line: &str) -> bool {
    let lower = line.to_ascii_lowercase();
    [
        "another instance of sober",
        "sober is already running",
        "sober instance is already running",
        "existing sober instance",
        "existing instance of sober",
        "sober is already open",
    ]
    .iter()
    .any(|marker| lower.contains(marker))
}

/// Parse PIDs written after a `pid` token (`pid 123`, `PID=123`, `pid:123`).
pub fn pids_in_text(text: &str) -> Vec<u32> {
    let lower = text.to_ascii_lowercase();
    let bytes = lower.as_bytes();
    let mut pids = Vec::new();
    for (idx, _) in lower.match_indices("pid") {
        if idx > 0 && bytes[idx - 1].is_ascii_alphanumeric() {
            continue;
        }
        let mut pos = idx + 3;
        while matches!(bytes.get(pos), Some(b' ') | Some(b'=') | Some(b':') | Some(b'#') | Some(b'(')) {
            pos += 1;
        }
        let start = pos;
        while matches!(bytes.get(pos), Some(b) if b.is_ascii_digit()) {
            pos += 1;
        }
        if pos > start {
            if let Ok(pid) = text[start..pos].parse::<u32>() {
                if pid > 0 && !pids.contains(&pid) {
                    pids.push(pid);
                }
            }
        }
    }
    pids
}

/// Exact Sober identifiers named in a line (app id and process tokens).
pub fn sober_identifiers_in_text(text: &str) -> Vec<String> {
    let mut ids = Vec::new();
    for token in text.split(|c: char| !(c.is_ascii_alphanumeric() || c == '.' || c == '-' || c == '_')) {
        if token.is_empty() {
            continue;
        }
        if token.to_ascii_lowercase().contains("sober") && !ids.contains(&token.to_string()) {
            ids.push(token.to_string());
        }
    }
    ids
}

/// Pure classification of diagnostic lines. Existing-instance lines are kept
/// out of `graphics_crash`: an untracked instance is not a graphics crash.
pub fn existing_sober_instance_from_text(text: &str) -> Option<ExistingSoberInstance> {
    let mut diag = ExistingSoberInstance::default();
    for line in text.lines().map(str::trim).filter(|l| existing_sober_instance_marker(l)) {
        diag.merge_line(line);
    }
    (!diag.lines.is_empty()).then_some(diag)
}

/// True when a `/proc` cmdline names a Sober process, not merely a test file
/// whose name happens to contain "sober".
pub fn sober_instance_identifier(cmdline: &str) -> Option<String> {
    let lower = cmdline.replace('\0', " ").to_ascii_lowercase();
    if lower.contains("org.vinegarhq.sober") {
        return Some("org.vinegarhq.Sober".to_string());
    }
    for token in lower.split_whitespace() {
        let base = token.rsplit('/').next().unwrap_or(token).trim_matches('"');
        if base == "sober" || base.starts_with("sober-") {
            return Some(base.to_string());
        }
    }
    None
}

/// Pre-flight scan for pre-existing untracked Sober processes. Report only:
/// exact PIDs and identifiers are returned; no process is signalled.
pub fn untracked_sober_instances(tracked: &[u32]) -> Option<ExistingSoberInstance> {
    let mut diag = ExistingSoberInstance::default();
    let self_pid = std::process::id();
    let Ok(entries) = std::fs::read_dir("/proc") else {
        return None;
    };
    for entry in entries.flatten() {
        let Ok(pid) = entry.file_name().to_string_lossy().parse::<u32>() else {
            continue;
        };
        if pid == self_pid || tracked.contains(&pid) {
            continue;
        }
        let Ok(cmdline) = std::fs::read_to_string(entry.path().join("cmdline")) else {
            continue;
        };
        if let Some(id) = sober_instance_identifier(&cmdline) {
            diag.pids.push(pid);
            if !diag.identifiers.contains(&id) {
                diag.identifiers.push(id.clone());
            }
            diag.lines.push(format!("pid {pid}: {id}"));
        }
    }
    (!diag.pids.is_empty()).then_some(diag)
}

/// Read and analyze the Sober logs. Missing or unreadable logs yield an empty report.
pub fn read_sober_logs() -> SoberLogReport {
    let mut text = String::new();
    let mut sources = Vec::new();
    for path in sober_log_paths() {
        match std::fs::read_to_string(&path) {
            Ok(chunk) => {
                sources.push(path.display().to_string());
                text.push_str(&chunk);
                text.push('\n');
            }
            Err(_) => continue,
        }
    }
    let mut report = analyze_sober_log_text(&text);
    report.sources = sources;
    report
}

/// Analyze log text into the structured report.
pub fn analyze_sober_log_text(text: &str) -> SoberLogReport {
    let mut report = SoberLogReport::default();
    if text.trim().is_empty() {
        return report;
    }
    let lines: Vec<&str> = text.lines().collect();
    let mut hydration_lines: Vec<String> = Vec::new();
    let mut props_hydrated = 0u32;
    let mut placeholder_kept = 0u32;

    for line in &lines {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let lower = trimmed.to_ascii_lowercase();
        // A pre-existing, untracked Sober instance is a distinct diagnostic:
        // never misreport it as a fatal graphics crash.
        if existing_sober_instance_marker(trimmed) {
            report
                .existing_sober_instance
                .get_or_insert_with(ExistingSoberInstance::default)
                .merge_line(trimmed);
            continue;
        }
        if crash_marker_in_text(trimmed).is_some() {
            report.crash_lines.push(trimmed.to_string());
        }
        let is_fatal = is_fatal_luau(&lower);
        let is_asset = is_asset_load_error(&lower);
        if is_fatal {
            report.fatal_luau_errors.push(trimmed.to_string());
        }
        if is_asset {
            report.asset_load_errors.push(trimmed.to_string());
        }
        if is_client_error(&lower) && !is_fatal && !is_asset {
            report.client_errors.push(trimmed.to_string());
        }
        if lower.contains("hydrat") {
            hydration_lines.push(trimmed.to_string());
            if let Some(n) = count_near(trimmed, &["props hydrated", "props_hydrated", "hydrated props", "propshydrated"]) {
                props_hydrated = props_hydrated.saturating_add(n);
            }
            if let Some(n) = count_near(
                trimmed,
                &[
                    "placeholders kept",
                    "placeholder kept",
                    "placeholder_kept",
                    "kept placeholders",
                    "kept placeholder",
                ],
            ) {
                placeholder_kept = placeholder_kept.saturating_add(n);
            }
        }
    }

    report.graphics_crash = !report.crash_lines.is_empty();
    report.hydration = HydrationReport {
        stats: hydration_lines.join(" | "),
        props_hydrated,
        placeholder_kept,
    };
    report.raw_tail = lines
        .iter()
        .rev()
        .take(40)
        .copied()
        .collect::<Vec<&str>>()
        .into_iter()
        .rev()
        .collect::<Vec<&str>>()
        .join("\n");
    report
}

fn is_fatal_luau(lower: &str) -> bool {
    if lower.contains("scripterror") || lower.contains("script error") {
        return true;
    }
    if lower.contains("fatal error") || lower.contains("fatal:") {
        return true;
    }
    lower.contains("luau") && (lower.contains("error") || lower.contains("failed"))
}

fn is_asset_load_error(lower: &str) -> bool {
    const MARKERS: [&str; 8] = [
        "failed to load asset",
        "asset load failed",
        "unable to load asset",
        "could not load asset",
        "couldn't load asset",
        "asseterror",
        "failed to fetch asset",
        "asset load error",
    ];
    MARKERS.iter().any(|m| lower.contains(m))
}

fn is_client_error(lower: &str) -> bool {
    lower.starts_with("error:")
        || lower.contains(",error [dflog::")
        || lower.contains(",error [flog::")
}

/// The number written next to `marker` (before or after it).
fn count_near(line: &str, markers: &[&str]) -> Option<u32> {
    let lower = line.to_ascii_lowercase();
    for marker in markers {
        let Some(idx) = lower.find(marker) else {
            continue;
        };
        let before: String = line[..idx]
            .trim_end()
            .chars()
            .rev()
            .take_while(|c| c.is_ascii_digit())
            .collect();
        if !before.is_empty() {
            if let Ok(n) = before.chars().rev().collect::<String>().parse::<u32>() {
                return Some(n);
            }
        }
        let after = line[idx + marker.len()..].trim_start();
        let after = after.strip_prefix(':').unwrap_or(after).trim_start();
        let digits: String = after.chars().take_while(|c| c.is_ascii_digit()).collect();
        if let Ok(n) = digits.parse::<u32>() {
            return Some(n);
        }
    }
    None
}

// ---------------------------------------------------------------------- helpers

/// The current UTC time as an ISO-8601 string.
pub fn iso_utc_now() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    iso_utc(secs)
}

/// Format a unix timestamp as an ISO-8601 UTC string.
pub fn iso_utc(secs: u64) -> String {
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    let (hour, minute, second) = (rem / 3600, (rem % 3600) / 60, rem % 60);
    // Civil-from-days (Howard Hinnant's algorithm).
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let year = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = if month <= 2 { year + 1 } else { year };
    format!(
        "{year:04}-{month:02}-{day:02}T{hour:02}:{minute:02}:{second:02}Z"
    )
}

// --- v1.45.0 Sober hardening helpers ---

/// A blocked plan carries a machine reason and an owner install hint. It must
/// never launch: no compositor means lavapipe and the real "no supported
/// graphics device" crash dialog, which is not a gameplay proof.
pub fn blocked_plan_error(plan: &SoberPlan) -> Option<String> {
    let reason = plan.blocked.as_deref()?;
    Some(match plan.install_hint.as_deref() {
        Some(hint) if !hint.is_empty() => format!(
            "refusing to launch Sober: {reason}; fix with: {hint}; no process was started"
        ),
        _ => format!("refusing to launch Sober: {reason}; no process was started"),
    })
}

/// Teardown decision for the Sober silent sink: only a module this process
/// created may be unloaded. A pre-existing owner sink is reused and survives.
pub fn sober_null_sink_teardown(
    created_index: Option<&str>,
    observed_index: Option<&str>,
) -> crate::studio_audio::NullSinkTeardown {
    crate::studio_audio::null_sink_teardown_decision(
        crate::studio_audio::NULL_SINK_NAME,
        created_index,
        observed_index,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn iso_utc_formats_a_known_timestamp() {
        assert_eq!(iso_utc(0), "1970-01-01T00:00:00Z");
        assert_eq!(iso_utc(1_700_000_000), "2023-11-14T22:13:20Z");
    }

    #[test]
    fn geometry_parsing() {
        assert!(is_valid_geometry("1280x720x24"));
        assert!(!is_valid_geometry("1280x720"));
        assert!(!is_valid_geometry("axbxcx24"));
        assert_eq!(geometry_size("1280x720x24"), (1280, 720));
    }

    #[test]
    fn png_size_reads_the_header() {
        let mut png = vec![0u8; 24];
        png[0..8].copy_from_slice(b"\x89PNG\r\n\x1a\n");
        png[16..20].copy_from_slice(&640u32.to_be_bytes());
        png[20..24].copy_from_slice(&480u32.to_be_bytes());
        assert_eq!(png_size(&png), Some((640, 480)));
        assert_eq!(png_size(&[0u8; 4]), None);
    }

    #[test]
    fn empty_log_analysis_is_clean() {
        let report = analyze_sober_log_text("");
        assert!(report.fatal_luau_errors.is_empty());
        assert!(report.asset_load_errors.is_empty());
        assert!(report.client_errors.is_empty());
        assert!(report.raw_tail.is_empty());
    }

    #[test]
    fn v145_blocked_plan_fails_closed_before_spawn() {
        let mut plan = plan_sober_spawn_with_probes(
            &BTreeMap::from([
                ("DISPLAY".to_string(), ":0".to_string()),
                ("XDG_RUNTIME_DIR".to_string(), "/run/user/1000".to_string()),
            ]),
            ":0",
            "muted",
            false,
            false,
            &[],
        );
        plan.blocked = Some("missing_host_compositor".to_string());
        plan.install_hint = Some("sudo pacman -S cage".to_string());
        let err = blocked_plan_error(&plan).expect("a blocked plan must refuse to launch");
        assert!(err.contains("missing_host_compositor"), "{err}");
        assert!(err.contains("sudo pacman -S cage"), "{err}");
        let mut good = plan.clone();
        good.blocked = None;
        assert_eq!(blocked_plan_error(&good), None);
        // start() must consult the guard before spawning any process.
        let src = include_str!("sober_runner.rs");
        let start = src.find("pub fn start(&mut self, req: &SoberStartRequest)").expect("start");
        let first_spawn = start + src[start..]
            .find("spawn_xvfb(&plan.display")
            .expect("first spawn") as usize;
        let guard = start + src[start..]
            .find("blocked_plan_error(&plan)")
            .expect("blocked guard") as usize;
        assert!(guard < first_spawn, "guard must run before any child spawn");
    }

    #[test]
    fn v145_pre_existing_null_sink_survives_sober_teardown() {
        // Sink existed before OpenRO ran: no owned module index -> REUSE, never unload.
        assert_eq!(
            sober_null_sink_teardown(None, Some("7")),
            crate::studio_audio::NullSinkTeardown::ReusePreExisting("7".to_string())
        );
        assert_eq!(sober_null_sink_teardown(None, None), crate::studio_audio::NullSinkTeardown::Noop);
        assert_eq!(
            sober_null_sink_teardown(Some("12"), Some("12")),
            crate::studio_audio::NullSinkTeardown::UnloadOwnModule("12".to_string())
        );
        // The production teardown must delegate to the ownership-checked helper.
        let src = include_str!("sober_runner.rs");
        let unload = src.find("pub fn unload_null_sink()").expect("unload_null_sink");
        let end = unload + src[unload..].find("
}").expect("end") as usize;
        assert!(
            src[unload..end].contains("drop_null_sink"),
            "teardown must use studio_audio::drop_null_sink, not a name-only unload"
        );
    }
}
