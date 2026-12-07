//! First-run basics for someone who just downloaded the app.

use openro_rs::data_dir::user_data_dir;
use std::net::TcpListener;
use std::path::PathBuf;
use std::process::Command;

fn env<'a>(pairs: &'a [(&'a str, &'a str)]) -> impl Fn(&str) -> Option<String> + 'a {
    move |k| pairs.iter().find(|(n, _)| *n == k).map(|(_, v)| v.to_string())
}

#[test]
fn games_live_in_a_per_user_folder() {
    assert_eq!(
        user_data_dir("windows", env(&[("APPDATA", "C:\\Users\\a\\AppData\\Roaming")])),
        Some(PathBuf::from("C:\\Users\\a\\AppData\\Roaming").join("OpenRO"))
    );
    assert_eq!(
        user_data_dir("macos", env(&[("HOME", "/Users/a")])),
        Some(PathBuf::from("/Users/a/Library/Application Support/OpenRO"))
    );
    assert_eq!(
        user_data_dir("linux", env(&[("HOME", "/home/a")])),
        Some(PathBuf::from("/home/a/.local/share/openro"))
    );
    assert_eq!(
        user_data_dir("linux", env(&[("HOME", "/home/a"), ("XDG_DATA_HOME", "/x")])),
        Some(PathBuf::from("/x/openro"))
    );
    assert_eq!(user_data_dir("linux", env(&[("HOME", " ")])), None);
}

#[test]
fn busy_port_gets_a_plain_message_not_a_panic() {
    let held = TcpListener::bind(("127.0.0.1", 0)).unwrap();
    let port = held.local_addr().unwrap().port();
    let dir = std::env::temp_dir().join(format!("openro-first-run-{port}"));
    let out = Command::new(env!("CARGO_BIN_EXE_openro-rs"))
        .args(["--no-open", "--port", &port.to_string(), "--data-dir"])
        .arg(&dir)
        .output()
        .unwrap();
    let _ = std::fs::remove_dir_all(&dir);
    let err = String::from_utf8_lossy(&out.stderr);
    assert_eq!(out.status.code(), Some(1), "{err}");
    assert!(err.contains("may already be running") && err.contains("--port"), "{err}");
    assert!(!err.contains("panicked"), "{err}");
}
