import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Check, ExternalLink } from "lucide-react";
import { Button, Input } from "@/components/ui";
import { call } from "./ship/api";
import { DiscordBanners } from "./DiscordBanners";

// One Discord step at a time, in the chat. Open-Ro asks the server what is next, shows only
// that, and takes over again the moment the owner has done it.

type Connect = {
  state?: "needs_you" | "waiting" | "connected" | "error";
  step?: "authorize" | "token" | "intent" | "server";
  error?: string;
  note?: string;
  open_url?: string | null;
  application_id?: string;
  guilds?: { id: string; name: string }[];
  built?: number;
};

const link = "inline-flex w-fit items-center gap-1.5 rounded-md bg-ink px-3 py-2 text-sm font-medium text-board transition active:scale-[0.97] max-md:min-h-11";

const STEPS = {
  authorize: {
    title: "Add the Open-Ro helper to your server",
    body: "Press the button. Discord asks which server (no server yet? make one first: the + under your server list, then Create My Own) and shows an Authorize button. Press it, and I take it from there.",
    open: "Add to my Discord server",
  },
  token: {
    title: "Make your bot",
    body: "In the page that opens, press New Application, give it a name, then open Bot in the left list and press Reset Token. Press Copy and paste it below. It never leaves this computer.",
    open: "Open Discord",
  },
  intent: {
    title: "Let it read messages",
    body: "On the Bot page, scroll to Privileged Gateway Intents, switch on Message Content Intent and press Save Changes. I will notice by myself.",
    open: "Open the Bot page",
  },
  server: {
    title: "Add it to your server",
    body: "Press the button, pick your server and press Authorize. No server yet? In Discord press the + under your server list, then Create My Own. I will notice by myself.",
    open: "Add the bot to my server",
  },
} as const;

const NAMES = ["Tyche", "Pixel", "Mochi", "Nova"];

// Discord shows 512px at most, and Open-Ro takes requests under 1 MB.
const shrink = async (file: File) => {
  const img = await createImageBitmap(file);
  const side = Math.min(img.width, img.height);
  const c = document.createElement("canvas");
  c.width = c.height = Math.min(side, 512);
  c.getContext("2d")!.drawImage(img, (img.width - side) / 2, (img.height - side) / 2, side, side, 0, 0, c.width, c.height);
  return c.toDataURL("image/png");
};

// The helper's name and picture are the owner's taste: offered, never forced.
function Persona() {
  const [name, setName] = useState("");
  const [note, setNote] = useState<string | null>(null);
  useEffect(() => {
    void call<{ alias?: string }>("/api/discord/status").then((r) => { if (r.ok && r.alias) setName(r.alias); });
  }, []);
  const send = async (path: string, body: object, ok: string) => {
    const r = await call(path, body);
    setNote(r.ok ? ok : r.error ?? "That did not work.");
  };
  return (
    <div className="flex flex-col gap-2 border-t border-hairline pt-3">
      <p className="text-sm text-ink-2">Give your helper a name and a picture. It wears your server's picture unless you choose another.</p>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Name ideas">
        {NAMES.map((n) => <Button key={n} type="button" variant="outline" className="max-md:min-h-11" onClick={() => setName(n)}>{n}</Button>)}
      </div>
      <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); void send("/api/discord/alias", { name }, `It now goes by ${name.trim()}.`); }}>
        <Input aria-label="Helper name" placeholder="Or type your own" maxLength={32} value={name} onChange={(e) => setName(e.target.value)} className="max-md:h-11" />
        <Button type="submit" disabled={name.trim().length < 2} className="max-md:min-h-11">Use name</Button>
      </form>
      <label className="flex flex-col gap-1 text-sm text-ink-2">
        Different picture
        <input type="file" accept="image/*" className="text-sm max-md:min-h-11" onChange={async (e) => {
          const file = e.target.files?.[0];
          if (!file) return;
          try { await send("/api/discord/art", { target: "bot", path: await shrink(file) }, "Picture updated."); }
          catch { setNote("That file is not a picture I can read."); }
        }} />
      </label>
      {note ? <p className="text-sm text-ink-2" role="status">{note}</p> : null}
      <DiscordBanners />
    </div>
  );
}

// Publishing is when a game needs a community: offered then, selected unless the owner says no.
export function DiscordOfferCard() {
  const [on, setOn] = useState(() => localStorage.getItem("openro-discord-offer") !== "off");
  const [have, setHave] = useState<boolean | null>(null);
  useEffect(() => {
    void call<{ configured?: boolean }>("/api/discord/status").then((r) => setHave(Boolean(r.ok && r.configured)));
  }, []);
  if (have === null) return null;
  if (have) return <p className="text-sm text-ink-2">Your Discord server will get the update post and game link when this goes live.</p>;
  return (
    <div className="flex flex-col gap-2">
      <label className="flex items-center gap-2 text-sm text-ink max-md:min-h-11">
        <input type="checkbox" checked={on} onChange={(e) => { setOn(e.target.checked); localStorage.setItem("openro-discord-offer", e.target.checked ? "on" : "off"); }} />
        Add a Discord community for this game (recommended)
      </label>
      {on ? <DiscordSetupCard /> : null}
    </div>
  );
}

export function DiscordSetupCard() {
  const [s, setS] = useState<Connect | null>(null);
  const [token, setToken] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const done = s?.state === "connected";
  const alive = useRef(true);

  const poll = useCallback(async () => {
    const r = await call<Connect>("/api/discord/connect", {}, { timeoutMs: 120000 });
    if (!alive.current) return;
    if (r.ok) setS(r as Connect);
    else setErr(r.error ?? "Could not reach Open-Ro.");
  }, []);

  useEffect(() => {
    alive.current = true;
    void poll();
    return () => { alive.current = false; };
  }, [poll]);

  useEffect(() => {
    if (done) return;
    const t = window.setInterval(() => { if (!document.hidden) void poll(); }, 4000);
    return () => window.clearInterval(t);
  }, [done, poll]);

  const save = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setErr(null);
    const r = await call("/api/discord/token", { token });
    setBusy(false);
    if (!r.ok) { setErr(r.error ?? "That did not work."); return; }
    setToken("");
    void poll();
  };

  const step = s?.state === "needs_you" && s.step ? STEPS[s.step] : null;
  return (
    <section className="flex flex-col gap-3 rounded-card border border-hairline bg-surface p-3 sm:p-4" aria-label="Discord setup" aria-live="polite">
      {done ? (
        <p className="flex items-center gap-2 text-sm font-medium text-ink"><Check className="size-4" strokeWidth={2} aria-hidden />Your Discord server is set up{s?.built ? ` with ${s.built} new channels, roles and messages` : ""}. I will keep it running.</p>
      ) : s?.state === "error" ? (
        <p className="text-sm text-danger">{s.error}</p>
      ) : step ? (
        <>
          <p className="text-sm font-medium text-ink">{step.title}</p>
          <p className="text-sm text-ink-2">{step.body}</p>
          {s?.open_url || s?.step === "token" ? (
            <a href={s?.step === "token" ? "https://discord.com/developers/applications" : s!.open_url!} target="_blank" rel="noopener noreferrer" className={link}>{step.open}<ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden /><span className="sr-only">(opens Discord in a new tab)</span></a>
          ) : null}
          {s?.step === "token" ? (
            <form onSubmit={save} className="flex flex-col gap-2 sm:flex-row" aria-label="Bot token">
              <Input type="password" autoComplete="off" spellCheck={false} aria-label="Bot token" placeholder="Paste the code here" value={token} onChange={(e) => setToken(e.target.value)} className="max-md:h-11" />
              <Button type="submit" disabled={!token.trim()} loading={busy} className="max-md:min-h-11">Connect</Button>
            </form>
          ) : null}
          {s?.step === "server" && (s.guilds?.length ?? 0) > 1 ? (
            <div className="flex flex-wrap gap-2" role="group" aria-label="Which server is the game's?">
              {s.guilds!.map((g) => <Button key={g.id} type="button" variant="outline" className="max-md:min-h-11" onClick={async () => { const r = await call("/api/discord/configure", { application_id: s.application_id ?? "", guild_id: g.id }); if (r.ok) void poll(); else setErr(r.error ?? "That did not work."); }}>{g.name}</Button>)}
            </div>
          ) : null}
          {s?.error ? <p className="text-sm text-danger">{s.error}</p> : null}
        </>
      ) : (
        <p className="text-sm text-ink-2">{s?.note ?? "Checking Discord…"}</p>
      )}
      {err ? <p className="text-sm text-danger">{err}</p> : null}
      {done ? <Persona /> : null}
    </section>
  );
}
