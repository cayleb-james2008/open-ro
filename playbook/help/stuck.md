# When you are stuck

**Open this when** something does not work and the message did not help.
**Done when** it works, or the person knows in one plain sentence what is wrong and what happens next.

## First

1. Read the message again. It usually names the next step.
2. Run `./ro start`. It looks at everything and repairs what it can.
3. Look at what you changed last. Undo it. Does it work now? Then it is that.

## The computer

| What you see | Do |
| --- | --- |
| `./ro` is not found | You are in another folder. Go to the one with `START.md` in it. In the old Windows Command Prompt it is `.\ro` |
| A download fails | Check the internet and run it again. A school or work network may block it: use another one |
| Windows warns about a file | It should not happen with these tools. Do not click it away. Tell the person what the warning says |
| It worked yesterday | `./ro start`. Studio updates itself, and sometimes the switch for agents is off again |

## Roblox Studio

| What you see | Do |
| --- | --- |
| Studio does not answer | Is it open? Does it ask something, such as signing in? Then: `./ro clicks studio-link` |
| It answers, but not with this game | `./ro studio open` |
| The picture is black or empty | Studio's window is minimised or behind a locked screen. Open it and try again |
| The picture shows an old version | `./ro studio stop`, then `./ro play` |
| What was made by hand is gone | It is not gone. The build said what it left out and where the copy is, and no copy is ever deleted. `./ro studio keep Workspace.Castle` puts it in the game for good, also from a copy |

## The game

Find out where it goes wrong before you change anything.

1. `./ro studio log` shows the first error. Only the first one counts, the others usually follow from it.
2. Make it happen again, in as few steps as you can.
3. Follow it from the button to the server and back. Where is the last place it was still right? Look there: `./ro studio luau` runs a few lines in the running game.
4. Say what you think is wrong **before** you fix it. When the fix does not help, your idea was wrong. Take the fix out again.
5. It works: write a test in `tests/` that would have caught it.

## Three tries and still broken

Stop. A fourth try of the same kind will not help either.

- Is something you never checked really true? Test that first.
- Take the simple way: leave that part out, or do it differently.
- Look it up in Roblox's own guides: `create.roblox.com/docs`, with `.md` at the end of the address.

Then tell the person: "The trees do not fall over yet. I tried three ways. I left it out for now, everything else works." That is a fine message.

## Accounts

| What you see | Do |
| --- | --- |
| The key was refused | `./ro connect NAME --again`. The page shows which boxes have to be ticked |
| The key was in the chat | It is no longer secret. The person deletes it where they made it and makes a new one |
| Roblox asks for a robot check or a code | Only the person can do that |
| A game or picture was taken down | Read Roblox's message with them. Change what it is about. Do not upload the same thing again. [What to do next](rules.md#when-something-was-taken-down) |

## The person is not happy

Ask what bothers them most, and only that. Change it, show a picture, ask again. Do not explain why it was hard.

## It is a mistake in Open-Ro

Look if there is a newer version: `./ro update`. Worse than before? `./ro update --undo` goes back one version. Still wrong? Offer to report it on [the problems page](https://github.com/cayleb-james2008/open-ro/issues). Write what you did, what happened and what should have happened. Leave out names, keys, links to their game and everything else that is theirs, and show them the text before you send it.