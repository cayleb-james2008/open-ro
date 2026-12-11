import { readCredential, decide, authorize, limiter } from "./core.js";

const API = "https://discord.com/api/v10";
export const PERMISSIONS = "19087640177782"; // same list as Open-Ro's own invite; never Administrator

export function env() {
  const e = process.env;
  const need = (k ) => e[k] || (() => { throw new Error(`${k} is not set`); })();
  return { SECRET: need("HUB_SECRET"), CLIENT_ID: need("CLIENT_ID"), CLIENT_SECRET: e.CLIENT_SECRET ?? "", BOT_TOKEN: e.BOT_TOKEN ?? "",
    REVOKED: e.REVOKED, EPOCH: e.EPOCH, KILL: e.KILL, ALLOWED_GUILDS: e.ALLOWED_GUILDS, PUBLIC_URL: e.PUBLIC_URL };
}

export const json = (status , body ) => Response.json(body, { status, headers: { "cache-control": "no-store" } });
const perGuild = limiter(1200, 60_000);

const channelGuilds = new Map (); // a channel never changes server
const CHANNEL_CACHE_MAX = 5000; // a warm instance keeps at most this many; the oldest goes first
async function channelGuild(e , id )                         {
  const hit = channelGuilds.get(id);
  if (hit) return hit;
  const r = await fetch(`${API}/channels/${id}`, { headers: { Authorization: `Bot ${e.BOT_TOKEN}` } });
  if (!r.ok) return null;
  const g = (await r.json()).guild_id;
  if (typeof g === "string") {
    if (channelGuilds.size >= CHANNEL_CACHE_MAX) channelGuilds.delete(channelGuilds.keys().next().value);
    channelGuilds.set(id, g);
  }
  return typeof g === "string" ? g : null;
}

/** The proxy: Open-Ro talks to this as if it were Discord, with its server credential as the "bot token". */
export async function proxy(req , path )                    {
  const e = env();
  const cred = /^Bot (\S+)$/.exec(req.headers.get("authorization") ?? "")?.[1] ?? "";
  const guild = readCredential(e, cred);
  if (!guild) return json(401, { message: "401: Unauthorized", code: 0 });
  if (!perGuild(guild)) return json(429, { message: "You are being rate limited.", retry_after: 30, global: false });
  const d = await authorize(e, decide(req.method, path, guild), (id) => channelGuild(e, id));
  if (!e.BOT_TOKEN) return json(503, { message: "The helper is not configured yet." });
  if (!d.allow) return json(d.status, { message: d.why, code: 0 });
  if (d.synth) return json(200, d.synth);
  const headers = { Authorization: `Bot ${e.BOT_TOKEN}`, "User-Agent": "OpenRO-Hub (https://github.com/cayleb-james2008/open-ro)" };
  for (const h of ["content-type", "x-audit-log-reason"]) if (req.headers.get(h)) headers[h] = req.headers.get(h) ;
  const hasBody = !["GET", "HEAD"].includes(req.method);
  // vercel.json rewrites /api/v10/<path> to /api/proxy?p=<path>; `p` is ours, not Discord's.
  const query = new URL(req.url).searchParams;
  query.delete("p");
  const search = query.size ? `?${query}` : "";
  const r = await fetch(`${API}${path}${search}`, { method: req.method, headers, body: hasBody ? await req.arrayBuffer() : undefined });
  const out = new Headers({ "cache-control": "no-store", "content-type": r.headers.get("content-type") ?? "application/json" });
  if (r.headers.get("retry-after")) out.set("retry-after", r.headers.get("retry-after") );
  return new Response(r.status === 204 ? null : await r.arrayBuffer(), { status: r.status, headers: out });
}
