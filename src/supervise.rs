//! Crash recovery and supervision: a one-instance-per-data-dir lock that
//! survives kill -9 (stale locks are detected and cleared), a clean exit on
//! SIGTERM/SIGINT, a bounded log, and `openro-rs service install` so the
//! operating system restarts the app after a crash.

use std::path::{Path, PathBuf};

pub const LOCK_NAME: &str = ".openro.pid";
const LOG_CAP: u64 = 5 * 1024 * 1024;

#[cfg(unix)]
unsafe extern "C" {
    fn kill(pid: i32, sig: i32) -> i32;
    fn signal(sig: i32, handler: extern "C" fn(i32)) -> usize;
    fn unlink(path: *const std::ffi::c_char) -> i32;
    fn _exit(code: i32) -> !;
}

/// Is `pid` a live OpenRO process? (A recycled pid owned by something else is stale.)
fn openro_alive(pid: u32) -> bool {
    #[cfg(unix)]
    {
        if unsafe { kill(pid as i32, 0) } != 0 && std::io::Error::last_os_error().raw_os_error() != Some(1) {
            return false;
        }
        match std::fs::read(format!("/proc/{pid}/cmdline")) {
            Ok(c) => String::from_utf8_lossy(&c).to_lowercase().contains("openro"),
            Err(_) => !Path::new("/proc/self").exists(), // no /proc (macOS): trust kill()
        }
    }
    #[cfg(not(unix))]
    {
        let _ = pid;
        false
    }
}

pub enum Lock {
    Fresh,
    /// The last run died without cleaning up (crash, kill -9, power loss).
    AfterCrash,
}

/// Take the data-dir lock. Err is a plain-words refusal when a live OpenRO already owns it.
pub fn acquire(data_dir: &Path) -> Result<Lock, String> {
    let path = data_dir.join(LOCK_NAME);
    let mut outcome = Lock::Fresh;
    if let Ok(text) = std::fs::read_to_string(&path) {
        match text.trim().parse::<u32>() {
            Ok(pid) if pid != std::process::id() && openro_alive(pid) => {
                return Err(format!(
                    "OpenRO is already running with this data folder (process {pid}). Close it first, or use a different --data-dir."
                ))
            }
            _ => outcome = Lock::AfterCrash,
        }
    }
    std::fs::write(&path, std::process::id().to_string())
        .map_err(|e| format!("cannot write {}: {e} (is the disk full or the folder read-only?)", path.display()))?;
    #[cfg(unix)]
    {
        static PATH: std::sync::OnceLock<std::ffi::CString> = std::sync::OnceLock::new();
        extern "C" fn bye(_: i32) {
            if let Some(p) = PATH.get() {
                unsafe { unlink(p.as_ptr()) };
            }
            unsafe { _exit(0) }
        }
        if let Ok(c) = std::ffi::CString::new(path.to_string_lossy().as_bytes()) {
            let _ = PATH.set(c);
            // Every save is already an atomic rename, so stopping is just: drop the lock, exit 0.
            unsafe {
                signal(15, bye);
                signal(2, bye);
            }
        }
    }
    Ok(outcome)
}

/// Keep `openro.log` (the file a service redirects output to) from growing forever.
pub fn rotate_log(data_dir: &Path) {
    let log = data_dir.join("openro.log");
    if std::fs::metadata(&log).is_ok_and(|m| m.len() > LOG_CAP) {
        let _ = std::fs::rename(&log, data_dir.join("openro.log.1"));
    }
}

pub fn systemd_unit(exe: &Path, port: u16, data_dir: &Path) -> String {
    format!(
        "[Unit]\nDescription=Open-Ro\nAfter=network.target\n\n[Service]\nExecStart=\"{}\" --headless --port {port} --data-dir \"{}\"\nRestart=always\nRestartSec=3\n\n[Install]\nWantedBy=default.target\n",
        exe.display(),
        data_dir.display()
    )
}

pub fn launchd_plist(exe: &Path, port: u16, data_dir: &Path) -> String {
    let log = data_dir.join("openro.log");
    format!(
        "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<plist version=\"1.0\"><dict>\n<key>Label</key><string>app.openro</string>\n<key>ProgramArguments</key><array><string>{}</string><string>--headless</string><string>--port</string><string>{port}</string><string>--data-dir</string><string>{}</string></array>\n<key>RunAtLoad</key><true/>\n<key>KeepAlive</key><true/>\n<key>StandardOutPath</key><string>{}</string>\n<key>StandardErrorPath</key><string>{}</string>\n</dict></plist>\n",
        exe.display(),
        data_dir.display(),
        log.display(),
        log.display()
    )
}

pub fn windows_task_xml(exe: &Path, port: u16, data_dir: &Path) -> String {
    format!(
        "<?xml version=\"1.0\" encoding=\"UTF-16\"?>\n<Task xmlns=\"http://schemas.microsoft.com/windows/2004/02/mit/task\"><Triggers><LogonTrigger><Enabled>true</Enabled></LogonTrigger></Triggers><Settings><RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure><ExecutionTimeLimit>PT0S</ExecutionTimeLimit><DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries><StopIfGoingOnBatteries>false</StopIfGoingOnBatteries></Settings><Actions><Exec><Command>{}</Command><Arguments>--headless --port {port} --data-dir \"{}\"</Arguments></Exec></Actions></Task>\n",
        exe.display(),
        data_dir.display()
    )
}

fn run(cmd: &str, args: &[&str]) -> Result<(), String> {
    match std::process::Command::new(cmd).args(args).status() {
        Ok(s) if s.success() => Ok(()),
        Ok(s) => Err(format!("`{cmd} {}` failed ({s})", args.join(" "))),
        Err(e) => Err(format!("cannot run {cmd}: {e}")),
    }
}

/// GET /api/health on loopback; true when an Open-Ro answers.
pub fn healthy(port: u16) -> bool {
    use std::io::{Read, Write};
    let Ok(mut s) = std::net::TcpStream::connect_timeout(
        &std::net::SocketAddr::from(([127, 0, 0, 1], port)),
        std::time::Duration::from_secs(2),
    ) else {
        return false;
    };
    let _ = s.set_read_timeout(Some(std::time::Duration::from_secs(3)));
    let _ = write!(s, "GET /api/health HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nConnection: close\r\n\r\n");
    let mut buf = String::new();
    let _ = s.read_to_string(&mut buf);
    buf.contains("\"name\":\"openro-rs\"")
}

/// Is Open-Ro set to start by itself when you sign in?
pub fn service_installed() -> bool {
    let home = std::env::var("HOME").unwrap_or_default();
    if cfg!(target_os = "macos") {
        PathBuf::from(&home).join("Library/LaunchAgents/app.openro.plist").exists()
    } else if cfg!(windows) {
        run("schtasks", &["/Query", "/TN", "Open-Ro"]).is_ok()
    } else {
        PathBuf::from(&home).join(".config/systemd/user/openro.service").exists()
    }
}

/// `openro-rs service install|uninstall|status [--port P] [--data-dir D]`
pub fn service_cli(args: &[String], port: u16, data_dir: &Path) -> Result<String, String> {
    let exe = std::env::current_exe().map_err(|e| format!("cannot find this program: {e}"))?;
    let data_dir: PathBuf = std::fs::canonicalize(data_dir).unwrap_or_else(|_| data_dir.to_path_buf());
    let home = std::env::var("HOME").unwrap_or_default();
    let sub = args.first().map(String::as_str).unwrap_or("");
    if sub == "status" {
        return Ok(if healthy(port) {
            format!("Open-Ro is running and healthy on port {port}.")
        } else {
            format!("Open-Ro is not answering on port {port}.")
        });
    }
    if sub != "install" && sub != "uninstall" {
        return Err("usage: openro-rs service install|uninstall|status [--port P] [--data-dir D]".into());
    }
    let install = sub == "install";
    // `--later`: set it up for the next sign-in without starting a second copy now (the one in use keeps the data folder).
    let later = args.iter().any(|a| a == "--later");
    if cfg!(target_os = "macos") {
        let plist = PathBuf::from(&home).join("Library/LaunchAgents/app.openro.plist");
        let p = plist.to_string_lossy().into_owned();
        if install {
            std::fs::create_dir_all(plist.parent().unwrap()).map_err(|e| e.to_string())?;
            std::fs::write(&plist, launchd_plist(&exe, port, &data_dir)).map_err(|e| e.to_string())?;
            if !later {
                run("launchctl", &["load", "-w", &p])?;
            }
        } else {
            let _ = run("launchctl", &["unload", &p]);
            let _ = std::fs::remove_file(&plist);
        }
    } else if cfg!(windows) {
        if install {
            let xml = std::env::temp_dir().join("openro-task.xml");
            std::fs::write(&xml, windows_task_xml(&exe, port, &data_dir)).map_err(|e| e.to_string())?;
            run("schtasks", &["/Create", "/F", "/TN", "Open-Ro", "/XML", &xml.to_string_lossy()])?;
            if !later {
                run("schtasks", &["/Run", "/TN", "Open-Ro"])?;
            }
        } else {
            run("schtasks", &["/Delete", "/F", "/TN", "Open-Ro"])?;
        }
    } else {
        let unit = PathBuf::from(&home).join(".config/systemd/user/openro.service");
        if install {
            std::fs::create_dir_all(unit.parent().unwrap()).map_err(|e| e.to_string())?;
            std::fs::write(&unit, systemd_unit(&exe, port, &data_dir)).map_err(|e| e.to_string())?;
            run("systemctl", &["--user", "daemon-reload"])?;
            run("systemctl", &["--user", "enable", "openro.service"])?;
            if !later {
                run("systemctl", &["--user", "start", "openro.service"])?;
            }
        } else {
            let _ = run("systemctl", &["--user", "disable", "--now", "openro.service"]);
            let _ = std::fs::remove_file(&unit);
            let _ = run("systemctl", &["--user", "daemon-reload"]);
        }
    }
    Ok(if install {
        if later {
            "Done. Open-Ro will start by itself the next time you sign in, and restart itself if it stops.".to_string()
        } else {
            format!("Installed. Open-Ro now starts on login and restarts itself after a crash (port {port}). Check with: openro-rs service status --port {port}")
        }
    } else {
        "Removed. Open-Ro will no longer restart itself.".into()
    })
}
