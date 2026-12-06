// Open-Ro Discord hub: one shared bot, many servers. Everything here is pure so it can be tested
// without Discord. The one rule: a credential names one server, and nothing else is reachable with it.
import { createHmac, createHash, timingSafeEqual } from "node:crypto";

export type Env = {
  SECRET: string;           // signs credentials, state and link blobs
  CLIENT_ID: string;
  REVOKED?: string;         // comma list of server ids cut off
  EPOCH?: string;           // bump to void every credential
  KILL?: string;            // "1" stops all proxying
  ALLOWED_GUILDS?: string;  // comma list; when set, only these servers can link or be reached
};

const b64u = (b: Buffer | string) => Buffer.from(b).toString("base64url");
const mac = (secret: string, data: string) => createHmac("sha256", secret).update(data).digest("base64url");
const same = (a: string, b: string) => a.length === b.length && timingSafeEqual(Buffer.from(a), Buffer.from(b));
const snowflake = (s: unknown): s is string => typeof s === "string" && /^\d{15,20}$/.test(s);

/** The credential Open-Ro stores in place of a bot token. Shaped like a token (three dotted parts). */
export function makeCredential(env: Env, guild: string): string {
  if (!snowflake(guild)) throw new Error("bad guild");
  const head = `${b64u(guild)}.${b64u(env.EPOCH ?? "0")}`;
  return `${head}.${mac(env.SECRET, `cred|${head}`)}`;
}

/** An owner can pin the hub to their own servers; unset means any server that completes the Authorize flow. */
export function allowed(env: Env, guild: string): boolean {
  const list = (env.ALLOWED_GUILDS ?? "").split(",").map((s) => s.trim()).filter(Boolean);
  return list.length === 0 || list.includes(guild);
}

/** The server a credential names, or null if it is forged, voided, revoked or the hub is off. */
export function readCredential(env: Env, cred: string): string | null {
  if (env.KILL === "1") return null;
  const parts = cred.split(".");
  if (parts.length !== 3) return null;
  const [g, e, sig] = parts;
  if (!same(sig, mac(env.SECRET, `cred|${g}.${e}`))) return null;
  const guild = Buffer.from(g, "base64url").toString();
  if (!snowflake(guild)) return null;
  if (Buffer.from(e, "base64url").toString() !== (env.EPOCH ?? "0")) return null;
  if ((env.REVOKED ?? "").split(",").map((s) => s.trim()).includes(guild)) return null;
  return allowed(env, guild) ? guild : null;
}

/** Signed, expiring blobs: the OAuth state and the hand-back code. */
export function seal(env: Env, kind: string, body: Record<string, unknown>, ttlSecs: number, now = Date.now()): string {
  const p = b64u(JSON.stringify({ ...body, k: kind, x: Math.floor(now / 1000) + ttlSecs }));
  return `${p}.${mac(env.SECRET, `seal|${p}`)}`;
}
export function open(env: Env, kind: string, blob: string, now = Date.now()): Record<string, unknown> | null {
  const [p, sig] = blob.split(".");
  if (!p || !sig || !same(sig, mac(env.SECRET, `seal|${p}`))) return null;
  try {
    const v = JSON.parse(Buffer.from(p, "base64url").toString());
    return v.k === kind && typeof v.x === "number" && v.x >= Math.floor(now / 1000) ? v : null;
  } catch {
    return null;
  }
}

/** PKCE-style: the hand-back is useless without the verifier only the local app holds. */
export const challengeOf = (verifier: string) => createHash("sha256").update(verifier).digest("base64url");
export const loopbackPort = (p: unknown): number | null => {
  const n = Number(p);
  return Number.isInteger(n) && n >= 1024 && n <= 65535 ? n : null;
};

// ------------------------------------------------------------------ what a credential may do

export type Decision =
  | { allow: true; guild: string; channel?: string; synth?: unknown }
  | { allow: false; status: number; why: string };

const deny = (why: string, status = 403): Decision => ({ allow: false, status, why });

/** `/guilds/{g}/<tail>` patterns, by method. Anything not listed is refused. */
const GUILD_TAILS: [RegExp, string[]][] = [
  [/^$/, ["GET", "PATCH"]],
  [/^\/channels$/, ["GET", "POST"]],
  [/^\/roles$/, ["GET", "POST"]],
  [/^\/roles\/\d+$/, ["PATCH"]],
  [/^\/onboarding$/, ["GET", "PUT"]],
  [/^\/welcome-screen$/, ["GET", "PATCH"]],
  [/^\/auto-moderation\/rules$/, ["GET", "POST"]],
  [/^\/auto-moderation\/rules\/\d+$/, ["PATCH"]],
  [/^\/scheduled-events$/, ["GET", "POST"]],
  [/^\/webhooks$/, ["GET"]],
  [/^\/threads\/active$/, ["GET"]],
  [/^\/bans\/\d+$/, ["PUT", "DELETE"]],
  [/^\/members\/\d+$/, ["PATCH", "DELETE"]],
  [/^\/members\/@me$/, ["PATCH"]],
  [/^\/members\/\d+\/roles\/\d+$/, ["PUT", "DELETE"]],
];

/** `/channels/{id}/<tail>` patterns, by method. The channel must belong to the credential's server. */
const CHANNEL_TAILS: [RegExp, string[]][] = [
  [/^$/, ["GET", "PATCH"]],
  [/^\/messages$/, ["GET", "POST"]],
  [/^\/messages\/\d+$/, ["GET", "PATCH", "DELETE"]],
  [/^\/messages\/\d+\/reactions\/[^/]+(\/@me)?$/, ["GET", "PUT", "DELETE"]],
  [/^\/threads$/, ["POST"]],
  [/^\/threads\/archived\/public$/, ["GET"]],
  [/^\/thread-members\/\d+$/, ["PUT"]],
  [/^\/permissions\/\d+$/, ["PUT"]],
  [/^\/webhooks$/, ["GET", "POST"]],
];

/** Decide a request. `path` starts after the API version, e.g. `/guilds/123/roles`. Never trusts anything but the credential. */
export function decide(method: string, path: string, guild: string): Decision {
  const m = method.toUpperCase();
  if (path.includes("..") || path.includes("//") || /%(2e|2f|5c|00)/i.test(path)) return deny("odd path");
  if (path === "/applications/@me" && m === "GET") return { allow: true, guild };
  if (path === "/users/@me" && m === "GET") return { allow: true, guild };
  if (path === "/users/@me/guilds" && m === "GET") return { allow: true, guild, synth: [{ id: guild }] };
  if (path.startsWith("/users/@me")) return deny("the shared bot's own profile is not editable");
  let g = /^\/guilds\/(\d+)(.*)$/.exec(path);
  if (g) {
    if (g[1] !== guild) return deny("another server");
    return GUILD_TAILS.some(([re, ms]) => re.test(g![2]) && ms.includes(m)) ? { allow: true, guild } : deny("not allowed");
  }
  g = /^\/channels\/(\d+)(.*)$/.exec(path);
  if (g) {
    return CHANNEL_TAILS.some(([re, ms]) => re.test(g![2]) && ms.includes(m)) ? { allow: true, guild, channel: g[1] } : deny("not allowed");
  }
  return deny("not allowed");
}

/** A forwarded request may only touch the caller's server; a channel is checked against Discord's own answer. */
export async function authorize(env: Env, d: Decision, channelGuild: (id: string) => Promise<string | null>): Promise<Decision> {
  if (!d.allow || !d.channel) return d;
  return (await channelGuild(d.channel)) === d.guild ? d : deny("another server");
}

/** A fixed-window counter per credential: a stand-in until the hub has a shared store. */
export function limiter(max: number, windowMs: number, now = () => Date.now()) {
  const seen = new Map<string, { at: number; n: number }>();
  return (key: string) => {
    const t = now();
    const e = seen.get(key);
    if (!e || t - e.at >= windowMs) {
      seen.set(key, { at: t, n: 1 });
      return true;
    }
    return ++e.n <= max;
  };
}
