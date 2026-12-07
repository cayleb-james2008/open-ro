//! Kill-and-restart tests: a kill -9 mid-run must leave the app restartable,
//! with state intact, stale locks cleared and a plain message about it.

use std::io::{Read, Write};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::time::{Duration, Instant};

fn free_port() -> u16 {
    std::net::TcpListener::bind("127.0.0.1:0").unwrap().local_addr().unwrap().port()
}

fn scratch(label: &str) -> PathBuf {
    let d = std::env::temp_dir().join(format!("openro-crash-{label}-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&d);
    std::fs::create_dir_all(&d).unwrap();
    d
}

fn start(dir: &PathBuf, port: u16) -> Child {
    Command::new(env!("CARGO_BIN_EXE_openro-rs"))
        .args(["--headless", "--port", &port.to_string(), "--data-dir"])
        .arg(dir)
        .env("OPENRO_NO_STUDIO", "1")
        .env("OPENRO_NO_AUTO_MODEL", "1")
        .env("OPENRO_NO_OPEN", "1")
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .unwrap()
}

fn wait_healthy(port: u16) {
    let t = Instant::now();
    while t.elapsed() < Duration::from_secs(30) {
        if openro_rs::supervise::healthy(port) {
            return;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    panic!("server never became healthy");
}

fn stderr_of(mut c: Child) -> String {
    let mut s = String::new();
    c.stderr.take().unwrap().read_to_string(&mut s).unwrap();
    let _ = c.wait();
    s
}

#[test]
fn kill9_then_restart_keeps_chats_clears_stale_lock_and_says_so() {
    let dir = scratch("kill9");
    let port = free_port();
    let mut a = start(&dir, port);
    wait_healthy(port);
    assert!(dir.join(".openro.pid").is_file());
    // A saved chat plus a half-written temp file, as a crash mid-save would leave.
    std::fs::write(
        dir.join("chats.json"),
        r#"{"chats":[{"id":"c1","title":"Keep me","lines":["You: hi"]}],"active":"c1"}"#,
    )
    .unwrap();
    std::fs::write(dir.join("chats.json.tmp"), "{\"chats\":[{\"id\"").unwrap();
    a.kill().unwrap(); // SIGKILL: no cleanup runs
    let _ = a.wait();
    assert!(dir.join(".openro.pid").is_file(), "kill -9 leaves a stale lock");

    let b = start(&dir, port);
    wait_healthy(port);
    let mut s = std::net::TcpStream::connect(("127.0.0.1", port)).unwrap();
    write!(s, "GET /api/chats HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n").unwrap();
    let mut body = String::new();
    s.read_to_string(&mut body).unwrap();
    assert!(body.contains("Keep me"), "chat survived: {body}");
    let mut b = b;
    b.kill().unwrap();
    let err = stderr_of(b);
    assert!(err.contains("did not shut down cleanly"), "plain-words notice missing: {err}");
}

#[test]
fn second_instance_is_refused_and_sigterm_releases_the_lock() {
    let dir = scratch("term");
    let port = free_port();
    let a = start(&dir, port);
    wait_healthy(port);
    let b = start(&dir, free_port());
    let err = stderr_of(b);
    assert!(err.contains("already running"), "{err}");
    // Port busy with a different data dir: a plain message, not a panic.
    let c = start(&scratch("term2"), port);
    let err = stderr_of(c);
    assert!(err.contains("already running at") && !err.contains("panicked"), "{err}");

    assert!(Command::new("kill").arg(a.id().to_string()).status().unwrap().success());
    let mut a = a;
    assert_eq!(a.wait().unwrap().code(), Some(0), "SIGTERM exits cleanly");
    assert!(!dir.join(".openro.pid").exists(), "lock removed on clean stop");
}

#[test]
fn corrupt_run_record_is_set_aside_not_fatal() {
    let dir = scratch("corrupt");
    let run = dir.join("teamwork-default/.openro/teamwork/r1");
    std::fs::create_dir_all(&run).unwrap();
    std::fs::write(run.join("run.json"), "{ not json").unwrap();
    std::fs::write(dir.join("chats.json"), "garbage").unwrap();
    let port = free_port();
    let mut a = start(&dir, port);
    wait_healthy(port);
    a.kill().unwrap();
    let _ = a.wait();
    assert!(run.join("run.json.bak").is_file());
    assert!(dir.join("chats.json.bak").is_file());
}

#[test]
fn service_files_restart_on_failure() {
    let exe = std::path::Path::new("/opt/openro-rs");
    let d = std::path::Path::new("/data");
    assert!(openro_rs::supervise::systemd_unit(exe, 18960, d).contains("Restart=always"));
    assert!(openro_rs::supervise::launchd_plist(exe, 18960, d).contains("<key>KeepAlive</key><true/>"));
    assert!(openro_rs::supervise::windows_task_xml(exe, 18960, d).contains("RestartOnFailure"));
}
