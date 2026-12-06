//! Studio opened after the app: the app connects to it on its own.
#![cfg(unix)]
use std::io::{Read, Write};
use std::os::unix::fs::PermissionsExt;
use std::time::{Duration, Instant};

fn script(path: &std::path::Path, body: &str) {
    std::fs::write(path, format!("#!/bin/sh\n{body}\n")).unwrap();
    std::fs::set_permissions(path, std::fs::Permissions::from_mode(0o755)).unwrap();
}

fn status(port: u16) -> String {
    let mut out = String::new();
    if let Ok(mut s) = std::net::TcpStream::connect(("127.0.0.1", port)) {
        let _ = s.write_all(format!("GET /api/status HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n").as_bytes());
        let _ = s.read_to_string(&mut out);
    }
    out
}

#[test]
fn connects_to_studio_opened_after_the_app_and_again_after_it_drops() {
    let home = std::env::temp_dir().join(format!("openro-autoconnect-{}", std::process::id()));
    let (bin, open) = (home.join(".local/bin"), home.join("studio-open"));
    std::fs::create_dir_all(&bin).unwrap();
    // Stand-ins: `flatpak ps` lists Vinegar only once the marker exists; the bridge is the mock Studio.
    script(&bin.join("flatpak"), &format!("[ -f '{}' ] && echo '1 org.vinegarhq.Vinegar'; exit 0", open.display()));
    let pids = home.join("bridge-pids");
    script(&bin.join("roblox-studio-mcp"), &format!("echo $$ >> '{}'; exec '{}'", pids.display(), env!("CARGO_BIN_EXE_mock_studio")));
    let port = std::net::TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port();
    let mut app = std::process::Command::new(env!("CARGO_BIN_EXE_openro-rs"))
        .args(["--port", &port.to_string(), "--no-open"])
        .env("HOME", &home)
        .env("PATH", format!("{}:/usr/bin:/bin", bin.display()))
        .env("OPENRO_DATA_DIR", home.join("data"))
        .env("MOCK_STUDIO_NAME_FILE", home.join("place-name"))
        .env_remove("OPENRO_MCP_COMMAND")
        .env_remove("OPENRO_NO_STUDIO")
        .spawn()
        .unwrap();
    let wait = |want: &str| {
        let end = Instant::now() + Duration::from_secs(30);
        while Instant::now() < end {
            if status(port).contains(want) {
                return true;
            }
            std::thread::sleep(Duration::from_millis(200));
        }
        false
    };
    let before = wait("\"workspace_mode\":\"local_place\"");
    // Someone else's game is open: with no matching project it is left alone.
    let place = home.join("place-name");
    std::fs::write(&place, "UntitledAnimeCardGame.rbxlx").unwrap();
    std::fs::write(&open, "").unwrap();
    std::thread::sleep(Duration::from_secs(12));
    let left_alone = status(port).contains("\"workspace_mode\":\"local_place\"");
    std::fs::write(&place, "Place1").unwrap();
    let after = wait("\"workspace_mode\":\"studio_mcp\"");
    // The bridge dies (Studio closed and reopened): the app starts a fresh one.
    let started = || std::fs::read_to_string(&pids).unwrap_or_default().lines().map(String::from).collect::<Vec<_>>();
    let first = started();
    let _ = std::process::Command::new("/bin/kill").args(&first).status();
    let end = Instant::now() + Duration::from_secs(30);
    while started().len() == first.len() && Instant::now() < end {
        std::thread::sleep(Duration::from_millis(200));
    }
    let again = started().len() > first.len() && wait("\"studio_connected\":true");
    let last = status(port);
    let _ = app.kill();
    let _ = app.wait();
    let _ = std::fs::remove_dir_all(&home);
    assert!(before && left_alone && after && again, "left_alone={left_alone} before={before} after={after} again={again}: {last}");
}
