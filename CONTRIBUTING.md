# Helping with Open-Ro

Thank you. You do not have to be a programmer: the most useful thing is to watch somebody use it and tell us where they got stuck.

## Report a problem

[Open an issue](https://github.com/cayleb-james2008/open-ro/issues/new/choose). Say what you asked for, what happened, and which AI app and computer you have. Please leave out keys, real names and links to somebody's private game.

Found something that could give away a key, spend money or harm a child? Do not write it in public: see [SECURITY.md](SECURITY.md).

## Change a guide

The guides are for AI agents, and what comes out of them is read by people who have never coded.

- One guide, one job. It starts with **Open this when** and **Done when**.
- Short sentences and everyday words. An example is better than a rule.
- A fact about Roblox, Discord or TikTok needs a link to their own page. Without one, write that it is a guess.
- Every command in it has to exist. `tests/test_docs.py` checks that, and all links.
- A real game may be named when the guide says what it does well, with a link. No names of real people, and no brands in example games.

The best test: give your version to an agent that has not seen it, ask it something a twelve-year-old would ask, and see what it does.

## Change the code

```sh
python3 -m unittest discover -s tests
```

That tests the commands, the guides, the starter and the showroom. `./ro start` first, because some of it needs the free tools.

- Python 3.9 or newer with nothing to install, on Windows, Mac and Linux.
- One job per file, under about 300 lines.
- A mistake somebody can fix is a `store.Stop` with the next step in it, never a crash.
- Money goes through `openro/limits.py`, keys through `openro/store.py`. No other way in.
- A bug comes with a test that failed before you fixed it.
- Do not add something because it might be useful one day.

Working with an agent? Send it this page and [AGENTS.md](AGENTS.md).

## Add an effect, a model or a sound

Only things you made yourself, or that are free for everybody to use and change, with a link to where that is written. Then see [showroom/README.md](showroom/README.md).

## What happens then

Every change is tested on all three kinds of computers. Small ones are looked at first. What you contribute is under the [MIT license](LICENSE), like the rest.