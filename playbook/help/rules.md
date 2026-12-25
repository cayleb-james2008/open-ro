# What is really allowed

**Open this when** the person asks "may I do this?" or you are about to refuse something over a Roblox rule.
**Done when** they know both the written rule and real enforcement practice, and have decided.

*Status snapshot: December 2026 (not legal advice).*

## What actually removes games

1. **Copied files or unpermitted IP takedowns:** Roblox removes first and listens later.
2. **Sexual/undressed content** (including inside free models or AI-generated creatures): strict automated enforcement.
3. **Custom chat or unfiltered player text** (must use Roblox chat + `TextService:FilterStringAsync`).
4. **Off-platform links or incentives:** never reward players for joining Discord or following externally.
5. **Malicious free models:** always strip scripts with `./ro studio keep`.

## What is fine (common false alarms)

- **Genre inspiration** built with your own code/assets (just avoid copycat names/thumbnails that trigger reduced exposure).
- **Fighting/mild scary themes** when content maturity answers are truthful.
- **Weapons/scary creatures in thumbnails** (as long as there is **no hit/punch, no gun pointed at someone/viewer, no crosshair, no blood** — Dec 11, 2026 rule).
- One emoji/tag in the title, and `"Join our community server"` in the description (link placed in the dedicated field via `./ro page set --discord LINK`).

## Gray areas (inform once, let the person decide)

- **Famous characters / brands:** Enforcement depends on the rights holder. State the risk once (can stay up or be removed overnight), note [Roblox's official license catalog](https://create.roblox.com/explore/licenses) (18+ owner accepts, revenue share), then follow the person's choice.
- **`"Roblox"` in game title:** Avoid it — old games have been taken down for it.
- **Paid random items (Robux eggs/wheels):** Show exact odds summing to 100% before purchase and hide where `session.noLuck` is true ([economy and shop](../2-build/economy-and-shop.md)).
- **Short videos:** On TikTok, enable **Disclose commercial content -> Your brand** for your own game; label realistic AI audio/visuals when in doubt; use commercial-cleared or CC0 audio.

## If something is taken down

1. Read the exact moderation notice together (image vs. game vs. account).
2. Do **not** re-upload the same thing or make an alt account.
3. Fix the flagged issue, then submit one short, polite appeal at [roblox.com/report-appeals](https://www.roblox.com/report-appeals).
