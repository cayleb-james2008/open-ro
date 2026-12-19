//! A rough AI usage meter: model calls and estimated tokens for today, and an
//! optional daily limit that stops new model calls once it is reached.
//! Tokens are estimated (about 4 characters each), so the numbers are a guide, not a bill.

use serde_json::{json, Value};
use std::path::{Path, PathBuf};
use std::sync::Mutex;

struct State {
    dir: Option<PathBuf>,
    day: u64,
    calls: u64,
    tokens: u64,
    limit: u64,
}

static STATE: Mutex<State> = Mutex::new(State { dir: None, day: 0, calls: 0, tokens: 0, limit: 0 });

fn today() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs() / 86_400)
        .unwrap_or(0)
}

fn save(s: &State) {
    if let Some(dir) = &s.dir {
        let body = json!({ "day": s.day, "calls": s.calls, "tokens": s.tokens, "daily_limit": s.limit });
        let path = dir.join("usage.json");
        if let Err(e) = std::fs::write(&path, body.to_string()) {
            eprintln!("openro: failed to save usage quota to {}: {e}", path.display());
        }
    }
}

fn roll(s: &mut State) {
    let d = today();
    if s.day != d {
        s.day = d;
        s.calls = 0;
        s.tokens = 0;
    }
}

/// Start counting in `dir`, picking up today's numbers and the limit from the last run.
pub fn init(dir: &Path) {
    let mut s = STATE.lock().unwrap_or_else(|e| e.into_inner());
    let v: Value = std::fs::read_to_string(dir.join("usage.json"))
        .ok()
        .and_then(|t| serde_json::from_str(&t).ok())
        .unwrap_or(Value::Null);
    let n = |k: &str| v.get(k).and_then(|x| x.as_u64()).unwrap_or(0);
    *s = State { dir: Some(dir.to_path_buf()), day: n("day"), calls: n("calls"), tokens: n("tokens"), limit: n("daily_limit") };
    roll(&mut s);
}

/// Refuses a new model call once today's limit is used up.
pub fn check() -> Result<(), String> {
    let mut s = STATE.lock().unwrap_or_else(|e| e.into_inner());
    roll(&mut s);
    if s.limit > 0 && s.tokens >= s.limit {
        return Err(format!(
            "Your daily AI limit ({} tokens) is used up, so nothing was built. Raise it in Settings > AI usage, or wait until tomorrow.",
            s.limit
        ));
    }
    Ok(())
}

/// Counts one model call from the characters sent and received.
pub fn record(chars_in: usize, chars_out: usize) {
    let mut s = STATE.lock().unwrap_or_else(|e| e.into_inner());
    roll(&mut s);
    s.calls += 1;
    s.tokens += ((chars_in + chars_out) as u64).div_ceil(4);
    save(&s);
}

/// Sets the daily limit in tokens; 0 means no limit.
pub fn set_limit(tokens: u64) {
    let mut s = STATE.lock().unwrap_or_else(|e| e.into_inner());
    roll(&mut s);
    s.limit = tokens;
    save(&s);
}

pub fn snapshot() -> Value {
    let mut s = STATE.lock().unwrap_or_else(|e| e.into_inner());
    roll(&mut s);
    json!({ "calls": s.calls, "tokens": s.tokens, "daily_limit": s.limit, "limit_reached": s.limit > 0 && s.tokens >= s.limit })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn counts_and_stops_at_the_limit() {
        let dir = std::env::temp_dir().join(format!("openro-usage-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        init(&dir);
        assert!(check().is_ok());
        record(400, 400);
        assert_eq!(snapshot()["tokens"], 200);
        set_limit(100);
        assert!(check().unwrap_err().contains("daily AI limit"));
        init(&dir); // survives a restart
        assert_eq!(snapshot()["daily_limit"], 100);
        set_limit(0);
        assert!(check().is_ok());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
