# Is it ready?

**Open this when** other people are about to play it, for the first time or after a change.
**Done when** every line is a yes you have seen yourself. A line you cannot test: tell the person which one and why.

## Run these

```sh
./ro check
./ro play
./ro play --players 2
```

All three end without an error, and you opened the pictures. A test that did not run counts as failed.

## It works

- [ ] A new player gets from the spawn to the first reward without help.
- [ ] Progress is still there the next time. Studio never keeps it, so starting twice there proves nothing. Write a test: give somebody 60 coins, `world.leave(person)`, `world.join` with the same number, and they still have 60. Then do it once for real, in the private game on Roblox.
- [ ] `newSave` gives nothing that was only for testing.
- [ ] You can die, fall off and leave in the middle of something, and nothing breaks.
- [ ] Every button does something, and nothing says "coming soon". Every menu closes, with a finger, a mouse and a controller. What a key does, a finger can do too.
- [ ] Every menu looks right for somebody new, and for [somebody who owns everything](players.md#a-save-to-test-with) and has a billion coins.
- [ ] You won and you lost every round and boss once. Both times the game says what comes next, and nobody is left standing in an empty place.
- [ ] A clock on the screen reaches zero when the thing really happens, at most a second off.
- [ ] Two players at once: nobody can take, block or break what belongs to the other.
- [ ] Everybody gets a place. A game with four gardens lets four people in: `./ro page set --server-size 4`.
- [ ] Somebody who sends nonsense gets nothing ([safe and fair](safe.md)).

## It is clear

- [ ] Every building, character, prop and hero thing is a made [model](../2-build/models.md) in one style. `./ro play` does not call it blocks.
- [ ] The first picture shows what to do.
- [ ] There is one goal on the screen, eight words at most.
- [ ] No text is cut off, tiny or on top of other text.
- [ ] The words are for players. No "test", no "todo", no name of a file.

## It feels good

- [ ] Every action has something to see and to hear.
- [ ] The music is quiet and can be turned off.
- [ ] There is a next thing to want at every moment of the first ten minutes.
- [ ] A fresh agent answered the [questions about feel](feel.md), and [pretend players](players.md) played exactly this version.

## It holds up next to the best

- [ ] The [score table](polish.md#score-it-against-the-best) in `notes.md` was filled for exactly this version. Every line passes, or the person heard which does not.

## When many come

More players means more servers, and each runs the same game. What breaks then is what one server or a shared list was never asked to do. No test here can copy a crowd, so check these in the code:

- [ ] Nothing is saved on every click. `core` saves by itself, so your code adds no saving of its own. Roblox [limits how often a server may save](https://create.roblox.com/docs/cloud-services/data-stores/error-codes-and-limits).
- [ ] A list shared by all servers, such as a top list, is read and written on a timer, not for every player action ([top lists](../2-build/systems/top-lists.md)).
- [ ] A full server still runs well: fill every plot and count the [weight](phones.md). Nothing loops over every player sixty times a second.

## It can stay online

What really gets games closed, or things in them removed, as of December 2026:

- [ ] The person knows what in it belongs to somebody else. Many big games have famous characters and stay, until the company behind one complains. Or the company makes an offer: the game stays and pays it a share. [No answer within 14 days counts as yes](https://create.roblox.com/docs/ip-licensing/creators#review-a-license-offer).
- [ ] The person knows about released songs: a machine takes most of them out, even when the artist said yes.
- [ ] Players write only in Roblox's own chat, and what they type anywhere else goes through its filter. In autumn 2026 [games were closed](https://devforum.roblox.com/t/4923191) over this, some by mistake.
- [ ] No blood, bare skin or anything sexual in a picture: a machine looks at every one. In the icon and the wide pictures also [no hit, no gun pointed at anybody and no crosshair](https://create.roblox.com/docs/production/publishing/thumbnails#content-guidelines). A weapon at rest and scary things are fine.
- [ ] No betting, dating, hate or drugs. That can cost the whole account.
- [ ] The answers about the content fit the game as it is today. If not, Roblox can take its rating away, and then [nobody can play it](https://create.roblox.com/docs/production/promotion/content-maturity).
- [ ] What costs Robux says exactly what you get.

The first two are for the person to decide. Say the risk once, then do what they want.

## It is fast

- [ ] `./ro play` says the picture is light enough, and so does `./ro studio weight` in the fullest place ([fast on phones](phones.md)).

## If it is already live

- [ ] An old save still loads. See [updates](../5-grow/updates.md).
- [ ] You know how to go back: `./ro publish --undo`.

## What nobody has tried yet

Studio cannot show how the game runs on an old phone, what twenty people do at once, or if something bought with real Robux arrives. Tell the person which of these nobody has tried. Whatever goes wrong there becomes a test first: it fails, you fix the game, it passes.
