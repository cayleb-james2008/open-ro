---
type: workflow
status: active
updated: 2026-12-15
---

# Policy, moderation and localization
Skills: `content-safety`.
proposed(claude, 2026-12-15): the method below is a suggestion, not an owner gate. Roblox facts carry their source; owner rules are in [standing rules](../rules/standing-rules.md).


## Player text
- Anything a player types that others can see (pet or base names, signs, trade notes) goes to the server, through `TextService:FilterStringAsync(text, userId)`, then `GetNonChatStringForBroadcastAsync` or `GetNonChatStringForUserAsync` ([text filtering](https://create.roblox.com/docs/ui/text-filtering)).
- If filtering errors, show nothing. Games that skip filtering can be taken down. `TextChatService` filters chat itself.
- Images: [checks](../checks/README.md).

## Publishing and audience
- With no age-restricted content, one question publishes to 16+ in most regions. Roblox Kids and Select need the full Maturity and Compliance questionnaire and, since 19 Nov 2026, 100 highly engaged players ([publishing](https://devforum.roblox.com/t/4930524)).
- Answer the questionnaire from what is really in the game (violence, fear, paid random items) and redo it when an update changes that.
- Random paid items: [37](37-monetization.md).

## Trading safety
- Check `IsPaidItemTradingAllowed` from `PolicyService` for anything bought with Robux.
- Both players see the final offer and confirm; any change clears both confirms.
- The server checks ownership at the moment of the swap, moves both sides in one step, saves, and logs it. Cancel on leave. Items in a trade cannot be sold or used.
- Test duplication: trade while leaving, selling, or opening a second trade.

## Localization
- Turn on [automatic translation](https://create.roblox.com/docs/production/localization/automatic-translations) and Automatic Text Capture early.
- Whole sentences in one string, not glued pieces; no words baked into images; leave room for longer text on phones.
- Set `AutoLocalize` off on player names and player-written text.
