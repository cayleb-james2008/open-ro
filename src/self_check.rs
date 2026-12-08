//! Self-check on what the agent tells the user: the point first, short, with
//! one line on what it assumed. The agent does the interrogating before the
//! user reads anything, so the user never gets a wall of text to sift.

use crate::studio_sync::StudioPullChange;
use serde_json::json;
use std::path::Path;

pub const PROMPT: &str = "\n\nBEFORE YOU FINISH, check your own summary (the user reads only this): \
lead with the one-sentence point, state only what you verified, cut everything the user does not need, \
skip lists of script or instance names unless asked, and keep it to 60 words or fewer. End with one final line `Assumed: <what you guessed or did not verify>`, \
or `Assumed: nothing` when everything was verified.\n\
NEVER hand work back early: before you say you are blocked or ask the user to do anything, try every tool you have \
(retry, another route, the browser, read a code from email, look up the fix). Only a step that truly needs the user's \
own hands (their login, 2FA, captcha, payment, approval) goes to them, as one short exact ask.";

const MAX_WORDS: usize = 70;
/// Replies this short ("Done.") are already tight.
const TRIVIAL_WORDS: usize = 12;

/// What to tell the agent when its summary is not tight, or None when it is fine.
pub fn rewrite_hint(summary: &str) -> Option<&'static str> {
    let words = summary.split_whitespace().count();
    if words < TRIVIAL_WORDS {
        return None;
    }
    let assumed = summary
        .lines()
        .rev()
        .find(|l| !l.trim().is_empty())
        .is_some_and(|l| l.trim_start().to_ascii_lowercase().starts_with("assumed:"));
    if words > MAX_WORDS || !assumed {
        Some("Your summary is not ready. Rewrite it: the one-sentence point first, only what you verified, no lists of names, 60 words or fewer, and a last line `Assumed: ...` (or `Assumed: nothing`). Reply with only {\"done\": true, \"summary\": \"...\"} and no steps, since your work already ran.")
    } else {
        None
    }
}

const GIVE_UP: [&str; 9] = [
    "blocked", "unable to", "i can't", "i cannot", "need you to", "you'll need to", "please log in", "please provide", "could not finish",
];

/// Sent back once when a summary hands work to the user or says it is stuck.
pub fn give_up_hint(summary: &str) -> Option<&'static str> {
    let low = summary.to_ascii_lowercase().replace('\u{2019}', "'");
    GIVE_UP.iter().any(|p| low.contains(p)).then_some(
        "Before you hand this back: is every step really human-only (their login, 2FA, captcha, payment, approval)? If not, keep going with your tools and retries. If yes, reply with only {\"done\": true, \"summary\": \"...\"} giving one short exact ask, and say what you already tried.",
    )
}

/// The chat line(s) for a summary: the `Assumed:` part gets its own line so it reads apart.
pub fn thread_lines(summary: &str) -> Vec<String> {
    match summary.find("Assumed:") {
        Some(i) if i > 0 => vec![
            format!("OpenRO: {}", summary[..i].trim()),
            format!("OpenRO: {}", summary[i..].trim()),
        ],
        _ => vec![format!("OpenRO: {summary}")],
    }
}

/// Keep what the owner changed by hand in Studio as a design precedent, so
/// later asks follow it. Best effort: a failed note never fails the pull.
pub fn note_owner_edits(project_dir: &Path, changes: &[StudioPullChange], secrets: &[&str]) {
    let edited: Vec<&str> = changes
        .iter()
        .filter(|c| c.status == "studio_modified" && c.baseline_hash.is_some())
        .map(|c| c.path.as_str())
        .collect();
    if edited.is_empty() {
        return;
    }
    let list = edited.iter().take(8).copied().collect::<Vec<_>>().join(", ");
    let body = json!({
        "title": "Owner hand-edited agent output",
        "rationale": format!("The owner changed these after the agent built them and kept the change: {list}. Treat their version as the preference; do not revert it."),
        "category": "design",
        "tags": ["owner-edit"],
    });
    let _ = crate::project_context::record_design_precedent(project_dir, &body, &[], secrets);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn assumed_gets_its_own_chat_line() {
        assert_eq!(thread_lines("Added it. Assumed: nothing.").len(), 2);
        assert_eq!(thread_lines("Done.").len(), 1);
    }

    #[test]
    fn give_up_words_bounce() {
        assert!(give_up_hint("I'm blocked: please log in to Discord.").is_some());
        assert!(give_up_hint("Added the shop.").is_none());
    }

    #[test]
    fn short_replies_pass() {
        assert!(rewrite_hint("Done.").is_none());
    }

    #[test]
    fn long_or_unassumed_replies_bounce() {
        let long = "word ".repeat(100) + "\nAssumed: nothing";
        assert!(rewrite_hint(&long).is_some());
        let no_line = "I added the rock crusher shop and the sell pad, and both played clean in the test run.";
        assert!(rewrite_hint(no_line).is_some());
    }

    #[test]
    fn tight_reply_with_assumed_line_passes() {
        let ok = "I added the rock crusher shop and the sell pad, and both played clean in the test run.\nAssumed: the price curve is fine for a first round.";
        assert!(rewrite_hint(ok).is_none());
    }
}
