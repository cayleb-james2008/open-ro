import { open, seal, allowed } from "../lib/core.js";
import { env, json } from "../lib/hub.js";

// Discord sends the owner back here. The server comes from Discord's answer to the code exchange,
// never from the address, which anyone can edit.
export async function GET(req ) {
  const u = new URL(req.url);
  const e = env();
  const st = open(e, "state", u.searchParams.get("state") ?? "");
  const code = u.searchParams.get("code");
  if (!st || !code) return json(400, { message: "That link expired. Start again from Open-Ro." });
  if (!e.CLIENT_SECRET) return json(503, { message: "The helper is not configured yet." });
  const r = await fetch("https://discord.com/api/v10/oauth2/token", {
    method: "POST", headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ client_id: e.CLIENT_ID, client_secret: e.CLIENT_SECRET, grant_type: "authorization_code", code,
      redirect_uri: `${e.PUBLIC_URL ?? u.origin}/api/callback` }),
  });
  const grant = r.ok ? await r.json() : {};
  const guild = grant.guild?.id;
  if (typeof guild !== "string") return json(400, { message: "Discord did not confirm a server. Start again from Open-Ro." });
  // The credential carries ban and role powers, so only the server's owner gets one.
  const me = await fetch("https://discord.com/api/v10/users/@me", { headers: { authorization: `Bearer ${grant.access_token}` } });
  if (!me.ok || (await me.json()).id !== grant.guild.owner_id) return json(403, { message: "Only the server's owner can connect it. Sign in to Discord as the owner and start again." });
  if (!allowed(e, guild)) return json(403, { message: "This helper is private to its owner's servers." });
  const blob = seal(e, "link", { guild, challenge: st.challenge }, 300);
  return Response.redirect(`http://127.0.0.1:${st.port}/#discord_link=${blob}`, 302);
}
