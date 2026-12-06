import { useCallback, useEffect, useId, useState, type FormEvent } from "react";
import { BadgeDollarSign, ExternalLink, MessagesSquare, PauseCircle, RefreshCw, Send, ShieldAlert } from "lucide-react";
import { Button, Input, Pill, PillIndicator, Textarea } from "@/components/ui";
import { call } from "./ship/api";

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
  invite_url?: string | null;
  open_tickets?: string[];
  owner_steps?: string[];
  last_upkeep?: { at: number; result?: Record<string, unknown>; error?: string } | null;
  upkeep_problems?: string[];
  upkeep_every_secs?: number;
  token_masked?: string | null;
  passphrase_set?: boolean;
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
type AdsStatus = {
  mode?: string;
  real_spend_switch?: boolean;
  spend_off_reason?: string;
  passphrase_set?: boolean;
  has_opencloud_key?: boolean;
  local_programs_on?: boolean;
  locked_until?: number;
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

function DiscordSection({ announce }: { announce: (m: string) => void }) {
  const [st, setSt] = useState<DiscordStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [token, setToken] = useState("");
  const [pass, setPass] = useState("");
  const [appId, setAppId] = useState("");
  const [guildId, setGuildId] = useState("");
  const [steps, setSteps] = useState<Step[] | null>(null);
  const [actions, setActions] = useState<ActionEntry[] | null>(null);
  const [ask, setAsk] = useState("");
  const [reply, setReply] = useState<AgentReply | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    const [s, log] = await Promise.all([
      call<DiscordStatus>("/api/discord/status"),
      call<{ actions: ActionEntry[] }>("/api/discord/actions?limit=30"),
    ]);
    if (!s.ok) {
      setErr(s.error || "Could not read the Discord status.");
      setSt(null);
      return;
    }
    setErr(null);
    setSt(s);
    setAppId((v) => v || s.application_id || "");
    setGuildId((v) => v || s.guild_id || "");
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

  // Changes that open Discord up need the owner passphrase; the server checks it.
  const withPass = <T extends object>(body: T) => ({ ...body, passphrase: pass });
  const needPass = () => {
    if (pass.trim()) return false;
    const m = "Type the owner passphrase first.";
    setErr(m);
    announce(m);
    document.getElementById("growth-pass")?.focus();
    return true;
  };
  const saveToken = (e: FormEvent) => {
    e.preventDefault();
    if (!token.trim() || needPass()) return;
    void run("token", () => call("/api/discord/token", withPass({ token: token.trim() })), "Bot token saved.").then((r) => {
      if (r.ok) setToken("");
    });
  };
  const saveServer = (e: FormEvent) => {
    e.preventDefault();
    if (needPass()) return;
    void run("server", () => call("/api/discord/configure", withPass({ application_id: appId.trim(), guild_id: guildId.trim() })), "Server saved.");
  };

  if (!st) {
    return (
      <section className={card} aria-labelledby="growth-discord">
        <h3 id="growth-discord" className="flex items-center gap-2 text-base font-medium text-ink"><MessagesSquare className="size-4" strokeWidth={1.5} aria-hidden />Discord</h3>
        {err ? <Notice tone="error">{err}</Notice> : <p className={sub}>Reading the Discord status…</p>}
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

      {!configured ? (
        <ol className="list-decimal space-y-1 pl-5 text-sm text-ink-2">
          {(st.owner_steps ?? []).map((s) => <li key={s}>{s}</li>)}
        </ol>
      ) : null}

      <div className="flex flex-col gap-1.5">
        <label htmlFor="growth-pass" className="text-sm font-medium text-ink">Owner passphrase</label>
        <p id="growth-pass-hint" className="text-xs text-ink-2">
          {st.passphrase_set
            ? "Needed to save the token or server, see or apply setup, resume changes, turn member reading on or ask the helper. Pausing never needs it."
            : "Not set yet. Set it once from a terminal with openro-rs --set-ads-passphrase. Until then, Discord can be paused but not connected or resumed."}
        </p>
        <Input id="growth-pass" type="password" autoComplete="off" spellCheck={false} aria-describedby="growth-pass-hint" value={pass} onChange={(e) => setPass(e.target.value)} className="max-md:h-11 sm:max-w-sm" />
      </div>

      <form onSubmit={saveToken} className="flex flex-col gap-1.5" aria-labelledby="growth-token-label">
        <label id="growth-token-label" htmlFor="growth-token" className="text-sm font-medium text-ink">Bot token</label>
        <p id="growth-token-hint" className="text-xs text-ink-2">{st.token_masked ? `Saved (${st.token_masked}). Paste a new one to replace it.` : "Kept in OpenRO's secret store on this computer. It is never shown again."}</p>
        <div className="flex flex-col gap-2 sm:flex-row">
          <Input id="growth-token" type="password" autoComplete="off" spellCheck={false} aria-describedby="growth-token-hint" value={token} onChange={(e) => setToken(e.target.value)} className="max-md:h-11" />
          <Button type="submit" size="default" disabled={!token.trim()} loading={busy === "token"} className="max-md:min-h-11">Save token</Button>
        </div>
      </form>

      <form onSubmit={saveServer} className="grid gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="growth-app" className="text-sm font-medium text-ink">Application id</label>
          <Input id="growth-app" inputMode="numeric" autoComplete="off" spellCheck={false} value={appId} onChange={(e) => setAppId(e.target.value)} className="font-mono max-md:h-11" />
        </div>
        <div className="flex flex-col gap-1.5">
          <label htmlFor="growth-guild" className="text-sm font-medium text-ink">Server id</label>
          <Input id="growth-guild" inputMode="numeric" autoComplete="off" spellCheck={false} value={guildId} onChange={(e) => setGuildId(e.target.value)} className="font-mono max-md:h-11" />
        </div>
        <Button type="submit" variant="outline" disabled={!appId.trim() || !guildId.trim()} loading={busy === "server"} className="max-md:min-h-11">Save server</Button>
      </form>
      {st.invite_url ? (
        <a href={st.invite_url} target="_blank" rel="noopener noreferrer" className="inline-flex w-fit items-center gap-1.5 text-sm text-blue underline-offset-2 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus">
          Invite the bot to your server <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden /><span className="sr-only">(opens Discord in a new tab)</span>
        </a>
      ) : null}

      <div className="flex flex-col gap-3 border-t border-hairline pt-3">
        <Toggle
          label="Pause all Discord changes"
          hint="While paused, OpenRO and its helper change nothing on Discord. Reading still works."
          checked={Boolean(st.paused)}
          disabled={busy !== null}
          onChange={(on) => {
            if (!on && needPass()) return;
            void run("pause", () => call("/api/discord/pause", on ? { paused: true } : withPass({ paused: false })), on ? "Discord changes paused." : "Discord changes resumed.");
          }}
        />
        <Toggle
          label="Let the AI helper read member messages"
          hint="Off by default. Turning it on sends members' messages to your AI model provider. Discord's developer terms neither allow nor ban this outright. As we read them (not legal advice), it is only OK if the provider has agreed in writing to use the messages just for you, with no training or reuse of its own, and deletes them when you stop. A personal chat plan, a free tier that trains on inputs, or a coding CLI subscription usually does not give that promise. Your bot also needs a privacy policy that names the provider, and the Message Content intent turned on in the Developer Portal. Telling members in the server that an AI reads messages is recommended."
          checked={Boolean(st.agent_reads_messages)}
          disabled={busy !== null}
          onChange={(on) => {
            if (on && needPass()) return;
            void run("reads", () => call("/api/discord/member-reading", on ? withPass({ on }) : { on }), on ? "Member reading on." : "Member reading off.");
          }}
        />
      </div>

      <div className="flex flex-col gap-2 border-t border-hairline pt-3">
        <h4 className="text-sm font-medium text-ink">Server setup</h4>
        <p className={sub}>Channels, roles and rules for the game's community. Applying only adds what is missing; it never deletes.</p>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" disabled={!configured} loading={busy === "preview"} className="max-md:min-h-11" onClick={() => !needPass() && void run("preview", async () => {
            const r = await call<{ steps: Step[] }>("/api/discord/preview", withPass({}), { timeoutMs: 60000 });
            if (r.ok) setSteps(r.steps ?? []);
            return r;
          })}>See changes</Button>
          <Button size="sm" disabled={!configured || st.paused} loading={busy === "apply"} className="max-md:min-h-11" onClick={() => !needPass() && void run("apply", async () => {
            const r = await call<{ steps: Step[] }>("/api/discord/apply", withPass({}), { timeoutMs: 120000 });
            if (r.ok) setSteps(r.steps ?? []);
            return r;
          }, "Setup applied.")}>Apply setup</Button>
        </div>
        {!configured ? <p className="text-xs text-ink-2">Save the token and server first.</p> : st.paused ? <p className="text-xs text-ink-2">Resume Discord changes to apply.</p> : null}
        {steps ? <StepList steps={steps} /> : null}
      </div>

      <form className="flex flex-col gap-2 border-t border-hairline pt-3" onSubmit={(e) => {
        e.preventDefault();
        if (!ask.trim() || needPass()) return;
        void run("ask", async () => {
          const r = await call<AgentReply>("/api/discord/agent", withPass({ message: ask.trim() }), { timeoutMs: 180000 });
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
    </section>
  );
}

function AdsSection({ announce }: { announce: (m: string) => void }) {
  const [st, setSt] = useState<AdsStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [pass, setPass] = useState<Record<string, string>>({});
  // Reading or pausing campaigns reaches the Roblox account, so it needs the owner passphrase.
  const [ownerPass, setOwnerPass] = useState("");

  const load = useCallback(async () => {
    const s = await call<AdsStatus>("/api/ads/status");
    if (!s.ok) {
      setErr(s.error || "Could not read the ads status.");
      setSt(null);
      return;
    }
    setErr(s.error ?? null);
    setSt(s);
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const act = async (label: string, url: string, body: unknown, done: string) => {
    setBusy(label);
    const r = await call(url, body, { timeoutMs: 60000 });
    setBusy(null);
    const msg = r.ok ? done : r.error || "That did not work.";
    setErr(r.ok ? null : msg);
    announce(msg);
    await load();
    return r;
  };

  const needOwnerPass = () => {
    if (ownerPass.trim()) return false;
    const m = "Type the owner passphrase first.";
    setErr(m);
    announce(m);
    document.getElementById("ads-pass")?.focus();
    return true;
  };

  const loadCampaigns = async () => {
    if (needOwnerPass()) return;
    setBusy("campaigns");
    const r = await call<{ campaigns: Campaign[] }>("/api/ads/campaigns", { passphrase: ownerPass }, { timeoutMs: 60000 });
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
        {err ? <Notice tone="error">{err}</Notice> : <p className={sub}>Reading the ads status…</p>}
        <Button variant="outline" size="sm" className="w-fit max-md:min-h-11" onClick={() => void load()}><RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />Try again</Button>
      </section>
    );
  }
  const proposals = st.proposals ?? [];
  const approved = Object.entries(st.campaigns ?? {});
  const lockedNow = (st.locked_until ?? 0) * 1000 > Date.now();
  const lastActions = st.last_tick?.result?.actions ?? [];
  return (
    <section className={card} aria-labelledby="growth-ads">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {heading}
        <Pill><PillIndicator variant={st.real_spend_switch ? "warning" : "info"} />{st.real_spend_switch ? "Real spend allowed" : "Real spend off"}</Pill>
      </div>
      {!st.real_spend_switch ? (
        <div className="flex gap-2 rounded-lg bg-board px-3 py-2">
          <ShieldAlert className="mt-0.5 size-4 shrink-0 text-ink-2" strokeWidth={1.5} aria-hidden />
          <p className="text-sm text-ink">{st.spend_off_reason}</p>
        </div>
      ) : null}
      {err ? <Notice tone="error">{err}</Notice> : null}

      <ul className="flex flex-col gap-1 text-sm text-ink-2">
        <li>{st.has_opencloud_key ? "Open Cloud key saved in Settings." : "No Open Cloud key yet. Add one in Settings to read campaigns."}</li>
        <li>{st.passphrase_set ? "Owner passphrase is set." : "No owner passphrase yet. Set it once from a terminal: openro-rs --set-ads-passphrase"}</li>
        {st.local_programs_on ? <li>Local programs are switched on (OPENRO_ALLOW_LOCAL_PROGRAMS=1), so approvals are refused.</li> : null}
        {lockedNow ? <li>Approvals are locked after wrong passphrases until {new Date((st.locked_until ?? 0) * 1000).toLocaleString()}.</li> : null}
        <li>The optimiser only ever pauses. {st.last_tick ? `Last pass ${when(st.last_tick.at)}.` : "It has not run a pass yet."}{st.last_tick?.result?.held ? ` It was held: ${st.last_tick.result.held}` : ""}</li>
      </ul>

      <div className="flex flex-col gap-2 border-t border-hairline pt-3">
        <h4 className="text-sm font-medium text-ink">Before you trust a pause</h4>
        <ul className="flex list-disc flex-col gap-1 pl-5 text-sm text-ink">
          <li>Ads are judged on clicks, not plays. The optimiser cannot see plays for each ad, and a picture that gets clicks may bring few players.</li>
          <li>A person should check that ad's plays in Ads Manager.</li>
          <li>Players who come from ads do not count for Home recommendations.</li>
        </ul>
        <p className="text-xs text-ink-2">An ad is paused for its click rate only from day 4, using data at least 2 days old, with 2,000 views or more and a clear gap to the best ad. At most one such pause a day, and it never leaves fewer than two ads running. A campaign that goes over what you approved is paused without waiting.</p>
      </div>

      <div className="flex flex-col gap-2 border-t border-hairline pt-3">
        <h4 className="text-sm font-medium text-ink">Waiting for your approval</h4>
        {proposals.length === 0 ? <p className={sub}>Nothing is waiting. Spend proposals appear here for you to approve or ignore.</p> : proposals.map((p) => (
          <form key={p.digest} className="flex flex-col gap-2 rounded-lg border border-hairline p-3" onSubmit={(e) => {
            e.preventDefault();
            const phrase = pass[p.digest] ?? "";
            setPass((m) => ({ ...m, [p.digest]: "" }));
            void act(`approve-${p.digest}`, "/api/ads/approve", { digest: p.digest, passphrase: phrase }, "Approved.");
          }}>
            <p className="text-sm text-ink">{p.summary}</p>
            <p className="flex flex-wrap gap-x-3 text-xs text-ink-3"><span className="font-mono">{p.digest.slice(0, 16)}</span><span>{when(p.created)}</span></p>
            <label htmlFor={`pp-${p.digest}`} className="text-sm font-medium text-ink">Owner passphrase</label>
            <div className="flex flex-col gap-2 sm:flex-row">
              <Input id={`pp-${p.digest}`} type="password" autoComplete="off" value={pass[p.digest] ?? ""} onChange={(e) => setPass((m) => ({ ...m, [p.digest]: e.target.value }))} className="max-md:h-11" />
              <Button type="submit" disabled={!(pass[p.digest] ?? "")} loading={busy === `approve-${p.digest}`} className="max-md:min-h-11">Approve</Button>
            </div>
            <p className="text-xs text-ink-2">Type it here only, never into chat.</p>
          </form>
        ))}
      </div>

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
        ) : <p className={sub}>No campaign has been approved. Everything stays a dry run.</p>}
        <div className="flex flex-col gap-1.5">
          <label htmlFor="ads-pass" className="text-sm font-medium text-ink">Owner passphrase</label>
          <p id="ads-pass-hint" className="text-xs text-ink-2">Needed to load or pause campaigns, because both reach your Roblox account.</p>
          <Input id="ads-pass" type="password" autoComplete="off" spellCheck={false} aria-describedby="ads-pass-hint" value={ownerPass} onChange={(e) => setOwnerPass(e.target.value)} className="max-md:h-11 sm:max-w-sm" />
        </div>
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
                  <Button variant="outline" size="xs" loading={busy === `pause-${c.id}`} className="max-md:min-h-11" onClick={() => {
                    if (needOwnerPass()) return;
                    void act(`pause-${c.id}`, "/api/ads/pause", { campaign_id: c.id, passphrase: ownerPass }, "Campaign paused.").then(() => loadCampaigns());
                  }}>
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
      <p className={sub}>Your game's Discord server and Roblox Ads. Owner controls. The in-app agent has no tools for this panel, and the Discord changes that open things up also need your owner passphrase.</p>
      <DiscordSection announce={setLive} />
      <AdsSection announce={setLive} />
      <p className="sr-only" role="status" aria-live="polite">{live}</p>
    </div>
  );
}
