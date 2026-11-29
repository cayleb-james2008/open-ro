//! OpenRO v1.48.0 read-only/status REST surface.
//!
//! Deliberately narrow: redacted provider status, model/effort validation,
//! pure Place-ID parsing, bounded public-CDN reference downloads and fail-closed
//! status descriptors. No route here can spend money, publish publicly, contact
//! a non-Roblox host, or read a credential value. Downloads are capped by count,
//! size and timeout, and measured locally into taste.dna.json. Other privileged
//! actions stay behind the Rust capability gates in `roblox_ads` / `liveops` and
//! require an interactive owner action.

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
            if let Some(id) = rest.strip_suffix("/git/init") {
                if !loopback {
                    return Some(Reply::err("403 Forbidden", "local only"));
                }
                if crate::taste::place_analyzer::is_safe_project_id(id) {
                    let dir = crate::server::resolve_project_dir(_shared, id)?;
                    let reply = match crate::projects::git_init(&dir) {
                        Ok(result) => Reply::ok(result.to_json()),
                        Err(e) => Reply::err("500 Internal Server Error", e),
                    };
                    return Some(reply);
                }
            }
            if let Some(id) = rest.strip_suffix("/reference/analyze") {
                if crate::taste::place_analyzer::is_safe_project_id(id) {
                    let payload = body_json(body)?;
                    let raw = payload.get("reference").and_then(Value::as_str)?;
                    let dir = crate::server::resolve_project_dir(_shared, id)?;
                    let fetcher = crate::taste::place_analyzer::UreqPlaceFetcher::default();
                    use crate::taste::place_analyzer as pa;
                    return Some(match pa::analyze_reference(raw, &fetcher) {
                        Ok(reference) => {
                            let meta = pa::PublicGameMeta {
                                name: reference.name.clone(),
                                description: reference.description.clone(),
                                genre: String::new(),
                                root_place_id: reference.place_id,
                                icon_url: reference.icon_url.clone(),
                                thumbnail_urls: reference.thumbnail_urls.clone(),
                                notes: reference.notes.clone(),
                            };
                            match pa::download_and_analyze(
                                &dir,
                                reference.place_id,
                                reference.universe_id,
                                &meta,
                                &fetcher,
                            ) {
                                Ok(analysis) => {
                                    let dna_path = crate::taste::TASTE_DNA_REL;
                                    Reply::ok(json!({
                                        "place_id": reference.place_id,
                                        "universe_id": reference.universe_id,
                                        "name": pa::brief_public(&meta.name, 120),
                                        "downloaded_images": analysis.downloaded.len(),
                                        "downloaded_bytes": analysis.downloaded.iter().map(|d| d.bytes).sum::<usize>(),
                                        "image_paths": analysis.downloaded.iter().map(|d| d.rel_path.clone()).collect::<Vec<_>>(),
                                        "taste_dna_path": dna_path,
                                        "taste_dna_written": dir.join(dna_path).is_file(),
                                        "taste_dna_hash": analysis.dna.hash(),
                                        "reference_count": analysis.dna.references.len(),
                                        "blueprint": analysis.blueprint,
                                        "notes": analysis.warnings.iter().take(12).map(|w| pa::brief_public(w, 200)).collect::<Vec<_>>(),
                                    }))
                                }
                                Err(e) => Reply::bad(e.to_string()),
                            }
                        }
                        Err(e) => Reply::bad(e.to_string()),
                    });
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
