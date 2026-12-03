//! OpenRO Live-Ops Control Plane & Real Player Telemetry (Gap #1).
//!
//! Covers:
//! - Open Cloud v2 DataStores (`standard-data-stores` and `ordered-data-stores`):
//!   list, get, optimistic-concurrency set (`confirm: true` + `expected_revision`
//!   + automatic pre-mutation backup in `.openro/liveops/ds-backups/`), delete.
//! - MessagingService live topic publish (`/cloud/v2/universes/{u}:publishMessage`,
//!   `confirm: true`).
//! - Remote Config control (`liveops/remote-config.json` <= 64 KiB, valid Luau
//!   identifier keys, deterministic `src/shared/LiveConfig.luau` codegen, optional
//!   `push_to_datastore`).
//! - Player Funnel & Economy Telemetry (`POST telemetry/ingest` appending to
//!   `.openro/liveops/telemetry.jsonl` and `GET telemetry/summary`).

use crate::opencloud::{
    bad, err, id_of, now_iso, ok_json, query_param, read_manifest, safe_rel, sha256_hex,
    universe_id, write_json_atomic, Client, Ctx, Oc, Reply, R,
};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use std::collections::{BTreeMap, BTreeSet, HashMap, HashSet};
use std::io::{BufRead, BufReader, Write};
use std::net::{IpAddr, Ipv4Addr, Ipv6Addr};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};
use std::time::{SystemTime, UNIX_EPOCH};

const MAX_REMOTE_CONFIG_BYTES: usize = 64 * 1024;
const MAX_MESSAGE_BYTES: usize = 1024;
const MAX_INGEST_BATCH: usize = 1000;
const MAX_TELEMETRY_FILE_BYTES: u64 = 16 * 1024 * 1024;
const MAX_DS_BACKUPS: usize = 50;
const DEFAULT_REMOTE_CONFIG_STORE: &str = "OpenRO_RemoteConfig";
const DEFAULT_REMOTE_CONFIG_KEY: &str = "config";
const DEFAULT_TELEMETRY_STORE: &str = "OpenRO_LiveTelemetry";
const MIN_FLUSH_INTERVAL_SECS: u64 = 60;
const MAX_FLUSH_INTERVAL_SECS: u64 = 3600;
const DEFAULT_FLUSH_INTERVAL_SECS: u64 = 60;
const MAX_SYNC_DAYS: u64 = 90;
const MAX_SYNC_PAGES: usize = 50;
const MAX_SEEN_EVENT_HASHES: usize = 5000;
const TELEMETRY_SYNC_STATE_REL: &str = ".openro/liveops/telemetry-sync-state.json";

static BACKUP_SEQ: AtomicU64 = AtomicU64::new(1);

const LUAU_HARD_KEYWORDS: &[&str] = &[
    "and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in",
    "local", "nil", "not", "or", "repeat", "return", "then", "true", "until", "while",
];

/// Route `/api/projects/:id/liveops/*` requests delegated from `opencloud::route`.
pub fn route(
    ctx: &Ctx,
    method: &str,
    root: &Path,
    tail: &[&str],
    query: &str,
    body: &Value,
) -> Option<R<Reply>> {
    match (method, tail) {
        ("GET", ["datastores"]) => Some(datastores_list(ctx, root, query).map(ok_json)),
        ("GET", ["datastores", "entry"]) => Some(datastore_entry_get(ctx, root, query).map(ok_json)),
        ("POST", ["datastores", "entry"]) => Some(datastore_entry_set(ctx, root, body).map(ok_json)),
        ("DELETE", ["datastores", "entry"]) => {
            Some(datastore_entry_delete(ctx, root, query, body).map(ok_json))
        }
        ("POST", ["messaging", "publish"]) => {
            Some(messaging_publish(ctx, root, body).map(ok_json))
        }
        ("GET", ["remote-config"]) => Some(remote_config_get(root).map(ok_json)),
        ("POST", ["remote-config"]) => Some(remote_config_set(ctx, root, body).map(ok_json)),
        ("POST", ["telemetry", "ingest"]) => Some(telemetry_ingest(root, body).map(ok_json)),
        ("POST", ["telemetry", "codegen"]) => Some(telemetry_codegen(root, body).map(ok_json)),
        ("POST", ["telemetry", "sync"]) => Some(telemetry_sync(ctx, root, body).map(ok_json)),
        ("GET", ["telemetry", "summary"]) => Some(telemetry_summary(root, query).map(ok_json)),
        ("GET", ["errors"]) => Some(liveops_errors(root, query).map(ok_json)),
        ("GET", ["analytics"]) => Some(analytics_get(ctx, root, query).map(ok_json)),
        ("GET", ["thumbnails"]) => Some(thumbnails_get(root).map(ok_json)),
        ("POST", ["thumbnails", "queue"]) => Some(thumbnails_queue(root, body).map(ok_json)),
        ("POST", ["thumbnails", "config"]) => Some(thumbnails_config(root, body).map(ok_json)),
        ("POST", ["thumbnails", "evaluate"]) => Some(thumbnails_evaluate(ctx, root, body).map(ok_json)),
        _ => None,
    }
}

// ------------------------------------------------------------------- helpers

fn percent_encode(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    for b in s.bytes() {
        if b.is_ascii_alphanumeric() || matches!(b, b'-' | b'_' | b'.' | b'~') {
            out.push(b as char);
        } else {
            out.push_str(&format!("%{b:02X}"));
        }
    }
    out
}

fn ds_kind_segment(kind: Option<&str>) -> R<(&'static str, &'static str)> {
    match kind.map(str::trim).filter(|s| !s.is_empty()).unwrap_or("standard") {
        "standard" | "standard-data-stores" => Ok(("standard", "standard-data-stores")),
        "ordered" | "ordered-data-stores" => Ok(("ordered", "ordered-data-stores")),
        other => bad(format!("Invalid DataStore kind '{other}'. Expected 'standard' or 'ordered'.")),
    }
}

fn validate_ds_token(name: &str, label: &str, max_len: usize) -> R<String> {
    let t = name.trim();
    if t.is_empty() {
        return bad(format!("{label} is required."));
    }
    if t.len() > max_len {
        return bad(format!("{label} exceeds {max_len} characters."));
    }
    if t.chars().any(|c| c.is_control()) || t.contains("..") {
        return bad(format!("{label} contains invalid characters."));
    }
    Ok(t.to_string())
}

fn validate_scope(raw: Option<&str>) -> R<String> {
    let s = raw.map(str::trim).filter(|v| !v.is_empty()).unwrap_or("global");
    validate_ds_token(s, "scope", 64)
}

fn body_opt_str<'a>(body: &'a Value, key: &str, label: &str) -> R<Option<&'a str>> {
    match body.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) => Ok(Some(s.as_str())),
        Some(_) => bad(format!("{label} must be a string.")),
    }
}

fn parse_expected_revision(body: &Value) -> R<Option<String>> {
    match body.get("expected_revision") {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) => {
            let t = s.trim();
            if t.is_empty() {
                return bad("expected_revision cannot be empty when provided.");
            }
            if t.len() > 256 || t.chars().any(|c| c.is_control()) {
                return bad("expected_revision contains invalid characters or exceeds 256 characters.");
            }
            Ok(Some(t.to_string()))
        }
        Some(_) => bad("expected_revision must be a string."),
    }
}

fn str_or_q<'a>(body: &'a Value, key: &str, query: &'a str) -> Option<String> {
    body.get(key)
        .and_then(Value::as_str)
        .map(String::from)
        .or_else(|| query_param(query, key))
}

fn last_path_segment(path: &str) -> &str {
    path.rsplit('/').next().unwrap_or(path)
}

fn extract_revision(v: &Value) -> String {
    v.get("revisionId")
        .or_else(|| v.get("etag"))
        .or_else(|| v.get("revision"))
        .and_then(Value::as_str)
        .map(str::trim)
        .unwrap_or("")
        .to_string()
}

fn extract_updated_at(v: &Value) -> Option<String> {
    v.get("revisionCreateTime")
        .or_else(|| v.get("updateTime"))
        .or_else(|| v.get("createTime"))
        .or_else(|| v.get("updated_at"))
        .and_then(Value::as_str)
        .map(String::from)
}

fn normalize_ds_entry(store: &str, scope: &str, fallback_key: Option<&str>, item: &Value) -> Value {
    let key = id_of(item, "id")
        .or_else(|| id_of(item, "key"))
        .or_else(|| {
            item.get("path")
                .and_then(Value::as_str)
                .map(|p| last_path_segment(p).to_string())
        })
        .or_else(|| fallback_key.map(String::from))
        .unwrap_or_default();
    let revision = extract_revision(item);
    let updated_at = extract_updated_at(item);
    let value = item.get("value").cloned().unwrap_or(Value::Null);
    json!({
        "store": store,
        "scope": scope,
        "key": key,
        "value": value,
        "revision": revision,
        "updated_at": updated_at,
    })
}

struct DsTarget<'a> {
    universe: &'a str,
    kind: &'a str,
    store: &'a str,
    scope: &'a str,
    key: &'a str,
}

fn parse_backup_order_key(fname: &str) -> (u128, u64) {
    let stem = fname.strip_suffix(".json").unwrap_or(fname);
    if let Some((ms_s, seq_s)) = stem.split_once('-') {
        let ms = ms_s.parse::<u128>().unwrap_or(0);
        let seq = seq_s.parse::<u64>().unwrap_or(0);
        return (ms, seq);
    }
    (0, 0)
}

fn prune_ds_backups(dir: &Path, max_keep: usize) {
    let Ok(rd) = std::fs::read_dir(dir) else {
        return;
    };
    let mut files: Vec<(u128, u64, String, PathBuf)> = Vec::new();
    for entry in rd.flatten() {
        let fname = entry.file_name().to_string_lossy().into_owned();
        if !fname.ends_with(".json") || fname.starts_with('.') {
            continue;
        }
        let path = entry.path();
        let Ok(meta) = std::fs::symlink_metadata(&path) else {
            continue;
        };
        if meta.file_type().is_symlink() || !meta.is_file() {
            continue;
        }
        let (ms, seq) = parse_backup_order_key(&fname);
        files.push((ms, seq, fname, path));
    }
    if files.len() <= max_keep {
        return;
    }
    files.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| a.1.cmp(&b.1)).then_with(|| a.2.cmp(&b.2)));
    let drop_n = files.len() - max_keep;
    for (_, _, _, path) in files.into_iter().take(drop_n) {
        let _ = std::fs::remove_file(path);
    }
}

fn write_ds_backup(
    root: &Path,
    action: &str,
    target: &DsTarget<'_>,
    expected_revision: Option<&str>,
    previous: Option<&Value>,
) -> R<String> {
    let ms = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or(0);
    let seq = BACKUP_SEQ.fetch_add(1, Ordering::Relaxed);
    let rel = format!(".openro/liveops/ds-backups/{ms}-{seq}.json");
    let path = safe_rel(root, &rel)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| Oc { status: 500, msg: format!("create backup dir: {e}") })?;
        if std::fs::symlink_metadata(parent).is_ok_and(|m| m.file_type().is_symlink()) {
            return bad("ds-backups directory cannot be a symlink.");
        }
    }
    let payload = json!({
        "ts": now_iso(),
        "action": action,
        "universe_id": target.universe,
        "kind": target.kind,
        "store": target.store,
        "scope": target.scope,
        "key": target.key,
        "expected_revision": expected_revision,
        "previous": previous.cloned().unwrap_or(Value::Null),
    });
    write_json_atomic(&path, &payload)?;
    if let Some(parent) = path.parent() {
        prune_ds_backups(parent, MAX_DS_BACKUPS);
    }
    Ok(rel)
}

fn fetch_existing_ds_entry(
    client: &Client,
    entry_path: &str,
    store: &str,
    scope: &str,
    key: &str,
) -> R<Option<(Value, String)>> {
    let (status, bytes) = client.call("GET", entry_path, None, None)?;
    if status == 404 {
        return Ok(None);
    }
    if !(200..300).contains(&status) {
        return err(502, client.upstream_msg(status, &bytes));
    }
    let raw: Value = serde_json::from_slice(&bytes)
        .map_err(|_| Oc { status: 502, msg: "Roblox answered with invalid JSON for DataStore entry.".into() })?;
    let norm = normalize_ds_entry(store, scope, Some(key), &raw);
    let rev = norm["revision"].as_str().unwrap_or("").to_string();
    Ok(Some((norm, rev)))
}

// --------------------------------------------------------------- datastores

fn datastores_list(ctx: &Ctx, root: &Path, query: &str) -> R<Value> {
    let u = universe_id(&read_manifest(root))?;
    let client = Client::new(ctx)?;
    let (kind, seg) = ds_kind_segment(query_param(query, "kind").as_deref())?;
    let store = query_param(query, "store").unwrap_or_default();
    let scope = validate_scope(query_param(query, "scope").as_deref())?;
    let prefix = query_param(query, "prefix").unwrap_or_default();
    let cursor = query_param(query, "cursor").unwrap_or_default();
    let limit = query_param(query, "limit")
        .and_then(|s| s.trim().parse::<usize>().ok())
        .unwrap_or(50)
        .clamp(1, 100);

    if store.trim().is_empty() {
        let mut path = format!("/cloud/v2/universes/{u}/{seg}?maxPageSize={limit}");
        if !cursor.trim().is_empty() {
            path.push_str(&format!("&pageToken={}", percent_encode(cursor.trim())));
        }
        if !prefix.trim().is_empty() {
            path.push_str(&format!("&prefix={}", percent_encode(prefix.trim())));
        }
        let v = client.json("GET", &path, None, None)?;
        let raw_list = v
            .get("standardDataStores")
            .or_else(|| v.get("orderedDataStores"))
            .or_else(|| v.get("stores"))
            .or_else(|| v.get("datastores"))
            .and_then(Value::as_array)
            .cloned()
            .unwrap_or_default();
        let stores: Vec<String> = raw_list
            .iter()
            .filter_map(|item| {
                item.as_str()
                    .map(String::from)
                    .or_else(|| id_of(item, "id"))
                    .or_else(|| id_of(item, "name"))
                    .or_else(|| {
                        item.get("path")
                            .and_then(Value::as_str)
                            .map(|p| last_path_segment(p).to_string())
                    })
            })
            .collect();
        let next_cursor = v.get("nextPageToken").and_then(Value::as_str).filter(|s| !s.is_empty());
        return Ok(json!({
            "ok": true,
            "kind": kind,
            "stores": stores,
            "entries": [],
            "next_cursor": next_cursor,
            "source": "opencloud",
        }));
    }

    let store_name = validate_ds_token(&store, "store", 128)?;
    let mut path = format!(
        "/cloud/v2/universes/{u}/{seg}/{}/scopes/{}/entries?maxPageSize={limit}",
        percent_encode(&store_name),
        percent_encode(&scope)
    );
    if !cursor.trim().is_empty() {
        path.push_str(&format!("&pageToken={}", percent_encode(cursor.trim())));
    }
    if !prefix.trim().is_empty() {
        path.push_str(&format!("&prefix={}", percent_encode(prefix.trim())));
    }
    let v = client.json("GET", &path, None, None)?;
    let raw_entries = v
        .get("standardDataStoreEntries")
        .or_else(|| v.get("orderedDataStoreEntries"))
        .or_else(|| v.get("entries"))
        .and_then(Value::as_array)
        .cloned()
        .unwrap_or_default();
    let entries: Vec<Value> = raw_entries
        .iter()
        .map(|item| normalize_ds_entry(&store_name, &scope, None, item))
        .filter(|e| {
            let p = prefix.trim();
            p.is_empty()
                || e["key"]
                    .as_str()
                    .is_some_and(|k| k.starts_with(p))
        })
        .collect();
    let next_cursor = v.get("nextPageToken").and_then(Value::as_str).filter(|s| !s.is_empty());
    Ok(json!({
        "ok": true,
        "kind": kind,
        "stores": [store_name],
        "entries": entries,
        "next_cursor": next_cursor,
        "source": "opencloud",
    }))
}

fn datastore_entry_get(ctx: &Ctx, root: &Path, query: &str) -> R<Value> {
    let u = universe_id(&read_manifest(root))?;
    let client = Client::new(ctx)?;
    let (kind, seg) = ds_kind_segment(query_param(query, "kind").as_deref())?;
    let store = validate_ds_token(&query_param(query, "store").unwrap_or_default(), "store", 128)?;
    let scope = validate_scope(query_param(query, "scope").as_deref())?;
    let key = validate_ds_token(&query_param(query, "key").unwrap_or_default(), "key", 256)?;
    let path = format!(
        "/cloud/v2/universes/{u}/{seg}/{}/scopes/{}/entries/{}",
        percent_encode(&store),
        percent_encode(&scope),
        percent_encode(&key)
    );
    let Some((entry, _)) = fetch_existing_ds_entry(&client, &path, &store, &scope, &key)? else {
        return err(404, format!("DataStore entry '{key}' was not found in '{store}'."));
    };
    Ok(json!({
        "ok": true,
        "kind": kind,
        "entry": entry,
        "source": "opencloud",
    }))
}

fn datastore_entry_set(ctx: &Ctx, root: &Path, body: &Value) -> R<Value> {
    if body.get("confirm").and_then(Value::as_bool) != Some(true) {
        return bad("Live DataStore writes require confirm: true.");
    }
    let u = universe_id(&read_manifest(root))?;
    let client = Client::new(ctx)?;
    let kind_raw = body_opt_str(body, "kind", "kind")?;
    let (kind, seg) = ds_kind_segment(kind_raw)?;
    let store = validate_ds_token(
        body_opt_str(body, "store", "store")?.unwrap_or(""),
        "store",
        128,
    )?;
    let scope = validate_scope(body_opt_str(body, "scope", "scope")?)?;
    let key = validate_ds_token(
        body_opt_str(body, "key", "key")?.unwrap_or(""),
        "key",
        256,
    )?;
    let value = body
        .get("value")
        .filter(|v| !v.is_null())
        .ok_or_else(|| Oc { status: 400, msg: "value is required (and cannot be null).".into() })?;
    if kind == "ordered" && value.as_i64().is_none() {
        return bad("OrderedDataStore value must be an integer.");
    }

    let expected_rev = parse_expected_revision(body)?;

    let entry_path = format!(
        "/cloud/v2/universes/{u}/{seg}/{}/scopes/{}/entries/{}",
        percent_encode(&store),
        percent_encode(&scope),
        percent_encode(&key)
    );
    let existing = fetch_existing_ds_entry(&client, &entry_path, &store, &scope, &key)?;

    match (&existing, expected_rev.as_deref()) {
        (None, Some(exp)) => {
            return err(
                409,
                format!("Optimistic concurrency conflict: entry '{key}' does not exist (expected revision '{exp}')."),
            );
        }
        (Some((_, cur_rev)), None) if !cur_rev.is_empty() => {
            return err(
                409,
                format!("Optimistic concurrency conflict: entry '{key}' exists at revision '{cur_rev}'. Provide expected_revision to overwrite."),
            );
        }
        (Some((_, cur_rev)), Some(exp)) if cur_rev != exp => {
            return err(
                409,
                format!("Optimistic concurrency conflict: expected revision '{exp}', current revision is '{cur_rev}'."),
            );
        }
        _ => {}
    }

    let backup_path = write_ds_backup(
        root,
        "set",
        &DsTarget {
            universe: &u,
            kind,
            store: &store,
            scope: &scope,
            key: &key,
        },
        expected_rev.as_deref(),
        existing.as_ref().map(|(e, _)| e),
    )?;

    let payload = json!({ "value": value }).to_string();
    let patch_path = format!("{entry_path}?allowMissing=true");
    let (status, bytes) = client.call(
        "PATCH",
        &patch_path,
        Some("application/json"),
        Some(payload.as_bytes()),
    )?;
    if status == 409 || status == 412 {
        return err(
            409,
            client.scrub("Optimistic concurrency conflict while updating DataStore entry."),
        );
    }
    client.check(status, &bytes)?;
    let updated: Value = if bytes.is_empty() {
        json!({ "value": value })
    } else {
        serde_json::from_slice(&bytes)
            .unwrap_or_else(|_| json!({ "value": value }))
    };
    let entry = normalize_ds_entry(&store, &scope, Some(&key), &updated);
    Ok(json!({
        "ok": true,
        "kind": kind,
        "entry": entry,
        "backup_path": backup_path,
        "source": "opencloud",
    }))
}

fn datastore_entry_delete(ctx: &Ctx, root: &Path, query: &str, body: &Value) -> R<Value> {
    if body.get("confirm").and_then(Value::as_bool) != Some(true) {
        return bad("Live DataStore deletes require confirm: true.");
    }
    let u = universe_id(&read_manifest(root))?;
    let client = Client::new(ctx)?;
    let _ = body_opt_str(body, "kind", "kind")?;
    let _ = body_opt_str(body, "store", "store")?;
    let _ = body_opt_str(body, "scope", "scope")?;
    let _ = body_opt_str(body, "key", "key")?;
    let (kind, seg) = ds_kind_segment(str_or_q(body, "kind", query).as_deref())?;
    let store = validate_ds_token(
        &str_or_q(body, "store", query).unwrap_or_default(),
        "store",
        128,
    )?;
    let scope = validate_scope(str_or_q(body, "scope", query).as_deref())?;
    let key = validate_ds_token(
        &str_or_q(body, "key", query).unwrap_or_default(),
        "key",
        256,
    )?;
    let expected_rev = parse_expected_revision(body)?;

    let entry_path = format!(
        "/cloud/v2/universes/{u}/{seg}/{}/scopes/{}/entries/{}",
        percent_encode(&store),
        percent_encode(&scope),
        percent_encode(&key)
    );
    let Some((prev_entry, cur_rev)) =
        fetch_existing_ds_entry(&client, &entry_path, &store, &scope, &key)?
    else {
        return err(404, format!("DataStore entry '{key}' was not found in '{store}'."));
    };
    if let Some(exp) = expected_rev.as_deref() {
        if cur_rev != exp {
            return err(
                409,
                format!("Optimistic concurrency conflict: expected revision '{exp}', current revision is '{cur_rev}'."),
            );
        }
    }

    let backup_path = write_ds_backup(
        root,
        "delete",
        &DsTarget {
            universe: &u,
            kind,
            store: &store,
            scope: &scope,
            key: &key,
        },
        expected_rev.as_deref(),
        Some(&prev_entry),
    )?;

    let (status, bytes) = client.call("DELETE", &entry_path, None, None)?;
    if status == 404 {
        return err(404, format!("DataStore entry '{key}' was not found in '{store}'."));
    }
    client.check(status, &bytes)?;
    Ok(json!({
        "ok": true,
        "deleted": true,
        "kind": kind,
        "store": store,
        "scope": scope,
        "key": key,
        "backup_path": backup_path,
        "source": "opencloud",
    }))
}

// ---------------------------------------------------------- messagingservice

fn messaging_publish(ctx: &Ctx, root: &Path, body: &Value) -> R<Value> {
    if body.get("confirm").and_then(Value::as_bool) != Some(true) {
        return bad("MessagingService broadcasts require confirm: true.");
    }
    let u = universe_id(&read_manifest(root))?;
    let client = Client::new(ctx)?;
    let topic = body
        .get("topic")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| Oc { status: 400, msg: "topic is required.".into() })?;
    if topic.len() > 80 || topic.chars().any(|c| c.is_control()) {
        return bad("topic must be 1..=80 non-control characters.");
    }
    let message_str = match body.get("message") {
        Some(Value::String(s)) => s.clone(),
        Some(v) if !v.is_null() => serde_json::to_string(v)
            .map_err(|e| Oc { status: 400, msg: format!("invalid message payload: {e}") })?,
        _ => return bad("message is required."),
    };
    if message_str.len() > MAX_MESSAGE_BYTES {
        return bad(format!(
            "MessagingService message exceeds {MAX_MESSAGE_BYTES} bytes ({} bytes).",
            message_str.len()
        ));
    }

    let payload = json!({
        "topic": topic,
        "message": message_str,
    })
    .to_string();
    let path = format!("/cloud/v2/universes/{u}:publishMessage");
    let _ = client.json("POST", &path, Some("application/json"), Some(payload.as_bytes()))?;
    Ok(json!({
        "ok": true,
        "topic": topic,
        "published": true,
        "published_at": now_iso(),
    }))
}

// ------------------------------------------------------------- remote config

pub fn is_valid_luau_identifier(key: &str) -> bool {
    if key.is_empty() || key.len() > 128 {
        return false;
    }
    let bytes = key.as_bytes();
    if !(bytes[0].is_ascii_alphabetic() || bytes[0] == b'_') {
        return false;
    }
    if !bytes[1..]
        .iter()
        .all(|b| b.is_ascii_alphanumeric() || *b == b'_')
    {
        return false;
    }
    !LUAU_HARD_KEYWORDS.contains(&key)
}

fn escape_luau_string(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '\\' => out.push_str("\\\\"),
            '"' => out.push_str("\\\""),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\x{:02X}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn json_to_luau_literal(v: &Value, indent: usize) -> String {
    match v {
        Value::Null => "nil".to_string(),
        Value::Bool(b) => if *b { "true" } else { "false" }.to_string(),
        Value::Number(n) => n.to_string(),
        Value::String(s) => escape_luau_string(s),
        Value::Array(arr) => {
            if arr.is_empty() {
                return "{}".to_string();
            }
            let pad = "\t".repeat(indent + 1);
            let close_pad = "\t".repeat(indent);
            let mut lines = Vec::with_capacity(arr.len());
            for item in arr {
                lines.push(format!("{pad}{},", json_to_luau_literal(item, indent + 1)));
            }
            format!("{{\n{}\n{close_pad}}}", lines.join("\n"))
        }
        Value::Object(obj) => {
            if obj.is_empty() {
                return "{}".to_string();
            }
            let sorted: BTreeMap<&String, &Value> = obj.iter().collect();
            let pad = "\t".repeat(indent + 1);
            let close_pad = "\t".repeat(indent);
            let mut lines = Vec::with_capacity(sorted.len());
            for (k, val) in sorted {
                if val.is_null() {
                    continue;
                }
                let key_expr = if is_valid_luau_identifier(k) {
                    k.to_string()
                } else {
                    format!("[{}]", escape_luau_string(k))
                };
                lines.push(format!(
                    "{pad}{key_expr} = {},",
                    json_to_luau_literal(val, indent + 1)
                ));
            }
            if lines.is_empty() {
                "{}".to_string()
            } else {
                format!("{{\n{}\n{close_pad}}}", lines.join("\n"))
            }
        }
    }
}

/// Deterministic `--!strict` Luau module generator for `src/shared/LiveConfig.luau`.
pub fn generate_live_config_luau(sorted: &BTreeMap<String, Value>) -> String {
    let mut defaults_obj = Map::new();
    for (k, v) in sorted {
        defaults_obj.insert(k.clone(), v.clone());
    }
    let defaults_literal = json_to_luau_literal(&Value::Object(defaults_obj), 0);
    format!(
        "--!strict
-- Generated deterministically by OpenRO Live-Ops Remote Config. Do not edit by hand.

local DataStoreService = game:GetService(\"DataStoreService\")
local MessagingService = game:GetService(\"MessagingService\")
local RunService = game:GetService(\"RunService\")

local STORE_NAME = \"OpenRO_RemoteConfig\"
local CONFIG_KEY = \"config\"
local TOPIC_NAME = \"LiveConfigUpdated\"

local DEFAULTS: {{ [string]: any }} = {defaults_literal}

local current: {{ [string]: any }} = table.clone(DEFAULTS)
local listeners: {{ (string, any) -> () }} = {{}}

local LiveConfig = {{}}
LiveConfig.DEFAULTS = DEFAULTS

local function applyPatch(patch: any)
\tif type(patch) ~= \"table\" then
\t\treturn
\tend
\tfor key, val in pairs(patch) do
\t\tif type(key) == \"string\" and current[key] ~= val then
\t\t\tcurrent[key] = val
\t\t\tfor _, cb in ipairs(listeners) do
\t\t\t\ttask.spawn(cb, key, val)
\t\t\tend
\t\tend
\tend
end

function LiveConfig.Get(key: string): any
\tlocal val = current[key]
\tif val ~= nil then
\t\treturn val
\tend
\treturn DEFAULTS[key]
end

function LiveConfig.GetAll(): {{ [string]: any }}
\treturn table.clone(current)
end

function LiveConfig.OnChanged(callback: (string, any) -> ()): () -> ()
\ttable.insert(listeners, callback)
\treturn function()
\t\tlocal idx = table.find(listeners, callback)
\t\tif idx then
\t\t\ttable.remove(listeners, idx)
\t\tend
\tend
end

function LiveConfig.Refresh(): boolean
\tif not RunService:IsServer() then
\t\treturn false
\tend
\tlocal ok, result = pcall(function()
\t\tlocal store = DataStoreService:GetDataStore(STORE_NAME)
\t\treturn store:GetAsync(CONFIG_KEY)
\tend)
\tif ok and type(result) == \"table\" then
\t\tapplyPatch(result)
\t\treturn true
\tend
\treturn false
end

function LiveConfig.StartPolling(intervalSeconds: number?)
\tlocal interval = math.max(10, intervalSeconds or 60)
\tif RunService:IsServer() then
\t\tpcall(function()
\t\t\tgame:BindToClose(function() end)
\t\tend)
\tend
\tpcall(function()
\t\tMessagingService:SubscribeAsync(TOPIC_NAME, function(msg)
\t\t\tif type(msg) == \"table\" and type(msg.Data) == \"table\" then
\t\t\t\tapplyPatch(msg.Data)
\t\t\telse
\t\t\t\tLiveConfig.Refresh()
\t\t\tend
\t\tend)
\tend)
\ttask.spawn(function()
\t\twhile true do
\t\t\tLiveConfig.Refresh()
\t\t\ttask.wait(interval)
\t\tend
\tend)
end

return LiveConfig
"
    )
}

fn validate_and_sort_remote_config(raw: &Value) -> R<(BTreeMap<String, Value>, Value, usize)> {
    let Some(obj) = raw.as_object() else {
        return bad("Remote Config must be a JSON object.");
    };
    let mut sorted = BTreeMap::new();
    for (k, v) in obj {
        if !is_valid_luau_identifier(k) {
            return bad(format!(
                "Invalid Remote Config key '{k}': keys must be valid Luau identifiers ([A-Za-z_][A-Za-z0-9_]*, non-keyword)."
            ));
        }
        sorted.insert(k.clone(), v.clone());
    }
    let mut out_map = Map::new();
    for (k, v) in &sorted {
        out_map.insert(k.clone(), v.clone());
    }
    let out_val = Value::Object(out_map);
    let compact_len = serde_json::to_string(&out_val)
        .map(|s| s.len())
        .unwrap_or(usize::MAX);
    if compact_len > MAX_REMOTE_CONFIG_BYTES {
        return bad(format!(
            "Remote Config exceeds the 64 KiB ({MAX_REMOTE_CONFIG_BYTES} bytes) cap ({compact_len} bytes)."
        ));
    }
    Ok((sorted, out_val, compact_len))
}

fn remote_config_get(root: &Path) -> R<Value> {
    let cfg_path = safe_rel(root, "liveops/remote-config.json")?;
    let luau_path = safe_rel(root, "src/shared/LiveConfig.luau")?;
    let config = if cfg_path.is_file() {
        let text = std::fs::read_to_string(&cfg_path)
            .map_err(|e| Oc { status: 500, msg: format!("read remote-config.json: {e}") })?;
        serde_json::from_str::<Value>(&text)
            .ok()
            .filter(Value::is_object)
            .unwrap_or_else(|| json!({}))
    } else {
        json!({})
    };
    let bytes = serde_json::to_string(&config).map(|s| s.len()).unwrap_or(2);
    Ok(json!({
        "ok": true,
        "config": config,
        "entries": config,
        "path": "liveops/remote-config.json",
        "luau_path": "src/shared/LiveConfig.luau",
        "luau_exists": luau_path.is_file(),
        "bytes": bytes,
    }))
}

fn remote_config_set(ctx: &Ctx, root: &Path, body: &Value) -> R<Value> {
    let raw_cfg = body
        .get("config")
        .or_else(|| body.get("entries"))
        .ok_or_else(|| Oc {
            status: 400,
            msg: "Send config: { ... } (or entries: { ... }) as a JSON object.".into(),
        })?;
    let (sorted, out_val, bytes) = validate_and_sort_remote_config(raw_cfg)?;

    let cfg_rel = "liveops/remote-config.json";
    let cfg_path = safe_rel(root, cfg_rel)?;
    if let Some(parent) = cfg_path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| Oc { status: 500, msg: format!("create liveops dir: {e}") })?;
    }
    write_json_atomic(&cfg_path, &out_val)?;

    let generate_luau = body
        .get("generate_luau")
        .or_else(|| body.get("codegen"))
        .and_then(Value::as_bool)
        .unwrap_or(true);
    let luau_rel = "src/shared/LiveConfig.luau";
    if generate_luau {
        let luau_path = safe_rel(root, luau_rel)?;
        if let Some(parent) = luau_path.parent() {
            std::fs::create_dir_all(parent)
                .map_err(|e| Oc { status: 500, msg: format!("create src/shared dir: {e}") })?;
        }
        let code = generate_live_config_luau(&sorted);
        let tmp = luau_path.with_extension("tmp-openro");
        std::fs::write(&tmp, code)
            .and_then(|_| std::fs::rename(&tmp, &luau_path))
            .map_err(|e| Oc { status: 500, msg: format!("write LiveConfig.luau: {e}") })?;
    }

    let push_ds = body
        .get("push_to_datastore")
        .and_then(Value::as_bool)
        .unwrap_or(false);
    let mut datastore_pushed = false;
    let mut backup_path: Option<String> = None;
    if push_ds {
        let u = universe_id(&read_manifest(root))?;
        let client = Client::new(ctx)?;
        let store = validate_ds_token(
            body.get("datastore")
                .or_else(|| body.get("datastore_name"))
                .and_then(Value::as_str)
                .unwrap_or(DEFAULT_REMOTE_CONFIG_STORE),
            "datastore",
            128,
        )?;
        let scope = validate_scope(body.get("scope").and_then(Value::as_str))?;
        let key = validate_ds_token(
            body.get("key")
                .or_else(|| body.get("datastore_key"))
                .and_then(Value::as_str)
                .unwrap_or(DEFAULT_REMOTE_CONFIG_KEY),
            "key",
            256,
        )?;
        let entry_path = format!(
            "/cloud/v2/universes/{u}/standard-data-stores/{}/scopes/{}/entries/{}",
            percent_encode(&store),
            percent_encode(&scope),
            percent_encode(&key)
        );
        let existing = fetch_existing_ds_entry(&client, &entry_path, &store, &scope, &key)?;
        backup_path = Some(write_ds_backup(
            root,
            "remote_config_push",
            &DsTarget {
                universe: &u,
                kind: "standard",
                store: &store,
                scope: &scope,
                key: &key,
            },
            None,
            existing.as_ref().map(|(e, _)| e),
        )?);
        let payload = json!({ "value": out_val }).to_string();
        let _ = client.json(
            "PATCH",
            &format!("{entry_path}?allowMissing=true"),
            Some("application/json"),
            Some(payload.as_bytes()),
        )?;
        datastore_pushed = true;
    }

    Ok(json!({
        "ok": true,
        "config": out_val,
        "entries": out_val,
        "path": cfg_rel,
        "luau_path": luau_rel,
        "luau_written": generate_luau,
        "datastore_pushed": datastore_pushed,
        "backup_path": backup_path,
        "bytes": bytes,
    }))
}

// ----------------------------------------------------------------- telemetry

fn telemetry_max_bytes() -> u64 {
    std::env::var("OPENRO_TELEMETRY_MAX_BYTES")
        .ok()
        .and_then(|s| s.trim().parse::<u64>().ok())
        .map(|n| n.clamp(512, MAX_TELEMETRY_FILE_BYTES))
        .unwrap_or(MAX_TELEMETRY_FILE_BYTES)
}

fn telemetry_path(root: &Path) -> R<PathBuf> {
    safe_rel(root, ".openro/liveops/telemetry.jsonl")
}

fn telemetry_sync_state_path(root: &Path) -> R<PathBuf> {
    safe_rel(root, TELEMETRY_SYNC_STATE_REL)
}

fn write_text_atomic(path: &Path, content: &str) -> R<()> {
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| Oc { status: 500, msg: format!("create parent dir: {e}") })?;
        if std::fs::symlink_metadata(parent).is_ok_and(|m| m.file_type().is_symlink()) {
            return bad("Target parent directory cannot be a symlink.");
        }
    }
    if std::fs::symlink_metadata(path).is_ok_and(|m| m.file_type().is_symlink()) {
        return bad("Target file cannot be a symlink.");
    }
    static LIVEOPS_TMP_SEQ: AtomicU64 = AtomicU64::new(1);
    let seq = LIVEOPS_TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("liveops");
    let tmp = path.with_file_name(format!(".{fname}.openro-tmp.{}.{seq}", std::process::id()));
    {
        let mut f = std::fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&tmp)
            .map_err(|e| Oc { status: 500, msg: format!("write {}: {e}", path.display()) })?;
        if let Err(e) = f.write_all(content.as_bytes()).and_then(|_| f.flush()) {
            let _ = std::fs::remove_file(&tmp);
            return Err(Oc { status: 500, msg: format!("write {}: {e}", path.display()) });
        }
    }
    if let Err(e) = std::fs::rename(&tmp, path) {
        let _ = std::fs::remove_file(&tmp);
        return Err(Oc { status: 500, msg: format!("write {}: {e}", path.display()) });
    }
    Ok(())
}

fn normalize_user_id(v: Option<&Value>) -> R<String> {
    match v {
        Some(Value::String(s)) => {
            let t = s.trim();
            if t.is_empty() || t.len() > 128 || t.chars().any(|c| c.is_control()) {
                return bad("Each telemetry event requires a valid non-empty user_id.");
            }
            Ok(t.to_string())
        }
        Some(Value::Number(n)) => Ok(n.to_string()),
        _ => bad("Each telemetry event requires a non-empty user_id."),
    }
}

fn normalize_optional_user_id(v: Option<&Value>, allow_server_default: bool) -> R<String> {
    match v {
        None | Some(Value::Null) if allow_server_default => Ok("server".to_string()),
        _ => normalize_user_id(v),
    }
}

fn opt_clean_str(obj: &Map<String, Value>, key: &str, max_len: usize) -> R<Option<String>> {
    match obj.get(key) {
        None | Some(Value::Null) => Ok(None),
        Some(Value::String(s)) => {
            let t = s.trim();
            if t.is_empty() {
                return Ok(None);
            }
            if t.chars().any(|c| c.is_control()) {
                return bad(format!("{key} contains invalid control characters."));
            }
            Ok(Some(t.chars().take(max_len).collect()))
        }
        Some(_) => bad(format!("{key} must be a string.")),
    }
}

fn opt_clean_version(obj: &Map<String, Value>) -> R<Option<u64>> {
    match obj
        .get("version_number")
        .or_else(|| obj.get("place_version"))
        .or_else(|| obj.get("version"))
    {
        None | Some(Value::Null) => Ok(None),
        Some(Value::Number(n)) => {
            if let Some(u) = n.as_u64() {
                Ok(Some(u))
            } else {
                bad("version_number must be a non-negative integer.")
            }
        }
        Some(Value::String(s)) => {
            let t = s.trim();
            if t.is_empty() {
                return Ok(None);
            }
            t.parse::<u64>()
                .map(Some)
                .map_err(|_| Oc { status: 400, msg: "version_number must be a non-negative integer.".into() })
        }
        Some(_) => bad("version_number must be a non-negative integer."),
    }
}

fn normalize_ts(v: Option<&Value>) -> String {
    match v {
        Some(Value::String(s)) if !s.trim().is_empty() && !s.chars().any(|c| c.is_control()) => {
            s.trim().to_string()
        }
        Some(Value::Number(n)) => n.to_string(),
        _ => now_iso(),
    }
}

fn normalize_telemetry_event(
    obj: &Map<String, Value>,
    default_source: &str,
    force_source: Option<&str>,
    idx_label: Option<usize>,
) -> R<Value> {
    let prefix = idx_label
        .map(|i| format!("events[{i}]."))
        .unwrap_or_default();
    let error_msg = opt_clean_str(obj, "error", 512)?
        .or_else(|| opt_clean_str(obj, "error_message", 512).ok().flatten())
        .or_else(|| {
            if obj.get("kind").and_then(Value::as_str).is_some_and(|k| k.eq_ignore_ascii_case("error")) {
                opt_clean_str(obj, "message", 512).ok().flatten()
            } else {
                None
            }
        });
    let raw_kind = obj
        .get("kind")
        .and_then(Value::as_str)
        .map(|s| s.trim().to_ascii_lowercase())
        .unwrap_or_else(|| {
            if error_msg.is_some() {
                "error".to_string()
            } else {
                String::new()
            }
        });
    if !matches!(
        raw_kind.as_str(),
        "onboarding" | "funnel" | "economy" | "custom" | "error" | "session_end"
    ) {
        return bad(format!(
            "{prefix}kind must be one of: onboarding, funnel, economy, custom, error, session_end."
        ));
    }
    let user_id = normalize_optional_user_id(obj.get("user_id"), raw_kind == "error")?;
    let step = opt_clean_str(obj, "step", 128)?;
    let zone = opt_clean_str(obj, "zone", 64)?;
    let tutorial_step = opt_clean_str(obj, "tutorial_step", 64)?;
    let session_secs = match obj.get("session_secs") {
        None | Some(Value::Null) => None,
        Some(v) => match v.as_f64() {
            Some(n) if n.is_finite() && n >= 0.0 => Some(n),
            _ => return bad(format!("{prefix}session_secs must be a non-negative finite number.")),
        },
    };
    let first_session = obj.get("first_session").and_then(Value::as_bool);
    let currency = opt_clean_str(obj, "currency", 64)?;
    let amount = match obj.get("amount") {
        None | Some(Value::Null) => None,
        Some(v) => match v.as_f64() {
            Some(n) if n.is_finite() => Some(n),
            _ => return bad(format!("{prefix}amount must be a finite number.")),
        },
    };
    let flow_type = opt_clean_str(obj, "flow_type", 64)?.map(|s| s.to_ascii_lowercase());
    let transaction_type = opt_clean_str(obj, "transaction_type", 128)?;
    let item_sku = opt_clean_str(obj, "item_sku", 128)?;
    let script_path = opt_clean_str(obj, "script_path", 512)?
        .or_else(|| opt_clean_str(obj, "script", 512).ok().flatten());
    let version_number = opt_clean_version(obj)?;
    let source = if let Some(forced) = force_source {
        forced.to_string()
    } else {
        match opt_clean_str(obj, "source", 64)? {
            None => default_source.to_string(),
            Some(s) => {
                let low = s.to_ascii_lowercase();
                if !matches!(low.as_str(), "sandbox" | "live_opencloud") {
                    return bad(format!("{prefix}source must be 'sandbox' or 'live_opencloud'."));
                }
                low
            }
        }
    };
    let ts = normalize_ts(obj.get("ts").or_else(|| obj.get("timestamp")));

    let mut out = Map::new();
    out.insert("kind".to_string(), json!(raw_kind));
    out.insert("user_id".to_string(), json!(user_id));
    if let Some(s) = step {
        out.insert("step".to_string(), json!(s));
    }
    if let Some(z) = zone {
        out.insert("zone".to_string(), json!(z));
    }
    if let Some(ts_step) = tutorial_step {
        out.insert("tutorial_step".to_string(), json!(ts_step));
    }
    if let Some(ss) = session_secs {
        out.insert("session_secs".to_string(), json!(ss));
    }
    if let Some(fs_flag) = first_session {
        out.insert("first_session".to_string(), json!(fs_flag));
    }
    if let Some(c) = currency {
        out.insert("currency".to_string(), json!(c));
    }
    if let Some(a) = amount {
        out.insert("amount".to_string(), json!(a));
    }
    if let Some(ft) = flow_type {
        out.insert("flow_type".to_string(), json!(ft));
    }
    if let Some(tt) = transaction_type {
        out.insert("transaction_type".to_string(), json!(tt));
    }
    if let Some(sku) = item_sku {
        out.insert("item_sku".to_string(), json!(sku));
    }
    if let Some(err_s) = error_msg {
        out.insert("error".to_string(), json!(err_s));
    }
    if let Some(sp) = script_path {
        out.insert("script_path".to_string(), json!(sp));
    }
    if let Some(ver) = version_number {
        out.insert("version_number".to_string(), json!(ver));
    }
    out.insert("source".to_string(), json!(source));
    out.insert("ts".to_string(), json!(ts));
    Ok(Value::Object(out))
}

fn append_telemetry_events(root: &Path, items: &[Value]) -> R<usize> {
    let path = telemetry_path(root)?;
    if items.is_empty() {
        return Ok(count_telemetry_lines(&path));
    }
    let mut serialized_lines = Vec::with_capacity(items.len());
    let mut incoming_bytes: u64 = 0;
    for item in items {
        let line = serde_json::to_string(item)
            .map_err(|e| Oc { status: 500, msg: format!("serialize telemetry event: {e}") })?;
        incoming_bytes = incoming_bytes.saturating_add(line.len() as u64 + 1);
        serialized_lines.push(line);
    }

    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| Oc { status: 500, msg: format!("create telemetry dir: {e}") })?;
        if std::fs::symlink_metadata(parent).is_ok_and(|m| m.file_type().is_symlink()) {
            return bad(".openro/liveops cannot be a symlink.");
        }
    }
    rotate_telemetry_if_needed(&path, incoming_bytes, telemetry_max_bytes())?;
    let mut file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&path)
        .map_err(|e| Oc { status: 500, msg: format!("open telemetry.jsonl: {e}") })?;
    for line in &serialized_lines {
        writeln!(file, "{line}")
            .map_err(|e| Oc { status: 500, msg: format!("write telemetry.jsonl: {e}") })?;
    }
    file.flush()
        .map_err(|e| Oc { status: 500, msg: format!("flush telemetry.jsonl: {e}") })?;
    Ok(count_telemetry_lines(&path))
}

fn rotate_telemetry_if_needed(path: &Path, incoming_bytes: u64, max_bytes: u64) -> R<()> {
    let Ok(meta) = std::fs::symlink_metadata(path) else {
        return Ok(());
    };
    if meta.file_type().is_symlink() {
        return bad("telemetry.jsonl cannot be a symlink.");
    }
    if meta.len().saturating_add(incoming_bytes) <= max_bytes {
        return Ok(());
    }
    let archive = path.with_file_name("telemetry.jsonl.1");
    if let Ok(arch_meta) = std::fs::symlink_metadata(&archive) {
        if arch_meta.file_type().is_symlink() {
            return bad("telemetry.jsonl.1 cannot be a symlink.");
        }
        let _ = std::fs::remove_file(&archive);
    }
    std::fs::rename(path, &archive)
        .map_err(|e| Oc { status: 500, msg: format!("rotate telemetry.jsonl: {e}") })?;
    Ok(())
}

fn telemetry_ingest(root: &Path, body: &Value) -> R<Value> {
    let Some(events) = body.get("events").and_then(Value::as_array) else {
        return bad("Send events: [...] as a JSON array.");
    };
    if events.is_empty() {
        return bad("events array cannot be empty.");
    }
    if events.len() > MAX_INGEST_BATCH {
        return bad(format!("events batch exceeds max {MAX_INGEST_BATCH} entries."));
    }

    let mut normalized = Vec::with_capacity(events.len());
    for (idx, ev) in events.iter().enumerate() {
        let Some(obj) = ev.as_object() else {
            return bad(format!("events[{idx}] must be an object."));
        };
        normalized.push(normalize_telemetry_event(obj, "sandbox", None, Some(idx))?);
    }

    let total_events = append_telemetry_events(root, &normalized)?;
    Ok(json!({
        "ok": true,
        "ingested": normalized.len(),
        "total_events": total_events,
    }))
}

// ------------------------------------------------ telemetry codegen & SSRF

fn is_forbidden_ip(ip: IpAddr) -> bool {
    match ip {
        IpAddr::V4(v4) => {
            let o = v4.octets();
            v4.is_loopback()
                || v4.is_private()
                || v4.is_link_local()
                || v4.is_broadcast()
                || v4.is_multicast()
                || v4.is_unspecified()
                || (o[0] == 100 && (64..=127).contains(&o[1]))
                || o[0] == 0
                || (o[0] == 192 && o[1] == 0 && o[2] == 0)
                || (o[0] == 192 && o[1] == 0 && o[2] == 2)
                || (o[0] == 198 && (18..=19).contains(&o[1]))
                || (o[0] == 198 && o[1] == 51 && o[2] == 100)
                || (o[0] == 203 && o[1] == 0 && o[2] == 113)
                || o[0] >= 240
        }
        IpAddr::V6(v6) => {
            let s = v6.segments();
            let seg0 = s[0];
            // Also block deprecated IPv4-compatible `::w.x.y.z` addresses (`s[0..6] == 0`)
            let ipv4_compat_forbidden = s[..6] == [0, 0, 0, 0, 0, 0]
                && (s[6] != 0 || s[7] > 1)
                && is_forbidden_ip(IpAddr::V4(Ipv4Addr::new(
                    (s[6] >> 8) as u8,
                    (s[6] & 0xff) as u8,
                    (s[7] >> 8) as u8,
                    (s[7] & 0xff) as u8,
                )));
            v6.is_loopback()
                || v6.is_multicast()
                || v6.is_unspecified()
                || (seg0 & 0xfe00) == 0xfc00
                || (seg0 & 0xffc0) == 0xfe80
                || (seg0 & 0xffc0) == 0xfec0
                || (seg0 == 0x0064 && s[1] == 0xff9b && (s[2] <= 1 || (s[2] == 0 && s[3] == 0)))
                || (s[0] == 0x0100 && s[1] == 0 && s[2] == 0 && s[3] == 0)
                || (s[0] == 0x2001 && s[1] == 0x0db8)
                || ipv4_compat_forbidden
                || v6.to_ipv4_mapped().is_some_and(|v4| is_forbidden_ip(IpAddr::V4(v4)))
        }
    }
}

fn pct_decode_ascii_lossy(s: &str) -> String {
    let b = s.as_bytes();
    let mut out = Vec::with_capacity(b.len());
    let mut i = 0;
    while i < b.len() {
        if b[i] == b'%' && i + 2 < b.len() {
            if let (Some(hi), Some(lo)) = (
                (b[i + 1] as char).to_digit(16),
                (b[i + 2] as char).to_digit(16),
            ) {
                out.push(((hi << 4) | lo) as u8);
                i += 3;
                continue;
            }
        }
        out.push(b[i]);
        i += 1;
    }
    String::from_utf8_lossy(&out).into_owned()
}

/// Validate an HTTPS-only external webhook relay URL against SSRF and secret leakage.
pub fn validate_https_relay_url(raw: &str) -> R<String> {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return bad("relay_url is required for webhook_relay mode.");
    }
    if trimmed.len() > 2048 {
        return bad("relay_url exceeds 2048 characters.");
    }
    if trimmed
        .chars()
        .any(|c| c.is_control() || c.is_whitespace() || matches!(c, '"' | '\\' | '<' | '>'))
    {
        return bad("relay_url contains invalid characters.");
    }
    let rest = trimmed
        .strip_prefix("https://")
        .ok_or_else(|| Oc { status: 400, msg: "relay_url must use https:// (plaintext http and non-HTTPS schemes are rejected).".into() })?;

    let (authority, tail) = match rest.find(['/', '?', '#']) {
        Some(idx) => (&rest[..idx], &rest[idx..]),
        None => (rest, ""),
    };
    if authority.is_empty() {
        return bad("relay_url must include a host.");
    }
    if authority.contains('@') {
        return bad("relay_url must not contain embedded credentials (@).");
    }

    let is_bracketed = authority.starts_with('[');
    let (host, port_opt) = if let Some(after_open) = authority.strip_prefix('[') {
        let Some(close_idx) = after_open.find(']') else {
            return bad("relay_url has an unclosed IPv6 host literal.");
        };
        let ip_str = &after_open[..close_idx];
        let rem = &after_open[close_idx + 1..];
        let port = if rem.is_empty() {
            None
        } else if let Some(p_str) = rem.strip_prefix(':') {
            Some(p_str)
        } else {
            return bad("relay_url has an invalid IPv6 authority.");
        };
        (ip_str, port)
    } else if let Some((h, p)) = authority.rsplit_once(':') {
        if h.contains(':') {
            return bad("relay_url IPv6 literals must be enclosed in brackets.");
        }
        (h, Some(p))
    } else {
        (authority, None)
    };

    if host.is_empty() {
        return bad("relay_url must include a non-empty host.");
    }
    if let Some(p_str) = port_opt {
        let port: u16 = p_str
            .parse()
            .map_err(|_| Oc { status: 400, msg: "relay_url has an invalid port.".into() })?;
        if port == 0 {
            return bad("relay_url port cannot be 0.");
        }
    }

    let lower_host = host.trim_end_matches('.').to_ascii_lowercase();
    if lower_host.is_empty()
        || lower_host == "localhost"
        || lower_host.ends_with(".localhost")
        || lower_host.ends_with(".local")
        || lower_host.ends_with(".localdomain")
        || lower_host.ends_with(".internal")
        || lower_host.ends_with(".arpa")
    {
        return bad("relay_url cannot target localhost or internal network hosts (SSRF blocked).");
    }

    if is_bracketed {
        let v6 = host
            .parse::<Ipv6Addr>()
            .map_err(|_| Oc { status: 400, msg: "relay_url has an invalid IPv6 host literal.".into() })?;
        if is_forbidden_ip(IpAddr::V6(v6)) {
            return bad("relay_url cannot target loopback, private, link-local, or reserved IP addresses (SSRF blocked).");
        }
    } else if let Ok(ip) = host.parse::<IpAddr>().or_else(|_| lower_host.parse::<IpAddr>()) {
        if is_forbidden_ip(ip) {
            return bad("relay_url cannot target loopback, private, link-local, or reserved IP addresses (SSRF blocked).");
        }
    } else {
        if lower_host.len() > 253 || !lower_host.contains('.') {
            return bad("relay_url host must be a fully-qualified public domain name.");
        }
        if !lower_host
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-'))
        {
            return bad("relay_url host contains invalid domain characters.");
        }
        let labels: Vec<&str> = lower_host.split('.').collect();
        if labels.iter().any(|l| {
            l.is_empty() || l.len() > 63 || l.starts_with('-') || l.ends_with('-')
        }) {
            return bad("relay_url host contains malformed domain labels.");
        }
        let tld = labels.last().copied().unwrap_or("");
        // Require a real alphabetic TLD (blocks octal/hex/shorthand IPv4 SSRF like 0177.0.0.1, 0x7f.1, 127.1).
        if tld.len() < 2
            || !tld.bytes().any(|b| b.is_ascii_alphabetic())
            || tld.bytes().all(|b| b.is_ascii_digit())
            || (tld.starts_with("0x") && tld[2..].bytes().all(|b| b.is_ascii_hexdigit()))
        {
            return bad("relay_url host must use a valid public DNS domain name.");
        }
    }

    if let Some(q_idx) = tail.find('?') {
        let query = tail[q_idx + 1..].split('#').next().unwrap_or("");
        for pair in query.split('&') {
            let raw_key = pair.split('=').next().unwrap_or("");
            let key = pct_decode_ascii_lossy(raw_key).to_ascii_lowercase();
            if matches!(
                key.as_str(),
                "token"
                    | "api_key"
                    | "apikey"
                    | "secret"
                    | "password"
                    | "x-api-key"
                    | "key"
                    | "access_token"
                    | "auth"
            ) {
                return bad("relay_url must not embed secrets or API keys in query parameters.");
            }
        }
    }

    Ok(trimmed.to_string())
}

/// Deterministic `--!strict` Luau telemetry collector module (`src/shared/LiveTelemetry.luau`).
pub fn generate_live_telemetry_luau() -> String {
    "--!strict
-- Generated deterministically by OpenRO Live-Ops Telemetry Codegen. Do not edit by hand.

local Players = game:GetService(\"Players\")
local RunService = game:GetService(\"RunService\")

export type TelemetryEvent = {
	kind: string,
	user_id: string,
	step: string?,
	zone: string?,
	tutorial_step: string?,
	session_secs: number?,
	first_session: boolean?,
	currency: string?,
	amount: number?,
	flow_type: string?,
	item_sku: string?,
	error: string?,
	script_path: string?,
	version_number: number?,
	ts: string,
}

local MAX_RING_BUFFER = 200
local buffer: { TelemetryEvent } = {}
local droppedCount = 0
local errorHooked = false
local sessionHooked = false
local playerJoinAt: { [number]: number } = {}
local playerZone: { [number]: string } = {}
local playerTutorialStep: { [number]: string } = {}
local playerReturning: { [number]: boolean } = {}

local LiveTelemetry = {}
LiveTelemetry.MAX_BUFFER_SIZE = MAX_RING_BUFFER

local function nowIso(): string
	local ok, iso = pcall(function()
		return DateTime.now():ToIsoDate()
	end)
	if ok and type(iso) == \"string\" then
		return iso
	end
	return tostring(os.time())
end

local function playerId(player: Player?): string
	if player ~= nil and typeof(player) == \"Instance\" and player:IsA(\"Player\") then
		return tostring(player.UserId)
	end
	return \"server\"
end

local function pushEvent(ev: TelemetryEvent)
	if #buffer >= MAX_RING_BUFFER then
		table.remove(buffer, 1)
		droppedCount += 1
	end
	table.insert(buffer, ev)
end

function LiveTelemetry.LogOnboarding(player: Player?, step: string)
	if type(step) ~= \"string\" or #step == 0 then
		return
	end
	pushEvent({
		kind = \"onboarding\",
		user_id = playerId(player),
		step = string.sub(step, 1, 128),
		ts = nowIso(),
	})
end

function LiveTelemetry.LogFunnel(player: Player?, step: string)
	if type(step) ~= \"string\" or #step == 0 then
		return
	end
	pushEvent({
		kind = \"funnel\",
		user_id = playerId(player),
		step = string.sub(step, 1, 128),
		ts = nowIso(),
	})
end

function LiveTelemetry.LogEconomy(
	player: Player?,
	currency: string,
	amount: number,
	flowType: string?,
	itemSku: string?
)
	if type(currency) ~= \"string\" or #currency == 0 or type(amount) ~= \"number\" then
		return
	end
	local sku = if type(itemSku) == \"string\" then string.sub(itemSku, 1, 128) else nil
	pushEvent({
		kind = \"economy\",
		user_id = playerId(player),
		currency = string.sub(currency, 1, 64),
		amount = amount,
		flow_type = if type(flowType) == \"string\" then string.lower(string.sub(flowType, 1, 32)) else \"sink\",
		item_sku = sku,
		step = sku,
		ts = nowIso(),
	})
end

function LiveTelemetry.LogCustom(player: Player?, step: string)
	if type(step) ~= \"string\" or #step == 0 then
		return
	end
	pushEvent({
		kind = \"custom\",
		user_id = playerId(player),
		step = string.sub(step, 1, 128),
		ts = nowIso(),
	})
end

local function currentPlaceVersion(): number
	local ok, ver = pcall(function()
		return (game :: any).PlaceVersion
	end)
	if ok and type(ver) == \"number\" then
		return ver
	end
	return 0
end

function LiveTelemetry.LogError(scriptPath: string?, message: string, versionNumber: number?)
	if type(message) ~= \"string\" or #message == 0 then
		return
	end
	pushEvent({
		kind = \"error\",
		user_id = \"server\",
		error = string.sub(message, 1, 512),
		script_path = if type(scriptPath) == \"string\" and #scriptPath > 0
			then string.sub(scriptPath, 1, 256)
			else nil,
		version_number = if type(versionNumber) == \"number\" then versionNumber else currentPlaceVersion(),
		ts = nowIso(),
	})
end

function LiveTelemetry.HookScriptErrors()
	if errorHooked or not RunService:IsServer() then
		return
	end
	errorHooked = true
	pcall(function()
		local ScriptContext = game:GetService(\"ScriptContext\")
		ScriptContext.Error:Connect(function(message: string, _trace: string, scriptInstance: Instance?)
			local path = if scriptInstance ~= nil then scriptInstance:GetFullName() else nil
			LiveTelemetry.LogError(path, message, currentPlaceVersion())
		end)
	end)
end

function LiveTelemetry.SetPlayerZone(player: Player, zone: string)
	if typeof(player) == \"Instance\" and player:IsA(\"Player\") and type(zone) == \"string\" and #zone > 0 then
		playerZone[player.UserId] = string.sub(zone, 1, 64)
	end
end

function LiveTelemetry.SetTutorialStep(player: Player, step: string)
	if typeof(player) == \"Instance\" and player:IsA(\"Player\") and type(step) == \"string\" and #step > 0 then
		playerTutorialStep[player.UserId] = string.sub(step, 1, 64)
	end
end

function LiveTelemetry.MarkReturningPlayer(player: Player)
	if typeof(player) == \"Instance\" and player:IsA(\"Player\") then
		playerReturning[player.UserId] = true
	end
end

function LiveTelemetry.HookSessionDropoff()
	if sessionHooked or not RunService:IsServer() then
		return
	end
	sessionHooked = true
	for _, p in ipairs(Players:GetPlayers()) do
		playerJoinAt[p.UserId] = os.clock()
		if playerZone[p.UserId] == nil then
			playerZone[p.UserId] = \"Just spawned\"
		end
	end
	Players.PlayerAdded:Connect(function(player: Player)
		playerJoinAt[player.UserId] = os.clock()
		if playerZone[player.UserId] == nil then
			playerZone[player.UserId] = \"Just spawned\"
		end
	end)
	Players.PlayerRemoving:Connect(function(player: Player)
		local uid = player.UserId
		local joined = playerJoinAt[uid]
		local elapsed = if joined ~= nil then math.max(0, os.clock() - joined) else 0
		local zone = playerZone[uid] or \"Just spawned\"
		local tutStep = playerTutorialStep[uid] or \"step: spawn\"
		local isFirst = playerReturning[uid] ~= true
		pushEvent({
			kind = \"session_end\",
			user_id = tostring(uid),
			zone = zone,
			tutorial_step = tutStep,
			session_secs = math.floor(elapsed * 10 + 0.5) / 10,
			first_session = isFirst,
			ts = nowIso(),
		})
		playerJoinAt[uid] = nil
		playerZone[uid] = nil
		playerTutorialStep[uid] = nil
		playerReturning[uid] = nil
	end)
end

function LiveTelemetry.PeekCount(): number
	return #buffer
end

function LiveTelemetry.DroppedCount(): number
	return droppedCount
end

function LiveTelemetry.Drain(): { TelemetryEvent }
	if #buffer == 0 then
		return {}
	end
	local drained = table.clone(buffer)
	table.clear(buffer)
	return drained
end

return LiveTelemetry
"
    .to_string()
}

/// Deterministic `--!strict` Luau server flush loop (`src/server/LiveTelemetryFlush.server.luau`).
pub fn generate_live_telemetry_flush_luau(
    mode: &str,
    store_name: &str,
    flush_interval_secs: u64,
    relay_url: Option<&str>,
) -> String {
    let interval = flush_interval_secs.clamp(MIN_FLUSH_INTERVAL_SECS, MAX_FLUSH_INTERVAL_SECS);
    if mode == "webhook_relay" {
        let relay_lit = escape_luau_string(relay_url.unwrap_or(""));
        return format!(
            "--!strict
-- Generated deterministically by OpenRO Live-Ops Telemetry Codegen. Do not edit by hand.
-- Mode: webhook_relay (HTTPS-only endpoint; zero hardcoded secrets)

local HttpService = game:GetService(\"HttpService\")
local ReplicatedStorage = game:GetService(\"ReplicatedStorage\")
local RunService = game:GetService(\"RunService\")

local RELAY_URL = {relay_lit}
local FLUSH_INTERVAL_SECS = {interval}

local sharedFolder = (ReplicatedStorage :: any):FindFirstChild(\"Shared\")
local telemetryModule = if sharedFolder ~= nil
	then sharedFolder:FindFirstChild(\"LiveTelemetry\")
	else (ReplicatedStorage :: any):FindFirstChild(\"LiveTelemetry\")
if telemetryModule == nil or not telemetryModule:IsA(\"ModuleScript\") then
	return
end

local LiveTelemetry = require(telemetryModule) :: any
LiveTelemetry.HookScriptErrors()
LiveTelemetry.HookSessionDropoff()

local flushing = false

local function currentBucketKey(): string
	local ok, utc = pcall(function()
		return os.date(\"!*t\")
	end)
	if ok and type(utc) == \"table\" and utc.year ~= nil then
		return string.format(\"bucket:%04d-%02d-%02d:%02d\", utc.year, utc.month, utc.day, utc.hour)
	end
	local iso = DateTime.now():ToIsoDate()
	return string.format(\"bucket:%s:%s\", string.sub(iso, 1, 10), string.sub(iso, 12, 13))
end

local function flushPending(): boolean
	if flushing or not RunService:IsServer() then
		return false
	end
	local batch = LiveTelemetry.Drain()
	if #batch == 0 then
		return true
	end
	flushing = true
	local bucketKey = currentBucketKey()
	local ok, errMsg = pcall(function()
		local body = HttpService:JSONEncode({{
			bucket = bucketKey,
			events = batch,
			sent_at = DateTime.now():ToIsoDate(),
		}})
		HttpService:RequestAsync({{
			Url = RELAY_URL,
			Method = \"POST\",
			Headers = {{
				[\"Content-Type\"] = \"application/json\",
			}},
			Body = body,
		}})
	end)
	flushing = false
	if not ok then
		warn(\"[LiveTelemetryFlush] Webhook relay flush failed: \" .. tostring(errMsg))
		return false
	end
	return true
end

game:BindToClose(function()
	flushPending()
end)

task.spawn(function()
	while true do
		task.wait(FLUSH_INTERVAL_SECS)
		flushPending()
	end
end)
"
        );
    }

    let store_lit = escape_luau_string(store_name);
    format!(
        "--!strict
-- Generated deterministically by OpenRO Live-Ops Telemetry Codegen. Do not edit by hand.
-- Mode: opencloud_datastore (zero hardcoded secrets; uses Roblox DataStoreService)

local DataStoreService = game:GetService(\"DataStoreService\")
local ReplicatedStorage = game:GetService(\"ReplicatedStorage\")
local RunService = game:GetService(\"RunService\")

local STORE_NAME = {store_lit}
local FLUSH_INTERVAL_SECS = {interval}
local MAX_BUCKET_EVENTS = 500

local sharedFolder = (ReplicatedStorage :: any):FindFirstChild(\"Shared\")
local telemetryModule = if sharedFolder ~= nil
	then sharedFolder:FindFirstChild(\"LiveTelemetry\")
	else (ReplicatedStorage :: any):FindFirstChild(\"LiveTelemetry\")
if telemetryModule == nil or not telemetryModule:IsA(\"ModuleScript\") then
	return
end

local LiveTelemetry = require(telemetryModule) :: any
LiveTelemetry.HookScriptErrors()
LiveTelemetry.HookSessionDropoff()

local telemetryStore = DataStoreService:GetDataStore(STORE_NAME)
local flushing = false

local function currentBucketKey(): string
	local ok, utc = pcall(function()
		return os.date(\"!*t\")
	end)
	if ok and type(utc) == \"table\" and utc.year ~= nil then
		return string.format(\"bucket:%04d-%02d-%02d:%02d\", utc.year, utc.month, utc.day, utc.hour)
	end
	local iso = DateTime.now():ToIsoDate()
	return string.format(\"bucket:%s:%s\", string.sub(iso, 1, 10), string.sub(iso, 12, 13))
end

local function flushPending(): boolean
	if flushing or not RunService:IsServer() then
		return false
	end
	local batch = LiveTelemetry.Drain()
	if #batch == 0 then
		return true
	end
	flushing = true
	local bucketKey = currentBucketKey()
	local ok, errMsg = pcall(function()
		telemetryStore:UpdateAsync(bucketKey, function(existing: any)
			local record: {{ [string]: any }} = if type(existing) == \"table\" then existing else {{}}
			local list: {{ any }} = if type(record.events) == \"table\" then record.events else {{}}
			for _, ev in ipairs(batch) do
				if #list >= MAX_BUCKET_EVENTS then
					table.remove(list, 1)
				end
				table.insert(list, ev)
			end
			record.bucket = bucketKey
			record.events = list
			record.updated_at = DateTime.now():ToIsoDate()
			return record
		end)
	end)
	flushing = false
	if not ok then
		warn(\"[LiveTelemetryFlush] DataStore flush failed: \" .. tostring(errMsg))
		return false
	end
	return true
end

game:BindToClose(function()
	flushPending()
end)

task.spawn(function()
	while true do
		task.wait(FLUSH_INTERVAL_SECS)
		flushPending()
	end
end)
"
    )
}

fn parse_flush_interval(body: &Value) -> R<u64> {
    match body.get("flush_interval_secs") {
        None | Some(Value::Null) => Ok(DEFAULT_FLUSH_INTERVAL_SECS),
        Some(v) => {
            let secs = if let Some(u) = v.as_u64() {
                u
            } else if let Some(f) = v.as_f64() {
                if !f.is_finite() || f < 0.0 || f.fract() != 0.0 {
                    return bad("flush_interval_secs must be an integer between 60 and 3600.");
                }
                f as u64
            } else {
                return bad("flush_interval_secs must be an integer between 60 and 3600.");
            };
            if !(MIN_FLUSH_INTERVAL_SECS..=MAX_FLUSH_INTERVAL_SECS).contains(&secs) {
                return bad(format!(
                    "flush_interval_secs must be between {MIN_FLUSH_INTERVAL_SECS} and {MAX_FLUSH_INTERVAL_SECS} seconds."
                ));
            }
            Ok(secs)
        }
    }
}

fn telemetry_codegen(root: &Path, body: &Value) -> R<Value> {
    let mode = match body_opt_str(body, "mode", "mode")? {
        None => "opencloud_datastore".to_string(),
        Some(s) => {
            let low = s.trim().to_ascii_lowercase();
            if !matches!(low.as_str(), "opencloud_datastore" | "webhook_relay") {
                return bad("mode must be 'opencloud_datastore' or 'webhook_relay'.");
            }
            low
        }
    };

    let store_name = match body_opt_str(body, "store_name", "store_name")? {
        None => DEFAULT_TELEMETRY_STORE.to_string(),
        Some(s) => validate_ds_token(s, "store_name", 128)?,
    };
    let flush_interval_secs = parse_flush_interval(body)?;

    let relay_url = match body_opt_str(body, "relay_url", "relay_url")? {
        Some(raw) if !raw.trim().is_empty() => Some(validate_https_relay_url(raw)?),
        _ => None,
    };
    if mode == "webhook_relay" && relay_url.is_none() {
        return bad("relay_url is required when mode is 'webhook_relay'.");
    }

    let shared_rel = "src/shared/LiveTelemetry.luau";
    let flush_rel = "src/server/LiveTelemetryFlush.server.luau";
    let shared_path = safe_rel(root, shared_rel)?;
    let flush_path = safe_rel(root, flush_rel)?;

    let shared_code = generate_live_telemetry_luau();
    let flush_code = generate_live_telemetry_flush_luau(
        &mode,
        &store_name,
        flush_interval_secs,
        relay_url.as_deref(),
    );

    write_text_atomic(&shared_path, &shared_code)?;
    write_text_atomic(&flush_path, &flush_code)?;

    let warnings: Vec<String> = Vec::new();
    Ok(json!({
        "ok": true,
        "mode": mode,
        "store_name": store_name,
        "flush_interval_secs": flush_interval_secs,
        "relay_url": relay_url,
        "files": [shared_rel, flush_rel],
        "warnings": warnings,
    }))
}

// ------------------------------------------------ telemetry sync & errors

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum TelemetrySourceFilter {
    All,
    LiveOpenCloud,
    Sandbox,
}

impl TelemetrySourceFilter {
    fn as_str(self) -> &'static str {
        match self {
            TelemetrySourceFilter::All => "all",
            TelemetrySourceFilter::LiveOpenCloud => "live_opencloud",
            TelemetrySourceFilter::Sandbox => "sandbox",
        }
    }

    fn matches(self, ev: &Value) -> bool {
        match self {
            TelemetrySourceFilter::All => true,
            TelemetrySourceFilter::LiveOpenCloud => {
                ev.get("source").and_then(Value::as_str) == Some("live_opencloud")
            }
            TelemetrySourceFilter::Sandbox => {
                ev.get("source").and_then(Value::as_str).unwrap_or("sandbox") == "sandbox"
            }
        }
    }
}

fn parse_source_filter(query: &str) -> R<TelemetrySourceFilter> {
    match query_param(query, "source")
        .map(|s| s.trim().to_ascii_lowercase())
        .filter(|s| !s.is_empty())
    {
        None => Ok(TelemetrySourceFilter::All),
        Some(s) if s == "all" => Ok(TelemetrySourceFilter::All),
        Some(s) if s == "live_opencloud" => Ok(TelemetrySourceFilter::LiveOpenCloud),
        Some(s) if s == "sandbox" => Ok(TelemetrySourceFilter::Sandbox),
        Some(other) => bad(format!(
            "Invalid source filter '{other}'. Expected 'all', 'live_opencloud', or 'sandbox'."
        )),
    }
}

struct SyncStateStore {
    store_name: String,
    source: String,
    last_sync_at: Option<String>,
    last_imported_count: usize,
    total_imported_count: usize,
    shard_revisions: BTreeMap<String, String>,
    seen_event_hashes: Vec<String>,
}

impl SyncStateStore {
    fn empty(store_name: &str, source: &str) -> Self {
        SyncStateStore {
            store_name: store_name.to_string(),
            source: source.to_string(),
            last_sync_at: None,
            last_imported_count: 0,
            total_imported_count: 0,
            shard_revisions: BTreeMap::new(),
            seen_event_hashes: Vec::new(),
        }
    }

    fn from_value(v: &Value, default_store: &str, default_source: &str) -> Self {
        let store_name = v
            .get("store_name")
            .and_then(Value::as_str)
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(default_store)
            .to_string();
        let source = v
            .get("source")
            .and_then(Value::as_str)
            .filter(|s| !s.trim().is_empty())
            .unwrap_or(default_source)
            .to_string();
        let last_sync_at = v.get("last_sync_at").and_then(Value::as_str).map(String::from);
        let last_imported_count = v
            .get("last_imported_count")
            .and_then(Value::as_u64)
            .unwrap_or(0) as usize;
        let total_imported_count = v
            .get("total_imported_count")
            .and_then(Value::as_u64)
            .unwrap_or(0) as usize;
        let mut shard_revisions = BTreeMap::new();
        if let Some(obj) = v.get("shard_revisions").and_then(Value::as_object) {
            for (k, rv) in obj {
                if let Some(s) = rv.as_str() {
                    shard_revisions.insert(k.clone(), s.to_string());
                }
            }
        }
        let mut seen_event_hashes = Vec::new();
        let mut seen_dedup = HashSet::new();
        if let Some(arr) = v.get("seen_event_hashes").and_then(Value::as_array) {
            for item in arr {
                if let Some(h) = item.as_str() {
                    if !h.is_empty() && seen_dedup.insert(h.to_string()) {
                        seen_event_hashes.push(h.to_string());
                    }
                }
            }
        }
        if seen_event_hashes.len() > MAX_SEEN_EVENT_HASHES {
            let overflow = seen_event_hashes.len() - MAX_SEEN_EVENT_HASHES;
            seen_event_hashes.drain(..overflow);
        }
        SyncStateStore {
            store_name,
            source,
            last_sync_at,
            last_imported_count,
            total_imported_count,
            shard_revisions,
            seen_event_hashes,
        }
    }

    fn to_public_json(&self) -> Value {
        json!({
            "store_name": self.store_name,
            "source": self.source,
            "last_sync_at": self.last_sync_at,
            "last_imported_count": self.last_imported_count,
            "total_imported_count": self.total_imported_count,
            "shards_tracked": self.shard_revisions.len(),
            "shard_revisions": self.shard_revisions,
        })
    }

    fn to_disk_json(&self) -> Value {
        json!({
            "store_name": self.store_name,
            "source": self.source,
            "last_sync_at": self.last_sync_at,
            "last_imported_count": self.last_imported_count,
            "total_imported_count": self.total_imported_count,
            "shards_tracked": self.shard_revisions.len(),
            "shard_revisions": self.shard_revisions,
            "seen_event_hashes": self.seen_event_hashes,
        })
    }
}

fn load_sync_state(root: &Path, default_store: &str, default_source: &str) -> R<Option<SyncStateStore>> {
    let path = telemetry_sync_state_path(root)?;
    let Ok(meta) = std::fs::symlink_metadata(&path) else {
        return Ok(None);
    };
    if meta.file_type().is_symlink() {
        return bad("telemetry-sync-state.json cannot be a symlink.");
    }
    if !meta.is_file() || meta.len() > MAX_TELEMETRY_FILE_BYTES {
        return Ok(None);
    }
    let Ok(text) = std::fs::read_to_string(&path) else {
        return Ok(None);
    };
    let Ok(val) = serde_json::from_str::<Value>(&text) else {
        return Ok(None);
    };
    if !val.is_object() {
        return Ok(None);
    }
    Ok(Some(SyncStateStore::from_value(&val, default_store, default_source)))
}

fn save_sync_state(root: &Path, state: &SyncStateStore) -> R<()> {
    let path = telemetry_sync_state_path(root)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| Oc { status: 500, msg: format!("create telemetry state dir: {e}") })?;
        if std::fs::symlink_metadata(parent).is_ok_and(|m| m.file_type().is_symlink()) {
            return bad(".openro/liveops cannot be a symlink.");
        }
    }
    write_json_atomic(&path, &state.to_disk_json())
}

fn parse_sync_days(body: &Value) -> R<u64> {
    match body.get("days") {
        None | Some(Value::Null) => Ok(7),
        Some(v) => {
            let days = if let Some(u) = v.as_u64() {
                u
            } else if let Some(f) = v.as_f64() {
                if !f.is_finite() || f < 0.0 || f.fract() != 0.0 {
                    return bad("days must be an integer between 1 and 90.");
                }
                f as u64
            } else {
                return bad("days must be an integer between 1 and 90.");
            };
            if !(1..=MAX_SYNC_DAYS).contains(&days) {
                return bad(format!("days must be between 1 and {MAX_SYNC_DAYS}."));
            }
            Ok(days)
        }
    }
}

fn extract_events_from_shard_value(val: &Value) -> Vec<Map<String, Value>> {
    let mut out = Vec::new();
    let arr_opt = val
        .as_array()
        .or_else(|| val.get("events").and_then(Value::as_array))
        .or_else(|| val.get("items").and_then(Value::as_array))
        .or_else(|| val.get("records").and_then(Value::as_array));
    if let Some(arr) = arr_opt {
        for item in arr {
            if let Some(obj) = item.as_object() {
                out.push(obj.clone());
            }
        }
        return out;
    }
    if let Some(obj) = val.as_object() {
        if obj.contains_key("kind") || obj.contains_key("error") || obj.contains_key("message") {
            out.push(obj.clone());
        }
    }
    out
}

fn event_dedupe_hash(
    shard_key: &str,
    occ_counts: &mut HashMap<String, usize>,
    raw_obj: &Map<String, Value>,
) -> String {
    let id_val = raw_obj.get("event_id").or_else(|| raw_obj.get("id"));
    if let Some(eid) = id_val.and_then(|v| match v {
        Value::String(s) => {
            let t = s.trim();
            if t.is_empty() { None } else { Some(t.to_string()) }
        }
        Value::Number(n) => Some(n.to_string()),
        _ => None,
    }) {
        return sha256_hex(format!("id|{shard_key}|{eid}").as_bytes());
    }
    let sorted: BTreeMap<&String, &Value> = raw_obj.iter().collect();
    let encoded = serde_json::to_string(&sorted).unwrap_or_default();
    let occ = occ_counts.entry(encoded.clone()).or_insert(0);
    *occ += 1;
    sha256_hex(format!("ev|{shard_key}|{}|{encoded}", *occ).as_bytes())
}

fn push_seen_hash(seen_vec: &mut Vec<String>, seen_set: &mut HashSet<String>, hash: String) {
    if seen_set.insert(hash.clone()) {
        seen_vec.push(hash);
        if seen_vec.len() > MAX_SEEN_EVENT_HASHES {
            let overflow = seen_vec.len() - MAX_SEEN_EVENT_HASHES;
            for old in seen_vec.drain(..overflow) {
                seen_set.remove(&old);
            }
        }
    }
}

fn telemetry_sync(ctx: &Ctx, root: &Path, body: &Value) -> R<Value> {
    let u = universe_id(&read_manifest(root))?;
    let client = Client::new(ctx)?;
    let source = match body_opt_str(body, "source", "source")? {
        None => "opencloud_datastore".to_string(),
        Some(s) => {
            let low = s.trim().to_ascii_lowercase();
            if !matches!(low.as_str(), "opencloud_datastore" | "creator_analytics") {
                return bad("source must be 'opencloud_datastore' or 'creator_analytics'.");
            }
            low
        }
    };
    let store_name = match body_opt_str(body, "store_name", "store_name")? {
        None => DEFAULT_TELEMETRY_STORE.to_string(),
        Some(s) => validate_ds_token(s, "store_name", 128)?,
    };
    let days = parse_sync_days(body)?;

    let mut state = load_sync_state(root, &store_name, &source)?
        .unwrap_or_else(|| SyncStateStore::empty(&store_name, &source));
    state.store_name = store_name.clone();
    state.source = source.clone();

    let mut seen_set: HashSet<String> = state.seen_event_hashes.iter().cloned().collect();
    let mut new_events: Vec<Value> = Vec::new();

    if source == "opencloud_datastore" {
        let mut page_token: Option<String> = None;
        for _ in 0..MAX_SYNC_PAGES {
            let mut path = format!(
                "/cloud/v2/universes/{u}/standard-data-stores/{}/scopes/global/entries?maxPageSize=100",
                percent_encode(&store_name)
            );
            if let Some(tok) = page_token.as_deref().filter(|s| !s.is_empty()) {
                path.push_str(&format!("&pageToken={}", percent_encode(tok)));
            }
            let (status, bytes) = client.call("GET", &path, None, None)?;
            if status == 404 {
                break;
            }
            client.check(status, &bytes)?;
            let v: Value = if bytes.is_empty() {
                json!({})
            } else {
                serde_json::from_slice(&bytes)
                    .map_err(|_| Oc { status: 502, msg: "Roblox answered with invalid JSON for DataStore entries.".into() })?
            };
            let raw_entries = v
                .get("standardDataStoreEntries")
                .or_else(|| v.get("entries"))
                .and_then(Value::as_array)
                .cloned()
                .unwrap_or_default();

            for item in &raw_entries {
                let key = id_of(item, "id")
                    .or_else(|| id_of(item, "key"))
                    .or_else(|| {
                        item.get("path")
                            .and_then(Value::as_str)
                            .map(|p| last_path_segment(p).to_string())
                    })
                    .unwrap_or_default();
                if key.is_empty() {
                    continue;
                }
                let mut rev = extract_revision(item);
                if !rev.is_empty() && state.shard_revisions.get(&key) == Some(&rev) {
                    continue;
                }
                let shard_value = if item.get("value").is_some_and(|val| !val.is_null()) && !rev.is_empty() {
                    item.get("value").cloned().unwrap_or(Value::Null)
                } else {
                    let entry_path = format!(
                        "/cloud/v2/universes/{u}/standard-data-stores/{}/scopes/global/entries/{}",
                        percent_encode(&store_name),
                        percent_encode(&key)
                    );
                    let Some((norm, fetched_rev)) =
                        fetch_existing_ds_entry(&client, &entry_path, &store_name, "global", &key)?
                    else {
                        continue;
                    };
                    rev = fetched_rev;
                    if !rev.is_empty() && state.shard_revisions.get(&key) == Some(&rev) {
                        continue;
                    }
                    norm.get("value").cloned().unwrap_or(Value::Null)
                };

                let raw_events = extract_events_from_shard_value(&shard_value);
                let mut occ_counts: HashMap<String, usize> = HashMap::new();
                for raw_obj in &raw_events {
                    let canonical =
                        normalize_telemetry_event(raw_obj, "live_opencloud", Some("live_opencloud"), None)?;
                    let h = event_dedupe_hash(&key, &mut occ_counts, raw_obj);
                    if seen_set.contains(&h) {
                        continue;
                    }
                    push_seen_hash(&mut state.seen_event_hashes, &mut seen_set, h);
                    new_events.push(canonical);
                }
                if !rev.is_empty() {
                    state.shard_revisions.insert(key, rev);
                }
            }

            let next = v
                .get("nextPageToken")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .map(String::from);
            if next.is_none() {
                break;
            }
            if next.as_deref() == page_token.as_deref() {
                return err(502, "Roblox DataStore pagination cursor stalled.");
            }
            page_token = next;
        }
    } else {
        let path = format!("/cloud/v2/universes/{u}/analytics/events?days={days}");
        let (status, bytes) = client.call("GET", &path, None, None)?;
        if status == 404 || status == 501 {
            return err(
                502,
                "Creator Analytics telemetry export is unavailable for this universe; use source='opencloud_datastore' with the OpenRO telemetry collector.",
            );
        }
        client.check(status, &bytes)?;
        let v: Value = if bytes.is_empty() {
            json!({})
        } else {
            serde_json::from_slice(&bytes)
                .map_err(|_| Oc { status: 502, msg: "Roblox answered with invalid JSON for Creator Analytics.".into() })?
        };
        let raw_events = extract_events_from_shard_value(&v);
        let mut occ_counts: HashMap<String, usize> = HashMap::new();
        for raw_obj in &raw_events {
            let canonical =
                normalize_telemetry_event(raw_obj, "live_opencloud", Some("live_opencloud"), None)?;
            let h = event_dedupe_hash("creator_analytics", &mut occ_counts, raw_obj);
            if seen_set.contains(&h) {
                continue;
            }
            push_seen_hash(&mut state.seen_event_hashes, &mut seen_set, h);
            new_events.push(canonical);
        }
    }

    let imported_count = new_events.len();
    if !new_events.is_empty() {
        let _ = append_telemetry_events(root, &new_events)?;
    }

    state.last_sync_at = Some(now_iso());
    state.last_imported_count = imported_count;
    state.total_imported_count = state.total_imported_count.saturating_add(imported_count);
    save_sync_state(root, &state)?;

    let public_state = state.to_public_json();
    let all_events = read_telemetry_events(root, TelemetrySourceFilter::All)?;
    let (all_errors, _) = aggregate_live_errors(&all_events);
    let top_errors: Vec<Value> = all_errors.into_iter().take(10).collect();
    let summary = compute_telemetry_summary_from_events(
        &all_events,
        TelemetrySourceFilter::All,
        Some(&public_state),
    );

    Ok(json!({
        "ok": true,
        "imported_count": imported_count,
        "sync_state": public_state,
        "summary": summary,
        "telemetry_summary": summary,
        "top_errors": top_errors,
    }))
}

fn parse_jsonl_events_from_file(
    file: std::fs::File,
    filter: Option<TelemetrySourceFilter>,
) -> Vec<Value> {
    const MAX_JSONL_LINE_BYTES: usize = 1024 * 1024;
    let mut reader = BufReader::new(file);
    let mut buf: Vec<u8> = Vec::new();
    let mut events = Vec::new();
    loop {
        buf.clear();
        let Ok(n) = reader.read_until(b'\n', &mut buf) else {
            break;
        };
        if n == 0 {
            break;
        }
        if buf.len() > MAX_JSONL_LINE_BYTES {
            continue;
        }
        let Ok(line_str) = std::str::from_utf8(&buf) else {
            continue;
        };
        let trimmed = line_str.trim();
        if trimmed.is_empty() {
            continue;
        }
        let Ok(ev) = serde_json::from_str::<Value>(trimmed) else {
            continue;
        };
        if !ev.is_object() {
            continue;
        }
        if let Some(f) = filter {
            if !f.matches(&ev) {
                continue;
            }
        }
        events.push(ev);
    }
    events
}

fn read_telemetry_events(root: &Path, filter: TelemetrySourceFilter) -> R<Vec<Value>> {
    let path = telemetry_path(root)?;
    if !path.exists() {
        return Ok(Vec::new());
    }
    if let Ok(meta) = std::fs::symlink_metadata(&path) {
        if meta.file_type().is_symlink() {
            return bad("telemetry.jsonl cannot be a symlink.");
        }
        if meta.len() > MAX_TELEMETRY_FILE_BYTES.saturating_mul(2) {
            return err(413, "telemetry.jsonl exceeds maximum size.");
        }
    }
    let file = std::fs::File::open(&path)
        .map_err(|e| Oc { status: 500, msg: format!("read telemetry.jsonl: {e}") })?;
    Ok(parse_jsonl_events_from_file(file, Some(filter)))
}

fn aggregate_live_errors(events: &[Value]) -> (Vec<Value>, usize) {
    struct ErrAgg {
        fingerprint: String,
        script_path: Option<String>,
        message: String,
        count: usize,
        first_seen: String,
        last_seen: String,
    }

    let mut groups: BTreeMap<String, ErrAgg> = BTreeMap::new();
    let mut total_error_events: usize = 0;

    for ev in events {
        let kind = ev.get("kind").and_then(Value::as_str).unwrap_or("");
        let err_msg = ev
            .get("error")
            .and_then(Value::as_str)
            .or_else(|| {
                if kind == "error" {
                    ev.get("message").and_then(Value::as_str)
                } else {
                    None
                }
            })
            .map(str::trim)
            .filter(|s| !s.is_empty());
        let Some(raw_msg) = err_msg else {
            continue;
        };
        total_error_events += 1;
        let norm_msg = raw_msg.split_whitespace().collect::<Vec<_>>().join(" ");
        let script_path = ev
            .get("script_path")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from);
        let fp = ev
            .get("fingerprint")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(String::from)
            .unwrap_or_else(|| {
                let sp = script_path.as_deref().unwrap_or("");
                let key = format!("{sp}|{norm_msg}");
                format!("err_{}", &sha256_hex(key.as_bytes())[..12])
            });
        let ts = ev
            .get("ts")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or("")
            .to_string();

        groups
            .entry(fp.clone())
            .and_modify(|agg| {
                agg.count += 1;
                if !ts.is_empty() {
                    if agg.first_seen.is_empty() || ts < agg.first_seen {
                        agg.first_seen = ts.clone();
                    }
                    if agg.last_seen.is_empty() || ts > agg.last_seen {
                        agg.last_seen = ts.clone();
                    }
                }
            })
            .or_insert_with(|| ErrAgg {
                fingerprint: fp,
                script_path,
                message: norm_msg,
                count: 1,
                first_seen: ts.clone(),
                last_seen: ts,
            });
    }

    let mut list: Vec<ErrAgg> = groups.into_values().collect();
    list.sort_by(|a, b| {
        b.count
            .cmp(&a.count)
            .then_with(|| b.last_seen.cmp(&a.last_seen))
            .then_with(|| a.fingerprint.cmp(&b.fingerprint))
    });

    let serialized: Vec<Value> = list
        .into_iter()
        .take(100)
        .map(|agg| {
            let mut obj = Map::new();
            obj.insert("fingerprint".to_string(), json!(agg.fingerprint));
            if let Some(sp) = agg.script_path {
                obj.insert("script_path".to_string(), json!(sp));
            }
            obj.insert("message".to_string(), json!(agg.message));
            obj.insert("count".to_string(), json!(agg.count));
            obj.insert("first_seen".to_string(), json!(agg.first_seen));
            obj.insert("last_seen".to_string(), json!(agg.last_seen));
            Value::Object(obj)
        })
        .collect();
    (serialized, total_error_events)
}

fn liveops_errors(root: &Path, query: &str) -> R<Value> {
    let filter = parse_source_filter(query)?;
    let events = read_telemetry_events(root, filter)?;
    let (errors, total_error_events) = aggregate_live_errors(&events);
    let sync_state = load_sync_state(root, DEFAULT_TELEMETRY_STORE, "opencloud_datastore")?
        .map(|s| s.to_public_json());
    Ok(json!({
        "ok": true,
        "source": filter.as_str(),
        "total_error_events": total_error_events,
        "errors": errors,
        "sync_state": sync_state,
    }))
}

fn count_telemetry_lines(path: &Path) -> usize {
    let Ok(f) = std::fs::File::open(path) else {
        return 0;
    };
    parse_jsonl_events_from_file(f, None).len()
}

fn round1(v: f64) -> f64 {
    if !v.is_finite() {
        return 0.0;
    }
    (v * 10.0).round() / 10.0
}

fn round2(v: f64) -> f64 {
    if !v.is_finite() {
        return 0.0;
    }
    (v * 100.0).round() / 100.0
}

fn compute_telemetry_summary_from_events(
    events: &[Value],
    filter: TelemetrySourceFilter,
    sync_state: Option<&Value>,
) -> Value {
    if events.is_empty() {
        return json!({
            "ok": true,
            "source": filter.as_str(),
            "dau_sample": 0,
            "total_events": 0,
            "error_count": 0,
            "top_errors": [],
            "funnel_steps": [],
            "arpdau_robux": 0.0,
            "top_sinks": [],
            "sync_state": sync_state,
            "alerts": [{
                "severity": "info",
                "title": "No player telemetry yet",
                "detail": "Run a headless sandbox test or ingest events to populate funnel and economy telemetry."
            }],
        });
    }

    let mut dau_users: BTreeSet<String> = BTreeSet::new();
    let mut step_order: Vec<String> = Vec::new();
    let mut step_users: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    let mut sink_totals: BTreeMap<String, (f64, u64)> = BTreeMap::new();
    let mut robux_revenue: f64 = 0.0;
    let total_events: usize = events.len();

    for ev in events {
        let user_id = ev
            .get("user_id")
            .and_then(|u| u.as_str().map(String::from).or_else(|| u.as_u64().map(|n| n.to_string())))
            .unwrap_or_default();
        let kind = ev.get("kind").and_then(Value::as_str).unwrap_or("");
        if !user_id.is_empty() && kind != "error" {
            dau_users.insert(user_id.clone());
        }
        if matches!(kind, "onboarding" | "funnel") {
            if let Some(step) = ev.get("step").and_then(Value::as_str).map(str::trim).filter(|s| !s.is_empty()) {
                let entry = step_users.entry(step.to_string()).or_insert_with(|| {
                    step_order.push(step.to_string());
                    BTreeSet::new()
                });
                if !user_id.is_empty() {
                    entry.insert(user_id.clone());
                }
            }
        } else if kind == "economy" {
            let currency = ev
                .get("currency")
                .and_then(Value::as_str)
                .map(str::trim)
                .unwrap_or("");
            let amount = ev
                .get("amount")
                .and_then(Value::as_f64)
                .filter(|a| a.is_finite())
                .unwrap_or(0.0);
            let flow = ev.get("flow_type").and_then(Value::as_str).unwrap_or("");
            if currency.eq_ignore_ascii_case("robux") || currency.eq_ignore_ascii_case("rbx") {
                robux_revenue += amount.abs();
            }
            if flow != "source" {
                let label = ev
                    .get("step")
                    .or_else(|| ev.get("item_sku"))
                    .or_else(|| ev.get("transaction_type"))
                    .or_else(|| ev.get("currency"))
                    .and_then(Value::as_str)
                    .map(str::trim)
                    .filter(|s| !s.is_empty())
                    .unwrap_or("economy_sink")
                    .to_string();
                let rec = sink_totals.entry(label).or_insert((0.0, 0));
                rec.0 += amount.abs();
                rec.1 += 1;
            }
        }
    }

    let (all_errors, error_count) = aggregate_live_errors(events);
    let top_errors: Vec<Value> = all_errors.into_iter().take(10).collect();

    let dau_sample = dau_users.len();
    let first_users = step_order
        .first()
        .and_then(|s| step_users.get(s))
        .map(BTreeSet::len)
        .unwrap_or(0);

    let mut funnel_steps = Vec::with_capacity(step_order.len());
    let mut alerts: Vec<Value> = Vec::new();
    let mut prev_users: Option<usize> = None;

    for step in &step_order {
        let users = step_users.get(step).map(BTreeSet::len).unwrap_or(0);
        let pct = if first_users > 0 {
            round1((users as f64 / first_users as f64) * 100.0)
        } else {
            0.0
        };
        let drop_off_pct = match prev_users {
            Some(prev) if prev > 0 && prev >= users => {
                round1(((prev - users) as f64 / prev as f64) * 100.0)
            }
            _ => 0.0,
        };
        if drop_off_pct >= 50.0 {
            alerts.push(json!({
                "severity": "warning",
                "title": format!("High funnel drop-off at '{step}'"),
                "detail": format!("{drop_off_pct:.1}% of players dropped before reaching '{step}'."),
            }));
        }
        funnel_steps.push(json!({
            "step": step,
            "users": users,
            "pct": pct,
            "drop_off_pct": drop_off_pct,
        }));
        prev_users = Some(users);
    }

    let mut sinks_vec: Vec<(String, f64, u64)> = sink_totals
        .into_iter()
        .map(|(label, (amt, count))| (label, amt, count))
        .collect();
    sinks_vec.sort_by(|a, b| {
        b.1.partial_cmp(&a.1)
            .unwrap_or(std::cmp::Ordering::Equal)
            .then_with(|| a.0.cmp(&b.0))
    });
    let top_sinks: Vec<Value> = sinks_vec
        .into_iter()
        .take(10)
        .map(|(label, amount, count)| {
            json!({
                "label": label,
                "amount": round2(amount),
                "events": count,
            })
        })
        .collect();

    let arpdau_robux = if dau_sample > 0 {
        round2(robux_revenue / dau_sample as f64)
    } else {
        0.0
    };

    if dau_sample > 0 && funnel_steps.is_empty() {
        alerts.push(json!({
            "severity": "info",
            "title": "No onboarding or funnel steps recorded",
            "detail": "Instrument AnalyticsService:LogOnboardingFunnelStepEvent to track tutorial drop-off.",
        }));
    }

    let where_players_leave = compute_where_players_leave(events, &funnel_steps, dau_sample);
    let brought_to_attention = compute_brought_to_attention(
        &where_players_leave,
        &funnel_steps,
        error_count,
        None,
    );

    json!({
        "ok": true,
        "source": filter.as_str(),
        "dau_sample": dau_sample,
        "total_events": total_events,
        "error_count": error_count,
        "top_errors": top_errors,
        "funnel_steps": funnel_steps,
        "arpdau_robux": arpdau_robux,
        "top_sinks": top_sinks,
        "sync_state": sync_state,
        "alerts": alerts,
        "where_players_leave": where_players_leave,
        "brought_to_attention": brought_to_attention,
    })
}

fn sorted_count_pct_rows(map: HashMap<String, usize>, total: usize, key_name: &str) -> Vec<Value> {
    let mut rows: Vec<(String, usize)> = map.into_iter().collect();
    rows.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    rows.into_iter()
        .take(12)
        .map(|(k, count)| {
            let pct = if total > 0 {
                round1((count as f64 / total as f64) * 100.0)
            } else {
                0.0
            };
            json!({
                key_name: k,
                "count": count,
                "pct": pct,
            })
        })
        .collect()
}

fn compute_where_players_leave(
    events: &[Value],
    funnel_steps: &[Value],
    dau_sample: usize,
) -> Value {
    let mut first_zone_counts: HashMap<String, usize> = HashMap::new();
    let mut all_zone_counts: HashMap<String, usize> = HashMap::new();
    let mut tut_counts: HashMap<String, usize> = HashMap::new();
    let mut first_secs: Vec<f64> = Vec::new();
    let mut first_session_total = 0usize;
    let mut all_session_total = 0usize;

    let bucket_labels = [
        "0-1 min",
        "1-3 min",
        "3-5 min",
        "5-10 min",
        "10-20 min",
        "20-40 min",
        "40 min+",
    ];
    let mut bucket_counts = [0usize; 7];

    for ev in events {
        if ev.get("kind").and_then(Value::as_str) != Some("session_end") {
            continue;
        }
        all_session_total += 1;
        let zone = ev
            .get("zone")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or("Just spawned")
            .to_string();
        let tut = ev
            .get("tutorial_step")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .unwrap_or("step: spawn")
            .to_string();
        let is_first = ev.get("first_session").and_then(Value::as_bool).unwrap_or(true);
        let secs = ev
            .get("session_secs")
            .and_then(Value::as_f64)
            .filter(|v| v.is_finite() && *v >= 0.0)
            .unwrap_or(0.0);

        *all_zone_counts.entry(zone.clone()).or_insert(0) += 1;
        *tut_counts.entry(tut).or_insert(0) += 1;

        if is_first {
            first_session_total += 1;
            *first_zone_counts.entry(zone).or_insert(0) += 1;
            first_secs.push(secs);
            let mins = secs / 60.0;
            let b_idx = if mins < 1.0 {
                0
            } else if mins < 3.0 {
                1
            } else if mins < 5.0 {
                2
            } else if mins < 10.0 {
                3
            } else if mins < 20.0 {
                4
            } else if mins < 40.0 {
                5
            } else {
                6
            };
            bucket_counts[b_idx] += 1;
        }
    }

    first_secs.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    let median_first_session_mins = if first_secs.is_empty() {
        0.0
    } else {
        let mid = first_secs.len() / 2;
        let med_s = if first_secs.len() % 2 == 1 {
            first_secs[mid]
        } else {
            (first_secs[mid - 1] + first_secs[mid]) * 0.5
        };
        round1(med_s / 60.0)
    };

    let sample_sessions = if first_session_total > 0 {
        first_session_total
    } else {
        dau_sample
    };
    let early_read = sample_sessions < 500;

    let mut first_session_by_zone = sorted_count_pct_rows(first_zone_counts, first_session_total, "zone");
    let all_sessions_by_zone = sorted_count_pct_rows(all_zone_counts, all_session_total, "zone");
    let mut by_tutorial_step = sorted_count_pct_rows(tut_counts, all_session_total, "step");

    // Fallback to onboarding/funnel steps when no session_end events have arrived yet.
    if by_tutorial_step.is_empty() && !funnel_steps.is_empty() {
        for f in funnel_steps.iter().take(10) {
            by_tutorial_step.push(json!({
                "step": f["step"],
                "count": f["users"],
                "pct": f["drop_off_pct"],
            }));
        }
        if first_session_by_zone.is_empty() {
            if let Some(first_f) = funnel_steps.first() {
                first_session_by_zone.push(json!({
                    "zone": first_f["step"],
                    "count": first_f["users"],
                    "pct": 100.0,
                }));
            }
        }
    }

    let session_length_buckets: Vec<Value> = bucket_labels
        .iter()
        .enumerate()
        .map(|(i, label)| {
            let count = bucket_counts[i];
            let pct = if first_session_total > 0 {
                round1((count as f64 / first_session_total as f64) * 100.0)
            } else {
                0.0
            };
            json!({
                "label": label,
                "count": count,
                "pct": pct,
            })
        })
        .collect();

    json!({
        "sample_sessions": sample_sessions,
        "all_session_count": all_session_total,
        "early_read": early_read,
        "median_first_session_mins": median_first_session_mins,
        "first_session_by_zone": first_session_by_zone,
        "all_sessions_by_zone": all_sessions_by_zone,
        "by_tutorial_step": by_tutorial_step,
        "session_length_buckets": session_length_buckets,
    })
}

fn compute_brought_to_attention(
    where_leave: &Value,
    funnel_steps: &[Value],
    error_count: usize,
    recommendation_ctr_pct: Option<f64>,
) -> Vec<Value> {
    let mut out = Vec::new();
    if let Some(zones) = where_leave.get("first_session_by_zone").and_then(Value::as_array) {
        if let Some(spawn) = zones.iter().find(|z| {
            z.get("zone")
                .and_then(Value::as_str)
                .is_some_and(|s| s.eq_ignore_ascii_case("just spawned"))
        }) {
            let pct = spawn.get("pct").and_then(Value::as_f64).unwrap_or(0.0);
            if pct >= 35.0 {
                out.push(json!({
                    "id": "spawn_dropoff",
                    "severity": "high",
                    "title": format!("Start here — {pct:.0}% of new players leave right after spawning"),
                    "detail": format!("{pct:.1}% of first-session exits happen in 'Just spawned' before reaching the first core loop."),
                    "likely_causes": [
                        "First objective or glowing path isn't visible within 3 seconds of spawn",
                        "Spawn tutorial blocks movement or takes too many clicks",
                    ],
                    "suggested_fix": "Place the first interactive loop prop within 12 studs of SpawnLocation with a clear arrow beam and instant reward.",
                    "swarm_prompt": format!("Fix early spawn drop-off ({pct:.1}% leaving at Just spawned): streamline onboarding in first 15s and guide players right into the core loop."),
                }));
            }
        }
    }

    if let Some(tut) = where_leave.get("by_tutorial_step").and_then(Value::as_array) {
        if let Some(top_step) = tut.first() {
            let pct = top_step.get("pct").and_then(Value::as_f64).unwrap_or(0.0);
            let step_name = top_step.get("step").and_then(Value::as_str).unwrap_or("tutorial");
            if pct >= 25.0 {
                out.push(json!({
                    "id": "tutorial_step_bottleneck",
                    "severity": "warning",
                    "title": format!("{pct:.0}% of exits stall at '{step_name}'"),
                    "detail": format!("Highest tutorial exit share occurs at '{step_name}'."),
                    "likely_causes": [
                        "Target prompt or UI button isn't obvious on mobile/desktop",
                        "Step requires too many repetitions before payoff",
                    ],
                    "suggested_fix": format!("Shorten '{step_name}' and highlight the target with a floating indicator."),
                    "swarm_prompt": format!("Fix tutorial bottleneck at '{step_name}' where {pct:.1}% of new players leave."),
                }));
            }
        }
    }

    for fs in funnel_steps {
        let drop = fs.get("drop_off_pct").and_then(Value::as_f64).unwrap_or(0.0);
        let step = fs.get("step").and_then(Value::as_str).unwrap_or("step");
        if drop >= 50.0 {
            out.push(json!({
                "id": format!("funnel_{step}"),
                "severity": "warning",
                "title": format!("High funnel drop before '{step}' ({drop:.0}%)"),
                "detail": format!("{drop:.1}% of players never reach '{step}'."),
                "likely_causes": ["Progression pacing wall or unclear next goal"],
                "suggested_fix": format!("Reduce friction leading into '{step}' and surface an early milestone reward."),
                "swarm_prompt": format!("Investigate and fix {drop:.1}% funnel drop-off before '{step}'."),
            }));
            break;
        }
    }

    if let Some(ctr) = recommendation_ctr_pct {
        if ctr < 2.5 {
            out.push(json!({
                "id": "low_recommendation_ctr",
                "severity": "warning",
                "title": format!("Low store click-through from recommendations ({ctr:.1}%)"),
                "detail": "Players see the thumbnail on Roblox Home/Discover but don't click.",
                "likely_causes": [
                    "Icon doesn't read clearly at small mobile sizes",
                    "Thumbnail doesn't show the game's most exciting action moment",
                ],
                "suggested_fix": "Queue higher-contrast action thumbnails in Store Thumbnails and enable Autopilot.",
                "swarm_prompt": "Design 3 high-contrast action thumbnails focused on the core game hook to lift recommendation CTR above 2.5%.",
            }));
        }
    }

    if error_count > 0 {
        out.push(json!({
            "id": "live_server_errors",
            "severity": "high",
            "title": format!("{error_count} live server script error(s) recorded"),
            "detail": "Unhandled server exceptions disconnect or soft-lock active players.",
            "likely_causes": ["Nil reference or unguarded RemoteEvent / DataStore call"],
            "suggested_fix": "Inspect top errors and add nil-guards + pcall wrappers.",
            "swarm_prompt": format!("Fix the {error_count} live server error(s) reported in LiveOps telemetry."),
        }));
    }

    out
}

fn now_epoch_secs() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

pub fn telemetry_summary_for_project(root: &Path) -> R<Value> {
    telemetry_summary(root, "")
}

pub fn analytics_for_project(ctx: &Ctx, root: &Path) -> R<Value> {
    analytics_get(ctx, root, "")
}

fn analytics_get(ctx: &Ctx, root: &Path, query: &str) -> R<Value> {
    let local_summary = telemetry_summary(root, query)?;
    let manifest = read_manifest(root);
    let Ok(uid) = universe_id(&manifest) else {
        return Ok(json!({
            "ok": true,
            "configured": false,
            "source": "local_telemetry",
            "message": "Set universeId in Project Settings to pull Roblox Open Cloud Analytics & Benchmarks.",
            "local_summary": local_summary,
        }));
    };
    let Ok(client) = Client::new(ctx) else {
        return Ok(json!({
            "ok": true,
            "configured": false,
            "universe_id": uid,
            "source": "local_telemetry",
            "message": "Add an Open Cloud API key (with universe.analytics:read) in Settings to pull Roblox Analytics.",
            "local_summary": local_summary,
        }));
    };

    let cache_rel = ".openro/liveops/analytics-cache.json";
    if let Ok(cache_abs) = safe_rel(root, cache_rel) {
        if let Ok(meta) = std::fs::metadata(&cache_abs) {
            if let Ok(modified) = meta.modified() {
                if let Ok(age) = SystemTime::now().duration_since(modified) {
                    if age.as_secs() <= 900 {
                        if let Ok(raw) = std::fs::read_to_string(&cache_abs) {
                            if let Ok(mut cached) = serde_json::from_str::<Value>(&raw) {
                                cached["local_summary"] = local_summary;
                                cached["cached"] = json!(true);
                                return Ok(cached);
                            }
                        }
                    }
                }
            }
        }
    }

    let end_iso = now_iso();
    let start_secs = now_epoch_secs().saturating_sub(7 * 86_400) as i64;
    let (days, rem) = (start_secs.div_euclid(86_400), start_secs.rem_euclid(86_400));
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    let start_iso = format!(
        "{y:04}-{m:02}-{d:02}T{:02}:{:02}:{:02}Z",
        rem / 3600,
        rem % 3600 / 60,
        rem % 60
    );

    let mut warnings: Vec<String> = Vec::new();
    let mut metrics: Map<String, Value> = Map::new();
    for metric_name in [
        "DailyActiveUsers",
        "Day1Retention",
        "Day7Retention",
        "AverageSessionTimeMinutes",
    ] {
        let path = format!("/analytics-query-api/v1/universes/{uid}/metrics");
        let payload = serde_json::to_vec(&json!({
            "metric": metric_name,
            "granularity": "OneDay",
            "startTime": start_iso,
            "endTime": end_iso,
        }))
        .unwrap_or_default();
        match client.json("POST", &path, Some("application/json"), Some(&payload)) {
            Ok(val) => {
                metrics.insert(metric_name.to_string(), val);
            }
            Err(e) => {
                warnings.push(format!("{metric_name}: {}", e.msg));
            }
        }
    }

    let benchmarks = match client.json(
        "GET",
        &format!("/analytics-benchmark/v1/universes/{uid}/benchmarks"),
        None,
        None,
    ) {
        Ok(b) => Some(b),
        Err(e) => {
            warnings.push(format!("benchmarks: {}", e.msg));
            None
        }
    };

    let result = json!({
        "ok": true,
        "configured": true,
        "universe_id": uid,
        "source": if metrics.is_empty() { "local_telemetry" } else { "opencloud_analytics" },
        "metrics": metrics,
        "benchmarks": benchmarks,
        "warnings": warnings,
        "fetched_at": end_iso,
        "local_summary": local_summary,
    });
    if let Ok(cache_abs) = safe_rel(root, cache_rel) {
        if let Some(parent) = cache_abs.parent() {
            let _ = std::fs::create_dir_all(parent);
        }
        let _ = write_json_atomic(&cache_abs, &result);
    }
    Ok(result)
}

// ------------------------------------------- Store Thumbnail Autopilot (fail-closed)

const THUMBNAIL_AUTOPILOT_REL: &str = ".openro/liveops/thumbnail-autopilot.json";

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ThumbnailSlot {
    pub slot: u32,
    pub id: String,
    pub label: String,
    pub path: Option<String>,
    pub views_7d: u64,
    pub ctr_pct: f64,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ApprovedThumbnail {
    pub id: String,
    pub path: String,
    pub label: String,
    pub approved_at: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SwapRecord {
    pub at: String,
    pub replaced_slot: u32,
    pub old_ctr_pct: f64,
    pub new_id: String,
    pub new_path: String,
    pub mode: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct ThumbnailAutopilotState {
    pub enabled: bool,
    pub game_is_private: bool,
    pub min_views_per_slot: u64,
    pub min_gap_pct: f64,
    pub max_swaps_per_day: u32,
    pub last_swap_epoch: Option<u64>,
    pub last_swap_at: Option<String>,
    pub active_slots: Vec<ThumbnailSlot>,
    pub approved_queue: Vec<ApprovedThumbnail>,
    pub swap_history: Vec<SwapRecord>,
}

impl Default for ThumbnailAutopilotState {
    fn default() -> Self {
        Self {
            enabled: false,
            game_is_private: true,
            min_views_per_slot: 3000,
            min_gap_pct: 0.5,
            max_swaps_per_day: 1,
            last_swap_epoch: None,
            last_swap_at: None,
            active_slots: Vec::new(),
            approved_queue: Vec::new(),
            swap_history: Vec::new(),
        }
    }
}

pub fn evaluate_thumbnail_autopilot(state: &ThumbnailAutopilotState, now_secs: u64) -> Value {
    if state.game_is_private {
        return json!({
            "action": "blocked",
            "reason": "Game is private on Roblox; thumbnails receive no public impressions.",
            "can_swap": false,
        });
    }
    if !state.enabled {
        return json!({
            "action": "paused",
            "reason": "Thumbnail Autopilot is paused.",
            "can_swap": false,
        });
    }
    if state.approved_queue.is_empty() {
        return json!({
            "action": "blocked",
            "reason": "No owner-approved thumbnails waiting in queue.",
            "can_swap": false,
        });
    }
    if let Some(last) = state.last_swap_epoch {
        if now_secs.saturating_sub(last) < 86_400 {
            return json!({
                "action": "cooldown",
                "reason": "Autopilot allows at most 1 thumbnail swap every 24 hours.",
                "can_swap": false,
            });
        }
    }
    if state.active_slots.len() < 2
        || state
            .active_slots
            .iter()
            .any(|s| s.views_7d < state.min_views_per_slot)
    {
        return json!({
            "action": "waiting_views",
            "reason": format!(
                "Every active thumbnail needs at least {} views this week before swapping.",
                state.min_views_per_slot
            ),
            "can_swap": false,
        });
    }
    let mut weakest = &state.active_slots[0];
    let mut best = &state.active_slots[0];
    for s in &state.active_slots[1..] {
        if s.ctr_pct < weakest.ctr_pct {
            weakest = s;
        }
        if s.ctr_pct > best.ctr_pct {
            best = s;
        }
    }
    let gap = best.ctr_pct - weakest.ctr_pct;
    if gap < state.min_gap_pct {
        return json!({
            "action": "no_clear_loser",
            "reason": format!(
                "CTR gap ({gap:.2}%) is below minimum {:.2}% threshold.",
                state.min_gap_pct
            ),
            "can_swap": false,
            "weakest_slot": weakest.slot,
            "best_slot": best.slot,
        });
    }
    let next = &state.approved_queue[0];
    json!({
        "action": "swap_ready",
        "can_swap": true,
        "weakest_slot": weakest.slot,
        "weakest_label": weakest.label,
        "weakest_ctr_pct": weakest.ctr_pct,
        "best_slot": best.slot,
        "best_ctr_pct": best.ctr_pct,
        "next_approved_id": next.id,
        "next_approved_path": next.path,
        "reason": format!(
            "Slot #{} ({:.2}% CTR) trails slot #{} ({:.2}% CTR) and can be replaced with '{}'.",
            weakest.slot, weakest.ctr_pct, best.slot, best.ctr_pct, next.label
        ),
    })
}

fn load_thumbnail_state(root: &Path) -> R<ThumbnailAutopilotState> {
    let abs = safe_rel(root, THUMBNAIL_AUTOPILOT_REL)?;
    if !abs.is_file() {
        return Ok(ThumbnailAutopilotState::default());
    }
    let raw = std::fs::read_to_string(&abs)
        .map_err(|e| Oc { status: 500, msg: format!("read thumbnail autopilot state: {e}") })?;
    serde_json::from_str::<ThumbnailAutopilotState>(&raw)
        .map_err(|e| Oc { status: 500, msg: format!("parse thumbnail autopilot state: {e}") })
}

fn save_thumbnail_state(root: &Path, state: &ThumbnailAutopilotState) -> R<()> {
    let abs = safe_rel(root, THUMBNAIL_AUTOPILOT_REL)?;
    if let Some(parent) = abs.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| Oc { status: 500, msg: format!("create liveops dir: {e}") })?;
    }
    let v = serde_json::to_value(state)
        .map_err(|e| Oc { status: 500, msg: format!("serialize thumbnail autopilot: {e}") })?;
    write_json_atomic(&abs, &v)
}

pub fn thumbnails_status_for_project(root: &Path) -> R<Value> {
    thumbnails_get(root)
}

fn thumbnails_get(root: &Path) -> R<Value> {
    let state = load_thumbnail_state(root)?;
    let eval = evaluate_thumbnail_autopilot(&state, now_epoch_secs());
    Ok(json!({
        "ok": true,
        "state": state,
        "evaluation": eval,
    }))
}

fn thumbnails_queue(root: &Path, body: &Value) -> R<Value> {
    let mut state = load_thumbnail_state(root)?;
    let action = body
        .get("action")
        .and_then(Value::as_str)
        .unwrap_or("add")
        .trim()
        .to_ascii_lowercase();
    if action == "remove" {
        let id = body.get("id").and_then(Value::as_str).unwrap_or("").trim();
        state.approved_queue.retain(|q| q.id != id);
        save_thumbnail_state(root, &state)?;
        let eval = evaluate_thumbnail_autopilot(&state, now_epoch_secs());
        return Ok(json!({ "ok": true, "state": state, "evaluation": eval }));
    }

    if !body.get("approved").and_then(Value::as_bool).unwrap_or(false) {
        return bad("Queuing a store thumbnail requires explicit owner approval (approved: true).");
    }
    let rel_path = body
        .get("path")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .ok_or_else(|| Oc { status: 400, msg: "path is required".into() })?;
    let abs = safe_rel(root, rel_path)?;
    if !abs.is_file() {
        return bad(format!("Thumbnail image '{rel_path}' does not exist in project."));
    }
    let low = rel_path.to_ascii_lowercase();
    if !(low.ends_with(".png") || low.ends_with(".jpg") || low.ends_with(".jpeg") || low.ends_with(".webp")) {
        return bad("Thumbnail image must be .png, .jpg, or .webp.");
    }
    let label = body
        .get("label")
        .and_then(Value::as_str)
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .unwrap_or(rel_path)
        .chars()
        .take(96)
        .collect::<String>();
    let id = format!("thumb-{}", &sha256_hex(rel_path.as_bytes())[..12]);
    if !state.approved_queue.iter().any(|q| q.id == id) {
        state.approved_queue.push(ApprovedThumbnail {
            id,
            path: rel_path.to_string(),
            label,
            approved_at: now_iso(),
        });
    }
    save_thumbnail_state(root, &state)?;
    let eval = evaluate_thumbnail_autopilot(&state, now_epoch_secs());
    Ok(json!({ "ok": true, "state": state, "evaluation": eval }))
}

fn thumbnails_config(root: &Path, body: &Value) -> R<Value> {
    let mut state = load_thumbnail_state(root)?;
    if let Some(en) = body.get("enabled").and_then(Value::as_bool) {
        state.enabled = en;
    }
    if let Some(priv_flag) = body.get("game_is_private").and_then(Value::as_bool) {
        state.game_is_private = priv_flag;
    }
    if let Some(mv) = body.get("min_views_per_slot").and_then(Value::as_u64) {
        state.min_views_per_slot = mv.clamp(1000, 100_000);
    }
    if let Some(gap) = body.get("min_gap_pct").and_then(Value::as_f64) {
        if gap.is_finite() {
            state.min_gap_pct = gap.clamp(0.1, 20.0);
        }
    }
    if let Some(slots) = body.get("active_slots").and_then(Value::as_array) {
        let mut parsed_slots = Vec::new();
        for (i, s) in slots.iter().take(5).enumerate() {
            parsed_slots.push(ThumbnailSlot {
                slot: s.get("slot").and_then(Value::as_u64).unwrap_or((i + 1) as u64) as u32,
                id: s
                    .get("id")
                    .and_then(Value::as_str)
                    .unwrap_or(&format!("slot-{}", i + 1))
                    .to_string(),
                label: s
                    .get("label")
                    .and_then(Value::as_str)
                    .unwrap_or(&format!("Thumbnail #{}", i + 1))
                    .to_string(),
                path: s.get("path").and_then(Value::as_str).map(str::to_string),
                views_7d: s.get("views_7d").and_then(Value::as_u64).unwrap_or(0),
                ctr_pct: s.get("ctr_pct").and_then(Value::as_f64).unwrap_or(0.0),
            });
        }
        state.active_slots = parsed_slots;
    }
    save_thumbnail_state(root, &state)?;
    let eval = evaluate_thumbnail_autopilot(&state, now_epoch_secs());
    Ok(json!({ "ok": true, "state": state, "evaluation": eval }))
}

fn thumbnails_evaluate(ctx: &Ctx, root: &Path, body: &Value) -> R<Value> {
    let mut state = load_thumbnail_state(root)?;
    let now_secs = now_epoch_secs();
    let eval = evaluate_thumbnail_autopilot(&state, now_secs);
    let apply = body.get("apply").and_then(Value::as_bool).unwrap_or(false);
    if !apply {
        return Ok(json!({
            "ok": true,
            "applied": false,
            "state": state,
            "evaluation": eval,
        }));
    }
    if !body.get("confirm").and_then(Value::as_bool).unwrap_or(false) {
        return bad("Applying a store thumbnail swap requires confirm: true.");
    }
    if eval.get("can_swap").and_then(Value::as_bool) != Some(true) {
        return bad(
            eval.get("reason")
                .and_then(Value::as_str)
                .unwrap_or("Thumbnail Autopilot gate is not swap_ready."),
        );
    }

    let weakest_slot_num = eval["weakest_slot"].as_u64().unwrap_or(1) as u32;
    let old_ctr = eval["weakest_ctr_pct"].as_f64().unwrap_or(0.0);
    let next_thumb = state.approved_queue.remove(0);

    let manifest = read_manifest(root);
    let mut mode = "queued_handoff".to_string();
    if let (Ok(uid), Ok(client)) = (universe_id(&manifest), Client::new(ctx)) {
        let api_path = format!("/thumbnail-personalization-api/v1/universes/{uid}/thumbnails");
        let payload = serde_json::to_vec(&json!({
            "slot": weakest_slot_num,
            "replacementPath": next_thumb.path,
            "label": next_thumb.label,
        }))
        .unwrap_or_default();
        if client
            .json("POST", &api_path, Some("application/json"), Some(&payload))
            .is_ok()
        {
            mode = "opencloud_applied".to_string();
        }
    }

    if let Some(slot) = state
        .active_slots
        .iter_mut()
        .find(|s| s.slot == weakest_slot_num)
    {
        slot.id = next_thumb.id.clone();
        slot.label = next_thumb.label.clone();
        slot.path = Some(next_thumb.path.clone());
        slot.views_7d = 0;
        slot.ctr_pct = 0.0;
    }

    let ts = now_iso();
    state.last_swap_epoch = Some(now_secs);
    state.last_swap_at = Some(ts.clone());
    state.swap_history.push(SwapRecord {
        at: ts,
        replaced_slot: weakest_slot_num,
        old_ctr_pct: old_ctr,
        new_id: next_thumb.id,
        new_path: next_thumb.path,
        mode: mode.clone(),
    });
    save_thumbnail_state(root, &state)?;
    let next_eval = evaluate_thumbnail_autopilot(&state, now_secs);
    Ok(json!({
        "ok": true,
        "applied": true,
        "mode": mode,
        "state": state,
        "evaluation": next_eval,
    }))
}

fn telemetry_summary(root: &Path, query: &str) -> R<Value> {
    let filter = parse_source_filter(query)?;
    let events = read_telemetry_events(root, filter)?;
    let sync_state = load_sync_state(root, DEFAULT_TELEMETRY_STORE, "opencloud_datastore")?
        .map(|s| s.to_public_json());
    Ok(compute_telemetry_summary_from_events(
        &events,
        filter,
        sync_state.as_ref(),
    ))
}

// ---------------------------------------------- v1.48 auto-update / LiveOps engine
//
// Pure data model + orchestration descriptors. No network publish happens here.
// Signature moment: PRIVATE/canary descriptors are produced automatically after
// verification; a PUBLIC descriptor exists only after an explicit interactive
// owner approval (analogous to the ads spend gate). Defaults, config, env and
// crafted JSON cannot promote anything to Public.

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum LiveOpsError {
    PublicPromotionNotApproved,
    VerificationIncomplete,
    InvalidStage(String),
}

impl std::fmt::Display for LiveOpsError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            LiveOpsError::PublicPromotionNotApproved => write!(
                f,
                "public promotion is not approved: an interactive owner confirmation is required"
            ),
            LiveOpsError::VerificationIncomplete => {
                write!(f, "build and verify steps have not all passed")
            }
            LiveOpsError::InvalidStage(m) => write!(f, "invalid publish stage: {m}"),
        }
    }
}

impl std::error::Error for LiveOpsError {}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PublishStage {
    Private,
    Canary,
    Public,
}

impl PublishStage {
    pub fn as_str(self) -> &'static str {
        match self {
            PublishStage::Private => "private",
            PublishStage::Canary => "canary",
            PublishStage::Public => "public",
        }
    }
}

/// Quality/KPI self-grade derived from the existing telemetry summary logic.
#[derive(Clone, Debug, Default, PartialEq, Serialize)]
pub struct QualityGrade {
    pub score: f64,
    pub error_count: u64,
    pub max_drop_off_pct: f64,
    pub arpdau_robux: f64,
    pub verdict: String,
}

pub fn grade_telemetry(events: &[Value]) -> QualityGrade {
    let summary = compute_telemetry_summary_from_events(events, TelemetrySourceFilter::All, None);
    let error_count = summary["error_count"].as_u64().unwrap_or(0);
    let mut max_drop = 0.0;
    if let Some(steps) = summary["funnel_steps"].as_array() {
        for step in steps {
            let d = step["drop_off_pct"].as_f64().unwrap_or(0.0);
            if d > max_drop {
                max_drop = d;
            }
        }
    }
    let arpdau_robux = summary["arpdau_robux"].as_f64().unwrap_or(0.0);
    let score = round2((100.0 - error_count as f64 * 2.0 - max_drop).clamp(0.0, 100.0));
    let verdict = if score >= 80.0 { "healthy" } else { "needs_patch" };
    QualityGrade {
        score,
        error_count,
        max_drop_off_pct: round2(max_drop),
        arpdau_robux,
        verdict: verdict.to_string(),
    }
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct PatchAction {
    pub id: String,
    pub detail: String,
    pub priority: String,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct PatchPlan {
    pub schema_version: u32,
    pub source_score: f64,
    pub actions: Vec<PatchAction>,
}

pub fn generate_patch_plan(grade: &QualityGrade) -> PatchPlan {
    let mut actions = Vec::new();
    if grade.error_count > 0 {
        actions.push(PatchAction {
            id: "stabilize-runtime-errors".to_string(),
            detail: format!("Fix {} runtime error cluster(s) seen in player telemetry.", grade.error_count),
            priority: "high".to_string(),
        });
    }
    if grade.max_drop_off_pct >= 20.0 {
        actions.push(PatchAction {
            id: "smooth-onboarding-funnel".to_string(),
            detail: format!("Reduce a {:.1}% drop-off in the onboarding funnel.", grade.max_drop_off_pct),
            priority: "high".to_string(),
        });
    }
    if grade.arpdau_robux <= 0.0 {
        actions.push(PatchAction {
            id: "tune-economy-balance".to_string(),
            detail: "Review early economy rewards so daily play has a clear goal.".to_string(),
            priority: "medium".to_string(),
        });
    }
    actions.push(PatchAction {
        id: "regression-suite".to_string(),
        detail: "Run the full build, Luau analysis and automated smoke suite.".to_string(),
        priority: "required".to_string(),
    });
    PatchPlan { schema_version: 1, source_score: grade.score, actions }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum VerificationStatus {
    Pending,
    Passed,
    Failed,
}

/// Build + verify step hooks. The lead marks `Passed` only after real gates run.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct BuildVerifyPlan {
    pub steps: Vec<String>,
    pub status: VerificationStatus,
}

impl BuildVerifyPlan {
    pub fn all_passed(&self) -> bool {
        self.status == VerificationStatus::Passed && !self.steps.is_empty()
    }

    pub fn with_external_result(mut self, status: VerificationStatus) -> Self {
        self.status = status;
        self
    }
}

pub fn build_verify_plan(patch: &PatchPlan) -> BuildVerifyPlan {
    let mut steps = vec![
        "cargo build --release".to_string(),
        "luau-lsp analyze".to_string(),
        "automated smoke suite".to_string(),
    ];
    if patch.actions.iter().any(|a| a.id == "regression-suite") {
        steps.push("manual regression pass".to_string());
    }
    BuildVerifyPlan { steps, status: VerificationStatus::Pending }
}

/// Deterministic rollback descriptor: previous place version plus hashed asset
/// and product snapshots. The caller supplies the snapshots; this never reads
/// or publishes them.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct RollbackManifest {
    pub previous_place_version: String,
    pub asset_snapshot_sha256: String,
    pub product_snapshot_sha256: String,
    pub steps: Vec<String>,
}

pub fn rollback_manifest(
    previous_place_version: &str,
    asset_snapshot: &Value,
    product_snapshot: &Value,
) -> RollbackManifest {
    let digest = |v: &Value| {
        let s = serde_json::to_string(v).unwrap_or_else(|_| "null".to_string());
        sha256_hex(s.as_bytes())
    };
    RollbackManifest {
        previous_place_version: previous_place_version.to_string(),
        asset_snapshot_sha256: digest(asset_snapshot),
        product_snapshot_sha256: digest(product_snapshot),
        steps: vec![
            format!("Restore place version {previous_place_version}"),
            "Restore the recorded asset snapshot".to_string(),
            "Restore the recorded product snapshot".to_string(),
        ],
    }
}

/// Player-facing patch notes: plain wording, no internal ids or hashes.
pub fn generate_patch_notes(patch: &PatchPlan) -> Vec<String> {
    patch
        .actions
        .iter()
        .filter(|a| a.id != "regression-suite")
        .map(|a| a.detail.clone())
        .collect()
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct PublishDescriptor {
    pub schema_version: u32,
    pub stage: PublishStage,
    pub target_place_id: String,
    pub previous_place_version: String,
    pub proposed_place_version: String,
    pub patch_notes: Vec<String>,
    pub rollback: RollbackManifest,
    /// False for every automatic stage; only an approved promotion sets true.
    pub public_promotable: bool,
    pub public_approval_fingerprint: Option<String>,
}

/// Produces only PRIVATE and CANARY descriptors. Never emits Public, and refuses
/// to stage anything until build+verify steps report success.
pub fn staged_publish_plan(
    patch: &PatchPlan,
    verify: &BuildVerifyPlan,
    target_place_id: &str,
    previous_place_version: &str,
    proposed_place_version: &str,
    asset_snapshot: &Value,
    product_snapshot: &Value,
) -> Result<Vec<PublishDescriptor>, LiveOpsError> {
    if !verify.all_passed() {
        return Err(LiveOpsError::VerificationIncomplete);
    }
    let notes = generate_patch_notes(patch);
    let rollback = rollback_manifest(previous_place_version, asset_snapshot, product_snapshot);
    Ok([PublishStage::Private, PublishStage::Canary]
        .into_iter()
        .map(|stage| PublishDescriptor {
            schema_version: 1,
            stage,
            target_place_id: target_place_id.to_string(),
            previous_place_version: previous_place_version.to_string(),
            proposed_place_version: proposed_place_version.to_string(),
            patch_notes: notes.clone(),
            rollback: rollback.clone(),
            public_promotable: false,
            public_approval_fingerprint: None,
        })
        .collect())
}

/// Interactive-owner capability for Public promotion. Private field, no
/// `Default` or `Deserialize` impl: untrusted input cannot construct one.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PublicApprovalToken {
    value: String,
}

impl PublicApprovalToken {
    /// ONLY constructor. The lead must call this from a real interactive owner
    /// confirmation, never from config, env, a file or a JSON body.
    pub fn from_interactive_owner_action(entered: &str) -> Option<Self> {
        let t = entered.trim();
        let ok = t.len() >= 8 && !t.chars().any(char::is_control);
        ok.then(|| Self { value: t.to_string() })
    }

    pub fn fingerprint(&self) -> String {
        sha256_hex(self.value.as_bytes())
    }
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct PublicPromotionApproval {
    pub approved: bool,
    owner_confirmation_token: Option<PublicApprovalToken>,
}

impl PublicPromotionApproval {
    pub fn from_interactive_owner(token: PublicApprovalToken) -> Self {
        Self { approved: true, owner_confirmation_token: Some(token) }
    }

    /// Crafted JSON can never promote: every field is ignored.
    pub fn from_untrusted_json(_raw: &Value) -> Self {
        Self::default()
    }

    fn gate(&self) -> Result<&PublicApprovalToken, LiveOpsError> {
        match (&self.owner_confirmation_token, self.approved) {
            (Some(token), true) => Ok(token),
            _ => Err(LiveOpsError::PublicPromotionNotApproved),
        }
    }
}

/// The ONLY path to a Public descriptor. Fails closed unless both the approval
/// flag and an interactive token are present, and only promotes a Canary stage.
pub fn promote_to_public(
    descriptor: &PublishDescriptor,
    approval: &PublicPromotionApproval,
) -> Result<PublishDescriptor, LiveOpsError> {
    let token = approval.gate()?;
    if descriptor.stage != PublishStage::Canary {
        return Err(LiveOpsError::InvalidStage(
            "only a verified canary can be promoted to public".to_string(),
        ));
    }
    let mut out = descriptor.clone();
    out.stage = PublishStage::Public;
    out.public_promotable = true;
    out.public_approval_fingerprint = Some(token.fingerprint());
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn luau_identifier_validation_rejects_keywords_and_bad_chars() {
        assert!(is_valid_luau_identifier("DropRateMultiplier"));
        assert!(is_valid_luau_identifier("_v2_flag"));
        assert!(!is_valid_luau_identifier(""));
        assert!(!is_valid_luau_identifier("2fast"));
        assert!(!is_valid_luau_identifier("drop-rate"));
        assert!(!is_valid_luau_identifier("local"));
        assert!(!is_valid_luau_identifier("function"));
        assert!(!is_valid_luau_identifier("a b"));
    }

    #[test]
    fn remote_config_codegen_is_deterministic() {
        let raw = json!({
            "ZetaFlag": true,
            "AlphaMultiplier": 1.5,
            "BannerText": "Double XP\nWeekend"
        });
        let (sorted, _, _) = validate_and_sort_remote_config(&raw).unwrap();
        let a = generate_live_config_luau(&sorted);
        let b = generate_live_config_luau(&sorted);
        assert_eq!(a, b);
        let idx_alpha = a.find("AlphaMultiplier").unwrap();
        let idx_banner = a.find("BannerText").unwrap();
        let idx_zeta = a.find("ZetaFlag").unwrap();
        assert!(idx_alpha < idx_banner && idx_banner < idx_zeta);
        assert!(a.contains("--!strict"));
        assert!(a.contains("DataStoreService:GetDataStore"));
        assert!(a.contains("MessagingService:SubscribeAsync"));
        let rep = crate::luau_check::analyze_script("ReplicatedStorage.Shared.LiveConfig", &a);
        assert!(
            rep.diagnostics.is_empty(),
            "LiveConfig.luau diagnostics: {:?}",
            rep.diagnostics
        );
    }

    #[test]
    fn telemetry_codegen_passes_strict_luau_checks_and_ssrf_url_validation() {
        assert!(validate_https_relay_url("https://telemetry.example.com/v1/ingest").is_ok());
        assert!(validate_https_relay_url("http://telemetry.example.com/ingest").is_err());
        assert!(validate_https_relay_url("https://127.0.0.1:8443/hook").is_err());
        assert!(validate_https_relay_url("https://localhost/hook").is_err());
        assert!(validate_https_relay_url("https://169.254.169.254/latest/meta-data").is_err());
        assert!(validate_https_relay_url("https://10.0.0.5/hook").is_err());
        assert!(validate_https_relay_url("https://[::1]/hook").is_err());
        assert!(validate_https_relay_url("https://user:pass@telemetry.example.com/hook").is_err());
        assert!(validate_https_relay_url("https://telemetry.example.com/hook?api_key=abc").is_err());

        let shared = generate_live_telemetry_luau();
        assert!(shared.starts_with("--!strict"));
        assert!(shared.contains("MAX_RING_BUFFER"));
        let rep_shared = crate::luau_check::analyze_script("ReplicatedStorage.Shared.LiveTelemetry", &shared);
        assert!(rep_shared.diagnostics.is_empty(), "LiveTelemetry diagnostics: {:?}", rep_shared.diagnostics);

        let flush_ds = generate_live_telemetry_flush_luau("opencloud_datastore", "OpenRO_LiveTelemetry", 120, None);
        assert!(flush_ds.starts_with("--!strict"));
        assert!(flush_ds.contains("BindToClose"));
        assert!(flush_ds.contains("bucket:%04d-%02d-%02d:%02d"));
        let rep_ds = crate::luau_check::analyze_script("ServerScriptService.Server.LiveTelemetryFlush", &flush_ds);
        assert!(rep_ds.diagnostics.is_empty(), "LiveTelemetryFlush DS diagnostics: {:?}", rep_ds.diagnostics);

        let flush_wh = generate_live_telemetry_flush_luau(
            "webhook_relay",
            "OpenRO_LiveTelemetry",
            90,
            Some("https://telemetry.example.com/ingest"),
        );
        assert!(flush_wh.starts_with("--!strict"));
        assert!(flush_wh.contains("BindToClose"));
        assert!(flush_wh.contains("https://telemetry.example.com/ingest"));
        let rep_wh = crate::luau_check::analyze_script("ServerScriptService.Server.LiveTelemetryFlush", &flush_wh);
        assert!(rep_wh.diagnostics.is_empty(), "LiveTelemetryFlush WH diagnostics: {:?}", rep_wh.diagnostics);
    }

    #[test]
    fn where_players_leave_and_diagnostics_compute_dropoff() {
        let events = vec![
            json!({ "kind": "session_end", "user_id": "1", "zone": "Just spawned", "tutorial_step": "step: roll", "session_secs": 32.0, "first_session": true }),
            json!({ "kind": "session_end", "user_id": "2", "zone": "Just spawned", "tutorial_step": "step: roll", "session_secs": 45.0, "first_session": true }),
            json!({ "kind": "session_end", "user_id": "3", "zone": "dunes", "tutorial_step": "step: move", "session_secs": 210.0, "first_session": true }),
        ];
        let summary = compute_telemetry_summary_from_events(&events, TelemetrySourceFilter::All, None);
        let w = &summary["where_players_leave"];
        assert_eq!(w["sample_sessions"], json!(3));
        assert_eq!(w["early_read"], json!(true));
        assert_eq!(w["first_session_by_zone"][0]["zone"], json!("Just spawned"));
        assert_eq!(w["session_length_buckets"][0]["label"], json!("0-1 min"));
        assert_eq!(w["session_length_buckets"][0]["count"], json!(2));
        let attn = summary["brought_to_attention"].as_array().unwrap();
        assert!(attn.iter().any(|a| a["id"] == "spawn_dropoff"));
    }

    #[test]
    fn thumbnail_autopilot_fails_closed_until_all_gates_pass() {
        let base_slots = vec![
            ThumbnailSlot { slot: 1, id: "s1".into(), label: "A".into(), path: None, views_7d: 4000, ctr_pct: 4.5 },
            ThumbnailSlot { slot: 2, id: "s2".into(), label: "B".into(), path: None, views_7d: 3500, ctr_pct: 1.8 },
        ];
        let mut st = ThumbnailAutopilotState {
            enabled: true,
            game_is_private: true,
            min_views_per_slot: 3000,
            min_gap_pct: 0.5,
            max_swaps_per_day: 1,
            last_swap_epoch: None,
            last_swap_at: None,
            active_slots: base_slots.clone(),
            approved_queue: vec![ApprovedThumbnail {
                id: "q1".into(),
                path: "art/thumb1.png".into(),
                label: "Hero".into(),
                approved_at: "2026-12-02T00:00:00Z".into(),
            }],
            swap_history: vec![],
        };
        assert_eq!(evaluate_thumbnail_autopilot(&st, 200_000)["action"], json!("blocked"));

        st.game_is_private = false;
        st.enabled = false;
        assert_eq!(evaluate_thumbnail_autopilot(&st, 200_000)["action"], json!("paused"));

        st.enabled = true;
        st.last_swap_epoch = Some(190_000);
        assert_eq!(evaluate_thumbnail_autopilot(&st, 200_000)["action"], json!("cooldown"));

        st.last_swap_epoch = Some(100_000);
        st.active_slots[1].views_7d = 500;
        assert_eq!(evaluate_thumbnail_autopilot(&st, 200_000)["action"], json!("waiting_views"));

        st.active_slots[1].views_7d = 3500;
        let ready = evaluate_thumbnail_autopilot(&st, 200_000);
        assert_eq!(ready["action"], json!("swap_ready"));
        assert_eq!(ready["can_swap"], json!(true));
        assert_eq!(ready["weakest_slot"], json!(2));
    }
}
