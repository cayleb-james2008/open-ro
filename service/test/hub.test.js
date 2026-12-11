import test from "node:test";
import assert from "node:assert/strict";

process.env.HUB_SECRET = "s".repeat(40); process.env.CLIENT_ID = "111"; process.env.CLIENT_SECRET = "cs"; process.env.BOT_TOKEN = "REAL-BOT-TOKEN";
const { makeCredential, seal, challengeOf } = await import("../lib/core.js");
const { proxy } = await import("../lib/hub.js");
const { GET: callback } = await import("../api/callback.js");
const { POST: redeem } = await import("../api/redeem.js");
const { GET: link } = await import("../api/link.js");

const A = "900000000000000001", B = "900000000000000002";
const env = { SECRET: "s".repeat(40), CLIENT_ID: "111" };
const calls = [];
const realFetch = globalThis.fetch;
function stub(handler ) {
  globalThis.fetch = (async (url , init = {}) => { calls.push({ url, init }); return handler(url, init); }) ;
}
test.after(() => { globalThis.fetch = realFetch; });
const req = (method , path , cred , body ) =>
  new Request(`https://hub.example/api/v10${path}`, { method, body, headers: cred ? { authorization: `Bot ${cred}`, "content-type": "application/json" } : {} });

test("the proxy swaps in the real bot token only for allowed calls on the caller's own server", async () => {
  const cred = makeCredential(env, A);
  stub((url) => url.endsWith(`/channels/${B}`) ? Response.json({ guild_id: A }) : Response.json({ ok: true }));
  calls.length = 0;
  const ok = await proxy(req("POST", `/channels/${B}/messages`, cred, '{"content":"hi"}'), `/channels/${B}/messages`);
  assert.equal(ok.status, 200);
  const sent = calls.at(-1) ;
  assert.equal(sent.url, `https://discord.com/api/v10/channels/${B}/messages`);
  assert.equal((sent.init.headers ).Authorization, "Bot REAL-BOT-TOKEN");
  assert.ok(!JSON.stringify(sent).includes(cred), "the customer's credential is never forwarded");
});

test("another server's channel, a forged credential and the bot's profile are refused before Discord is asked to act", async () => {
  const cred = makeCredential(env, A);
  const C = "900000000000000077";
  stub((url) => url.endsWith(`/channels/${C}`) ? Response.json({ guild_id: "900000000000000009" }) : Response.json({ leaked: true }));
  calls.length = 0;
  assert.equal((await proxy(req("POST", `/channels/${C}/messages`, cred, "{}"), `/channels/${C}/messages`)).status, 403);
  assert.equal((await proxy(req("GET", `/guilds/${B}/roles`, cred), `/guilds/${B}/roles`)).status, 403);
  assert.equal((await proxy(req("PATCH", "/users/@me", cred, '{"username":"x"}'), "/users/@me")).status, 403);
  assert.equal((await proxy(req("GET", "/guilds/1/roles", "x.y.z"), "/guilds/1/roles")).status, 401);
  assert.equal((await proxy(req("GET", "/guilds/1/roles"), "/guilds/1/roles")).status, 401);
  assert.deepEqual(calls.filter((c) => !c.url.endsWith(`/channels/${C}`)), [], "nothing was forwarded");
  const list = await proxy(req("GET", "/users/@me/guilds", cred), "/users/@me/guilds");
  assert.deepEqual(await list.json(), [{ id: A }]);
});

test("linking: the server comes from Discord's answer, the hand-back needs the app's verifier", async () => {
  const verifier = "v".repeat(43), challenge = challengeOf(verifier);
  const start = link(new Request(`https://hub.example/api/link?port=18960&challenge=${challenge}`));
  const to = new URL(start.headers.get("location") );
  assert.equal(to.origin + to.pathname, "https://discord.com/oauth2/authorize");
  assert.equal(to.searchParams.get("scope"), "bot identify");
  assert.ok(!to.searchParams.get("permissions") .includes("8") || to.searchParams.get("permissions") === "19087640177782");
  const state = to.searchParams.get("state") ;
  assert.equal(link(new Request(`https://hub.example/api/link?port=80&challenge=${challenge}`)).status, 400, "only loopback ports");

  stub(() => Response.json({ guild: { id: A }, access_token: "x" }));
  // A tampered address cannot name another server: guild_id in the query is ignored.
  const back = await callback(new Request(`https://hub.example/api/callback?code=c&state=${encodeURIComponent(state)}&guild_id=${B}`));
  const loc = back.headers.get("location") ;
  assert.match(loc, /^http:\/\/127\.0\.0\.1:18960\/#discord_link=/);
  const blob = loc.split("discord_link=")[1];
  const post = (body ) => redeem(new Request("https://hub.example/api/redeem", { method: "POST", body: JSON.stringify(body) }));
  assert.equal((await post({ blob, verifier: "w".repeat(43) })).status, 400, "wrong verifier");
  const good = await (await post({ blob, verifier })).json();
  assert.equal(good.guild, A);
  const { readCredential } = await import("../lib/core.js");
  assert.equal(readCredential(env, good.credential), A);
  assert.equal((await callback(new Request("https://hub.example/api/callback?code=c&state=forged"))).status, 400);
  stub(() => Response.json({ message: "bad" }, { status: 400 }));
  assert.equal((await callback(new Request(`https://hub.example/api/callback?code=c&state=${encodeURIComponent(state)}`))).status, 400, "no server from Discord, no link");
  process.env.ALLOWED_GUILDS = B;
  stub(() => Response.json({ guild: { id: A } }));
  assert.equal((await callback(new Request(`https://hub.example/api/callback?code=c&state=${encodeURIComponent(state)}`))).status, 403, "a private hub turns other servers away");
  delete process.env.ALLOWED_GUILDS;
  void seal;
});

test("the rewrite's own p parameter is not passed on to Discord; real query parameters are", async () => {
  const cred = makeCredential(env, A);
  stub((url) => url.endsWith(`/channels/${B}`) ? Response.json({ guild_id: A }) : Response.json([]));
  calls.length = 0;
  const viaRewrite = new Request(`https://hub.example/api/proxy?p=channels/${B}/messages&limit=50`,
    { method: "GET", headers: { authorization: `Bot ${cred}` } });
  assert.equal((await proxy(viaRewrite, `/channels/${B}/messages`)).status, 200);
  assert.equal(calls.at(-1).url, `https://discord.com/api/v10/channels/${B}/messages?limit=50`);
  calls.length = 0;
  const bare = new Request(`https://hub.example/api/proxy?p=channels/${B}/messages`, { method: "GET", headers: { authorization: `Bot ${cred}` } });
  await proxy(bare, `/channels/${B}/messages`);
  assert.equal(calls.at(-1).url, `https://discord.com/api/v10/channels/${B}/messages`);
});
