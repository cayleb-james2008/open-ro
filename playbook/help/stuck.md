# When you are stuck

**Open this when** a command or Studio step fails and its output did not solve it.
**Done when** it works, or the person has one plain-English sentence naming what is blocked and the next step.

## 1. First checks

1. Re-read the full command output — it usually names the next command.
2. Run `./ro start` to verify and repair helper tools.
3. Undo your last change to confirm whether it caused the failure.

## 2. Common problems

| Symptom | Fix |
| --- | --- |
| `./ro` not found | `cd` into the Open-Ro folder (containing `START.md`). On Windows CMD use `.\ro` |
| Studio doesn't respond | Confirm Studio is open, signed in, and not behind a dialog; run `./ro clicks studio-link` |
| Wrong game open in Studio | `./ro studio open` |
| Black or empty screenshot | Studio is minimized or behind a locked screen — bring it visible and retry |
| Stale game version | `./ro studio stop`, then `./ro play` |
| Hand-made model vanished | Check build output for the backup path; lock it in with `./ro studio keep Workspace.Model` |
| Key rejected / leaked | `./ro connect NAME --again` (if pasted in chat, revoke it and generate a new one) |
| Robot check / 2FA prompt | Only the person can complete it |

## 3. Debugging a broken game

1. `./ro studio log` — fix the **first** error first.
2. Reproduce in minimal steps; inspect live state with `./ro studio luau`.
3. State your hypothesis **before** editing. If the fix fails, revert it.
4. Once fixed, add a regression test in `tests/`.

## 4. Three-strike rule

After **three** failed tries on the same approach, **stop**. Test your premise, check current docs (`create.roblox.com/docs/...md`), or take a simpler design. Tell the person plainly what you left out and what works.

## 5. Open-Ro CLI bug

Try `./ro update` (or `./ro update --undo` if an update regressed). Still broken? Draft an issue for [GitHub Issues](https://github.com/cayleb-james2008/open-ro/issues) without keys, links, or private data, and show it before posting.
