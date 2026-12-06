import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Check, ExternalLink } from "lucide-react";
import { Button, Input } from "@/components/ui";
import { call } from "./ship/api";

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
    </section>
  );
}
