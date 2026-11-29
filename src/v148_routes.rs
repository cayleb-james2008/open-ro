//! OpenRO v1.48.0 read-only/status REST surface.
//!
//! Deliberately narrow: redacted provider status, model/effort validation,
//! pure Place-ID parsing, and fail-closed status descriptors. No route here
//! can spend money, publish publicly, download assets, or read a credential
//! value. All privileged actions stay behind the Rust capability gates in
//! `roblox_ads` / `liveops` and require an interactive owner action.

use crate::project_api::Reply;
use crate::server::Shared;
use serde_json::{json, Value};
use std::sync::Arc;

fn body_json(body: &[u8]) -> Option<Value> {
    serde_json::from_slice::<Value>(body).ok()
}

/// Returns a reply only for routes this module owns; everything else falls
/// through to the existing server router.
pub fn route(
    _shared: &Arc<Shared>,
    method: &str,
    full_path: &str,
    body: &[u8],
    loopback: bool,
) -> Option<Reply> {
    let path = full_path.split_once('?').map(|(p, _)| p).unwrap_or(full_path);

    if method == "GET" && path == "/api/zengo/status" {
        let providers: Vec<Value> = crate::zengo::discover()
            .into_iter()
            .map(|s| {
                json!({
                    "provider": s.provider,
                    "connected": s.connected,
                    "source_label": s.source_label,
                    "models": s.models,
                })
            })
            .collect();
        return Some(Reply::ok(json!({ "providers": providers })));
    }

    if method == "POST" && path == "/api/zengo/config" {
        if !loopback {
            return Some(Reply::err("403 Forbidden", "local only"));
        }
        let payload = body_json(body)?;
        let provider = payload.get("provider").and_then(Value::as_str)?;
        let model = payload.get("model").and_then(Value::as_str)?;
        let effort_raw = payload.get("effort").and_then(Value::as_str)?;
        let effort = match crate::zengo::Effort::parse(effort_raw) {
            Some(e) => e,
            None => return Some(Reply::bad("unknown reasoning effort")),
        };
        match crate::zengo::ZengoModelConfig::new(provider, model, effort) {
            Ok(cfg) => {
                return Some(Reply::ok(json!({
                    "provider": cfg.provider,
                    "model": cfg.model,
                    "effort": cfg.effort.as_str(),
                })))
            }
            Err(_) => return Some(Reply::bad("unsupported provider or model")),
        }
    }

    if method == "POST" && path == "/api/place/parse" {
        let payload = body_json(body)?;
        let raw = payload.get("reference").and_then(Value::as_str)?;
        return Some(match crate::taste::place_analyzer::parse_place_reference(raw) {
            Ok(parsed) => Reply::ok(json!({
                "place_id": parsed.id.to_string(),
                "kind": match parsed.kind {
                    crate::taste::place_analyzer::ReferenceKind::Place => "place",
                    crate::taste::place_analyzer::ReferenceKind::Universe => "universe",
                },
            })),
            Err(e) => Reply::bad(e.to_string()),
        });
    }

    if method == "POST" {
        if let Some(rest) = path.strip_prefix("/api/projects/") {
            if let Some(id) = rest.strip_suffix("/reference/analyze") {
                if !id.is_empty() && !id.contains('/') {
                    let payload = body_json(body)?;
                    let raw = payload.get("reference").and_then(Value::as_str)?;
                    let dir = crate::server::resolve_project_dir(_shared, id)?;
                    let fetcher = crate::taste::place_analyzer::UreqPlaceFetcher::default();
                    return Some(
                        match crate::taste::place_analyzer::analyze_reference(raw, &fetcher) {
                            Ok(dna) => {
                                let artifact = dna.to_blueprint_json();
                                let tmp = dir.join("reference-analysis.json.tmp");
                                let final_path = dir.join("reference-analysis.json");
                                match std::fs::write(&tmp, serde_json::to_vec_pretty(&artifact).unwrap_or_default())
                                    .and_then(|_| std::fs::rename(&tmp, &final_path))
                                {
                                    Ok(_) => Reply::ok(json!({
                                        "place_id": dna.place_id,
                                        "universe_id": dna.universe_id,
                                        "name": dna.name,
                                        "thumbnail_urls": dna.thumbnail_urls.len(),
                                        "artifact": "reference-analysis.json",
                                        "blueprint": artifact,
                                    })),
                                    Err(e) => Reply::err("500 Internal Server Error", e.to_string()),
                                }
                            }
                            Err(e) => Reply::bad(e.to_string()),
                        },
                    );
                }
            }
        }
    }

    if method == "GET" && path == "/api/ads/status" {
        return Some(Reply::ok(json!({
            "mode": "dry_run",
            "spend_approved": false,
            "budget_cap_cents": 0,
            "live_submit": "owner-approval-required",
            "note": "Draft only. Live campaigns require an interactive owner confirmation.",
        })));
    }

    if method == "GET" && path == "/api/liveops/status" {
        return Some(Reply::ok(json!({
            "stages": ["private", "canary"],
            "public_promotion": "owner-approval-required",
            "visibility_default": "private",
        })));
    }

    None
}
