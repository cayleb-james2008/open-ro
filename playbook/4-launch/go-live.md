# Go live

**Open this when** the person likes the game and wants to put it on Roblox (private, friends, or public).
**Done when** the game is live at the chosen stage and the person clearly knows who can join right now.

## Stage 1: Private (only them)

```sh
./ro connect roblox
./ro publish --note "first version"
```

`connect` opens a local page with exact clicks (never ask for keys in chat). `publish` uploads as private and prints the link so they can test on their own phone.

## Stage 2: Up to 10 friends

Pass [is it ready?](../3-check/ready.md) first.
- Age check: `./ro clicks age-check` (done on Roblox, never by you).
- Invite friends: `./ro clicks friends`.

Have them watch a friend play **without helping**, noting where they got stuck and when they laughed. Fix that before Stage 3.

## Stage 3: Public (16+ first)

1. Confirm `GameConfig.steps` tracks onboarding ([updates and numbers](../5-grow/updates-and-numbers.md)).
2. Attach Discord invite if ready.
3. Publish real [store page](store-page.md) art (automatic thumbnails do not get recommended).
4. `./ro clicks release` — account must be >=2 days old, age-checked, in good standing. Answer content maturity questions honestly.

Tell them plainly: *"Your game opens first to age-checked players 16+ and your trusted friends. Younger players unlock once Roblox approves the game under Kids and Select."*

## Stage 4: Under 16 (Kids and Select)

Start early (`./ro clicks all-ages`): full content rating questionnaire, age check + 2-step verification, Roblox Plus (2 months) or refundable 1,000 Robux fee, and **100 active 16+ players within 60 days** (or refundable 50,000 Robux fee). Current rules: [Kids and Select](https://create.roblox.com/docs/production/publishing/kids-and-select).

## First 48 hours & ongoing updates

- Open Wed/Thu, fix top issue, promote Friday. Check `./ro stats` daily (errors first, then biggest funnel drop).
- Enable Roblox auto-translation under **Localization** (**Capture text from experience UI while users play** + **Use Translated Content**).
- Ship updates with `./ro check`, `./ro play`, and `./ro publish --note "..."` (`--restart` moves active servers within 10m; `--undo` rolls back).
- Common failures: not age-checked / account <2 days; missing key scope (`./ro connect roblox --check`); saved but not live (File -> Publish in Studio).
