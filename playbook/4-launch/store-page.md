# The game's page

**Open this when** publishing publicly, or when impressions are high and plays are low.
**Done when** a stranger glancing at the icon/thumbnail and title for two seconds knows what you do in the game.

```sh
./ro page show
```

## 1. Wide thumbnails (`1920x1080`, <3 MB, 3–5 distinct ideas)

- **Close-up action:** 1–2 clear subjects filling the frame. Small-next-to-giant reads best.
- **Simple, high-contrast background:** Tested at phone size, clean backgrounds communicate ~4× faster than busy ones.
- **Text:** None, or 1–3 huge words (`GROWS OFFLINE`, `+$8,500`, `BEFORE / AFTER`). Keep letters >=10% of image height.
- **Strict Dec 2026 rule (icon + thumbnails):** **Never show a hit/punch, a gun aimed at someone or the viewer, a crosshair, blood, or bare skin.** Since **December 11, 2026**, Roblox automatically replaces violating thumbnails and icons — leaving the game unrecommended ([notice](https://devforum.roblox.com/t/5027988), [guidelines](https://create.roblox.com/docs/production/publishing/thumbnails#content-guidelines)).
- **True to the game:** Misleading art tanks first-minute retention and discovery.

Capture HUD-free shots in Studio:
```sh
./ro studio view computer
./ro studio shot --clean --camera 6 3 10 --look 0 5 0
./ro page picture thumbnail big-lemon.png falling-lemon.png island.png
./ro page picture icon lemon-face.png
```

Uploading 2–5 thumbnails enables Roblox A/B testing automatically. Once each hits ~1,000 views, replace the weakest.

## 2. Would somebody pick it?

Put your thumbnail/icon/title small in a row beside the three `bar/` games with no hint which is yours. Ask **five fresh agents** (shuffled order): *"Which one do you click, and what do you do in it?"* Pass when yours gets >=2 picks and every picker accurately names the gameplay.

## 3. Icon (`512x512`), Title & Description

- **Icon:** One face or hero object filling the square; no text needed. Seasonal flair (e.g., hat/snow) lifts clicks — remove when the season ends.
- **Title:** Action verb first (`"Grow a Lemon Island"`), ~15–20 chars (phone truncation). Put tags like `[UPDATE]` or `[BETA]` in brackets and change only the tag, never the core name. Avoid `"FREE"`, `"Robux"`, and `"Roblox"`.
- **Description (~90 words):** One-line hook + 4–8 short bullet lines + current code/update. **No links and never write external chat-app names** (Roblox turns the whole text to `####`). Set invite via `./ro page set --discord LINK` and copy via `./ro page set --description-file FILE`.
