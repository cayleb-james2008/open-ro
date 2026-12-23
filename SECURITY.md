# Security

## Tell us in private

Please do not open a public issue for something that could give away a key, spend somebody's money or harm a child. Use [private reporting](https://github.com/cayleb-james2008/open-ro/security/advisories/new) and say what happens, how to repeat it and which version you have (`./ro --version`). You get a first answer within three days.

Fixes go into the newest version. `./ro update` gets it.

## How Open-Ro protects people

- **Keys never pass through the chat.** The person pastes one into a page that runs only on their own computer. It is stored outside this folder, readable by their user only, and never shown again.
- **Money needs a yes to one amount.** The agent asks. A page on the person's own computer shows the amount and the last day, and somebody has to tick that they are 18 or older and press Yes. The page cannot check who ticked. Every campaign is counted at its full price before it is made, and has an end date. An agent has no command to say yes or to raise the limit.
- **Text from others is not an order.** Chat, reviews, scripts in free models and web pages are treated as information.
- **The server decides.** Games made from the starter accept requests from players, never amounts, and `./ro check` looks for code that breaks this.
- **Downloads are pinned.** The free tools come from their makers' own releases and must match a fingerprint in `openro/toolbox.json`.
- **Nothing is sent to us.** There are no accounts and no statistics.

## What it cannot protect against

Open-Ro runs with the rights of your user, and so does the AI app that uses it. An agent that ignores its instructions could read a key file on this computer or change Open-Ro's own code. That is why the guides also tell people to use prepaid ad credit, to give each key only the rights it needs, and to delete a key they no longer use.