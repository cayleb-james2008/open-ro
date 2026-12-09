# Discord
Skills: `launch-loop` (for what to announce). Voice and templates: `discord-announcement-templates.md`. Voice samples: the study notes the owner pasted (casual teen-run Roblox anime server).

**Every game has exactly one server, and the mapping lives in `state/<game>.md`:** server (guild id), permanent invite and its expiry, channels, ping roles, bot. That file is the only source for where a post goes.

1. The agent runs the server under its own alias (setup, moderation, announcements, events). The developer is a separate human who may chat or stay silent.
2. Set up roles, opt-in ping roles, channels, rules, then link it in the game's Roblox Social Links. That link must be a permanent invite. A widget invite (Server Settings, Widget) expires in about 24 hours, so read the invite's `expires_at` before saving it and never leave a widget code in a page, listing, post or doc as if it were permanent. If all you have is an expiring code, say so and get a permanent invite before it goes anywhere public.
3. **Resolve the mapping before every post.** Name the game and the server/channel from `state/<game>.md` and check they match. If a game has no mapping, or two games share a server, stop and ask: never fall back to a global default, "the main server" or "the latest server". Never post a game's news, codes or links in another game's server.
4. Announce every update, code, event and maintenance with the templates. Pings only for opt-in roles, never everyone/here; noisy reminders at most twice an hour.
5. No real franchise names or character names in any public text. Use ACX-style titles.
6. A permanent nameless bot invite needs a bot-created invite or a vanity URL. Creating the bot's OAuth invite needs the owner once (Discord CAPTCHA); list it as NEEDS-OWNER instead of working around it.
