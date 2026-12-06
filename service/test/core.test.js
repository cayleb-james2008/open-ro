import test from "node:test";
import assert from "node:assert/strict";
import { makeCredential, readCredential, seal, open, challengeOf, decide, authorize, limiter, loopbackPort, } from "../lib/core.js";

const env = { SECRET: "s".repeat(40), CLIENT_ID: "1" };
const A = "900000000000000001", B = "900000000000000002";

test("a credential names one server and cannot be forged, voided or revoked", () => {
  const c = makeCredential(env, A);
  assert.equal(c.split(".").length, 3);
  assert.ok(c.length >= 50, "passes Open-Ro's token shape check");
  assert.equal(readCredential(env, c), A);
  const [, e, s] = c.split(".");
  assert.equal(readCredential(env, `${Buffer.from(B).toString("base64url")}.${e}.${s}`), null, "swapped server");
  assert.equal(readCredential({ ...env, SECRET: "t".repeat(40) }, c), null);
  assert.equal(readCredential({ ...env, EPOCH: "1" }, c), null, "epoch bump voids all");
  assert.equal(readCredential({ ...env, REVOKED: `x,${A}` }, c), null);
  assert.equal(readCredential({ ...env, KILL: "1" }, c), null, "kill switch");
  assert.equal(readCredential({ ...env, ALLOWED_GUILDS: `${A}` }, c), A, "pinned to its owner's server");
  assert.equal(readCredential({ ...env, ALLOWED_GUILDS: B }, c), null, "not on the owner's list");
  assert.equal(readCredential(env, "a.b.c"), null);
});

test("sealed blobs expire, carry their kind and resist tampering", () => {
  const t = 1_000_000_000_000;
  const b = seal(env, "state", { port: 18960 }, 60, t);
  assert.equal(open(env, "state", b, t + 1000)?.port, 18960);
  assert.equal(open(env, "link", b, t + 1000), null, "wrong kind");
  assert.equal(open(env, "state", b, t + 61_000), null, "expired");
  assert.equal(open(env, "state", b.replace(/^./, "x"), t), null, "tampered");
  assert.equal(challengeOf("v"), challengeOf("v"));
  assert.notEqual(challengeOf("v"), challengeOf("w"));
  assert.equal(loopbackPort("18960"), 18960);
  assert.equal(loopbackPort("80"), null);
  assert.equal(loopbackPort("x"), null);
});

test("every route the local app uses is allowed for its own server", () => {
  for (const [m, p] of [["GET", `/guilds/${A}`], ["PATCH", `/guilds/${A}`], ["GET", `/guilds/${A}/roles`], ["POST", `/guilds/${A}/channels`],
    ["PATCH", `/guilds/${A}/roles/${B}`], ["PUT", `/guilds/${A}/onboarding`], ["POST", `/guilds/${A}/auto-moderation/rules`],
    ["PATCH", `/guilds/${A}/members/${B}`], ["PUT", `/guilds/${A}/bans/${B}`], ["PATCH", `/guilds/${A}/members/@me`],
    ["POST", `/channels/${B}/messages`], ["GET", `/channels/${B}/messages`], ["PUT", `/channels/${B}/messages/${A}/reactions/%F0%9F%8E%AB/@me`],
    ["POST", `/channels/${B}/threads`], ["PUT", `/channels/${B}/permissions/${A}`], ["GET", "/applications/@me"], ["GET", "/users/@me/guilds"]]) {
    assert.equal(decide(m, p, A).allow, true, `${m} ${p}`);
  }
});

test("another server, the bot's own profile and anything unlisted are refused", () => {
  for (const [m, p] of [["GET", `/guilds/${B}`], ["POST", `/guilds/${B}/channels`], ["DELETE", `/guilds/${A}`], ["POST", `/guilds/${A}/leave`],
    ["PATCH", "/users/@me"], ["PUT", "/users/@me/guilds/1"], ["DELETE", `/channels/${B}`], ["GET", "/users/123"], ["GET", "/gateway/bot"],
    ["GET", `/guilds/${A}/../${B}`], ["GET", `/guilds/${A}/members`], ["GET", "/oauth2/applications/@me"], ["POST", "/webhooks/1/abc"],
    ["DELETE", `/guilds/${A}/channels`], ["GET", `/guilds/${A}//roles`], ["GET", `/guilds/${A}/roles%2f..%2f${B}`]]) {
    assert.equal(decide(m, p, A).allow, false, `${m} ${p}`);
  }
});

test("the guild list is only the caller's, and a channel must belong to the caller's server", async () => {
  const d = decide("GET", "/users/@me/guilds", A);
  assert.deepEqual(d.allow && d.synth, [{ id: A }]);
  const ch = decide("POST", `/channels/${B}/messages`, A);
  assert.equal((await authorize(env, ch, async () => A)).allow, true);
  assert.equal((await authorize(env, ch, async () => "900000000000000009")).allow, false, "channel of someone else");
  assert.equal((await authorize(env, ch, async () => null)).allow, false, "unknown channel");
});

test("the limiter allows a burst then stops until the window passes", () => {
  let t = 0;
  const ok = limiter(3, 1000, () => t);
  assert.deepEqual([ok("a"), ok("a"), ok("a"), ok("a"), ok("b")], [true, true, true, false, true]);
  t = 1500;
  assert.equal(ok("a"), true);
});

test("the helper can clear a member's tap on a ticket or role button", () => {
  assert.ok(decide("DELETE", "/channels/1/messages/2/reactions/%F0%9F%8E%AB/900", "9").allow);
});
