//! Research accepts a plain game name by resolving it through Roblox search.
use openro_rs::market_taste::research_roblox_game_to_project_with_base;
use std::io::{Read, Write};
use std::net::TcpListener;
use std::time::Duration;

#[test]
fn a_game_name_resolves_through_search() {
    let listener = TcpListener::bind("127.0.0.1:0").unwrap();
    let base = format!("http://{}", listener.local_addr().unwrap());
    let server = std::thread::spawn(move || {
        let mut paths = Vec::new();
        for _ in 0..2 {
            let Ok((mut s, _)) = listener.accept() else { break };
            let mut buf = [0u8; 4096];
            let n = s.read(&mut buf).unwrap_or(0);
            let path = String::from_utf8_lossy(&buf[..n]).lines().next().unwrap_or("").to_string();
            let body = if path.contains("omni-search") {
                r#"{"searchResults":[{"contents":[{"universeId":4242,"name":"Crusher Game"}]}]}"#
            } else {
                r#"{"data":[]}"#
            };
            let _ = write!(s, "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}", body.len(), body);
            paths.push(path);
        }
        paths
    });
    let dir = std::env::temp_dir().join(format!("openro-name-{}", std::process::id()));
    std::fs::create_dir_all(&dir).unwrap();
    let _ = research_roblox_game_to_project_with_base(&dir, "Crusher Game", None, Some(&base), Duration::from_secs(3));
    let paths = server.join().unwrap();
    let _ = std::fs::remove_dir_all(&dir);
    assert!(paths[0].contains("omni-search") && paths[0].contains("Crusher%20Game"), "{paths:?}");
    assert!(paths.iter().any(|p| p.contains("universeIds=4242")), "{paths:?}");
}
