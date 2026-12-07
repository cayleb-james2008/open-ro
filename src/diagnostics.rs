//! "Report a problem": a plain-text summary a beginner can paste into a message.
//! It holds the version, the setup in words and the end of the log, with anything key-shaped hidden.
//! Nothing is sent anywhere; the owner copies it.

/// Hides anything that looks like a key or token (a long run of letters, digits, `-` and `_`).
pub fn scrub(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut run = String::new();
    let flush = |run: &mut String, out: &mut String| {
        out.push_str(if run.len() >= 24 { "[hidden]" } else { run.as_str() });
        run.clear();
    };
    for c in text.chars() {
        if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
            run.push(c);
        } else {
            flush(&mut run, &mut out);
            out.push(c);
        }
    }
    flush(&mut run, &mut out);
    out
}

/// The last `n` lines of the log in `data_dir`, scrubbed.
pub fn log_tail(data_dir: &std::path::Path, n: usize) -> String {
    let text = std::fs::read_to_string(data_dir.join("openro.log")).unwrap_or_default();
    let lines: Vec<&str> = text.lines().collect();
    scrub(&lines[lines.len().saturating_sub(n)..].join("\n"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hides_keys_and_keeps_words() {
        let s = scrub("model failed: sk-ant-api03-AbCdEfGhIjKlMnOpQrStUvWx9 not accepted (HTTP 401)");
        assert!(!s.contains("AbCdEf") && s.contains("not accepted (HTTP 401)"));
    }
}
