//! Offline CLI: build the card-game craft-lessons sample project locally.
//! Usage: cargo run --bin build-lesson-sample -- <DEST_DIR>
//! No server, no model call, no publish, no Roblox upload.

use std::path::PathBuf;

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let Some(dest) = args.get(1).map(PathBuf::from) else {
        eprintln!("usage: build-lesson-sample <DEST_DIR>");
        std::process::exit(2);
    };
    match openro_rs::lesson_sample::build(&dest) {
        Ok(summary) => println!("{}", serde_json::to_string_pretty(&summary).unwrap()),
        Err(e) => {
            eprintln!("build-lesson-sample: {e}");
            std::process::exit(1);
        }
    }
}
