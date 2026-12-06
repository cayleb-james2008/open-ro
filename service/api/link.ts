import { seal, loopbackPort } from "../lib/core.ts";
import { env, json, PERMISSIONS } from "../lib/hub.ts";

// Open-Ro opens this in the owner's browser: it sends them to Discord's own Authorize page.
export function GET(req: Request) {
  const u = new URL(req.url);
  const port = loopbackPort(u.searchParams.get("port"));
  const challenge = u.searchParams.get("challenge") ?? "";
  if (!port || !/^[A-Za-z0-9_-]{43}$/.test(challenge)) return json(400, { message: "Open this from Open-Ro." });
  const e = env();
  const to = new URL("https://discord.com/oauth2/authorize");
  to.search = new URLSearchParams({
    client_id: e.CLIENT_ID, response_type: "code", scope: "bot identify", permissions: PERMISSIONS,
    redirect_uri: `${e.PUBLIC_URL ?? u.origin}/api/callback`, state: seal(e, "state", { port, challenge }, 900),
  }).toString();
  return Response.redirect(to.toString(), 302);
}
