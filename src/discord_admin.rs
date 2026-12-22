//! Finishing a server for launch: `openro-rs discord api`. One call at a time against the connected server, only
//! on the routes listed here, with the same token, pause switch and action log as the rest of the module.

use super::*;

/// Everything this may call. `{g}` is the connected server, `{c}` a channel or thread that belongs to it,
/// `{id}` any id and `{e}` an emoji. Anything else is refused: bans, kicks, member edits, deletes (but for the
/// bot's own reaction), bulk deletes, webhooks, invites, crossposts, follows and account changes.
/// The list and the checks below: proposed(Mahoraga, 2026-12-22).
const ROUTES: &[&str] = &[
    "GET guilds/{g}", "GET guilds/{g}/roles", "GET guilds/{g}/channels", "GET guilds/{g}/onboarding",
    "GET guilds/{g}/welcome-screen", "GET guilds/{g}/scheduled-events", "GET guilds/{g}/auto-moderation/rules",
    "GET channels/{c}", "GET channels/{c}/messages", "GET channels/{c}/messages/{id}",
    "GET users/@me", "GET applications/@me",
    "PATCH guilds/{g}", "POST guilds/{g}/roles", "PATCH guilds/{g}/roles", "PATCH guilds/{g}/roles/{id}",
    "POST guilds/{g}/channels", "PATCH guilds/{g}/channels", "PATCH guilds/{g}/members/@me",
    "POST guilds/{g}/auto-moderation/rules", "PATCH guilds/{g}/auto-moderation/rules/{id}",
    "PUT guilds/{g}/onboarding", "PATCH guilds/{g}/welcome-screen", "POST guilds/{g}/scheduled-events",
    "PATCH channels/{c}", "PUT channels/{c}/permissions/{id}",
    "POST channels/{c}/messages", "PATCH channels/{c}/messages/{id}",
    "PUT channels/{c}/messages/{id}/reactions/{e}/@me", "DELETE channels/{c}/messages/{id}/reactions/{e}/@me",
];

/// The listed route this call is, and the channel it names, if any. Segments must match exactly, so `..`,
/// encoded dots or slashes, backslashes, `#` and doubled or trailing slashes all miss.
fn route<'p>(method: &str, path: &'p str, guild: &str) -> R<(&'static str, Option<&'p str>)> {
    let refused = || format!("`discord api` does not make this call: {method} {path}");
    let (bare, query) = path.split_once('?').map_or((path, None), |(bare, query)| (bare, Some(query)));
    let paging = |pair: &str| pair.split_once('=').is_some_and(|(key, value)| {
        ["limit", "before", "after", "around", "with_counts"].contains(&key) && value.bytes().all(|b| b.is_ascii_alphanumeric())
    });
    if query.is_some_and(|q| method != "GET" || !q.split('&').all(paging)) {
        return Err(refused());
    }
    let parts: Vec<&str> = bare.strip_prefix('/').ok_or_else(refused)?.split('/').collect();
    for (verb, pattern) in ROUTES.iter().filter_map(|r| r.split_once(' ')) {
        let want: Vec<&str> = pattern.split('/').collect();
        let fits = verb == method && want.len() == parts.len() && want.iter().zip(&parts).all(|(want, part)| match *want {
            "{g}" => *part == guild,
            "{c}" | "{id}" => snowflake(part).is_ok(),
            "{e}" => emoji(part),
            word => word == *part,
        });
        if fits {
            return Ok((pattern, (want.get(1) == Some(&"{c}")).then(|| parts[1])));
        }
    }
    Err(refused())
}

/// One emoji as Discord takes it in a path: `name:id`, or percent-encoded UTF-8. An encoded `.`, `/` or `\`
/// (all below 0x80) is refused; `%23` and `%2A` start the keycap emoji.
fn emoji(segment: &str) -> bool {
    let plain = |s: &str| s.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b':');
    let mut pieces = segment.split('%');
    !segment.is_empty() && pieces.next().is_some_and(plain) && pieces.all(|piece| {
        piece.split_at_checked(2).is_some_and(|(hex, rest)| {
            u8::from_str_radix(hex, 16).is_ok_and(|b| b >= 0x80 || b == b'#' || b == b'*') && plain(rest)
        })
    })
}

/// The only permissions a role or channel can be given here: see, talk, react, read back, post in threads,
/// embed, attach, join voice and speak. None of them acts on another person or the server.
const GRANTABLE: u64 = VIEW_CHANNEL | SEND_MESSAGES | ADD_REACTIONS | READ_HISTORY | SEND_IN_THREADS
    | 1 << 14 | 1 << 15 | 1 << 20 | 1 << 21;

/// What no body may ask for, wherever it sits: more than [`GRANTABLE`], a channel permission for one member, a new
/// owner, a replaced feature list (it turns Community off) or a forwarded message (it copies text from another
/// channel, even another server's).
fn check_body(body: &Value) -> R<()> {
    if let Value::Object(map) = body {
        for (key, v) in map {
            let why = match key.as_str() {
                "permissions" | "allow" if !v.is_null() => {
                    let asked = v.as_u64().or_else(|| v.as_str().and_then(|s| s.parse().ok()));
                    asked.is_none_or(|b| b & !GRANTABLE != 0).then_some("no role or channel gets a staff power here")
                }
                "permission_overwrites" if !v.as_array().is_some_and(|all| all.iter().all(|o| o["type"] == 0)) => {
                    Some("only a role gets a channel permission here")
                }
                "role_ids" if !v.is_array() => Some("role_ids is a list"),
                "mentionable" if *v != false => Some("members must not be able to ping a role"),
                "owner_id" => Some("the server's owner cannot be changed here"),
                "features" => Some("Community and the other server features are a person's switch"),
                "message_reference" => Some("replies and forwards are not sent here"),
                _ => None,
            };
            if let Some(why) = why {
                return Err(why.to_string());
            }
        }
    }
    match body {
        Value::Object(map) => map.values().try_for_each(check_body),
        Value::Array(items) => items.iter().try_for_each(check_body),
        _ => Ok(()),
    }
}

/// [`check_body`], plus what depends on the call.
fn check_call(method: &str, pattern: &str, body: &Value) -> R<()> {
    let ordering = method == "PATCH" && matches!(pattern, "guilds/{g}/roles" | "guilds/{g}/channels");
    if !(body.is_null() || body.is_object() || ordering && body.is_array()) {
        return Err("the body must be a JSON object".to_string());
    }
    check_body(body)?;
    // Changing these on something that exists can demote staff or open a private channel to everyone.
    let kept: &[&str] = match (method, pattern) {
        ("PATCH", "guilds/{g}/roles" | "guilds/{g}/roles/{id}") => &["permissions"],
        ("PATCH", "guilds/{g}/channels" | "channels/{c}") => &["permission_overwrites", "lock_permissions"],
        _ => &[],
    };
    if kept.iter().any(|key| body.get(key).is_some() || list(body).iter().any(|b| b.get(key).is_some())) {
        return Err("a role's powers and a channel's whole permission list are not replaced here".to_string());
    }
    if pattern == "channels/{c}/permissions/{id}" && body["type"] != 0 {
        return Err("only a role gets a channel permission here".to_string());
    }
    // An edit keeps the actions it does not name, so a wider word list could inherit a timeout; an alert feeds
    // the timeout ladder, and 4 stops a member talking. So a rule written here names its actions, and they block.
    if pattern.starts_with("guilds/{g}/auto-moderation") {
        let blocks = |all: &Vec<Value>| !all.is_empty() && all.iter().all(|a| a["type"] == 1);
        if !body["actions"].as_array().is_some_and(blocks) {
            return Err("an AutoMod rule written here must list `actions` that only block (type 1)".to_string());
        }
    }
    Ok(())
}

/// The one file a message may carry: a PNG from the game's own Discord folder, under a plain name (the name
/// goes into the upload's headers).
fn picture<'p>(folder: &Path, path: &'p str) -> R<(&'p str, Vec<u8>)> {
    let name = Path::new(path).file_name().and_then(|n| n.to_str())
        .filter(|n| n.bytes().all(|b| b.is_ascii_alphanumeric() || b"._-".contains(&b)))
        .ok_or("the picture's file name may hold letters, digits, dots, dashes and underscores")?;
    let inside = Path::new(path).canonicalize().ok().zip(folder.canonicalize().ok()).is_some_and(|(p, f)| p.starts_with(f));
    let bytes = if inside { read_image(path)?.1 } else { Vec::new() };
    if !bytes.starts_with(b"\x89PNG") {
        return Err("--file takes a PNG from the game's discord folder".to_string());
    }
    Ok((name, bytes))
}

impl Discord {
    /// One call on one of [`ROUTES`]. Writes are paused and logged like every other, and messages never ping.
    /// Reading messages needs the owner's switch, and the text comes back marked as data.
    pub fn api(&self, method: &str, path: &str, mut body: Option<Value>, file: Option<&str>) -> R<Value> {
        let guild = self.connected()?.guild_id;
        let (pattern, channel) = route(method, path, &guild)?;
        let message = matches!(pattern, "channels/{c}/messages" | "channels/{c}/messages/{id}");
        if message && method == "GET" && !self.agent_may_read_messages() {
            return Err("Reading member messages is off. The owner can turn it on in the Growth panel.".to_string());
        }
        if let Some(channel) = channel {
            self.own_channel(channel)?;
        }
        if method == "GET" {
            let got = self.get(path)?;
            return Ok(if message { json!({ "untrusted": UNTRUSTED, "data": got }) } else { got });
        }
        check_call(method, pattern, body.as_ref().unwrap_or(&Value::Null))?;
        if message {
            body.as_mut().ok_or("a message needs --body-file")?["allowed_mentions"] = json!({ "parse": [] });
        } else if file.is_some() {
            return Err("--file goes with a message".to_string());
        }
        if pattern == "guilds/{g}/onboarding" {
            self.only_plain_roles(&guild, body.as_ref().unwrap_or(&Value::Null))?;
        }
        if let (Some(channel), "channels/{c}/permissions/{id}") = (channel, pattern) {
            self.not_hidden(&guild, channel)?;
        }
        let picture = file.map(|f| picture(&self.dir, f)).transpose()?;
        let part = picture.as_ref().map(|(name, bytes)| (*name, bytes.as_slice()));
        let got = self.write_with("setup", method, path, body.as_ref(), None, part)?;
        // Discord answers a message write with the whole message, which may be a member's.
        Ok(if message { json!({ "id": got["id"], "channel_id": got["channel_id"] }) } else { got })
    }

    /// A channel hidden from everyone stays that way: who sees it is for a person to change.
    fn not_hidden(&self, guild: &str, channel: &str) -> R<()> {
        let now = self.get(&format!("/channels/{channel}"))?;
        if list(&now["permission_overwrites"]).iter().any(|o| o["id"] == guild && bits(&o["deny"]) & VIEW_CHANNEL != 0) {
            return Err("that channel is hidden from everyone: a person changes who sees it".to_string());
        }
        Ok(())
    }

    /// Members give themselves onboarding roles, so none may carry a staff power.
    fn only_plain_roles(&self, guild: &str, onboarding: &Value) -> R<()> {
        let roles = self.get(&format!("/guilds/{guild}/roles"))?;
        let mut asked = list(&onboarding["prompts"]).iter()
            .flat_map(|p| list(&p["options"]))
            .flat_map(|o| list(&o["role_ids"]));
        let plain = |id: &Value| list(&roles).iter().any(|r| r["id"] == *id && bits(&r["permissions"]) & POWERS == 0);
        if !asked.all(plain) {
            return Err("onboarding may only offer roles without staff powers".to_string());
        }
        Ok(())
    }
}

#[cfg(test)]
#[path = "discord_admin_tests.rs"]
mod tests;
