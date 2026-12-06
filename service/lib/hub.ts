import { type Env, readCredential, decide, authorize, limiter } from "./core.ts";

const API = "https://discord.com/api/v10";
export const PERMISSIONS = "19087640177782"; // same list as Open-Ro's own invite; never Administrator

export function env(): Env & { BOT_TOKEN: string; CLIENT_SECRET: string; PUBLIC_URL?: string } {
  const e = process.env;
  const need = (k: string) => e[k] || (() => { throw new Error(`${k} is not set`); })();
  return { SECRET: need("HUB_SECRET"), CLIENT_ID: need("CLIENT_ID"), CLIENT_SECRET: need("CLIENT_SECRET"), BOT_TOKEN: need("BOT_TOKEN"),
    REVOKED: e.REVOKED, EPOCH: e.EPOCH, KILL: e.KILL, ALLOWED_GUILDS: e.ALLOWED_GUILDS, PUBLIC_URL: e.PUBLIC_URL };
}

export const json = (status: number, body: unknown) => Response.json(body, { status, headers: { "cache-control": "no-store" } });
const perGuild = limiter(1200, 60_000);

const channelGuilds = new Map<string, string>(); // a channel never changes server
async function channelGuild(e: ReturnType<typeof env>, id: string): Promise<string | null> {
  const hit = channelGuilds.get(id);
  if (hit) return hit;
  const r = await fetch(`${API}/channels/${id}`, { headers: { Authorization: `Bot ${e.BOT_TOKEN}` } });
  if (!r.ok) return null;
  const g = (await r.json()).guild_id;
  if (typeof g === "string") channelGuilds.set(id, g);
  return typeof g === "string" ? g : null;
}

/** The proxy: Open-Ro talks to this as if it were Discord, with its server credential as the "bot token". */
export async function proxy(req: Request, path: string): Promise<Response> {
  const e = env();
  const cred = /^Bot (\S+)$/.exec(req.headers.get("authorization") ?? "")?.[1] ?? "";
  const guild = readCredential(e, cred);
  if (!guild) return json(401, { message: "401: Unauthorized", code: 0 });
  if (!perGuild(guild)) return json(429, { message: "You are being rate limited.", retry_after: 30, global: false });
  const d = await authorize(e, decide(req.method, path, guild), (id) => channelGuild(e, id));
  if (!d.allow) return json(d.status, { message: d.why, code: 0 });
  if (d.synth) return json(200, d.synth);
  const headers: Record<string, string> = { Authorization: `Bot ${e.BOT_TOKEN}`, "User-Agent": "OpenRO-Hub (https://github.com/cayleb-james2008/open-ro)" };
  for (const h of ["content-type", "x-audit-log-reason"]) if (req.headers.get(h)) headers[h] = req.headers.get(h)!;
  const hasBody = !["GET", "HEAD"].includes(req.method);
  const r = await fetch(`${API}${path}${new URL(req.url).search}`, { method: req.method, headers, body: hasBody ? await req.arrayBuffer() : undefined });
  const out = new Headers({ "cache-control": "no-store", "content-type": r.headers.get("content-type") ?? "application/json" });
  if (r.headers.get("retry-after")) out.set("retry-after", r.headers.get("retry-after")!);
  return new Response(r.status === 204 ? null : await r.arrayBuffer(), { status: r.status, headers: out });
}
