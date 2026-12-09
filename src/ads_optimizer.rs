//! The thinking half of the ads optimiser: score each thumbnail against the whole funnel
//! (impression, click, play), say what to fix, and brief the next thumbnails. Pure
//! functions over numbers; `roblox_ads.rs` feeds them and does the pausing.
//!
//! Plays per thumbnail are not in Roblox's API, only in Ads Manager's page, so the agent
//! reads them from the owner's signed-in browser and passes them in (`ads_report`).
//! Thresholds are this product's defaults, not Roblox rules.

use serde_json::{json, Value};

/// One thumbnail's numbers over the same window.
#[derive(Clone, Debug, PartialEq)]
pub struct Row {
    pub asset_id: String,
    pub ad_id: Option<String>,
    pub spend_usd: Option<f64>,
    pub impressions: f64,
    pub clicks: Option<f64>,
    pub plays: Option<f64>,
}

/// How much evidence a "clearly worse" call needs for one kind of outcome.
#[derive(Clone, Copy)]
pub struct Evidence {
    pub min_impressions: f64,
    pub min_best_hits: f64,
    pub min_expected_hits: f64,
}

pub const CLICKS: Evidence = Evidence {
    min_impressions: 2_000.0,
    min_best_hits: 100.0,
    min_expected_hits: 60.0,
};
pub const PLAYS: Evidence = Evidence {
    min_impressions: 2_000.0,
    min_best_hits: 30.0,
    min_expected_hits: 15.0,
};
pub const WORSE_RATIO: f64 = 1.5;
pub const WORSE_Z: f64 = 2.58;
/// Roblox allows ten thumbnails in one campaign.
pub const MAX_THUMBNAILS: usize = 10;
/// Click rate the launch loop treats as passing.
const CTR_PASS_PCT: f64 = 2.5;
/// Share of clicks that should turn into plays; below it the page, not the thumbnail, leaks.
const CLICK_TO_PLAY_MIN_PCT: f64 = 40.0;

/// `(id, impressions, hits)` triples: the one clearly worst entry against the best, if any.
/// Same test for clicks and plays: a rate below best / 1.5 and a pooled two-proportion
/// z of at least 2.58, with enough views and hits on both sides.
pub fn clear_loser<'a>(rows: &[(&'a str, f64, f64)], need: Evidence) -> Option<(&'a str, &'a str)> {
    let rate = |r: &(&str, f64, f64)| r.2 / r.1;
    let best = *rows
        .iter()
        .filter(|r| r.1 > 0.0)
        .max_by(|a, b| rate(a).total_cmp(&rate(b)))?;
    if best.1 < need.min_impressions || best.2 < need.min_best_hits {
        return None;
    }
    let best_rate = rate(&best);
    rows.iter()
        .filter(|r| {
            let (_, shown, hits) = **r;
            if shown < need.min_impressions || shown * best_rate < need.min_expected_hits {
                return false;
            }
            if rate(r) * WORSE_RATIO >= best_rate {
                return false;
            }
            let pooled = (hits + best.2) / (shown + best.1);
            let error = (pooled * (1.0 - pooled) * (1.0 / shown + 1.0 / best.1)).sqrt();
            error > 0.0 && (best_rate - rate(r)) / error >= WORSE_Z
        })
        .min_by(|a, b| rate(a).total_cmp(&rate(b)))
        .map(|r| (r.0, best.0))
}

fn pct(n: f64, d: f64) -> Option<f64> {
    (d > 0.0).then(|| (n / d * 1000.0).round() / 10.0)
}

fn money(v: f64) -> f64 {
    (v * 100.0).round() / 100.0
}

/// Score every thumbnail and say what to do about the set. `live` is how many thumbnails
/// are serving now.
pub fn review(rows: &[Row], live: usize) -> Value {
    let by_plays = rows.iter().all(|r| r.plays.is_some());
    let (need, pick): (Evidence, fn(&Row) -> Option<f64>) = if by_plays {
        (PLAYS, |r| r.plays)
    } else {
        (CLICKS, |r| r.clicks)
    };
    let triples: Vec<(&str, f64, f64)> = rows
        .iter()
        .filter_map(|r| Some((r.asset_id.as_str(), r.impressions, pick(r)?)))
        .collect();
    let loser = clear_loser(&triples, need);
    let best = triples
        .iter()
        .filter(|t| t.1 >= need.min_impressions)
        .max_by(|a, b| (a.2 / a.1).total_cmp(&(b.2 / b.1)))
        .map(|t| t.0);
    let scored: Vec<Value> = rows
        .iter()
        .map(|r| {
            let verdict = match (loser, best) {
                _ if r.impressions < need.min_impressions => "too early",
                (Some((l, _)), _) if l == r.asset_id => "loser",
                (_, Some(b)) if b == r.asset_id => "leader",
                _ => "keep watching",
            };
            json!({
                "asset_id": r.asset_id,
                "ad_id": r.ad_id,
                "impressions": r.impressions,
                "clicks": r.clicks,
                "plays": r.plays,
                "click_rate_pct": r.clicks.and_then(|c| pct(c, r.impressions)),
                "plays_per_1000_impressions": r.plays.map(|p| (p / r.impressions.max(1.0) * 10_000.0).round() / 10.0),
                "click_to_play_pct": r.plays.zip(r.clicks).and_then(|(p, c)| pct(p, c)),
                "cost_per_play_usd": r.spend_usd.zip(r.plays).filter(|(_, p)| *p > 0.0).map(|(s, p)| money(s / p)),
                "verdict": verdict,
            })
        })
        .collect();

    let (shown, clicks) = rows.iter().fold((0.0, 0.0), |(i, c), r| {
        (i + r.impressions, c + r.clicks.unwrap_or(0.0))
    });
    let plays: f64 = rows.iter().filter_map(|r| r.plays).sum();
    let mut next = Vec::new();
    if let Some(ctr) = pct(clicks, shown).filter(|_| shown >= 1_000.0) {
        if ctr < CTR_PASS_PCT {
            next.push(format!("Click rate is {ctr}% across all thumbnails, under {CTR_PASS_PCT}%: the thumbnails are the weak spot, so the next move is new thumbnails, not more budget."));
        }
    }
    if by_plays && clicks >= 100.0 {
        if let Some(p) = pct(plays, clicks).filter(|p| *p < CLICK_TO_PLAY_MIN_PCT) {
            next.push(format!("Only {p}% of clicks turn into plays (under {CLICK_TO_PLAY_MIN_PCT}%): people click and bounce before the game loads. Check the thumbnail's promise against the first screen and the load time, and that the game page has a gameplay video, before buying more clicks."));
        }
    }
    if !by_plays {
        next.push("Plays per thumbnail are missing. Read the campaign's asset table in Ads Manager (date range ending 2+ days ago) and send it with ads_report; until then only click rates judge the thumbnails.".to_string());
    }
    let mut brief = Value::Null;
    if let Some((l, b)) = loser {
        next.push(format!("Thumbnail {l} is clearly behind {b}: it is paused for you when the optimiser's pause rules allow it."));
    }
    if live < MAX_THUMBNAILS
        && (loser.is_some() || live < 3)
        && rows.iter().any(|r| r.impressions >= need.min_impressions)
    {
        let room = MAX_THUMBNAILS.saturating_sub(live).min(3);
        brief = json!({
            "make": room,
            "style_anchors": best,
            "avoid_like": loser.map(|l| l.0),
            "rules": [
                "if saved_workflow is not empty, follow it for every variant; otherwise attach the leader's image and the accepted set as style anchors plus outside references from popular games; wording alone never holds a style",
                "change one thing per variant (character pose, crop, aura colour, text size) so the next read says why one wins",
                "no blood, gore or substances; edit the leader and remove only a violation, never soften the style",
                "no real franchise character or place names in text on the thumbnail",
                "run the content-safety check, then ads_upload_creative, add it to the campaign in Ads Manager, and ads_propose ResumeAd so the owner approves it"
            ],
        });
        next.push(format!("Room for {room} new thumbnail(s) in this campaign (limit {MAX_THUMBNAILS}). Brief is below."));
    }
    if next.is_empty() {
        next.push("Nothing to change yet. Keep serving and read again tomorrow.".to_string());
    }
    json!({ "metric": if by_plays { "plays" } else { "clicks" }, "thumbnails": scored, "next": next, "creative_brief": brief })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(a: &str, i: f64, c: f64, p: Option<f64>) -> Row {
        Row {
            asset_id: a.into(),
            ad_id: None,
            spend_usd: Some(10.0),
            impressions: i,
            clicks: Some(c),
            plays: p,
        }
    }

    #[test]
    fn a_clear_gap_names_the_loser_and_a_small_one_does_not() {
        let big = [("a", 10_000.0, 400.0), ("b", 10_000.0, 150.0)];
        assert_eq!(clear_loser(&big, CLICKS), Some(("b", "a")));
        let close = [("a", 10_000.0, 400.0), ("b", 10_000.0, 350.0)];
        assert_eq!(clear_loser(&close, CLICKS), None);
        let thin = [("a", 300.0, 30.0), ("b", 300.0, 3.0)];
        assert_eq!(clear_loser(&thin, CLICKS), None);
    }

    #[test]
    fn plays_judge_when_every_row_has_them_and_clicks_otherwise() {
        let with = [
            row("a", 10_000.0, 300.0, Some(120.0)),
            row("b", 10_000.0, 300.0, Some(40.0)),
        ];
        let r = review(&with, 2);
        assert_eq!(r["metric"], "plays");
        assert_eq!(r["thumbnails"][1]["verdict"], "loser");
        let without = [
            row("a", 10_000.0, 400.0, None),
            row("b", 10_000.0, 150.0, None),
        ];
        let r = review(&without, 2);
        assert_eq!(r["metric"], "clicks");
        assert!(r["next"]
            .to_string()
            .contains("Plays per thumbnail are missing"));
    }

    #[test]
    fn a_leaking_page_is_not_blamed_on_the_thumbnail() {
        let rows = [
            row("a", 10_000.0, 500.0, Some(100.0)),
            row("b", 10_000.0, 480.0, Some(95.0)),
        ];
        assert!(review(&rows, 3)["next"]
            .to_string()
            .contains("turn into plays"));
        assert!(review(&rows, 3)["next"].to_string().contains("gameplay video"));
    }

    #[test]
    fn the_brief_never_asks_past_ten_thumbnails() {
        let rows = [
            row("a", 10_000.0, 400.0, None),
            row("b", 10_000.0, 150.0, None),
        ];
        assert_eq!(review(&rows, 9)["creative_brief"]["make"], 1);
        assert!(review(&rows, 10)["creative_brief"].is_null());
    }
}
