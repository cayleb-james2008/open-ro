import { open, challengeOf, makeCredential, limiter } from "../lib/core.ts";
import { env, json } from "../lib/hub.ts";

const ok = limiter(30, 60_000);

// Open-Ro trades the hand-back for the server's credential. Only the app that started the link holds the verifier.
export async function POST(req: Request) {
  if (!ok(req.headers.get("x-forwarded-for") ?? "?")) return json(429, { message: "Slow down." });
  const e = env();
  const body = await req.json().catch(() => ({}));
  const link = open(e, "link", String(body.blob ?? ""));
  if (!link || challengeOf(String(body.verifier ?? "")) !== link.challenge) return json(400, { message: "That link expired. Start again from Open-Ro." });
  return json(200, { credential: makeCredential(e, String(link.guild)), guild: link.guild });
}
