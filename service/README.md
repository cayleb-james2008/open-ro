# Open-Ro Discord hub

One small Vercel project per owner. It holds that owner's Discord bot and lets only their Open-Ro act on only their servers.
Open-Ro's agent deploys this to the owner's own Vercel account; nothing here is shared between owners.

Deploy only with `vercel deploy --prod` from this folder. Do not connect the Vercel project to a Git repository: a push would replace the helper with the repository root.

Environment (set on the owner's Vercel project):

| Name | What |
|---|---|
| `HUB_SECRET` | long random string; signs credentials |
| `CLIENT_ID`, `CLIENT_SECRET` | the owner's Discord application |
| `BOT_TOKEN` | the owner's bot token |
| `ALLOWED_GUILDS` | optional comma list of server ids; when set, no other server can link |
| `REVOKED`, `EPOCH`, `KILL` | cut off servers, void all credentials, stop everything |

In the Discord application: turn on "Requires OAuth2 Code Grant" and add `https://<project>.vercel.app/api/callback` as a redirect.

`npm test` runs the checks, including that one server can never reach another.
