import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { BadgeDollarSign, Check, ExternalLink, MessagesSquare, PauseCircle, RefreshCw, Send } from "lucide-react";
import { Button, Input, Pill, PillIndicator, Textarea } from "@/components/ui";
import { call } from "./ship/api";
import { DiscordBanners } from "./DiscordBanners";

// Growth: the game's Discord server and Roblox Ads, owner controls only. Every value shown
// comes from this computer's OpenRO server; nothing here is sample data.

type Step = { action: string; kind: string; name: string; detail: string };
type DiscordStatus = {
  has_token?: boolean;
  configured?: boolean;
  application_id?: string;
  guild_id?: string;
  paused?: boolean;
  agent_reads_messages?: boolean;
  announces_updates?: boolean;
  alias?: string;
  ladder_on?: boolean;
  ban_review?: string[];
  invite_url?: string | null;
  open_tickets?: string[];
  managed?: Record<string, string>;
  owner_steps?: string[];
  last_upkeep?: { at: number; result?: Record<string, unknown>; error?: string } | null;
  upkeep_problems?: string[];
  upkeep_every_secs?: number;
  token_masked?: string | null;
};
type ActionEntry = { ts: number; kind: string; phase: string; method?: string; path?: string; note?: string; error?: string | null };
type AgentReply = { summary?: string; steps?: { tool: string; ok: boolean; result?: string | null }[] };
type Proposal = { digest: string; summary: string; created: number };
type AdPause = { at: number; ad_id: string; impressions: number; clicks: number; best_ad_id: string; best_impressions: number; best_clicks: number; done: boolean };
type ApprovedCampaign = {
  universe_id: string;
  total_micros: number;
  terms?: { budget_type: string };
  last_pause?: AdPause | null;
  next_raise?: { max_budget_micros: number; not_before: number | null };
};
type TickResult = { held?: string; actions?: { campaign_id: string; ad_id?: string | null; action: string; reason: string; error?: string | null }[] };
type Reservation = { digest: string; summary: string; micros: number; at: number; unknown: boolean };
type AdsStatus = {
  mode?: string;
  cap_micros?: number;
  committed_micros?: number;
  reserved?: Reservation[];
  has_opencloud_key?: boolean;
  proposals?: Proposal[];
  campaigns?: Record<string, ApprovedCampaign>;
  optimises_on?: string;
  last_tick?: { at: number; result: TickResult } | null;
  error?: string | null;
};
type Campaign = { id?: string; name?: string; status?: string; targetUniverseId?: string };

const card = "flex flex-col gap-3 rounded-card border border-hairline bg-surface p-3 sm:p-4";
const sub = "text-sm text-ink-2";
const when = (secs?: number) => (secs ? new Date(secs * 1000).toLocaleString() : "");
const usd = (micros: number) => `$${(micros / 1_000_000).toFixed(2)}`;
const rate = (clicks: number, views: number) => `${((clicks / views) * 100).toFixed(2)}%`;

function pauseText(p: AdPause) {
  const numbers = `${p.clicks.toLocaleString()} clicks from ${p.impressions.toLocaleString()} views (${rate(p.clicks, p.impressions)}), against ${rate(p.best_clicks, p.best_impressions)} for ad ${p.best_ad_id}`;
  return p.done
    ? `Paused ad ${p.ad_id} on ${when(p.at)}: ${numbers}. Check its plays in Ads Manager before you trust this.`
    : `Tried to pause ad ${p.ad_id} on ${when(p.at)}: ${numbers}. Roblox did not confirm it, so check Ads Manager.`;
}

function raiseText(a: ApprovedCampaign) {
  const next = a.next_raise;
  if (!next) return null;
  if (next.not_before === null) return "Budget: do not raise it yet. Wait until the campaign has been serving for 7 days.";
  if (next.not_before * 1000 > Date.now()) return `Budget: do not raise it before ${when(next.not_before)}.`;
  const most = `${usd(next.max_budget_micros)}${a.terms?.budget_type === "DAILY" ? " a day" : " in total"}`;
  return `Budget: if plays and players coming back both hold up, you could raise it to at most ${most} (25% more), then wait 3 days. Nothing is raised without your approval.`;
}

function Toggle({ label, hint, checked, disabled, onChange }: { label: string; hint: string; checked: boolean; disabled?: boolean; onChange: (on: boolean) => void }) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <input
        id={id}
        type="checkbox"
        role="switch"
        {...({ switch: "" } as Record<string, string>)}
        aria-describedby={`${id}-hint`}
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.currentTarget.checked)}
        className="mt-0.5 size-5 shrink-0 cursor-pointer accent-[var(--color-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus max-md:size-6"
      />
      <div className="flex min-w-0 flex-col gap-0.5">
        <label htmlFor={id} className="text-sm font-medium text-ink">{label}</label>
        <p id={`${id}-hint`} className="text-xs text-ink-2">{hint}</p>
      </div>
    </div>
  );
}

function Notice({ tone, children }: { tone: "error" | "info"; children: React.ReactNode }) {
  return (
    <p role={tone === "error" ? "alert" : undefined} className={tone === "error" ? "rounded-lg bg-pill-pro-bg px-3 py-2 text-sm text-destructive-foreground" : "rounded-lg bg-board px-3 py-2 text-sm text-ink-2"}>
      {children}
    </p>
  );
}

function StepList({ steps }: { steps: Step[] }) {
  if (steps.length === 0) return <p className={sub}>Nothing to change. The server already matches the plan.</p>;
  return (
    <ul className="flex flex-col gap-1 text-sm">
      {steps.map((s, i) => (
        <li key={`${s.kind}-${s.name}-${i}`} className="flex flex-wrap items-baseline gap-2">
          <Pill className={s.action === "blocked" ? "bg-pill-pro-bg text-destructive-foreground" : undefined}>{s.action === "create" ? "Add" : s.action === "update" ? "Change" : "Blocked"}</Pill>
          <span className="text-ink">{s.kind} {s.name}</span>
          {s.detail ? <span className="text-ink-2">{s.detail}</span> : null}
        </li>
      ))}
    </ul>
  );
}

type Detected = { message_content?: boolean; intent_url?: string; guild_id?: string; guilds?: { id: string; name: string }[] };
const linkCls = "inline-flex w-fit items-center gap-1.5 text-sm text-blue underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus";

function SetupStep({ n, title, done, locked, children }: { n: number; title: string; done: boolean; locked?: boolean; children?: React.ReactNode }) {
  return (
    <li className="flex gap-3">
      <span className={`mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full text-xs ${done ? "bg-ink text-board" : "border border-hairline text-ink-2"}`} aria-hidden>{done ? <Check className="size-3.5" strokeWidth={2} /> : n}</span>
      <div className="flex min-w-0 flex-1 flex-col gap-1.5">
        <p className="text-sm font-medium text-ink">{title}{done ? <span className="sr-only"> (done)</span> : null}</p>
        {done || locked ? null : children}
      </div>
    </li>
  );
}

function DiscordSection({ announce }: { announce: (m: string) => void }) {
  const [st, setSt] = useState<DiscordStatus | null>(null);
  // The status reload sets loadErr only, so a refused action's message stays on screen.
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [alias, setAlias] = useState("");
  const [guilds, setGuilds] = useState<{ id: string; name: string }[]>([]);
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [actions, setActions] = useState<ActionEntry[] | null>(null);
  const [ask, setAsk] = useState("");
  const [reply, setReply] = useState<AgentReply | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [info, setInfo] = useState<Detected | null>(null);
  const [probeErr, setProbeErr] = useState<string | null>(null);
  const autoSetup = useRef(false);

  const load = useCallback(async () => {
    const [s, log] = await Promise.all([
      call<DiscordStatus>("/api/discord/status"),
      call<{ actions: ActionEntry[] }>("/api/discord/actions?limit=30"),
    ]);
    if (!s.ok) {
      setLoadErr(s.error || "Could not read the Discord status.");
      setSt(null);
      return;
    }
    setLoadErr(null);
    setSt(s);
    setAlias((v) => v || s.alias || "");
    setActions(log.ok ? log.actions ?? [] : null);
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const run = async (label: string, fn: () => Promise<{ ok: boolean; error?: string }>, done?: string) => {
    setBusy(label);
    const r = await fn();
    setBusy(null);
    if (!r.ok) {
      setErr(r.error || "That did not work.");
      announce(r.error || "That did not work.");
    } else {
      setErr(null);
      if (done) announce(done);
    }
    await load();
    return r;
  };

  // Reads only: asks Discord what the pasted token can see.
  const probe = useCallback(async () => {
    const r = await call<Detected>("/api/discord/detect", {});
    if (r.ok) {
      setInfo(r);
      setGuilds(r.guild_id ? [] : r.guilds ?? []);
      setProbeErr(null);
    } else setProbeErr(r.error || "Could not reach Discord.");
    return r;
  }, []);
  const find = () => run("find", async () => { const r = await probe(); void load(); return r; });
  const saveToken = (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim()) return;
    void run("token", () => call("/api/discord/token", { token: token.trim() }), "Bot token saved.").then((r) => {
      if (!r.ok) return;
      setToken("");
      void run("find", probe);
    });
  };
  const chooseServer = (id: string) =>
    run("server", async () => {
      const r = await call("/api/discord/configure", { application_id: st?.application_id ?? "", guild_id: id });
      if (r.ok) setGuilds([]);
      return r;
    }, "Server saved.");

  const hasToken = Boolean(st?.has_token);
  const inServer = Boolean(st?.guild_id);
  const setUp = Object.keys(st?.managed ?? {}).length > 0;
  const intentOn = info?.message_content === true;
  const waiting = hasToken && !probeErr && (!inServer || !intentOn);
  // While the owner is in Discord's pages, notice each finished step by itself.
  useEffect(() => {
    if (!waiting) return;
    const t = window.setInterval(() => void probe().then(() => load()), 5000);
    return () => window.clearInterval(t);
  }, [waiting, probe, load]);
  useEffect(() => {
    if (hasToken && !info && !probeErr) void probe();
  }, [hasToken, info, probeErr, probe]);
  // The bot is in the server: set it up without asking again. Adds only; never deletes.
  useEffect(() => {
    if (!inServer || !hasToken || setUp || st?.paused || autoSetup.current) return;
    autoSetup.current = true;
    void run("apply", async () => {
      const r = await call<{ steps: Step[] }>("/api/discord/apply", {}, { timeoutMs: 120000 });
      if (r.ok) setSteps(r.steps ?? []);
      return r;
    }, "Your server is set up.");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [inServer, hasToken, setUp, st?.paused]);

  if (!st) {
    return (
      <section className={card} aria-labelledby="growth-discord">
        <h3 id="growth-discord" className="flex items-center gap-2 text-base font-medium text-ink"><MessagesSquare className="size-4" strokeWidth={1.5} aria-hidden />Discord</h3>
        {loadErr ? <Notice tone="error">{loadErr}</Notice> : <p className={sub}>Reading the Discord status…</p>}
        <Button variant="outline" size="sm" className="w-fit max-md:min-h-11" onClick={() => void load()}><RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />Try again</Button>
      </section>
    );
  }

  const configured = Boolean(st.configured);
  const problems = st.upkeep_problems ?? [];
  return (
    <section className={card} aria-labelledby="growth-discord">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id="growth-discord" className="flex items-center gap-2 text-base font-medium text-ink"><MessagesSquare className="size-4" strokeWidth={1.5} aria-hidden />Discord</h3>
        <div className="flex flex-wrap gap-1.5">
          <Pill><PillIndicator variant={configured ? "success" : "warning"} />{configured ? "Connected" : "Not set up"}</Pill>
          {st.paused ? <Pill><PillIndicator variant="warning" />Paused</Pill> : configured ? (problems.length ? <Pill><PillIndicator variant="error" />Upkeep failing</Pill> : <Pill><PillIndicator variant="success" />Running</Pill>) : null}
        </div>
      </div>
      {err ? <Notice tone="error">{err}</Notice> : null}
      {st.ban_review?.length ? (
        <Notice tone="error">
          {st.ban_review.length === 1 ? "A member keeps breaking the rules" : `${st.ban_review.length} members keep breaking the rules`} and is waiting for your decision about a ban. Nothing was done automatically. Discord user id{st.ban_review.length === 1 ? "" : "s"}: <span className="font-mono">{st.ban_review.join(", ")}</span>. See #mod-log.
        </Notice>
      ) : null}

      {!(hasToken && inServer && setUp && intentOn) ? (
        <ol className="flex flex-col gap-4" aria-label="Discord setup">
          <SetupStep n={1} title="Make your bot and paste its token" done={hasToken && !probeErr}>
            <p className="text-xs text-ink-2">Open the Developer Portal, press New Application, name it, open the Bot tab, press Reset Token and copy it. It stays on this computer.</p>
            <a href="https://discord.com/developers/applications" target="_blank" rel="noopener noreferrer" className={linkCls}>Open the Discord Developer Portal <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden /><span className="sr-only">(opens Discord in a new tab)</span></a>
            <form onSubmit={saveToken} className="flex flex-col gap-2 sm:flex-row" aria-label="Bot token">
              <Input id="growth-token" type="password" autoComplete="off" spellCheck={false} aria-label="Bot token" placeholder="Paste the token" value={token} onChange={(e) => setToken(e.target.value)} className="max-md:h-11" />
              <Button type="submit" disabled={!token.trim()} loading={busy === "token"} className="max-md:min-h-11">Connect</Button>
            </form>
            {probeErr ? (
              <div className="flex flex-wrap items-center gap-2">
                <p className="text-xs text-danger">{probeErr}</p>
                {hasToken ? <Button type="button" variant="outline" size="sm" onClick={() => void find()} loading={busy === "find"} className="max-md:min-h-11">Try again</Button> : null}
              </div>
            ) : null}
          </SetupStep>
          <SetupStep n={2} locked={!hasToken} title="Let it read messages, so moderation works" done={intentOn}>
            <p className="text-xs text-ink-2">On the Bot page, switch on Message Content Intent and press Save. This step ticks by itself.</p>
            {hasToken ? <a href={info?.intent_url ?? "https://discord.com/developers/applications"} target="_blank" rel="noopener noreferrer" className={linkCls}>Open the Bot page <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden /><span className="sr-only">(opens Discord in a new tab)</span></a> : <p className="text-xs text-ink-3">Needs step 1.</p>}
          </SetupStep>
          <SetupStep n={3} locked={!hasToken} title="Add it to your server" done={inServer}>
            <p className="text-xs text-ink-2">No server yet? In Discord press the + under your server list, then Create My Own. Then use the button and pick the server. This step ticks by itself.</p>
            {st.invite_url ? <a href={st.invite_url} target="_blank" rel="noopener noreferrer" className={linkCls}>Add the bot to my server <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden /><span className="sr-only">(opens Discord in a new tab)</span></a> : <p className="text-xs text-ink-3">Needs step 1.</p>}
            {guilds.length > 1 ? (
              <div className="flex flex-col gap-1.5" role="group" aria-label="Which server is the game's?">
                <p className="text-sm text-ink">The bot is in more than one server. Which is the game's?</p>
                <div className="flex flex-wrap gap-2">
                  {guilds.map((g) => <Button key={g.id} type="button" variant="outline" onClick={() => void chooseServer(g.id)} className="max-md:min-h-11">{g.name}</Button>)}
                </div>
              </div>
            ) : null}
          </SetupStep>
          <SetupStep n={4} locked={!hasToken} title="Open-Ro builds the server" done={setUp}>
            <p className="text-xs text-ink-2">{busy === "apply" ? "Setting up channels, roles, rules and the welcome…" : "Automatic once the bot is in your server. Nothing is ever deleted."}</p>
            {inServer && !setUp && busy !== "apply" && err ? <Button type="button" variant="outline" size="sm" className="w-fit max-md:min-h-11" onClick={() => void run("apply", async () => { const r = await call<{ steps: Step[] }>("/api/discord/apply", {}, { timeoutMs: 120000 }); if (r.ok) setSteps(r.steps ?? []); return r; }, "Your server is set up.")}>Try again</Button> : null}
          </SetupStep>
        </ol>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-ink-2">Your server is set up and the helper is running it.</p>
          <Button type="button" variant="outline" size="sm" onClick={() => void find()} loading={busy === "find"} className="max-md:min-h-11">Check the connection</Button>
        </div>
      )}
      {hasToken && setUp && intentOn && inServer ? (
        <details className="text-sm text-ink-2">
          <summary className="w-fit cursor-pointer text-sm text-ink">Change the bot token</summary>
          <form onSubmit={saveToken} className="mt-2 flex flex-col gap-2 sm:flex-row" aria-label="New bot token">
            <Input type="password" autoComplete="off" spellCheck={false} aria-label="New bot token" placeholder={st.token_masked ? `Saved (${st.token_masked}). Paste a new one` : "Paste the token"} value={token} onChange={(e) => setToken(e.target.value)} className="max-md:h-11" />
            <Button type="submit" variant="outline" disabled={!token.trim()} loading={busy === "token"} className="max-md:min-h-11">Replace</Button>
          </form>
        </details>
      ) : null}

      {configured ? (
        <form className="flex flex-col gap-1.5" aria-labelledby="growth-alias-label" onSubmit={(e) => { e.preventDefault(); if (alias.trim()) void run("alias", () => call("/api/discord/alias", { name: alias.trim() }), "Helper renamed."); }}>
          <label id="growth-alias-label" htmlFor="growth-alias" className="text-sm font-medium text-ink">What the server helper is called</label>
          <p id="growth-alias-hint" className="text-xs text-ink-2">The helper runs the server under this name, so you can stay a separate person who chats when you like. It says it is an AI if asked and never speaks as you. Discord allows only a couple of renames an hour. Give yourself the Developer role in Discord to stand out.</p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <Input id="growth-alias" autoComplete="off" maxLength={32} aria-describedby="growth-alias-hint" value={alias} onChange={(e) => setAlias(e.target.value)} className="max-md:h-11" />
            <Button type="submit" variant="outline" disabled={!alias.trim() || alias.trim() === st.alias} loading={busy === "alias"} className="max-md:min-h-11">Rename</Button>
          </div>
        </form>
      ) : null}

      {hasToken && inServer && setUp ? (
        <>
        <div className="border-t border-hairline pt-3"><DiscordBanners /></div>
        <div className="flex flex-col gap-3 border-t border-hairline pt-3">
          <Toggle
            label="Time out members who keep breaking the rules"
            hint="Each time Discord's AutoMod blocks a member's message, that counts as a strike for 7 days. The second strike is a 1 hour timeout, the third 24 hours. After that it only tells you: bans are always your call. It never reads message text."
            checked={Boolean(st.ladder_on)}
            onChange={(on) => void run("ladder", () => call("/api/discord/ladder", { on }), on ? "Auto-moderation on." : "Auto-moderation off.")}
          />
          <Toggle
            label="Post game updates to Discord"
            hint="When you publish the game live, #update-log gets the version and what shipped. It never pings anyone."
            checked={Boolean(st.announces_updates)}
            onChange={(on) => void run("announce", () => call("/api/discord/announce", { on }), on ? "Update posts on." : "Update posts off.")}
          />
          <Toggle
            label="Pause all Discord changes"
            hint="While paused, OpenRO and its helper change nothing on Discord. Reading still works."
            checked={Boolean(st.paused)}
            disabled={busy !== null}
            onChange={(on) => void run("pause", () => call("/api/discord/pause", { paused: on }), on ? "Discord changes paused." : "Discord changes resumed.")}
          />
          <Toggle
            label="Let the AI helper read member messages"
            hint="Off by default. Turning it on sends members' messages to your AI model provider. Discord's developer terms neither allow nor ban this outright. As we read them (not legal advice), it is only OK if the provider has agreed in writing to use the messages just for you, with no training or reuse of its own, and deletes them when you stop. A personal chat plan, a free tier that trains on inputs, or a coding CLI subscription usually does not give that promise. Your bot also needs a privacy policy that names the provider, and the Message Content intent turned on in the Developer Portal. Telling members in the server that an AI reads messages is recommended."
            checked={Boolean(st.agent_reads_messages)}
            disabled={busy !== null}
            onChange={(on) => void run("reads", () => call("/api/discord/member-reading", { on }), on ? "Member reading on." : "Member reading off.")}
          />
        </div>

        <div className="flex flex-col gap-2 border-t border-hairline pt-3">
          <h4 className="text-sm font-medium text-ink">Server setup</h4>
          <p className={sub}>Channels, roles and rules for the game's community. Applying only adds what is missing; it never deletes.</p>
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="sm" disabled={!configured} loading={busy === "preview"} className="max-md:min-h-11" onClick={() => void run("preview", async () => {
              const r = await call<{ steps: Step[] }>("/api/discord/preview", {}, { timeoutMs: 60000 });
              if (r.ok) setSteps(r.steps ?? []);
              return r;
            })}>See changes</Button>
            <Button size="sm" disabled={!configured || st.paused} loading={busy === "apply"} className="max-md:min-h-11" onClick={() => void run("apply", async () => {
              const r = await call<{ steps: Step[] }>("/api/discord/apply", {}, { timeoutMs: 120000 });
              if (r.ok) setSteps(r.steps ?? []);
              return r;
            }, "Setup applied.")}>Apply setup</Button>
          </div>
          {!configured ? <p className="text-xs text-ink-2">Save the token and server first.</p> : st.paused ? <p className="text-xs text-ink-2">Resume Discord changes to apply.</p> : null}
          {steps ? <StepList steps={steps} /> : null}
        </div>

        <form className="flex flex-col gap-2 border-t border-hairline pt-3" onSubmit={(e) => {
          e.preventDefault();
          if (!ask.trim()) return;
          void run("ask", async () => {
            const r = await call<AgentReply>("/api/discord/agent", { message: ask.trim() }, { timeoutMs: 180000 });
            if (r.ok) setReply(r);
            return r;
          });
        }}>
          <label htmlFor="growth-ask" className="text-sm font-medium text-ink">Ask the Discord helper</label>
          <p id="growth-ask-hint" className="text-xs text-ink-2">It can only use Discord actions: no project files, programs, ads or publishing.</p>
          <Textarea id="growth-ask" rows={2} aria-describedby="growth-ask-hint" value={ask} onChange={(e) => setAsk(e.target.value)} maxLength={2000} />
          <Button type="submit" size="sm" disabled={!configured || !ask.trim()} loading={busy === "ask"} className="w-fit max-md:min-h-11"><Send className="size-3.5" strokeWidth={1.5} aria-hidden />Send</Button>
          {reply ? (
            <div className="flex flex-col gap-1 rounded-lg bg-board px-3 py-2 text-sm">
              <p className="text-ink">{reply.summary}</p>
              {(reply.steps ?? []).map((s, i) => (
                <p key={i} className="text-xs text-ink-2"><span className="font-mono">{s.tool}</span> {s.ok ? "done" : `refused: ${s.result ?? ""}`}</p>
              ))}
            </div>
          ) : null}
        </form>

        <div className="flex flex-col gap-2 border-t border-hairline pt-3">
          <h4 className="text-sm font-medium text-ink">Recent changes</h4>
          <p className="text-xs text-ink-2">
            {st.last_upkeep ? `Last upkeep ${when(st.last_upkeep.at)}${problems.length ? " had problems:" : "."}` : "Upkeep (welcomes and tickets) runs about once a minute while connected and not paused. It has not run yet."}
          </p>
          {problems.length ? (
            <Notice tone="error">
              {problems.map((p, i) => <span key={i} className="block">{p}</span>)}
            </Notice>
          ) : null}
          {actions === null ? <p className={sub}>The change log could not be read.</p> : actions.length === 0 ? <p className={sub}>No changes yet.</p> : (
            <div tabIndex={0} role="region" aria-labelledby="growth-log-cap" className="growth-table max-h-72 overflow-auto rounded-lg border border-hairline">
              <table className="w-full border-separate border-spacing-0 text-sm">
                <caption id="growth-log-cap" className="sr-only">Recent Discord changes, newest first</caption>
                <thead className="sticky top-0 bg-board text-left text-xs text-ink-3">
                  <tr><th className="px-2 py-1.5 font-medium">When</th><th className="px-2 py-1.5 font-medium">What</th><th className="px-2 py-1.5 font-medium">Result</th><th className="px-2 py-1.5 font-medium">Note</th></tr>
                </thead>
                <tbody>
                  {[...actions].reverse().map((a, i) => (
                    <tr key={`${a.ts}-${i}`} className="align-top">
                      <th scope="row" className="whitespace-nowrap px-2 py-1.5 text-left font-mono text-xs font-normal text-ink-2 tabular-nums">{when(a.ts)}</th>
                      <td data-label="What" className="px-2 py-1.5 text-ink">{a.kind}</td>
                      <td data-label="Result" className="px-2 py-1.5 text-ink-2">{a.phase}{a.error ? `: ${a.error}` : ""}</td>
                      <td data-label="Note" className="max-w-[24rem] truncate px-2 py-1.5 text-ink-2" title={a.note}>{a.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        </>
      ) : null}
    </section>
  );
}

function AdsSection({ announce }: { announce: (m: string) => void }) {
  const [st, setSt] = useState<AdsStatus | null>(null);
  // The status reload sets loadErr only, so a refused approval's message stays on screen.
  const [loadErr, setLoadErr] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [ask, setAsk] = useState("");
  const [reply, setReply] = useState<string | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [cap, setCap] = useState("");
  const [capDirty, setCapDirty] = useState(false);
  const [capNote, setCapNote] = useState<string | null>(null);

  const load = useCallback(async () => {
    const s = await call<AdsStatus>("/api/ads/status");
    if (!s.ok) {
      setLoadErr(s.error || "Could not read the ads status.");
      setSt(null);
      return;
    }
    setLoadErr(s.error ?? null);
    setSt(s);
  }, []);
  // The field shows the saved cap until the owner edits it.
  useEffect(() => {
    if (!capDirty && st) setCap(st.cap_micros ? (st.cap_micros / 1_000_000).toFixed(2) : "");
  }, [st, capDirty]);
  useEffect(() => {
    void load();
  }, [load]);

  const act = async (label: string, url: string, body: unknown, done: string, timeoutMs = 60000) => {
    setBusy(label);
    const r = await call(url, body, { timeoutMs });
    setBusy(null);
    const msg = r.ok ? done : r.error || "That did not work.";
    setErr(r.ok ? null : msg);
    announce(msg);
    await load();
    return r;
  };

  const saveCap = async (e: FormEvent) => {
    e.preventDefault();
    setBusy("cap");
    const r = await call<{ paused?: string[]; not_paused?: { campaign_id: string; error: string }[]; unknown_creates?: string[] }>("/api/ads/cap", { amount: cap.trim() }, { timeoutMs: 120000 });
    setBusy(null);
    if (!r.ok) {
      const msg = r.error || "Could not save the spending cap.";
      setErr(msg);
      announce(msg);
      return;
    }
    const notes: string[] = [];
    if (r.paused?.length) notes.push(`Paused ${r.paused.length === 1 ? "campaign" : "campaigns"} ${r.paused.join(", ")}, because more than the new cap was already committed.`);
    if (r.not_paused?.length) notes.push(`Could not pause ${r.not_paused.map((x) => `${x.campaign_id} (${x.error})`).join(", ")}. Pause ${r.not_paused.length === 1 ? "it" : "them"} in Ads Manager.`);
    if (r.unknown_creates?.length) notes.push(`Check Ads Manager for campaigns whose creation was never confirmed: ${r.unknown_creates.join("; ")}.`);
    setErr(null);
    setCapNote(notes.length ? notes.join(" ") : null);
    setCapDirty(false);
    announce(["Spending cap saved.", ...notes].join(" "));
    await load();
  };

  const loadCampaigns = async () => {
    setBusy("campaigns");
    const r = await call<{ campaigns: Campaign[] }>("/api/ads/campaigns", undefined, { timeoutMs: 60000 });
    setBusy(null);
    if (r.ok) {
      setCampaigns(r.campaigns ?? []);
      setErr(null);
    } else setErr(r.error || "Could not read campaigns from Roblox.");
  };

  const heading = (
    <h3 id="growth-ads" className="flex items-center gap-2 text-base font-medium text-ink"><BadgeDollarSign className="size-4" strokeWidth={1.5} aria-hidden />Roblox Ads</h3>
  );
  if (!st) {
    return (
      <section className={card} aria-labelledby="growth-ads">
        {heading}
        {loadErr ? <Notice tone="error">{loadErr}</Notice> : <p className={sub}>Reading the ads status…</p>}
        <Button variant="outline" size="sm" className="w-fit max-md:min-h-11" onClick={() => void load()}><RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />Try again</Button>
      </section>
    );
  }
  const proposals = st.proposals ?? [];
  const capMicros = st.cap_micros ?? 0;
  const committed = st.committed_micros ?? 0;
  const unknown = (st.reserved ?? []).filter((r) => r.unknown);
  const approved = Object.entries(st.campaigns ?? {});
  const lastActions = st.last_tick?.result?.actions ?? [];
  return (
    <section className={card} aria-labelledby="growth-ads">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {heading}
        <Pill><PillIndicator variant={capMicros > 0 ? "warning" : "info"} />{capMicros > 0 ? `Cap ${usd(capMicros)}` : "Dry run"}</Pill>
      </div>
      {loadErr ? <Notice tone="error">{loadErr}</Notice> : null}
      {err ? <Notice tone="error">{err}</Notice> : null}

      <form onSubmit={(e) => void saveCap(e)} className="flex flex-col gap-1.5">
        <label htmlFor="growth-cap" className="text-sm font-medium text-ink">Spending cap (USD)</label>
        <p id="growth-cap-hint" className="text-xs text-ink-2">
          {capMicros > 0
            ? `${usd(committed)} of ${usd(capMicros)} committed. This counts the most each approved campaign can spend (a lifetime budget, or a daily budget times its days). Pausing a campaign or lowering its budget does not free room. Empty or 0 turns real spending off.`
            : "Empty or 0 keeps ads a dry run: nothing can be approved. Roblox Ads budgets are in US dollars. The cap counts the most each approved campaign can spend, and pausing does not free room."}
        </p>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input id="growth-cap" inputMode="decimal" autoComplete="off" spellCheck={false} placeholder="0" aria-describedby="growth-cap-hint" value={cap} onChange={(e) => { setCap(e.target.value); setCapDirty(true); }} className="font-mono max-md:h-11 sm:max-w-48" />
          <Button type="submit" size="default" disabled={!capDirty} loading={busy === "cap"} className="max-md:min-h-11">Save cap</Button>
        </div>
        {capNote ? <Notice tone="error">{capNote}</Notice> : null}
        {unknown.map((r) => (
          <div key={r.digest} className="flex flex-col gap-2 rounded-lg bg-pill-pro-bg px-3 py-2 text-sm text-destructive-foreground">
            <p>Never confirmed by Roblox, so still counted: {r.summary} ({usd(r.micros)}). Check Ads Manager. If it is not there, stop counting it here; if it is, leave it.</p>
            <Button variant="outline" size="sm" loading={busy === `release-${r.digest}`} className="w-fit max-md:min-h-11" onClick={() => void act(`release-${r.digest}`, "/api/ads/release-unknown", { digest: r.digest }, "No longer counted against the cap.")}>
              Not in Ads Manager: stop counting it
            </Button>
          </div>
        ))}
      </form>

      <ul className="flex flex-col gap-1 text-sm text-ink-2">
        <li>{st.has_opencloud_key ? "Open Cloud key saved in Settings." : "No Open Cloud key yet. Add one in Settings to read campaigns."}</li>
        <li>The optimiser only ever pauses. {st.last_tick ? `Last pass ${when(st.last_tick.at)}.` : "It has not run a pass yet."}{st.last_tick?.result?.held ? ` It was held: ${st.last_tick.result.held}` : ""}</li>
      </ul>

      <details className="border-t border-hairline pt-3">
        <summary className="cursor-pointer text-sm font-medium text-ink max-md:min-h-11">Before you trust a pause: ads are judged on clicks, not plays</summary>
        <ul className="flex mt-2 list-disc flex-col gap-1 pl-5 text-sm text-ink">
          <li>Ads are judged on clicks, not plays. The optimiser cannot see plays for each ad, and a picture that gets clicks may bring few players.</li>
          <li>A person should check that ad's plays in Ads Manager.</li>
          <li>Players who come from ads do not count for Home recommendations.</li>
        </ul>
        <p className="mt-2 text-xs text-ink-2">An ad is paused for its click rate only from day 4, using data at least 2 days old, with 2,000 views or more and a clear gap to the best ad. At most one such pause a day, and it never leaves fewer than two ads running. A campaign that goes over what you approved is paused without waiting.</p>
      </details>

      <div className="flex flex-col gap-2 border-t border-hairline pt-3">
        <h4 className="text-sm font-medium text-ink">Waiting for your approval</h4>
        {proposals.length === 0 ? <p className={sub}>Nothing is waiting. Spend proposals appear here for you to approve or ignore.</p> : proposals.map((p) => (
          <div key={p.digest} className="flex flex-col gap-2 rounded-lg border border-hairline p-3">
            <p className="text-sm text-ink">{p.summary}</p>
            <p className="flex flex-wrap gap-x-3 text-xs text-ink-3"><span className="font-mono">{p.digest.slice(0, 16)}</span><span>{when(p.created)}</span></p>
            <Button size="sm" loading={busy === `approve-${p.digest}`} className="w-fit max-md:min-h-11" onClick={() => void act(`approve-${p.digest}`, "/api/ads/approve", { digest: p.digest }, "Approved.")}>Approve</Button>
          </div>
        ))}
      </div>

      <form className="flex flex-col gap-2 border-t border-hairline pt-3" onSubmit={(e) => {
        e.preventDefault();
        const message = ask.trim();
        if (!message) return;
        setReply(null);
        void act("ask", "/api/chat", { message }, "The agent answered.", 600000).then((r) => {
          if (r.ok) {
            setAsk("");
            setReply(typeof r.summary === "string" && r.summary.trim() ? r.summary : "Done.");
          }
        });
      }}>
        <label htmlFor="growth-ads-ask" className="text-sm font-medium text-ink">Ask the agent</label>
        <p id="growth-ads-ask-hint" className="text-xs text-ink-2">For example: propose a $5 a day campaign for 7 days, pause the campaign, or welcome new players on Discord. It cannot approve spend or change the cap; proposals wait above for you.</p>
        <Textarea id="growth-ads-ask" rows={2} aria-describedby="growth-ads-ask-hint" value={ask} onChange={(e) => setAsk(e.target.value)} maxLength={2000} />
        <Button type="submit" size="sm" disabled={!ask.trim()} loading={busy === "ask"} className="w-fit max-md:min-h-11"><Send className="size-3.5" strokeWidth={1.5} aria-hidden />Send</Button>
        {reply ? <p className="rounded-lg bg-board px-3 py-2 text-sm text-ink">{reply}</p> : null}
      </form>

      <div className="flex flex-col gap-2 border-t border-hairline pt-3">
        <h4 className="text-sm font-medium text-ink">Campaigns</h4>
        {approved.length > 0 ? (
          <ul className="flex flex-col gap-1 text-sm">
            {approved.map(([id, a]) => (
              <li key={id} className="flex flex-col gap-1 rounded-lg border border-hairline p-3">
                <p className="flex flex-wrap items-center gap-x-2">
                  <span className="break-all font-mono text-ink">{id}</span>
                  <span className="text-ink-2">approved up to {usd(a.total_micros)} for experience {a.universe_id}</span>
                </p>
                {lastActions.filter((x) => x.campaign_id === id).map((x, i) => (
                  <p key={i} className="text-ink-2">
                    Last pass: {x.action === "hold" ? "nothing paused" : x.action === "pause_ad" ? `asked to pause ad ${x.ad_id}` : "asked to pause the campaign"} ({x.reason}).{x.error ? ` It failed: ${x.error}` : ""}
                  </p>
                ))}
                {a.last_pause ? <p className="text-ink">{pauseText(a.last_pause)}</p> : null}
                <p className="text-xs text-ink-2">{raiseText(a)}</p>
              </li>
            ))}
          </ul>
        ) : <p className={sub}>No campaign has been approved yet.</p>}
        <Button variant="outline" size="sm" disabled={!st.has_opencloud_key} loading={busy === "campaigns"} className="w-fit max-md:min-h-11" onClick={() => void loadCampaigns()}>
          <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />Load campaigns from Roblox
        </Button>
        {campaigns ? (campaigns.length === 0 ? <p className={sub}>Roblox reports no campaigns.</p> : (
          <ul className="flex flex-col gap-1.5 text-sm">
            {campaigns.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-2">
                <span className="text-ink">{c.name}</span>
                <Pill>{c.status ?? "unknown"}</Pill>
                {c.id && c.status !== "PAUSED" ? (
                  <Button variant="outline" size="xs" loading={busy === `pause-${c.id}`} className="max-md:min-h-11" onClick={() => void act(`pause-${c.id}`, "/api/ads/pause", { campaign_id: c.id }, "Campaign paused.").then(() => loadCampaigns())}>
                    <PauseCircle className="size-3.5" strokeWidth={1.5} aria-hidden />Pause
                  </Button>
                ) : null}
              </li>
            ))}
          </ul>
        )) : null}
      </div>
    </section>
  );
}

export function GrowthPanel() {
  const [live, setLive] = useState("");
  return (
    <div className="flex flex-col gap-3">
      <p className={sub}>Your game's Discord server and Roblox Ads. Spending always needs your approval here.</p>
      <DiscordSection announce={setLive} />
      <AdsSection announce={setLive} />
      <p className="sr-only" role="status" aria-live="polite">{live}</p>
    </div>
  );
}
