# Go live

**Open this when** the person likes the game and wants to play it on Roblox, with friends or with everybody.
**Done when** the game is where they want it, and they know who can play it now and who cannot yet.

There are four steps, and a game can stay on any of them for as long as they like.

Step 1 is private, so it can happen any time. Before step 2, do [make it as good as the best](../3-check/polish.md) until it passes.

## Step 1: on Roblox, only for them

They need to be signed in and to give you a key once. The key lets you work on their games and nothing else, and you never see it.

```sh
./ro connect roblox
./ro publish --note "first version"
```

`connect` opens a page on their computer with every click on it. Tell them: "A page just opened. Follow it, and tell me when it says connected."

`publish` puts the game on Roblox as a private game and prints a link. Now they can play it on their own phone.

## Step 2: up to 10 friends

Best way to find out what is fun, and nobody has to be 16 for it. Go through [is it ready?](../3-check/ready.md) first.

- They do Roblox's age check: `./ro clicks age-check`. Roblox does it, you never see it.
- They invite friends: `./ro clicks friends`. A friend needs the age check too, and has to be about as old as they are or a trusted friend.

Then ask them to watch a friend play **without helping**, and to tell you two things: where they got stuck, and when they laughed. Fix that before step 3.

## Step 3: everybody of 16 and over

In this order:

1. Name what you want to count in `GameConfig.steps` ([numbers](../5-grow/numbers.md)).
2. A Discord server, if they want one. Its invite belongs on the page.
3. A [page](store-page.md) that people want to click. A game with only an automatic picture is not recommended to anybody.
4. `./ro clicks release`. Roblox wants an account that is at least two days old, in good standing and age-checked. It asks for the type of game, which can be changed once in 30 days, and what is in it. Answer for the strongest thing anybody can see, and again when an update changes that.

Say this honestly, before they press the button:

> Your game will be open to everyone who is 16 or older and did Roblox's age check, and to your trusted friends of any age. Others can join once Roblox has let the game through for younger players too. We can work on that together, it takes some weeks.

That is Roblox's rule for every new game. Nobody of 13 can bring their class this way: classmates come in through step 2, as trusted friends, or when their parents allow this one game in Roblox's parental controls.

## Step 4: younger players too

Start this early, it takes weeks: `./ro clicks all-ages`. In short, Roblox wants

- the full list of questions about the game answered truthfully (you can prepare the answers)
- an age check: under 18 a face scan is enough, from 18 on it is an ID. And two-step sign-in
- Roblox Plus for two months in a row, or 1,000 Robux once. Roblox gives them back later, unless the game is removed for good. One of its pages says after 90 days, another says when 25 very active players have kept playing for 60 days
- 100 different players of 16 and over within 60 days who are very active on Roblox. It looks at how old their accounts are, what they play and what they spend anywhere on Roblox. Or a refundable fee of 50,000 Robux

So people who play a lot have to find yours: a good [page](store-page.md) and [videos](videos.md). Then Roblox looks at the game one last time. It says up to 48 hours. Makers report anything from one day to more than five weeks, so promise nobody a date. The current rules: [Kids and Select](https://create.roblox.com/docs/production/publishing/kids-and-select).

## The first two days

Open it on a Wednesday or Thursday, fix the worst, and tell people on Friday.

- **After ten minutes:** join from the public link and play the first minute. On Creator Hub, **Analytics**, **View Events** shows whether steps arrive.
- **Every morning:** `./ro stats`. Errors first, then the step where most people stop. Fix that one thing, publish, and look at the next.
- **The wrong players came?** Change the picture before you change the game.
- **Hardly anybody came?** That is normal, and not held against a game. No ads yet.
- **Other languages:** Roblox translates the words in a game for free. On [their games](https://create.roblox.com/dashboard/creations) the person opens the game's **Localization**, and under **Settings** switches on **Capture text from experience UI while users play** and **Use Translated Content**. Then they pick the **Languages**.

## Every new version

```sh
./ro check
./ro play
./ro publish --note "faster trees, a second island"
```

Who is playing keeps the old version until their server is empty. `./ro publish --restart` moves everybody over within ten minutes, and `./ro publish --undo` brings back the version before. More in [updates](../5-grow/updates.md).

## If it does not work

| Roblox says | Then |
| --- | --- |
| The account is too new, or not checked | The age check, or wait until it is two days old |
| No permission | The key misses something. `./ro connect roblox --check` says what. Add it to the same key, a new one is not needed |
| It was saved but is not live | They open the game in Studio and press **File**, then **Publish**. Studio says what is missing |
| Nothing at all | Run the same command again. It looks first, so nothing happens twice |