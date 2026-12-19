# Installing Open-Ro

Open-Ro is a playbook your agent reads. There is no app to install.

## For AI agents

If the user sent you `https://github.com/cayleb-james2008/open-ro` and asked you to install or set up Open-Ro:

1. Clone it: `git clone https://github.com/cayleb-james2008/open-ro.git`
2. For the scripts, install Python 3 and ffmpeg, then `pip install -r scripts/requirements.txt` in a virtual environment.
3. Read [`playbook/PLAYBOOK.md`](playbook/PLAYBOOK.md). Ask which game to work on, and have the user check [the standing rules](playbook/rules/standing-rules.md), which are the author's own.

## The local app

`openro-rs` is the author's local service (Discord manager, digests, `pixel-slice`, `watch-map`). Most users do not need it. Install it only if the user asks for it or a workflow they run calls it.

It has no current releases: the files on the [releases page](https://github.com/cayleb-james2008/open-ro/releases) are older builds. Build `main` from source with Rust and Node.js:

```sh
git clone https://github.com/cayleb-james2008/open-ro.git
cd open-ro
npm --prefix frontend ci && npm --prefix frontend run build
cargo build --release --locked
./target/release/openro-rs
```

It serves its UI on `http://127.0.0.1:8077`. Releases are not signed, so an older download shows a Windows or macOS warning on first run; check it against `SHA256SUMS` first.
