//! Watch and Map Engine:
//! Strict watch-only competitive game research synthesizer.
//! Ingests gameplay video transcripts, keyframe observations, public wikis, update logs,
//! public announcements (e.g. code drops, changelogs), and optional public storefront metadata
//! (GamePasses, badges, live metrics) across 1..N peer Roblox games, producing a structured
//! 6-pillar map (`loop`, `shop`, `monetization`, `progression`, `retention`, `cadence`) plus
//! cross-game synthesis in both JSON and Markdown.
//!
//! Strict Watch-Only Guard:
//! - Refuses any source claiming Roblox client automation, bot-play, memory/client scraping,
//!   or live bot interaction.
//! - Keeps clean-room separation: borrow mechanics and pacing structures only, never peer
//!   names, art, UI layouts, thumbnails, or hero rosters. Adds zero IP/copyright filters on
//!   the user's own creative direction.

use crate::opencloud::{now_iso, safe_rel, Oc};
use crate::projects::now_ms;
use crate::study_check::record_evidence;
use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::io::Write;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

pub const WATCH_MAP_SCHEMA: &str = "openro.watch_map.v1";
pub const WATCH_MAP_PILLARS: [&str; 6] = [
    "loop",
    "shop",
    "monetization",
    "progression",
    "retention",
    "cadence",
];

const PROHIBITED_SOURCE_MARKERS: &[&str] = &[
    "bot_play",
    "bot-play",
    "botplay",
    "client_automation",
    "roblox_bot",
    "live_player_bot",
    "auto_play_client",
    "memory_scrape",
    "exploit",
    "decompile",
    "asset_rip",
];

static WATCH_MAP_TMP_SEQ: AtomicU64 = AtomicU64::new(1);

fn bad(msg: impl Into<String>) -> Oc {
    Oc {
        status: 400,
        msg: msg.into(),
    }
}

fn err(status: u16, msg: impl Into<String>) -> Oc {
    Oc {
        status,
        msg: msg.into(),
    }
}

fn write_atomic_bytes(path: &Path, bytes: &[u8]) -> Result<(), Oc> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| err(500, format!("create dir '{}': {e}", parent.display())))?;
    }
    if let Ok(meta) = std::fs::symlink_metadata(path) {
        if meta.file_type().is_symlink() {
            return Err(bad(format!(
                "refusing to overwrite symlink '{}'",
                path.display()
            )));
        }
    }
    let parent = path
        .parent()
        .ok_or_else(|| err(500, "missing parent path for atomic write"))?;
    let fname = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("watch-map");
    let seq = WATCH_MAP_TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let tmp = parent.join(format!(".{fname}.tmp-{}-{seq}", std::process::id()));
    let write_res = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(&tmp)
        .and_then(|mut f| f.write_all(bytes).and_then(|_| f.flush()));
    if let Err(e) = write_res {
        let _ = std::fs::remove_file(&tmp);
        return Err(err(500, format!("write '{}': {e}", path.display())));
    }
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(err(500, format!("commit '{}': {e}", path.display())));
    }
    Ok(())
}

fn write_atomic_json(path: &Path, value: &Value) -> Result<(), Oc> {
    let text = serde_json::to_string_pretty(value)
        .map_err(|e| err(500, format!("serialize watch-map JSON: {e}")))?;
    write_atomic_bytes(path, text.as_bytes())
}

pub fn sanitize_slug(raw: &str) -> Result<String, Oc> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return Ok("watch-map".to_string());
    }
    let mut out = String::new();
    for ch in trimmed.chars() {
        if ch.is_ascii_alphanumeric() || matches!(ch, '-' | '_') {
            out.push(ch.to_ascii_lowercase());
        } else if (ch.is_whitespace() || ch == '/') && !out.ends_with('-') && !out.is_empty() {
            out.push('-');
        }
        if out.len() >= 64 {
            break;
        }
    }
    let clean = out.trim_matches(|c| c == '-' || c == '_').to_string();
    if clean.is_empty() {
        return Err(bad("watch-map slug must contain letters or digits"));
    }
    Ok(clean)
}

fn check_watch_only_value(val: &Value, context: &str) -> Result<(), Oc> {
    if let Some(obj) = val.as_object() {
        for key in ["source", "source_type", "method", "capture_mode", "kind"] {
            if let Some(s) = obj.get(key).and_then(Value::as_str) {
                let low = s.trim().to_ascii_lowercase();
                if low == "live_player"
                    || low == "sober"
                    || PROHIBITED_SOURCE_MARKERS.iter().any(|m| low.contains(m))
                {
                    return Err(bad(format!(
                        "watch-only policy violation in {context}: prohibited source '{s}' (research must use gameplay videos, frames, wikis, update logs, or public announcements only; never bot-play or automate Roblox)"
                    )));
                }
            }
        }
        if obj.get("bot_played").and_then(Value::as_bool) == Some(true)
            || obj.get("automated_client").and_then(Value::as_bool) == Some(true)
        {
            return Err(bad(format!(
                "watch-only policy violation in {context}: bot_played/automated_client is forbidden"
            )));
        }
    }
    Ok(())
}

fn str_list(v: Option<&Value>) -> Vec<String> {
    let Some(arr) = v.and_then(Value::as_array) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for item in arr {
        if let Some(s) = item.as_str().map(str::trim).filter(|s| !s.is_empty()) {
            out.push(s.to_string());
        }
    }
    out
}

fn push_unique(vec: &mut Vec<String>, item: impl Into<String>) {
    let s = item.into();
    let trimmed = s.trim();
    if trimmed.is_empty() {
        return;
    }
    if !vec.iter().any(|x| x.eq_ignore_ascii_case(trimmed)) {
        vec.push(trimmed.to_string());
    }
}

fn merge_unique(base: &mut Vec<String>, extra: Vec<String>) {
    for item in extra {
        push_unique(base, item);
    }
}

fn corpus_has_needle(corpus_lower: &str, needle: &str) -> bool {
    if needle.contains(' ') || needle.contains('-') || needle.len() >= 6 {
        return corpus_lower.contains(needle);
    }
    let bytes = corpus_lower.as_bytes();
    let nlen = needle.len();
    let mut from = 0usize;
    while let Some(pos) = corpus_lower[from..].find(needle) {
        let abs = from + pos;
        let before_ok = abs == 0 || !bytes[abs - 1].is_ascii_alphanumeric();
        let after = abs + nlen;
        let after_ok = after >= bytes.len() || !bytes[after].is_ascii_alphanumeric();
        if before_ok && after_ok {
            return true;
        }
        from = abs + 1;
    }
    false
}

fn corpus_has_any(corpus_lower: &str, needles: &[&str]) -> bool {
    needles.iter().any(|n| corpus_has_needle(corpus_lower, n))
}

fn classify_game_pass(name: &str, effect: &str, price: Option<u64>) -> &'static str {
    let name_low = name.to_ascii_lowercase();
    let low = format!("{name_low} {}", effect.to_ascii_lowercase());
    if name_low.contains("send") || name_low.contains("gift") || low.contains("gift-to-friend") {
        return "gifting_social";
    }
    if name_low.contains("vip") || name_low.contains("starter") {
        return "vip_bundle";
    }
    if low.contains("skip") || low.contains("instant") || low.contains("fast") {
        return "convenience_skip";
    }
    if name_low.contains("speed") || low.contains("2x speed") || low.contains("3x speed") || low.contains("climb speed") {
        return "convenience_speed";
    }
    if low.contains("auto") || low.contains("equip anywhere") || low.contains("hatch all") || low.contains("triple hatch") || low.contains("10 egg") {
        return "convenience_auto";
    }
    if low.contains("bag") || low.contains("storage") || low.contains("slot") || low.contains("pet equip") || low.contains("+1") {
        return "convenience_storage";
    }
    if low.contains("luck") || low.contains("shiny") {
        return "luck_gacha";
    }
    if low.contains("drop") || low.contains("money") || low.contains("win") || low.contains("coin") || low.contains("gem") || low.contains("offline") || low.contains("afk") || low.contains("2x") {
        return "multiplier_drops_currency";
    }
    if price.is_some_and(|p| p >= 500) {
        return "high_tier_boost";
    }
    "other"
}

fn median_u64(sorted: &[u64]) -> Option<u64> {
    if sorted.is_empty() {
        return None;
    }
    let mid = sorted.len() / 2;
    if sorted.len() % 2 == 1 {
        Some(sorted[mid])
    } else {
        Some((sorted[mid - 1] + sorted[mid]) / 2)
    }
}

fn detect_patterns(corpus_lower: &str, rules: &[(&str, &[&str])]) -> Vec<String> {
    let mut found = Vec::new();
    for (label, needles) in rules {
        if corpus_has_any(corpus_lower, needles) {
            push_unique(&mut found, *label);
        }
    }
    found
}

fn map_single_game(raw: &Value, index: usize) -> Result<Value, Oc> {
    check_watch_only_value(raw, &format!("games[{index}]"))?;
    let name = raw
        .get("name")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| bad(format!("games[{index}].name is required")))?;

    let sources = raw.get("sources").unwrap_or(raw);
    check_watch_only_value(sources, &format!("games[{index}].sources"))?;

    let transcripts = sources
        .get("video_transcripts")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let frames = sources
        .get("frame_observations")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let wiki_pages = sources
        .get("wiki_pages")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let update_logs = sources
        .get("update_logs")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let announcements = sources
        .get("public_announcements")
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let game_passes = sources
        .get("game_passes")
        .or_else(|| raw.get("game_passes"))
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let badges = sources
        .get("badges")
        .or_else(|| raw.get("badges"))
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();

    for (i, t) in transcripts.iter().enumerate() {
        check_watch_only_value(t, &format!("games[{index}].video_transcripts[{i}]"))?;
    }
    for (i, f) in frames.iter().enumerate() {
        check_watch_only_value(f, &format!("games[{index}].frame_observations[{i}]"))?;
    }
    for (i, w) in wiki_pages.iter().enumerate() {
        check_watch_only_value(w, &format!("games[{index}].wiki_pages[{i}]"))?;
    }
    for (i, u) in update_logs.iter().enumerate() {
        check_watch_only_value(u, &format!("games[{index}].update_logs[{i}]"))?;
    }
    for (i, a) in announcements.iter().enumerate() {
        check_watch_only_value(a, &format!("games[{index}].public_announcements[{i}]"))?;
    }

    let watch_source_count = transcripts.len()
        + frames.len()
        + wiki_pages.len()
        + update_logs.len()
        + announcements.len();
    if watch_source_count == 0 {
        return Err(bad(format!(
            "game '{name}' needs at least 1 watch-only source (video_transcripts, frame_observations, wiki_pages, update_logs, or public_announcements)"
        )));
    }

    // Build combined lowercase text corpus from all ingested watch-only sources.
    let mut corpus_parts: Vec<String> = Vec::new();
    let mut total_transcript_chars: usize = 0;
    let mut video_summaries: Vec<Value> = Vec::new();

    for t in &transcripts {
        let title = t.get("title").and_then(Value::as_str).unwrap_or("").trim();
        let url = t.get("url").and_then(Value::as_str).unwrap_or("").trim();
        let vid = t.get("video_id").and_then(Value::as_str).unwrap_or("").trim();
        let channel = t.get("channel").and_then(Value::as_str).unwrap_or("").trim();
        let text = t
            .get("transcript_text")
            .or_else(|| t.get("transcript"))
            .or_else(|| t.get("text"))
            .and_then(Value::as_str)
            .unwrap_or("")
            .trim();
        total_transcript_chars += text.chars().count();
        corpus_parts.push(title.to_string());
        corpus_parts.push(text.to_string());
        if let Some(ts_arr) = t.get("timestamps").and_then(Value::as_array) {
            for ts in ts_arr {
                if let Some(topic) = ts.get("topic").and_then(Value::as_str) {
                    corpus_parts.push(topic.to_string());
                }
                if let Some(note) = ts.get("note").and_then(Value::as_str) {
                    corpus_parts.push(note.to_string());
                }
            }
        }
        video_summaries.push(json!({
            "video_id": vid,
            "title": title,
            "url": url,
            "channel": channel,
            "duration_s": t.get("duration_s").and_then(Value::as_u64),
            "transcript_chars": text.chars().count(),
        }));
    }

    let mut frame_roles: Vec<String> = Vec::new();
    let mut frame_summaries: Vec<Value> = Vec::new();
    for f in &frames {
        let role = f
            .get("screen_role")
            .or_else(|| f.get("role"))
            .and_then(Value::as_str)
            .unwrap_or("gameplay")
            .trim();
        push_unique(&mut frame_roles, role);
        let visual = f.get("visual_notes").and_then(Value::as_str).unwrap_or("").trim();
        let hud = f.get("hud_density").and_then(Value::as_str).unwrap_or("").trim();
        let mech = str_list(f.get("observed_mechanics"));
        corpus_parts.push(role.to_string());
        corpus_parts.push(visual.to_string());
        corpus_parts.push(hud.to_string());
        corpus_parts.extend(mech.iter().cloned());
        frame_summaries.push(json!({
            "video_id": f.get("video_id").and_then(Value::as_str).unwrap_or(""),
            "timestamp_s": f.get("timestamp_s").and_then(Value::as_f64),
            "frame_path": f.get("frame_path").and_then(Value::as_str).unwrap_or(""),
            "screen_role": role,
            "hud_density": hud,
            "observed_mechanics": mech,
            "visual_notes": visual,
        }));
    }

    let mut wiki_urls: Vec<String> = Vec::new();
    for w in &wiki_pages {
        let title = w.get("title").and_then(Value::as_str).unwrap_or("").trim();
        let url = w.get("url").and_then(Value::as_str).unwrap_or("").trim();
        let excerpt = w.get("excerpt").and_then(Value::as_str).unwrap_or("").trim();
        if !url.is_empty() {
            push_unique(&mut wiki_urls, url);
        }
        corpus_parts.push(title.to_string());
        corpus_parts.push(excerpt.to_string());
        corpus_parts.extend(str_list(w.get("mechanics_notes")));
    }

    let mut update_versions: Vec<String> = Vec::new();
    let mut update_highlights: Vec<String> = Vec::new();
    for u in &update_logs {
        let ver = u.get("version").and_then(Value::as_str).unwrap_or("").trim();
        if !ver.is_empty() {
            push_unique(&mut update_versions, ver);
        }
        let note = u.get("cadence_note").and_then(Value::as_str).unwrap_or("").trim();
        if !note.is_empty() {
            corpus_parts.push(note.to_string());
        }
        for h in str_list(u.get("highlights")) {
            corpus_parts.push(h.clone());
            push_unique(&mut update_highlights, h);
        }
    }

    let mut codes: Vec<Value> = Vec::new();
    let mut announcement_channels: Vec<String> = Vec::new();
    let mut level_gated_codes: usize = 0;
    let mut group_gated_codes: usize = 0;
    for a in &announcements {
        let src = a.get("source").and_then(Value::as_str).unwrap_or("public").trim();
        push_unique(&mut announcement_channels, src);
        let summary = a.get("summary").and_then(Value::as_str).unwrap_or("").trim();
        corpus_parts.push(summary.to_string());
        if let Some(arr) = a.get("codes").and_then(Value::as_array) {
            for c in arr {
                let code = c.get("code").and_then(Value::as_str).unwrap_or("").trim();
                let reward = c.get("reward").and_then(Value::as_str).unwrap_or("").trim();
                let req = c.get("requirement").and_then(Value::as_str).unwrap_or("").trim();
                let req_low = req.to_ascii_lowercase();
                if req_low.contains("level") || req_low.contains("lv") {
                    level_gated_codes += 1;
                }
                if req_low.contains("group") {
                    group_gated_codes += 1;
                }
                corpus_parts.push(format!("{code} {reward} {req}"));
                if !code.is_empty() {
                    codes.push(json!({
                        "code": code,
                        "reward": reward,
                        "requirement": req,
                    }));
                }
            }
        }
    }

    for b in &badges {
        if let Some(bn) = b.get("name").and_then(Value::as_str) {
            corpus_parts.push(bn.to_string());
        }
        if let Some(bd) = b.get("description").and_then(Value::as_str) {
            corpus_parts.push(bd.to_string());
        }
    }

    let mut classified_passes: Vec<Value> = Vec::new();
    let mut priced: Vec<u64> = Vec::new();
    let mut conv_99_399: usize = 0;
    let mut whale_500_plus: usize = 0;
    let mut giftable_count: usize = 0;
    let mut pass_categories: BTreeMap<String, usize> = BTreeMap::new();

    for gp in &game_passes {
        let pname = gp.get("name").and_then(Value::as_str).unwrap_or("").trim();
        let effect = gp.get("effect").and_then(Value::as_str).unwrap_or("").trim();
        let price = gp
            .get("price_robux")
            .or_else(|| gp.get("price"))
            .and_then(Value::as_u64);
        let cat = gp
            .get("category")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or_else(|| classify_game_pass(pname, effect, price));
        *pass_categories.entry(cat.to_string()).or_insert(0) += 1;
        if cat == "gifting_social" {
            giftable_count += 1;
        }
        if let Some(p) = price {
            priced.push(p);
            if (49..=399).contains(&p)
                && matches!(
                    cat,
                    "convenience_skip"
                        | "convenience_speed"
                        | "convenience_auto"
                        | "convenience_storage"
                        | "vip_bundle"
                        | "multiplier_drops_currency"
                        | "luck_gacha"
                )
            {
                conv_99_399 += 1;
            }
            if p >= 500 {
                whale_500_plus += 1;
            }
        }
        corpus_parts.push(format!("{pname} {effect}"));
        classified_passes.push(json!({
            "name": pname,
            "price_robux": price,
            "category": cat,
            "effect": effect,
        }));
    }
    priced.sort_unstable();

    let corpus_lower = corpus_parts.join("\n").to_ascii_lowercase();

    // 1. Core Loop extraction
    let mut loop_mechanics = detect_patterns(
        &corpus_lower,
        &[
            ("gacha_summon", &["summon", "banner", "gacha", "pull", "wish", "roll"]),
            ("squad_formation", &["squad", "lineup", "front line", "frontline", "backline", "4 hero", "team of"]),
            ("idle_auto_battle", &["auto battle", "auto-battle", "auto story", "auto next", "afk", "idle"]),
            ("manual_or_auto_ultimates", &["ultimate", "auto skill", "manual battle", "ability"]),
            ("wave_or_tower_climb", &["wave", "tower", "climb", "floor", "summit", "stage"]),
            ("jump_and_bank_payout", &["jump off", "jumping off", "higher you climb", "teleport down"]),
            ("action_dodge_parry", &["parry", "dodge", "dash", "stamina"]),
            ("pet_egg_multiplier", &["pet", "egg", "hatch", "beast egg"]),
            ("wings_or_gear_speed_scaling", &["wings", "jetpack", "equip", "weapon", "armor"]),
            ("co_op_party_or_raid", &["co-op", "party", "raid", "raid defense", "world boss"]),
        ],
    );
    let mut afk_toggles = detect_patterns(
        &corpus_lower,
        &[
            ("auto_battle", &["auto battle", "auto-battle", "auto play"]),
            ("auto_next_stage", &["auto next", "auto story", "auto raid"]),
            ("auto_summon_or_hatch", &["auto summon", "auto roll", "hatch all", "fast hatch"]),
            ("auto_sell_filter", &["auto sell", "auto-sell", "auto to sell"]),
            ("speed_toggle_2x_3x", &["2x speed", "3x speed", "times two", "2xspeed"]),
            ("offline_rewards", &["offline reward", "while you're offline", "while offline"]),
            ("low_fx_afk_mode", &["flashing lights", "turn off this effect", "afk with your phone"]),
        ],
    );

    // 2. Shop extraction
    let mut shop_surfaces = detect_patterns(
        &corpus_lower,
        &[
            ("summon_banner", &["summon", "banner", "multiroll"]),
            ("egg_pet_hatchery", &["egg", "hatch", "beast egg"]),
            ("gear_and_upgrade_bench", &["gear", "ore", "limit break", "upgrade", "stardust"]),
            ("crest_or_class_reroll", &["crest", "class dice", "trait", "reroll"]),
            ("wing_or_mobility_shop", &["wings", "jetpack"]),
            ("daily_rotating_shop", &["daily shop", "daily chest"]),
            ("guild_shop", &["guild shop"]),
            ("player_trading_and_auction", &["auction house", "trading", "trade"]),
            ("robux_gamepass_store", &["gamepass", "game pass", "robux", "vip"]),
        ],
    );
    let mut currencies = detect_patterns(
        &corpus_lower,
        &[
            ("Gems", &["gems", "gem"]),
            ("Coins / Cash", &["coins", "coin", "money", "cash"]),
            ("Ore", &["ore", "ores"]),
            ("Crest Tokens", &["crest token", "crest roll", "crest"]),
            ("Wins", &["wins", "win"]),
            ("Wishes", &["wishes", "wish"]),
            ("Class Dice", &["class dice"]),
            ("Stardust", &["stardust"]),
            ("Spirits", &["spirits", "spirit"]),
            ("Gold", &["gold"]),
        ],
    );

    // 3. Monetization model classification
    let monetization_model = if whale_500_plus >= 2 && conv_99_399 >= 4 {
        "tiered_convenience_plus_whale_luck"
    } else if conv_99_399 >= 4 && whale_500_plus == 0 {
        "low_friction_convenience_99_to_399"
    } else if priced.len() <= 4 && whale_500_plus <= 1 {
        "lean_qol_and_vip"
    } else {
        "hybrid_passes_and_boosts"
    };

    // 4. Progression extraction
    let mut progression_layers = detect_patterns(
        &corpus_lower,
        &[
            ("rarity_tiers", &["rare", "epic", "legendary", "mythic", "secret", "divine"]),
            ("awakening_or_evolution", &["awaken", "awakening", "evolve", "limit break"]),
            ("gear_and_ore_crafting", &["gear", "ore", "weapon", "armor", "ring", "stardust"]),
            ("crests_traits_or_classes", &["crest", "class dice", "enchant", "passive"]),
            ("pets_fusion_and_shinies", &["pet", "pets", "shiny", "shinies", "fuse pets", "fusion"]),
            ("multi_world_or_difficulty_gates", &["world 2", "world 3", "world 4", "36 worlds", "nightmare", "heroic", "abyss"]),
            ("raids_and_rush_modes", &["raid", "boss rush", "elemental rush", "secret boss"]),
            ("global_world_boss", &["world boss"]),
            ("guilds_and_guild_boss", &["guild", "guild boss"]),
            ("infinite_endgame", &["infinite mode", "endless", "wave 50", "infinity"]),
            ("trading_and_auction_house", &["auction house", "trading", "trade"]),
            ("duels_or_leaderboards", &["duel", "leaderboard", "elo"]),
            ("side_activities_fishing_index", &["fishing", "index", "boot camp"]),
        ],
    );

    // 5. Retention extraction
    let mut retention_hooks = detect_patterns(
        &corpus_lower,
        &[
            ("offline_rewards", &["offline reward", "while you're offline"]),
            ("daily_login_and_chests", &["daily login", "daily chest", "daily shop", "wheel spin", "free gift"]),
            ("level_gated_ccu_codes", &["ccu", "level required", "level req", "level-locked", "level locked", "requires level"]),
            ("group_gated_codes_and_perks", &["join their group", "join our group", "dev group", "group"]),
            ("creator_codes", &["creator code"]),
            ("weekly_guild_quests", &["weekly quest", "guild"]),
            ("global_cross_server_boss", &["world boss"]),
            ("seasonal_limited_events", &["festival", "event", "limited", "holiday"]),
            ("collection_index_milestones", &["index", "unlock 32", "33 badges", "torchbearer"]),
            ("social_gifting_and_coop", &["send", "party", "co-op", "friends", "trade"]),
        ],
    );

    // 6. Cadence extraction
    let cadence_pattern = if corpus_has_any(&corpus_lower, &["weekly", "upd3", "update 3", "upd 3"]) {
        "weekly_major_updates_plus_hotfixes"
    } else if corpus_has_any(&corpus_lower, &["new world", "36 worlds", "festival"]) {
        "frequent_world_and_event_expansions"
    } else if !update_logs.is_empty() {
        "iterative_versioned_content_patches"
    } else {
        "observed_from_storefront_and_guides"
    };

    // Merge optional curated overrides per game so analysts/agents can enrich deterministic signals.
    let overrides = raw.get("overrides").unwrap_or(&Value::Null);
    let mut loop_summary = overrides
        .pointer("/loop/summary")
        .or_else(|| raw.pointer("/loop/summary"))
        .and_then(Value::as_str)
        .unwrap_or("")
        .trim()
        .to_string();
    merge_unique(
        &mut loop_mechanics,
        str_list(overrides.pointer("/loop/mechanics").or_else(|| raw.pointer("/loop/mechanics"))),
    );
    merge_unique(
        &mut afk_toggles,
        str_list(overrides.pointer("/loop/afk_toggles").or_else(|| raw.pointer("/loop/afk_toggles"))),
    );
    if loop_summary.is_empty() {
        loop_summary = format!(
            "Observed core loop combining {} ({} AFK/QoL controls across {} inspected frame roles).",
            if loop_mechanics.is_empty() {
                "progression loop".to_string()
            } else {
                loop_mechanics.iter().take(4).cloned().collect::<Vec<_>>().join(", ")
            },
            afk_toggles.len(),
            frame_roles.len()
        );
    }

    let mut shop_notes = str_list(overrides.pointer("/shop/notes").or_else(|| raw.pointer("/shop/notes")));
    merge_unique(
        &mut shop_surfaces,
        str_list(overrides.pointer("/shop/surfaces").or_else(|| raw.pointer("/shop/surfaces"))),
    );
    merge_unique(
        &mut currencies,
        str_list(overrides.pointer("/shop/currencies").or_else(|| raw.pointer("/shop/currencies"))),
    );
    if shop_notes.is_empty() && !shop_surfaces.is_empty() {
        shop_notes.push(format!(
            "{} shop/sink surfaces observed across {} currencies.",
            shop_surfaces.len(),
            currencies.len()
        ));
    }

    let monetization_notes = str_list(
        overrides
            .pointer("/monetization/notes")
            .or_else(|| raw.pointer("/monetization/notes")),
    );
    let mut progression_notes = str_list(
        overrides
            .pointer("/progression/notes")
            .or_else(|| raw.pointer("/progression/notes")),
    );
    merge_unique(
        &mut progression_layers,
        str_list(overrides.pointer("/progression/layers").or_else(|| raw.pointer("/progression/layers"))),
    );
    if progression_notes.is_empty() && !progression_layers.is_empty() {
        progression_notes.push(format!(
            "{} progression layers identified from watch-only sources.",
            progression_layers.len()
        ));
    }

    let mut retention_notes = str_list(
        overrides
            .pointer("/retention/notes")
            .or_else(|| raw.pointer("/retention/notes")),
    );
    merge_unique(
        &mut retention_hooks,
        str_list(overrides.pointer("/retention/hooks").or_else(|| raw.pointer("/retention/hooks"))),
    );
    if retention_notes.is_empty() && !retention_hooks.is_empty() {
        retention_notes.push(format!(
            "{} retention hooks observed ({} documented codes; {} level-gated, {} group-gated).",
            retention_hooks.len(),
            codes.len(),
            level_gated_codes,
            group_gated_codes
        ));
    }

    let cadence_notes = str_list(
        overrides
            .pointer("/cadence/notes")
            .or_else(|| raw.pointer("/cadence/notes")),
    );

    let metrics = raw.get("metrics").cloned().unwrap_or_else(|| json!({}));

    Ok(json!({
        "name": name,
        "creator": raw.get("creator").and_then(Value::as_str).unwrap_or(""),
        "place_id": raw.get("place_id").and_then(Value::as_u64),
        "universe_id": raw.get("universe_id").and_then(Value::as_u64),
        "metrics": metrics,
        "evidence_counts": {
            "video_transcripts": transcripts.len(),
            "transcript_chars": total_transcript_chars,
            "frame_observations": frames.len(),
            "wiki_pages": wiki_pages.len(),
            "update_logs": update_logs.len(),
            "public_announcements": announcements.len(),
            "game_passes": classified_passes.len(),
            "badges": badges.len(),
        },
        "sources_cited": {
            "videos": video_summaries,
            "frames": frame_summaries,
            "wiki_urls": wiki_urls,
            "update_versions": update_versions,
            "announcement_channels": announcement_channels,
        },
        "pillars": {
            "loop": {
                "summary": loop_summary,
                "mechanics": loop_mechanics,
                "afk_toggles": afk_toggles,
                "frame_screen_roles": frame_roles,
            },
            "shop": {
                "surfaces": shop_surfaces,
                "currencies": currencies,
                "notes": shop_notes,
            },
            "monetization": {
                "model": monetization_model,
                "pass_count": classified_passes.len(),
                "priced_pass_count": priced.len(),
                "min_robux": priced.first().copied(),
                "median_robux": median_u64(&priced),
                "max_robux": priced.last().copied(),
                "convenience_49_to_399_count": conv_99_399,
                "whale_500_plus_count": whale_500_plus,
                "giftable_pass_count": giftable_count,
                "category_counts": pass_categories,
                "passes": classified_passes,
                "notes": monetization_notes,
            },
            "progression": {
                "layers": progression_layers,
                "badge_count": badges.len(),
                "notes": progression_notes,
            },
            "retention": {
                "hooks": retention_hooks,
                "code_count": codes.len(),
                "level_gated_code_count": level_gated_codes,
                "group_gated_code_count": group_gated_codes,
                "codes": codes,
                "notes": retention_notes,
            },
            "cadence": {
                "pattern": cadence_pattern,
                "update_versions": update_versions,
                "highlights": update_highlights,
                "channels": announcement_channels,
                "notes": cadence_notes,
            },
        }
    }))
}

fn tally_field(games: &[Value], pointer: &str) -> Vec<Value> {
    let mut counts: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for g in games {
        let gname = g.get("name").and_then(Value::as_str).unwrap_or("unknown");
        if let Some(arr) = g.pointer(pointer).and_then(Value::as_array) {
            for item in arr {
                if let Some(s) = item.as_str() {
                    let entry = counts.entry(s.to_string()).or_default();
                    if !entry.iter().any(|x| x == gname) {
                        entry.push(gname.to_string());
                    }
                }
            }
        }
    }
    let mut rows: Vec<(usize, String, Vec<String>)> = counts
        .into_iter()
        .map(|(k, v)| (v.len(), k, v))
        .collect();
    rows.sort_by(|a, b| b.0.cmp(&a.0).then_with(|| a.1.cmp(&b.1)));
    rows.into_iter()
        .map(|(count, pattern, observed_in)| {
            json!({
                "pattern": pattern,
                "game_count": count,
                "observed_in": observed_in,
            })
        })
        .collect()
}

/// Build a complete Watch-and-Map structured JSON document from watch-only game inputs.
pub fn build_watch_map(input: &Value) -> Result<Value, Oc> {
    check_watch_only_value(input, "root")?;
    let games_raw = input
        .get("games")
        .and_then(Value::as_array)
        .ok_or_else(|| bad("watch_and_map requires a non-empty 'games' array"))?;
    if games_raw.is_empty() || games_raw.len() > 12 {
        return Err(bad("watch_and_map requires between 1 and 12 games"));
    }

    let title = input
        .get("title")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or("Roblox Watch-and-Map Competitive Analysis");
    let slug = sanitize_slug(
        input
            .get("slug")
            .and_then(Value::as_str)
            .unwrap_or(title),
    )?;

    let mut mapped_games: Vec<Value> = Vec::with_capacity(games_raw.len());
    let mut total_transcripts: usize = 0;
    let mut total_transcript_chars: usize = 0;
    let mut total_frames: usize = 0;
    let mut total_wikis: usize = 0;
    let mut total_updates: usize = 0;
    let mut total_announcements: usize = 0;
    let mut all_priced_passes: Vec<u64> = Vec::new();
    let mut monetization_rows: Vec<Value> = Vec::new();

    for (idx, g) in games_raw.iter().enumerate() {
        let mapped = map_single_game(g, idx)?;
        total_transcripts += mapped.pointer("/evidence_counts/video_transcripts").and_then(Value::as_u64).unwrap_or(0) as usize;
        total_transcript_chars += mapped.pointer("/evidence_counts/transcript_chars").and_then(Value::as_u64).unwrap_or(0) as usize;
        total_frames += mapped.pointer("/evidence_counts/frame_observations").and_then(Value::as_u64).unwrap_or(0) as usize;
        total_wikis += mapped.pointer("/evidence_counts/wiki_pages").and_then(Value::as_u64).unwrap_or(0) as usize;
        total_updates += mapped.pointer("/evidence_counts/update_logs").and_then(Value::as_u64).unwrap_or(0) as usize;
        total_announcements += mapped.pointer("/evidence_counts/public_announcements").and_then(Value::as_u64).unwrap_or(0) as usize;

        if let Some(passes) = mapped.pointer("/pillars/monetization/passes").and_then(Value::as_array) {
            for p in passes {
                if let Some(price) = p.get("price_robux").and_then(Value::as_u64) {
                    all_priced_passes.push(price);
                }
            }
        }
        monetization_rows.push(json!({
            "game": mapped["name"],
            "model": mapped["pillars"]["monetization"]["model"],
            "pass_count": mapped["pillars"]["monetization"]["pass_count"],
            "min_robux": mapped["pillars"]["monetization"]["min_robux"],
            "median_robux": mapped["pillars"]["monetization"]["median_robux"],
            "max_robux": mapped["pillars"]["monetization"]["max_robux"],
            "convenience_49_to_399_count": mapped["pillars"]["monetization"]["convenience_49_to_399_count"],
            "whale_500_plus_count": mapped["pillars"]["monetization"]["whale_500_plus_count"],
            "giftable_pass_count": mapped["pillars"]["monetization"]["giftable_pass_count"],
        }));
        mapped_games.push(mapped);
    }
    all_priced_passes.sort_unstable();

    let loop_patterns = tally_field(&mapped_games, "/pillars/loop/mechanics");
    let afk_patterns = tally_field(&mapped_games, "/pillars/loop/afk_toggles");
    let shop_patterns = tally_field(&mapped_games, "/pillars/shop/surfaces");
    let progression_patterns = tally_field(&mapped_games, "/pillars/progression/layers");
    let retention_patterns = tally_field(&mapped_games, "/pillars/retention/hooks");

    let target_game = input.get("target_game").cloned().unwrap_or(Value::Null);
    let target_recommendations = input
        .get("target_recommendations")
        .cloned()
        .unwrap_or_else(|| {
            json!({
                "core_loop": "Anchor on a fast, readable auto-battle/climb loop with optional manual ultimates, clear stage/floor milestones, and zero dead-time friction.",
                "shop_and_sinks": "Pair a primary summon/roll currency with dedicated upgrade sinks (ore/stardust + trait/crest rerolls) and auto-sell filters for low-rarity drops.",
                "monetization": "Keep core convenience passes in the 99-399 Robux sweet spot (skip animation, 2x speed, storage, 2x drops, instant roll) with zero pay-to-win walls; gate any Robux pricing changes behind owner approval.",
                "progression_ladder": [
                    "Core loop: summon -> 4-slot squad -> auto-climb floors -> boss every 10 floors",
                    "Offline rewards + collection index milestones",
                    "Awakening / limit break + gear & ore crafting",
                    "Pets / eggs / shinies + trait/crest rolls",
                    "Co-op raids + cross-server World Boss",
                    "Guilds + guild boss + weekly quests",
                    "Infinite endless endgame + anti-alt-guarded trading/auction last"
                ],
                "retention_and_codes": "Use level-gated CCU milestone codes + group perks + daily chests/offline rewards; guard against alt-account code farming before unlocking player trading.",
                "cadence": "Ship weekly named updates (~1h new endgame + QoL batch) announced via Discord with plain-language changelogs and milestone codes.",
                "clean_room_rule": "Borrow mechanics and pacing math only; never reuse peer names, art, UI layouts, thumbnails, or hero rosters."
            })
        });

    Ok(json!({
        "ok": true,
        "schema": WATCH_MAP_SCHEMA,
        "slug": slug,
        "title": title,
        "generated_at": now_iso(),
        "generated_at_ms": now_ms(),
        "provenance": {
            "watch_only_verified": true,
            "prohibited_methods_blocked": ["bot_play", "client_automation", "memory_scrape", "asset_ripping", "layout_cloning"],
            "clean_room_guardrail": "Borrow mechanics, economy pacing, and retention structures only. Never borrow peer names, art, UI layouts, thumbnails, or hero lists.",
            "totals": {
                "games": mapped_games.len(),
                "video_transcripts": total_transcripts,
                "transcript_chars": total_transcript_chars,
                "frame_observations": total_frames,
                "wiki_pages": total_wikis,
                "update_logs": total_updates,
                "public_announcements": total_announcements,
            }
        },
        "target_game": target_game,
        "games": mapped_games,
        "synthesis": {
            "cross_game_patterns": {
                "loop_mechanics": loop_patterns,
                "afk_toggles": afk_patterns,
                "shop_surfaces": shop_patterns,
                "progression_layers": progression_patterns,
                "retention_hooks": retention_patterns,
            },
            "monetization_benchmark": {
                "overall_min_robux": all_priced_passes.first().copied(),
                "overall_median_robux": median_u64(&all_priced_passes),
                "overall_max_robux": all_priced_passes.last().copied(),
                "by_game": monetization_rows,
            },
            "target_recommendations": target_recommendations,
        }
    }))
}

fn fmt_opt_u64(v: Option<u64>) -> String {
    v.map(|n| n.to_string()).unwrap_or_else(|| "n/a".to_string())
}

fn fmt_list_inline(val: Option<&Value>) -> String {
    let list = str_list(val);
    if list.is_empty() {
        "—".to_string()
    } else {
        list.join(", ")
    }
}

/// Render a structured Watch-and-Map JSON document into a comprehensive Markdown report.
pub fn render_watch_map_markdown(doc: &Value) -> String {
    let title = doc["title"].as_str().unwrap_or("Watch and Map Report");
    let generated_at = doc["generated_at"].as_str().unwrap_or("");
    let totals = &doc["provenance"]["totals"];
    let games = doc["games"].as_array().cloned().unwrap_or_default();

    let mut md = String::new();
    md.push_str(&format!("# {title}\n\n"));
    md.push_str(&format!(
        "- **Schema:** `{}` · **Generated:** `{generated_at}`\n",
        doc["schema"].as_str().unwrap_or(WATCH_MAP_SCHEMA)
    ));
    md.push_str(&format!(
        "- **Watch-Only Verified:** `{}` (prohibited: bot-play, client automation, asset/layout cloning)\n",
        doc["provenance"]["watch_only_verified"].as_bool().unwrap_or(false)
    ));
    md.push_str(&format!(
        "- **Ingested Watch-Only Evidence:** {} games · {} video transcripts ({} chars) · {} frame observations · {} wiki pages · {} update logs · {} public announcements\n\n",
        totals["games"].as_u64().unwrap_or(0),
        totals["video_transcripts"].as_u64().unwrap_or(0),
        totals["transcript_chars"].as_u64().unwrap_or(0),
        totals["frame_observations"].as_u64().unwrap_or(0),
        totals["wiki_pages"].as_u64().unwrap_or(0),
        totals["update_logs"].as_u64().unwrap_or(0),
        totals["public_announcements"].as_u64().unwrap_or(0),
    ));

    if let Some(tg) = doc.get("target_game").and_then(Value::as_object) {
        if !tg.is_empty() {
            md.push_str("## Target Game Context\n\n");
            for (k, v) in tg {
                let txt = match v {
                    Value::String(s) => s.clone(),
                    other => other.to_string(),
                };
                md.push_str(&format!("- **{k}:** {txt}\n"));
            }
            md.push('\n');
        }
    }

    md.push_str("## Benchmark Comparison Matrix\n\n");
    md.push_str("| Game | Live CCU | Visits | Likes | Pass Range (R$) | Monetization Model | Sources (Vid/Frm/Wiki/Upd/Ann) |\n");
    md.push_str("|---|---:|---:|---:|---|---|---|\n");
    for g in &games {
        let name = g["name"].as_str().unwrap_or("");
        let m = &g["metrics"];
        let ccu = fmt_opt_u64(m.get("playing").and_then(Value::as_u64));
        let visits = fmt_opt_u64(m.get("visits").and_then(Value::as_u64));
        let likes = m
            .get("like_ratio_pct")
            .and_then(Value::as_f64)
            .map(|r| format!("{r:.2}%"))
            .unwrap_or_else(|| "n/a".to_string());
        let mon = &g["pillars"]["monetization"];
        let range = format!(
            "{}–{} (med {})",
            fmt_opt_u64(mon.get("min_robux").and_then(Value::as_u64)),
            fmt_opt_u64(mon.get("max_robux").and_then(Value::as_u64)),
            fmt_opt_u64(mon.get("median_robux").and_then(Value::as_u64)),
        );
        let model = mon["model"].as_str().unwrap_or("");
        let ec = &g["evidence_counts"];
        let src_str = format!(
            "{}/{}/{}/{}/{}",
            ec["video_transcripts"].as_u64().unwrap_or(0),
            ec["frame_observations"].as_u64().unwrap_or(0),
            ec["wiki_pages"].as_u64().unwrap_or(0),
            ec["update_logs"].as_u64().unwrap_or(0),
            ec["public_announcements"].as_u64().unwrap_or(0),
        );
        md.push_str(&format!(
            "| {name} | {ccu} | {visits} | {likes} | {range} | `{model}` | {src_str} |\n"
        ));
    }
    md.push('\n');

    // Cross-game synthesis
    md.push_str("## Cross-Game Pattern Synthesis\n\n");
    let synth = &doc["synthesis"]["cross_game_patterns"];
    for (heading, key) in [
        ("Core Loop Mechanics", "loop_mechanics"),
        ("AFK & QoL Controls", "afk_toggles"),
        ("Shop Surfaces & Sinks", "shop_surfaces"),
        ("Progression Layers", "progression_layers"),
        ("Retention Hooks", "retention_hooks"),
    ] {
        md.push_str(&format!("### {heading}\n\n"));
        if let Some(arr) = synth.get(key).and_then(Value::as_array) {
            for row in arr {
                let pat = row["pattern"].as_str().unwrap_or("");
                let cnt = row["game_count"].as_u64().unwrap_or(0);
                let in_games = fmt_list_inline(row.get("observed_in"));
                md.push_str(&format!("- `{pat}` ({cnt}/{}) — {in_games}\n", games.len()));
            }
        }
        md.push('\n');
    }

    let mb = &doc["synthesis"]["monetization_benchmark"];
    md.push_str("### Monetization Benchmark\n\n");
    md.push_str(&format!(
        "- **Across all priced passes:** min `{}` R$, median `{}` R$, max `{}` R$\n\n",
        fmt_opt_u64(mb.get("overall_min_robux").and_then(Value::as_u64)),
        fmt_opt_u64(mb.get("overall_median_robux").and_then(Value::as_u64)),
        fmt_opt_u64(mb.get("overall_max_robux").and_then(Value::as_u64)),
    ));

    // Per-game deep dives
    md.push_str("## Per-Game Watch-and-Map Deep Dives\n\n");
    for (idx, g) in games.iter().enumerate() {
        let name = g["name"].as_str().unwrap_or("Unknown");
        let creator = g["creator"].as_str().unwrap_or("");
        let place_id = fmt_opt_u64(g.get("place_id").and_then(Value::as_u64));
        let uid = fmt_opt_u64(g.get("universe_id").and_then(Value::as_u64));
        md.push_str(&format!("### {}. {name}\n\n", idx + 1));
        md.push_str(&format!(
            "- **Creator:** {creator} · **Place ID:** `{place_id}` · **Universe ID:** `{uid}`\n"
        ));
        let m = &g["metrics"];
        if m.as_object().is_some_and(|o| !o.is_empty()) {
            md.push_str(&format!(
                "- **Public Metrics:** {} playing · {} visits · {}% likes · created `{}` · updated `{}`\n",
                fmt_opt_u64(m.get("playing").and_then(Value::as_u64)),
                fmt_opt_u64(m.get("visits").and_then(Value::as_u64)),
                m.get("like_ratio_pct").and_then(Value::as_f64).map(|r| format!("{r:.2}")).unwrap_or_else(|| "n/a".into()),
                m.get("created").and_then(Value::as_str).unwrap_or("n/a"),
                m.get("updated").and_then(Value::as_str).unwrap_or("n/a"),
            ));
        }

        let p = &g["pillars"];
        md.push_str("\n#### 1. Core Loop\n");
        md.push_str(&format!("{}\n", p["loop"]["summary"].as_str().unwrap_or("")));
        md.push_str(&format!("- **Mechanics:** {}\n", fmt_list_inline(p.pointer("/loop/mechanics"))));
        md.push_str(&format!("- **AFK / QoL Toggles:** {}\n", fmt_list_inline(p.pointer("/loop/afk_toggles"))));
        md.push_str(&format!("- **Inspected Frame Roles:** {}\n", fmt_list_inline(p.pointer("/loop/frame_screen_roles"))));

        md.push_str("\n#### 2. Shop & Currencies\n");
        md.push_str(&format!("- **Surfaces:** {}\n", fmt_list_inline(p.pointer("/shop/surfaces"))));
        md.push_str(&format!("- **Currencies:** {}\n", fmt_list_inline(p.pointer("/shop/currencies"))));
        for n in str_list(p.pointer("/shop/notes")) {
            md.push_str(&format!("- {n}\n"));
        }

        md.push_str("\n#### 3. Monetization\n");
        let mon = &p["monetization"];
        md.push_str(&format!(
            "- **Model:** `{}` · **Passes:** {} total ({} priced: {}–{} R$, median {} R$) · **49–399 R$ Convenience:** {} · **500+ R$ Tier:** {} · **Giftable:** {}\n",
            mon["model"].as_str().unwrap_or(""),
            mon["pass_count"].as_u64().unwrap_or(0),
            mon["priced_pass_count"].as_u64().unwrap_or(0),
            fmt_opt_u64(mon.get("min_robux").and_then(Value::as_u64)),
            fmt_opt_u64(mon.get("max_robux").and_then(Value::as_u64)),
            fmt_opt_u64(mon.get("median_robux").and_then(Value::as_u64)),
            mon["convenience_49_to_399_count"].as_u64().unwrap_or(0),
            mon["whale_500_plus_count"].as_u64().unwrap_or(0),
            mon["giftable_pass_count"].as_u64().unwrap_or(0),
        ));
        if let Some(passes) = mon.get("passes").and_then(Value::as_array) {
            for gp in passes.iter().take(20) {
                let gn = gp["name"].as_str().unwrap_or("");
                let price = gp
                    .get("price_robux")
                    .and_then(Value::as_u64)
                    .map(|r| format!("{r} R$"))
                    .unwrap_or_else(|| "off-sale / gift".to_string());
                let cat = gp["category"].as_str().unwrap_or("");
                let eff = gp["effect"].as_str().unwrap_or("");
                if eff.is_empty() {
                    md.push_str(&format!("  - **{gn}** ({price}, `{cat}`)\n"));
                } else {
                    md.push_str(&format!("  - **{gn}** ({price}, `{cat}`) — {eff}\n"));
                }
            }
        }
        for n in str_list(mon.get("notes")) {
            md.push_str(&format!("- {n}\n"));
        }

        md.push_str("\n#### 4. Progression\n");
        md.push_str(&format!(
            "- **Layers:** {}\n",
            fmt_list_inline(p.pointer("/progression/layers"))
        ));
        md.push_str(&format!(
            "- **Public Badges:** {}\n",
            p["progression"]["badge_count"].as_u64().unwrap_or(0)
        ));
        for n in str_list(p.pointer("/progression/notes")) {
            md.push_str(&format!("- {n}\n"));
        }

        md.push_str("\n#### 5. Retention & Codes\n");
        md.push_str(&format!(
            "- **Hooks:** {}\n",
            fmt_list_inline(p.pointer("/retention/hooks"))
        ));
        md.push_str(&format!(
            "- **Observed Codes:** {} ({} level-gated, {} group-gated)\n",
            p["retention"]["code_count"].as_u64().unwrap_or(0),
            p["retention"]["level_gated_code_count"].as_u64().unwrap_or(0),
            p["retention"]["group_gated_code_count"].as_u64().unwrap_or(0),
        ));
        if let Some(codes) = p.pointer("/retention/codes").and_then(Value::as_array) {
            for c in codes.iter().take(12) {
                let code = c["code"].as_str().unwrap_or("");
                let rew = c["reward"].as_str().unwrap_or("");
                let req = c["requirement"].as_str().unwrap_or("");
                if req.is_empty() {
                    md.push_str(&format!("  - `{code}` — {rew}\n"));
                } else {
                    md.push_str(&format!("  - `{code}` — {rew} (*{req}*)\n"));
                }
            }
        }
        for n in str_list(p.pointer("/retention/notes")) {
            md.push_str(&format!("- {n}\n"));
        }

        md.push_str("\n#### 6. Update Cadence & Announcements\n");
        md.push_str(&format!(
            "- **Pattern:** `{}` · **Channels:** {}\n",
            p["cadence"]["pattern"].as_str().unwrap_or(""),
            fmt_list_inline(p.pointer("/cadence/channels"))
        ));
        if let Some(hl) = p.pointer("/cadence/highlights").and_then(Value::as_array) {
            for h in hl.iter().take(8) {
                if let Some(s) = h.as_str() {
                    md.push_str(&format!("  - {s}\n"));
                }
            }
        }
        for n in str_list(p.pointer("/cadence/notes")) {
            md.push_str(&format!("- {n}\n"));
        }

        md.push_str("\n#### Watch-Only Sources Cited\n");
        if let Some(vids) = g.pointer("/sources_cited/videos").and_then(Value::as_array) {
            for v in vids {
                let vt = v["title"].as_str().unwrap_or("");
                let vu = v["url"].as_str().unwrap_or("");
                let ch = v["channel"].as_str().unwrap_or("");
                let tc = v["transcript_chars"].as_u64().unwrap_or(0);
                md.push_str(&format!("- **Video:** [{vt}]({vu}) ({ch}, {tc} transcript chars)\n"));
            }
        }
        if let Some(frames) = g.pointer("/sources_cited/frames").and_then(Value::as_array) {
            for f in frames {
                let role = f["screen_role"].as_str().unwrap_or("");
                let vid = f["video_id"].as_str().unwrap_or("");
                let ts = f.get("timestamp_s").and_then(Value::as_f64).map(|t| format!("{t:.0}s")).unwrap_or_default();
                let notes = f["visual_notes"].as_str().unwrap_or("");
                md.push_str(&format!("- **Frame (`{role}`, `{vid}` @ {ts}):** {notes}\n"));
            }
        }
        for wu in str_list(g.pointer("/sources_cited/wiki_urls")) {
            md.push_str(&format!("- **Wiki/Guide:** {wu}\n"));
        }
        md.push('\n');
    }

    // Target recommendations
    if let Some(recs) = doc.pointer("/synthesis/target_recommendations").and_then(Value::as_object) {
        md.push_str("## Actionable Design Synthesis (Clean-Room Target Blueprint)\n\n");
        for (k, v) in recs {
            match v {
                Value::Array(arr) => {
                    md.push_str(&format!("### {k}\n\n"));
                    for (i, item) in arr.iter().enumerate() {
                        if let Some(s) = item.as_str() {
                            md.push_str(&format!("{}. {s}\n", i + 1));
                        }
                    }
                    md.push('\n');
                }
                Value::String(s) => {
                    md.push_str(&format!("- **{k}:** {s}\n"));
                }
                other => {
                    md.push_str(&format!("- **{k}:** {other}\n"));
                }
            }
        }
        md.push('\n');
    }

    md
}

fn watch_map_paths(slug: &str) -> (String, String) {
    (
        format!("refs/watch-maps/{slug}.json"),
        format!("refs/watch-maps/{slug}.md"),
    )
}

/// Run Watch-and-Map inside a project folder, writing `refs/watch-maps/<slug>.{json,md}`,
/// updating `refs/watch-maps/latest.json`, and recording canonical SHA-256 `observed` evidence.
pub fn run_watch_map_in_project(project_dir: &Path, body: &Value) -> Result<Value, Oc> {
    let mut doc = build_watch_map(body)?;
    let slug = doc["slug"].as_str().unwrap_or("watch-map").to_string();
    let (json_rel, md_rel) = watch_map_paths(&slug);
    doc["json_path"] = json!(json_rel);
    doc["markdown_path"] = json!(md_rel);

    let json_abs = safe_rel(project_dir, &json_rel)?;
    let md_abs = safe_rel(project_dir, &md_rel)?;
    let md = render_watch_map_markdown(&doc);

    write_atomic_json(&json_abs, &doc)?;
    write_atomic_bytes(&md_abs, md.as_bytes())?;

    let latest_abs = safe_rel(project_dir, "refs/watch-maps/latest.json")?;
    let latest = json!({
        "slug": slug,
        "title": doc["title"],
        "json_path": json_rel,
        "markdown_path": md_rel,
        "games": doc["games"].as_array().map(|a| a.len()).unwrap_or(0),
        "updated_at_ms": now_ms(),
    });
    write_atomic_json(&latest_abs, &latest)?;

    if let Ok(ev) = record_evidence(
        project_dir,
        &json!({
            "kind": "watch_and_map",
            "source": "watch_and_map",
            "summary": format!(
                "Watch-and-Map '{}' across {} games ({} transcripts, {} frames, {} wikis, {} update logs)",
                doc["title"].as_str().unwrap_or("watch-map"),
                doc["provenance"]["totals"]["games"].as_u64().unwrap_or(0),
                doc["provenance"]["totals"]["video_transcripts"].as_u64().unwrap_or(0),
                doc["provenance"]["totals"]["frame_observations"].as_u64().unwrap_or(0),
                doc["provenance"]["totals"]["wiki_pages"].as_u64().unwrap_or(0),
                doc["provenance"]["totals"]["update_logs"].as_u64().unwrap_or(0),
            ),
            "confidence": "observed",
            "authority": "external_surface",
            "coverage": "watch_only+transcripts+frames+wiki+updates",
            "refs": [json_rel, md_rel],
            "data": {
                "slug": slug,
                "watch_only_verified": true,
                "games": doc["games"].as_array().map(|a| {
                    a.iter().filter_map(|g| g.get("name").and_then(Value::as_str)).collect::<Vec<_>>()
                }).unwrap_or_default(),
            }
        }),
    ) {
        if let Some(eid) = ev.pointer("/evidence/id").and_then(Value::as_str) {
            doc["evidence_id"] = json!(eid);
            let _ = write_atomic_json(&json_abs, &doc);
        }
    }

    Ok(doc)
}

/// Read an existing project watch-map by slug (or latest if `slug` is None).
pub fn get_watch_map(project_dir: &Path, slug: Option<&str>) -> Result<Value, Oc> {
    let target_slug = if let Some(raw) = slug.map(str::trim).filter(|s| !s.is_empty()) {
        sanitize_slug(raw)?
    } else {
        let latest_abs = safe_rel(project_dir, "refs/watch-maps/latest.json")?;
        let raw = std::fs::read_to_string(&latest_abs)
            .map_err(|_| err(404, "no watch-map found for this project yet"))?;
        let v: Value = serde_json::from_str(&raw)
            .map_err(|e| err(500, format!("corrupt refs/watch-maps/latest.json: {e}")))?;
        v.get("slug")
            .and_then(Value::as_str)
            .map(ToString::to_string)
            .ok_or_else(|| err(404, "latest watch-map missing slug"))?
    };
    let (json_rel, _) = watch_map_paths(&target_slug);
    let abs = safe_rel(project_dir, &json_rel)?;
    let raw = std::fs::read_to_string(&abs)
        .map_err(|_| err(404, format!("watch-map '{target_slug}' not found")))?;
    serde_json::from_str(&raw).map_err(|e| err(500, format!("corrupt watch-map '{target_slug}': {e}")))
}

/// List saved watch-maps under `<project_dir>/refs/watch-maps/`.
pub fn list_watch_maps(project_dir: &Path) -> Result<Value, Oc> {
    let dir = safe_rel(project_dir, "refs/watch-maps")?;
    if !dir.is_dir() {
        return Ok(json!({ "ok": true, "count": 0, "maps": [] }));
    }
    let mut maps: Vec<Value> = Vec::new();
    let rd = std::fs::read_dir(&dir)
        .map_err(|e| err(500, format!("read refs/watch-maps: {e}")))?;
    let mut paths: Vec<PathBuf> = rd.flatten().map(|e| e.path()).collect();
    paths.sort();
    for path in paths {
        let Some(fname) = path.file_name().and_then(|s| s.to_str()) else {
            continue;
        };
        if !fname.ends_with(".json") || fname == "latest.json" || fname.starts_with('.') {
            continue;
        }
        if let Ok(raw) = std::fs::read_to_string(&path) {
            if let Ok(doc) = serde_json::from_str::<Value>(&raw) {
                maps.push(json!({
                    "slug": doc["slug"],
                    "title": doc["title"],
                    "generated_at": doc["generated_at"],
                    "games": doc["games"].as_array().map(|a| a.len()).unwrap_or(0),
                    "json_path": doc["json_path"],
                    "markdown_path": doc["markdown_path"],
                }));
            }
        }
    }
    Ok(json!({
        "ok": true,
        "count": maps.len(),
        "maps": maps,
    }))
}

/// Agent tool entrypoint (`watch_and_map`): supports `action: "map" | "get" | "list"`.
/// Defaults to `"map"` when `games` is present, else `"list"`.
pub fn tool(project_dir: &Path, args: &Value) -> Result<Value, String> {
    let action = args
        .get("action")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| {
            if args.get("games").is_some() {
                "map"
            } else if args.get("slug").is_some() {
                "get"
            } else {
                "list"
            }
        });

    match action {
        "map" | "build" | "create" => {
            run_watch_map_in_project(project_dir, args).map_err(|oc| oc.msg)
        }
        "get" | "read" => {
            let slug = args.get("slug").and_then(Value::as_str);
            get_watch_map(project_dir, slug).map_err(|oc| oc.msg)
        }
        "list" => list_watch_maps(project_dir).map_err(|oc| oc.msg),
        other => Err(format!(
            "watch_and_map action '{other}' is not supported (use map, get, or list)"
        )),
    }
}

/// Standalone CLI runner (`openro-rs watch-map --input <in.json> [--out-json <p>] [--out-md <p>] [--out-dir <dir>]`).
pub fn cli(args: &[String]) -> Result<String, String> {
    let mut input_path: Option<PathBuf> = None;
    let mut out_json: Option<PathBuf> = None;
    let mut out_md: Option<PathBuf> = None;
    let mut out_dir: Option<PathBuf> = None;

    let mut i = 0usize;
    while i < args.len() {
        match args[i].as_str() {
            "-h" | "--help" => {
                return Ok(
                    "Usage: openro-rs watch-map --input <bundle.json> [--out-json <file.json>] [--out-md <file.md>] [--out-dir <dir>]\n\n\
                     Builds a strict watch-only 6-pillar (loop/shop/monetization/progression/retention/cadence) JSON + Markdown map\n\
                     from video transcripts, frame observations, wiki pages, update logs, and public announcements."
                        .to_string(),
                );
            }
            "--input" | "-i" => {
                let val = args.get(i + 1).ok_or("--input requires a JSON file path")?;
                input_path = Some(PathBuf::from(val));
                i += 2;
            }
            "--out-json" => {
                let val = args.get(i + 1).ok_or("--out-json requires a file path")?;
                out_json = Some(PathBuf::from(val));
                i += 2;
            }
            "--out-md" => {
                let val = args.get(i + 1).ok_or("--out-md requires a file path")?;
                out_md = Some(PathBuf::from(val));
                i += 2;
            }
            "--out-dir" => {
                let val = args.get(i + 1).ok_or("--out-dir requires a directory path")?;
                out_dir = Some(PathBuf::from(val));
                i += 2;
            }
            other => {
                return Err(format!(
                    "watch-map: unknown argument '{other}' (run with --help)"
                ));
            }
        }
    }

    let in_file = input_path.ok_or("watch-map requires --input <bundle.json>")?;
    let raw = std::fs::read_to_string(&in_file)
        .map_err(|e| format!("read '{}': {e}", in_file.display()))?;
    let input: Value = serde_json::from_str(&raw)
        .map_err(|e| format!("parse JSON '{}': {e}", in_file.display()))?;

    let mut doc = build_watch_map(&input).map_err(|oc| oc.msg)?;
    let slug = doc["slug"].as_str().unwrap_or("watch-map").to_string();
    let md = render_watch_map_markdown(&doc);

    let json_dest = out_json.or_else(|| out_dir.as_ref().map(|d| d.join(format!("{slug}.json"))));
    let md_dest = out_md.or_else(|| out_dir.as_ref().map(|d| d.join(format!("{slug}.md"))));

    if let Some(ref p) = json_dest {
        doc["json_path"] = json!(p.to_string_lossy());
    }
    if let Some(ref p) = md_dest {
        doc["markdown_path"] = json!(p.to_string_lossy());
    }
    if let Some(ref p) = json_dest {
        write_atomic_json(p, &doc).map_err(|oc| oc.msg)?;
    }
    if let Some(ref p) = md_dest {
        write_atomic_bytes(p, md.as_bytes()).map_err(|oc| oc.msg)?;
    }

    if json_dest.is_none() && md_dest.is_none() {
        return serde_json::to_string_pretty(&doc).map_err(|e| e.to_string());
    }

    Ok(json!({
        "ok": true,
        "slug": slug,
        "games": doc["games"].as_array().map(|a| a.len()).unwrap_or(0),
        "watch_only_verified": doc["provenance"]["watch_only_verified"],
        "out_json": json_dest.map(|p| p.to_string_lossy().into_owned()),
        "out_md": md_dest.map(|p| p.to_string_lossy().into_owned()),
    })
    .to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample_bundle() -> Value {
        json!({
            "slug": "pixel-idle-sample",
            "title": "Sample Pixel Idle Watch Map",
            "target_game": {
                "name": "Sample Tower Cards",
                "core_twist": "4-card pixel squad climbing a floor tower"
            },
            "games": [
                {
                    "name": "Peer Idle Alpha",
                    "creator": "StudioA",
                    "place_id": 1001,
                    "universe_id": 2001,
                    "metrics": { "playing": 50000, "visits": 10000000, "like_ratio_pct": 96.5 },
                    "sources": {
                        "video_transcripts": [
                            {
                                "video_id": "abc12345678",
                                "title": "Peer Idle Alpha Beginner Guide",
                                "url": "https://www.youtube.com/watch?v=abc12345678",
                                "channel": "GuideChannel",
                                "transcript_text": "Summon heroes with gems, build a 4 hero frontline and backline squad, turn on auto battle and auto next story, farm ore for gear and crest rolls, join a guild for weekly quests and world boss, and claim offline rewards."
                            }
                        ],
                        "frame_observations": [
                            {
                                "video_id": "abc12345678",
                                "timestamp_s": 42,
                                "screen_role": "combat_hud",
                                "hud_density": "compact_perimeter",
                                "observed_mechanics": ["2x speed toggle", "manual ultimate bar"],
                                "visual_notes": "Clean 2D pixel sprites with top wave bar and bottom ultimate buttons."
                            }
                        ],
                        "wiki_pages": [
                            {
                                "title": "Peer Idle Alpha Wiki",
                                "url": "https://example.com/wiki/peer-alpha",
                                "excerpt": "Features Infinite Mode, Boss Rush, Awakening, Pets and Auction House unlocked at level 50."
                            }
                        ],
                        "update_logs": [
                            {
                                "version": "UPD3",
                                "date": "2026-12-01",
                                "highlights": ["Weekly update adding Abyss raid and item locking"]
                            }
                        ],
                        "public_announcements": [
                            {
                                "source": "Discord",
                                "summary": "Milestone CCU code drop",
                                "codes": [
                                    { "code": "50KCCU", "reward": "200k Gems + 50k Ore", "requirement": "Level 30" }
                                ]
                            }
                        ],
                        "game_passes": [
                            { "name": "Skip Summon Animation", "price_robux": 99, "effect": "Skips routine summon animations" },
                            { "name": "2x Speed", "price_robux": 149, "effect": "2x battle speed toggle" },
                            { "name": "Bigger Bag", "price_robux": 149, "effect": "+250 gear storage" },
                            { "name": "VIP", "price_robux": 199, "effect": "VIP perks" },
                            { "name": "2x Drops", "price_robux": 399, "effect": "Doubles item drops" }
                        ]
                    }
                }
            ]
        })
    }

    #[test]
    fn builds_structured_six_pillar_map_and_markdown() {
        let doc = build_watch_map(&sample_bundle()).expect("build_watch_map succeeds");
        assert_eq!(doc["ok"], json!(true));
        assert_eq!(doc["schema"], json!(WATCH_MAP_SCHEMA));
        assert_eq!(doc["provenance"]["watch_only_verified"], json!(true));
        let g = &doc["games"][0];
        for pillar in WATCH_MAP_PILLARS {
            assert!(g["pillars"].get(pillar).is_some(), "missing pillar {pillar}");
        }
        assert_eq!(g["pillars"]["monetization"]["min_robux"], json!(99));
        assert_eq!(g["pillars"]["monetization"]["median_robux"], json!(149));
        assert_eq!(g["pillars"]["monetization"]["max_robux"], json!(399));
        assert_eq!(
            g["pillars"]["monetization"]["model"],
            json!("low_friction_convenience_99_to_399")
        );
        assert_eq!(g["pillars"]["retention"]["level_gated_code_count"], json!(1));
        assert_eq!(
            g["pillars"]["cadence"]["pattern"],
            json!("weekly_major_updates_plus_hotfixes")
        );

        let md = render_watch_map_markdown(&doc);
        assert!(md.contains("# Sample Pixel Idle Watch Map"));
        assert!(md.contains("## Benchmark Comparison Matrix"));
        assert!(md.contains("Peer Idle Alpha"));
        assert!(md.contains("`50KCCU`"));
        assert!(md.contains("Skip Summon Animation"));
    }

    #[test]
    fn vip_classification_and_word_boundaries_avoid_false_positives() {
        assert_eq!(
            classify_game_pass("VIP", "4th Guild Expedition slot + walk speed", Some(199)),
            "vip_bundle"
        );
        assert!(!corpus_has_needle("get more coins before the store closes", "ore"));
        assert!(corpus_has_needle("50,000 ore and 200k gems", "ore"));
    }

    #[test]
    fn rejects_bot_play_or_client_automation_sources() {
        let mut bad_bundle = sample_bundle();
        bad_bundle["games"][0]["sources"]["frame_observations"][0]["source"] = json!("live_player");
        let err = build_watch_map(&bad_bundle).unwrap_err();
        assert_eq!(err.status, 400);
        assert!(err.msg.contains("watch-only policy violation"));

        let mut bad_bot = sample_bundle();
        bad_bot["games"][0]["bot_played"] = json!(true);
        let err2 = build_watch_map(&bad_bot).unwrap_err();
        assert_eq!(err2.status, 400);
        assert!(err2.msg.contains("watch-only policy violation"));
    }

    #[test]
    fn rejects_game_without_any_watch_only_sources() {
        let input = json!({
            "title": "Empty",
            "games": [{ "name": "No Sources Game", "sources": {} }]
        });
        let err = build_watch_map(&input).unwrap_err();
        assert_eq!(err.status, 400);
        assert!(err.msg.contains("at least 1 watch-only source"));
    }

    #[test]
    fn project_tool_saves_json_md_latest_and_evidence() {
        let dir = std::env::var("CARGO_TARGET_DIR")
            .map(PathBuf::from)
            .unwrap_or_else(|_| std::env::temp_dir())
            .join(format!("watch-map-unit-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        std::fs::create_dir_all(&dir).unwrap();

        let res = tool(&dir, &sample_bundle()).expect("tool map succeeds");
        assert_eq!(res["slug"], json!("pixel-idle-sample"));
        assert!(dir.join("refs/watch-maps/pixel-idle-sample.json").is_file());
        assert!(dir.join("refs/watch-maps/pixel-idle-sample.md").is_file());
        assert!(dir.join("refs/watch-maps/latest.json").is_file());
        assert!(dir.join(".openro/investigation/evidence.jsonl").is_file());

        let got = tool(&dir, &json!({ "action": "get", "slug": "pixel-idle-sample" })).unwrap();
        assert_eq!(got["title"], json!("Sample Pixel Idle Watch Map"));

        let listed = tool(&dir, &json!({ "action": "list" })).unwrap();
        assert_eq!(listed["count"], json!(1));

        let _ = std::fs::remove_dir_all(&dir);
    }
}
