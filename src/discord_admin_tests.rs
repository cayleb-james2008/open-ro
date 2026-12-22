//! What `discord api` lets through, and what it refuses.

use super::*;

const HOME: &str = "900000000000000001";
const AWAY: &str = "911111111111111111";
const CHAT: &str = "900000000000000011";
const POST: &str = "900000000000000060";

#[test]
fn only_the_listed_calls_on_this_server_get_through() {
    let fill = |p: &str| p.replace("{g}", HOME).replace("{c}", CHAT).replace("{id}", POST).replace("{e}", "%F0%9F%8E%AB");
    for (method, pattern) in ROUTES.iter().filter_map(|r| r.split_once(' ')) {
        assert!(route(method, &format!("/{}", fill(pattern)), HOME).is_ok(), "{method} {pattern}");
    }
    let paged = format!("/channels/{CHAT}/messages?limit=5&before={POST}");
    assert_eq!(route("GET", &paged, HOME).unwrap().1, Some(CHAT));
    for reaction in ["name_1:900000000000000070", "%23%EF%B8%8F%E2%83%A3", "%f0%9f%93%a3"] {
        assert!(route("PUT", &format!("/channels/{CHAT}/messages/{POST}/reactions/{reaction}/@me"), HOME).is_ok(), "{reaction}");
    }

    let (g, c, m) = (format!("/guilds/{HOME}"), format!("/channels/{CHAT}"), format!("/channels/{CHAT}/messages/{POST}"));
    let refused: Vec<(&str, String)> = vec![
        // Another server, and ways of walking to one.
        ("GET", format!("/guilds/{AWAY}")),
        ("PATCH", format!("/guilds/{AWAY}")),
        ("GET", format!("{g}/../{AWAY}")),
        ("GET", format!("{g}/%2e%2e/{AWAY}")),
        ("GET", format!("{g}/%2E./{AWAY}")),
        ("GET", format!("{g}/.\t./{AWAY}")),
        ("GET", format!("{g}\\..\\{AWAY}")),
        ("GET", format!("{g}%2froles")),
        ("GET", format!("{g}?guild_id={AWAY}")),
        ("GET", format!("{g}?limit=1#x")),
        ("PATCH", format!("{g}?limit=1")),
        ("GET", format!("{g}/")),
        ("GET", format!("/{g}")),
        ("GET", g[1..].to_string()),
        ("GET", format!("https://example.invalid{g}")),
        // Deletes, including one hidden behind a fragment that only looks like the bot's reaction.
        ("DELETE", g.clone()),
        ("DELETE", c.clone()),
        ("DELETE", m.clone()),
        ("DELETE", format!("{g}/roles/{POST}#/reactions/x/@me")),
        ("DELETE", format!("{m}/reactions/x/{POST}")),
        ("DELETE", format!("{m}/reactions")),
        ("PUT", format!("{m}/reactions/%2e%2e/@me")),
        ("PUT", format!("{m}/reactions/%2F/@me")),
        ("PUT", format!("{m}/reactions/x%/@me")),
        // Members.
        ("PUT", format!("{g}/bans/{POST}")),
        ("POST", format!("{g}/bulk-ban")),
        ("POST", format!("{g}/prune")),
        ("PATCH", format!("{g}/members/{POST}")),
        ("PUT", format!("{g}/members/{POST}/roles/{POST}")),
        ("GET", format!("{g}/members")),
        ("POST", format!("{c}/messages/bulk-delete")),
        // Out of the server, or credentials.
        ("POST", format!("{m}/crosspost")),
        ("POST", format!("{c}/followers")),
        ("POST", format!("{c}/invites")),
        ("GET", format!("{g}/invites")),
        ("GET", format!("{g}/webhooks")),
        ("POST", format!("{c}/webhooks")),
        ("POST", "/webhooks/1/x".to_string()),
        ("GET", "/invites/abc".to_string()),
        // The bot's account, which every server shares.
        ("PATCH", "/users/@me".to_string()),
        ("POST", "/users/@me/channels".to_string()),
        ("GET", "/users/@me/guilds".to_string()),
        ("PATCH", "/applications/@me".to_string()),
        // Methods are upper case.
        ("get", g.clone()),
        ("patch", g.clone()),
        ("delete", format!("{m}/reactions/x/@me")),
    ];
    for (method, path) in refused {
        assert!(route(method, &path, HOME).is_err(), "let through: {method} {path}");
    }
}

#[test]
fn a_body_cannot_hand_out_powers_reach_a_member_or_forward_a_message() {
    let admin = (1u64 << 3).to_string();
    for bad in [
        json!({ "permissions": admin }),
        json!({ "permissions": BAN_MEMBERS }),
        json!({ "permissions": (1u64 << 22).to_string() }), // mute members
        json!({ "permissions": "everything" }),
        json!({ "permission_overwrites": [{ "id": HOME, "type": 0, "allow": MENTION_EVERYONE.to_string() }] }),
        json!({ "permission_overwrites": [{ "id": POST, "type": 1, "deny": "1024" }] }),
        json!({ "permission_overwrites": "none" }),
        json!({ "mentionable": true }),
        json!({ "owner_id": POST }),
        json!({ "features": [] }),
        json!({ "prompts": [{ "options": [{ "role_ids": CHAT }] }] }),
        json!({ "message_reference": { "type": 1, "channel_id": CHAT, "message_id": POST } }),
    ] {
        assert!(check_body(&bad).is_err(), "let through: {bad}");
    }
    let fine = json!({ "permissions": "0", "permission_overwrites": [{ "type": 0, "allow": "1024", "deny": MENTION_EVERYONE.to_string() }] });
    assert_eq!(check_body(&fine), Ok(()));
}

#[test]
fn calls_that_change_what_exists_are_held_back() {
    let (rule, one_rule) = ("guilds/{g}/auto-moderation/rules", "guilds/{g}/auto-moderation/rules/{id}");
    let words = json!({ "trigger_metadata": { "keyword_filter": ["*a*"] } });
    let with = |kind: Value| json!({ "actions": [{ "type": kind }] });
    let refused = [
        // A rule keeps the actions an edit does not name, and only blocking is harmless.
        ("PATCH", one_rule, words),
        ("PATCH", one_rule, json!({ "actions": [] })),
        ("POST", rule, with(json!(2))),
        ("POST", rule, with(json!(3))),
        ("PATCH", one_rule, with(json!(4))),
        ("POST", rule, with(json!("1"))),
        ("PATCH", "guilds/{g}/roles/{id}", json!({ "permissions": "0" })),
        ("PATCH", "guilds/{g}/roles", json!([{ "id": POST, "permissions": "0" }])),
        ("PATCH", "channels/{c}", json!({ "permission_overwrites": [] })),
        ("PATCH", "guilds/{g}/channels", json!([{ "id": CHAT, "lock_permissions": true }])),
        ("PUT", "channels/{c}/permissions/{id}", json!({ "type": 1, "deny": "1024" })),
        ("PUT", "channels/{c}/permissions/{id}", Value::Null),
        ("PATCH", "guilds/{g}", json!([])),
    ];
    for (method, pattern, body) in refused {
        assert!(check_call(method, pattern, &body).is_err(), "let through: {method} {pattern} {body}");
    }
    for (method, pattern, body) in [
        ("PATCH", one_rule, with(json!(1))),
        ("PATCH", "guilds/{g}/roles/{id}", json!({ "name": "Update Ping" })),
        ("PATCH", "guilds/{g}/channels", json!([{ "id": CHAT, "position": 1 }])),
        ("PUT", "channels/{c}/permissions/{id}", json!({ "type": 0, "deny": "1024" })),
    ] {
        assert_eq!(check_call(method, pattern, &body), Ok(()), "{method} {pattern}");
    }
}
