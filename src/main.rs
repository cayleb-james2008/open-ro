//! OpenRO — you describe the game, it builds it.
//!
//! A proactive creative agent in a Studio Workbench, backed by Rune Luau code
//! generation, a real persistent Local Place Engine (persisting `place.json` +
//! Roblox Studio `game.rbxlx` XML), and live Roblox Studio MCP auto-detection.
//!
//! Environment:
//!   OPENRO_MODEL_BASE_URL   default auto-probed local gateway or OpenCode Go
//!   OPENRO_MODEL_ID         default gateway model or deepseek-v4.1-flash
//!   OPENRO_MODEL_API_KEY    optional for loopback URLs; required for remote
//!   OPENRO_MCP_COMMAND      explicit Studio MCP server command
//!   OPENRO_NO_LOCAL_PLACE   set to "1" to stay disconnected when MCP is absent
//!   OPENRO_GAME_NAME        default "Untitled Game"
//!   OPENRO_DATA_DIR         default "openro-data" if it exists here, else a per-user folder
//!   OPENRO_PORT             default 8077

use openro_rs::agent::Agent;
use openro_rs::config::RuntimeConfig;
use openro_rs::mcp::McpClient;
use openro_rs::model::model_from_config;
use openro_rs::place::{LocalPlace, PlaceBackend};
use openro_rs::server::{serve, Shared};
use std::net::TcpListener;

fn env_nonempty(key: &str) -> Option<String> {
    std::env::var(key).ok().filter(|s| !s.trim().is_empty())
}

fn env_flag(key: &str) -> bool {
    std::env::var(key)
        .ok()
        .is_some_and(|v| v.trim() == "1" || v.trim().eq_ignore_ascii_case("true"))
}

#[cfg(target_env = "gnu")]
unsafe extern "C" {
    fn mallopt(param: i32, value: i32) -> i32;
}

fn main() {
    #[cfg(target_env = "gnu")]
    unsafe {
        // Bound glibc heap arenas (M_ARENA_MAX = -8, M_MMAP_THRESHOLD = -3) so concurrent
        // worker threads share 1 compact arena and free JSON/HTML buffers (>=8 KiB) via munmap.
        let _ = mallopt(-8, 1);
        let _ = mallopt(-3, 8 * 1024);
    }
    let cli_args: Vec<String> = std::env::args().collect();
    if cli_args.get(1).is_some_and(|a| a == "watch-map") {
        match openro_rs::watch_map::cli(&cli_args[2..]) {
            Ok(out) => {
                println!("{out}");
                return;
            }
            Err(e) => {
                eprintln!("openro-rs watch-map: {e}");
                std::process::exit(2);
            }
        }
    }
    if cli_args.get(1).is_some_and(|a| a == "pixel-render") {
        match openro_rs::codeart_pixel::cli(&cli_args[2..]) {
            Ok(out) => {
                println!("{out}");
                return;
            }
            Err(e) => {
                eprintln!("openro-rs pixel-render: {e}");
                std::process::exit(2);
            }
        }
    }
    if cli_args.get(1).is_some_and(|a| a == "pixel-slice") {
        match openro_rs::codeart_pixel::cli_slice(&cli_args[2..]) {
            Ok(out) => {
                println!("{out}");
                return;
            }
            Err(e) => {
                eprintln!("openro-rs pixel-slice: {e}");
                std::process::exit(2);
            }
        }
    }
    if cli_args.get(1).is_some_and(|a| a == "discord") {
        match openro_rs::growth::discord_cli(&cli_args[2..]) {
            Ok(out) => {
                println!("{out}");
                return;
            }
            Err(e) => {
                eprintln!("openro-rs discord: {e}");
                std::process::exit(2);
            }
        }
    }
    if cli_args
        .iter()
        .skip(1)
        .any(|a| a == "--version" || a == "-V")
    {
        println!("openro-rs {}", env!("CARGO_PKG_VERSION"));
        return;
    }
    if cli_args.iter().skip(1).any(|a| a == "--help" || a == "-h") {
        println!(
            "openro-rs {} — Roblox Game Builder Studio Workbench\n\n\
             Usage: openro-rs [OPTIONS]\n       \
             openro-rs watch-map --input <bundle.json> [--out-json <file>] [--out-md <file>] [--out-dir <dir>]\n       \
             openro-rs pixel-render --spec <spec.json> --out-dir <rel> [--mode pixelspec|rig|fx|autotile|parallax|svg|layout|ambient] [--scale 4..8]\n       \
             openro-rs discord <digest|preview|apply|status|read-server|post|image|art> <data-dir> [flags]\n       \
             openro-rs pixel-slice --sheet <raw-4x2.png> --out-dir <rel> [--rows 2] [--cols 4] [--key-color auto|green|magenta] [--scale 4..8]\n\n\
             Options:\n  \
             --port <PORT>         Listen port (default: $OPENRO_PORT or 8077)\n  \
             --data-dir <PATH>     Data directory (default: $OPENRO_DATA_DIR, an existing ./openro-data, or your user data folder)\n  \
             --no-open             Start server without opening a desktop app window\n  \
             --headless            Alias for --no-open (headless/CI mode)\n  \
             -V, --version         Print version and exit\n  \
             -h, --help            Print help and exit",
            env!("CARGO_PKG_VERSION")
        );
        return;
    }

    let svc_args: Option<Vec<String>> = cli_args.get(1).filter(|a| *a == "service").map(|_| cli_args[2..].to_vec());
    let mut cli_port: Option<u16> = None;
    let mut cli_data_dir: Option<std::path::PathBuf> = None;
    let mut i = 1usize;
    while i < cli_args.len() {
        let arg = &cli_args[i];
        if i == 1 && svc_args.is_some() || (svc_args.is_some() && i == 2 && !arg.starts_with("--")) {
            i += 1;
        } else if arg == "--no-open" || arg == "--headless" {
            i += 1;
        } else if arg == "--port" {
            let Some(val) = cli_args.get(i + 1) else {
                eprintln!("openro-rs: --port requires a port number");
                std::process::exit(2);
            };
            match val.parse::<u16>() {
                Ok(p) => cli_port = Some(p),
                Err(_) => {
                    eprintln!("openro-rs: invalid --port value '{val}'");
                    std::process::exit(2);
                }
            }
            i += 2;
        } else if let Some(val) = arg.strip_prefix("--port=") {
            match val.parse::<u16>() {
                Ok(p) => cli_port = Some(p),
                Err(_) => {
                    eprintln!("openro-rs: invalid --port value '{val}'");
                    std::process::exit(2);
                }
            }
            i += 1;
        } else if arg == "--data-dir" {
            let Some(val) = cli_args.get(i + 1).filter(|v| !v.trim().is_empty()) else {
                eprintln!("openro-rs: --data-dir requires a directory path");
                std::process::exit(2);
            };
            cli_data_dir = Some(std::path::PathBuf::from(val));
            i += 2;
        } else if let Some(val) = arg.strip_prefix("--data-dir=") {
            if val.trim().is_empty() {
                eprintln!("openro-rs: --data-dir requires a directory path");
                std::process::exit(2);
            }
            cli_data_dir = Some(std::path::PathBuf::from(val));
            i += 1;
        } else {
            eprintln!("openro-rs: unknown option '{arg}' (run with --help for valid options)");
            std::process::exit(2);
        }
    }

    let data_dir = cli_data_dir
        .or_else(|| env_nonempty("OPENRO_DATA_DIR").map(std::path::PathBuf::from))
        .unwrap_or_else(openro_rs::data_dir::default_data_dir);
    if let Some(sa) = &svc_args {
        let port = cli_port
            .or_else(|| std::env::var("OPENRO_PORT").ok().and_then(|p| p.parse().ok()))
            .unwrap_or(8077);
        match openro_rs::supervise::service_cli(sa, port, &data_dir) {
            Ok(m) => println!("{m}"),
            Err(e) => {
                eprintln!("openro: {e}");
                std::process::exit(1);
            }
        }
        return;
    }
    let _ = std::fs::create_dir_all(&data_dir);
    openro_rs::supervise::rotate_log(&data_dir);
    match openro_rs::supervise::acquire(&data_dir) {
        Ok(openro_rs::supervise::Lock::AfterCrash) => eprintln!(
            "openro: the last run did not shut down cleanly (crash or forced stop). Saved chats and projects were kept; unfinished runs resume or show as paused."
        ),
        Ok(_) => {}
        Err(e) => {
            eprintln!("openro: {e}");
            std::process::exit(1);
        }
    }
    // HTTP requests (and the agent behind them) must not choose what this process runs.
    openro_rs::mcp::restrict_commands_to_owner(&data_dir);
    let saved_cfg = RuntimeConfig::load(&data_dir);

    let game_name = env_nonempty("OPENRO_GAME_NAME").unwrap_or_else(|| "Untitled Game".to_string());

    // Bind TCP listener early so HTTP health/UI responds in <50 ms while passive
    // Studio/gateway/plugin detection finishes asynchronously.
    let port: u16 = cli_port
        .or_else(|| std::env::var("OPENRO_PORT").ok().and_then(|p| p.parse().ok()))
        .unwrap_or(8077);
    let listener = TcpListener::bind(("127.0.0.1", port)).unwrap_or_else(|e| {
        if openro_rs::supervise::healthy(port) {
            eprintln!("openro: Open-Ro is already running at http://127.0.0.1:{port}. Open that address, or pick another --port.");
        } else {
            eprintln!("openro: port {port} is busy ({e}). Close whatever is using it, or pick another --port.");
        }
        let _ = std::fs::remove_file(data_dir.join(openro_rs::supervise::LOCK_NAME));
        std::process::exit(1);
    });
    let url = format!("http://127.0.0.1:{port}");

    // 1. Fast non-blocking model resolution (defer gateway network probes if needed).
    // Only the provider the person chose is used; nothing is detected or guessed.
    let model = model_from_config(&saved_cfg, Some(&data_dir));

    let warmup_agy_models = model.is_antigravity();
    if warmup_agy_models {
        eprintln!("openro: model {} via Antigravity CLI", model.model_id());
    } else if model.is_loopback() {
        eprintln!("openro: connected local model {} @ {}", model.model_id(), model.base_url());
    } else if !model.is_configured() {
        eprintln!(
            "openro: no model configured (choose an AI in Settings, or set OPENRO_MODEL_API_KEY) — chat will refuse honestly"
        );
    }

    // 2. Studio / Place Backend resolution:
    //    explicit OPENRO_MCP_COMMAND stays synchronous (tests/CI); passive Vinegar/saved MCP
    //    detection + spawn runs asynchronously after listener bind so Cold Boot stays <50 ms.
    let no_local_place = env_flag("OPENRO_NO_LOCAL_PLACE");
    // OPENRO_NO_STUDIO=1: a copy that never reaches for any Studio window on this machine
    // (for tests, demos and second copies running next to someone's real work).
    let no_studio = env_flag("OPENRO_NO_STUDIO");
    let explicit_mcp = if no_studio { None } else { env_nonempty("OPENRO_MCP_COMMAND") };
    let saved_mode = saved_cfg.workspace_mode.as_deref().unwrap_or("auto").to_string();

    let mut defer_mcp_probe = false;
    let backend: Option<PlaceBackend> = if let Some(cmd) = explicit_mcp {
        match McpClient::spawn(&cmd) {
            Ok(client) => {
                eprintln!("openro: Studio connected via OPENRO_MCP_COMMAND");
                Some(PlaceBackend::Mcp(client))
            }
            Err(e) => {
                eprintln!("openro: Studio bridge failed to start: {e}");
                None
            }
        }
    } else if saved_mode == "local_place" {
        let place = LocalPlace::open(data_dir.clone(), game_name.clone());
        eprintln!("openro: Local Place Engine ready ({})", data_dir.join("game.rbxlx").display());
        Some(PlaceBackend::Local(place))
    } else if no_local_place {
        defer_mcp_probe = !no_studio;
        None
    } else {
        defer_mcp_probe = !no_studio;
        let place = LocalPlace::open(data_dir.clone(), game_name.clone());
        Some(PlaceBackend::Local(place))
    };

    let mut agent = match backend {
        Some(PlaceBackend::Local(place)) => Agent::with_local_place(model, place),
        other => Agent::with_backend(model, other),
    };

    eprintln!("openro: serving {url}");

    // Change sets persist next to the chats, so a restart does not
    // silently orphan every revert.
    agent.set_changes_file(data_dir.join("changes.json"));
    let shared = Shared::with_data_dir(Some(agent), game_name, data_dir.clone());
    // Discord upkeep about once a minute and the ads optimiser, off the request threads.
    openro_rs::growth::start_workers(&shared);
    openro_rs::checkin::start(&shared);
    // Defer passive Studio MCP spawn, Vinegar plugin install, local gateway probe, and agy CLI warmup
    // off the critical HTTP cold-boot path so Cold Boot stays fast even under CPU pinning.
    {
        let bg_shared = std::sync::Arc::clone(&shared);
        let bg_data_dir = data_dir.clone();
        std::thread::spawn(move || {
            bg_shared.updater.start_background();
            std::thread::sleep(std::time::Duration::from_millis(200));
            openro_rs::server::prewarm_index_cache(&bg_shared);

            if warmup_agy_models {
                let _ = openro_rs::model::agy_models(false);
            }

            if let Some(installed) = openro_rs::studio_plugin::maybe_auto_install_vinegar_plugin(
                &bg_shared.studio_plugin,
                &bg_data_dir,
                port,
            ) {
                eprintln!(
                    "openro: auto-installed {} into {}",
                    openro_rs::studio_plugin::COMPANION_PLUGIN_FILENAME,
                    installed.display()
                );
            }
        });
    }

    // Studio can be opened before or after the app, so keep looking (cheap `flatpak ps` when closed).
    if defer_mcp_probe {
        let shared = std::sync::Arc::clone(&shared);
        std::thread::spawn(move || loop {
            openro_rs::server::auto_connect_studio(&shared);
            std::thread::sleep(std::time::Duration::from_secs(5));
        });
    }

    // Launch chromeless standalone desktop app window on Linux/Windows/macOS
    // unless --no-open / --headless / OPENRO_NO_OPEN=1 / CI / headless display.
    let desktop_outcome = openro_rs::desktop::launch_desktop_window(&url, &data_dir, &cli_args);
    if desktop_outcome.launched {
        eprintln!(
            "openro: launched desktop window ({})",
            desktop_outcome.reason
        );
    }

    if let Err(e) = serve(listener, shared) {
        eprintln!("openro: server error: {e}");
        std::process::exit(1);
    }
}
