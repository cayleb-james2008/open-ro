import { useCallback, useEffect, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { CalendarCheck, ChevronRight, Gauge, LifeBuoy, Power } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { post, read } from "./data";

type Usage = { calls: number; tokens: number; daily_limit: number; limit_reached: boolean };

/** One closed settings row: the name and its state; the rest opens in place. */
export function Fold({ title, icon, state, children }: { title: string; icon: ReactNode; state?: string; children: ReactNode }) {
  return (
    <details aria-label={title} className="group px-3.5">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2.5 py-2.5 text-ink [&::-webkit-details-marker]:hidden">
        <span className="flex-none text-icon [&>svg]:size-[18px]">{icon}</span>
        <span className="min-w-0 text-base font-medium">{title}</span>
        <span className="ms-auto flex-none text-[13px] tabular-nums text-ink-2">{state}</span>
        <ChevronRight className="size-4 flex-none text-icon group-open:rotate-90" strokeWidth={1.75} aria-hidden />
      </summary>
      <div className="flex flex-col gap-2.5 pb-3.5">{children}</div>
    </details>
  );
}

/** What the AI has used today (an estimate) and an optional daily limit that stops new model calls. */
export function UsageSection() {
  const [u, setU] = useState<Usage | null>(null);
  const [limit, setLimit] = useState("");
  const load = useCallback(() => {
    read<Usage>("/api/usage").then((v) => { setU(v); setLimit(v.daily_limit ? String(v.daily_limit) : ""); }).catch(() => {});
  }, []);
  useEffect(load, [load]);
  const save = async (value: number) => {
    try { setU(await post<Usage>("/api/usage", { daily_limit: value })); toast.success(value ? "Daily limit saved" : "Daily limit removed"); }
    catch { toast.error("Could not save the limit"); }
  };
  if (!u) return null;
  return (
    <Fold title="AI usage" icon={<Gauge strokeWidth={1.75} aria-hidden />} state={u.limit_reached ? "Paused: limit reached" : `${u.calls.toLocaleString()} calls today`}>
      <p className="text-[13px] text-ink-2">
        Today: {u.calls.toLocaleString()} AI calls, about {u.tokens.toLocaleString()} tokens. This is an estimate to show how busy the agents are, not a bill.
        {u.limit_reached && " The daily limit is reached, so the agents are paused until tomorrow or until you raise it."}
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Input
          aria-label="Daily limit in tokens"
          inputMode="numeric"
          placeholder="No limit"
          value={limit}
          onChange={(e) => setLimit(e.target.value.replace(/\D/g, ""))}
          className="max-w-44"
        />
        <Button variant="outline" size="sm" onClick={() => void save(Number(limit) || 0)} className="bg-surface max-md:min-h-11">Set daily limit</Button>
      </div>
    </Fold>
  );
}

/** Copies a plain summary (version, setup, recent log lines, no keys) and says where the games live. */
export function HelpSection() {
  const [dir, setDir] = useState("");
  useEffect(() => { read<{ data_dir?: string }>("/api/diagnostics").then((d) => setDir(d.data_dir ?? "")).catch(() => {}); }, []);
  const copy = async () => {
    try {
      const { text } = await read<{ text: string }>("/api/diagnostics");
      await navigator.clipboard.writeText(text);
      toast.success("Copied. Paste it into your message; it has no keys in it.");
    } catch { toast.error("Could not copy the report"); }
  };
  return (
    <Fold title="Help & backup" icon={<LifeBuoy strokeWidth={1.75} aria-hidden />}>
      <p className="text-xs text-ink-2">Something broke? Copy a short report to send with your question. It has the version and recent errors, with keys and passwords left out, and nothing is sent anywhere.</p>
      <div><Button variant="outline" size="sm" onClick={() => void copy()} className="bg-surface max-md:min-h-11">Copy problem report</Button></div>
      {dir && <p className="text-xs text-ink-2">Your games, chats and settings live in <span className="font-mono">{dir}</span>. To back them up, close Open-Ro and copy that folder somewhere safe. To move to a new computer, put it back in the same place.</p>}
    </Fold>
  );
}

type ToggleProps = { label: string; icon: ReactNode; api: string; on: string; off: string };

/** A switch the computer remembers: shows what it does now and flips it. */
function ToggleSection({ label, icon, api, on: onText, off: offText }: ToggleProps) {
  const [on, setOn] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { read<{ on: boolean }>(api).then((v) => setOn(v.on)).catch(() => {}); }, [api]);
  if (on === null) return null;
  const flip = async () => {
    setBusy(true);
    try { const v = await post<{ on: boolean; message?: string }>(api, { on: !on }); setOn(v.on); if (v.message) toast.success(v.message); }
    catch (e) { toast.error(e instanceof Error ? e.message : "Could not change this"); }
    setBusy(false);
  };
  return (
    <Fold title={label} icon={icon} state={on ? "On" : "Off"}>
      <p className="text-[13px] text-ink-2">{on ? onText : offText.replace(/^Off\. /, "")}</p>
      <div><Button variant="outline" size="sm" disabled={busy} onClick={() => void flip()} className="bg-surface max-md:min-h-11">{on ? "Turn off" : "Turn on"}</Button></div>
    </Fold>
  );
}

/** Start Open-Ro by itself at sign-in so the Discord helper and announcements keep running without a window. */
export const BackgroundSection = () => (
  <ToggleSection
    label="Keep running in the background"
    icon={<Power className="size-4" strokeWidth={1.5} aria-hidden />}
    api="/api/background"
    on="On. Open-Ro starts by itself when you sign in and restarts if it stops, so your Discord helper and announcements keep going without a window."
    off="Off. Your Discord helper and announcements only work while Open-Ro is open. Turn this on to start it by itself when you sign in."
  />
);

/** Once a week the agent tells you how the published game is doing. */
export const CheckinSection = () => (
  <ToggleSection
    label="Weekly game check-in"
    icon={<CalendarCheck className="size-4" strokeWidth={1.5} aria-hidden />}
    api="/api/checkin"
    on="On. Once a week, while Open-Ro is open, the agent looks at how your published game is doing and tells you in the chat. It only reads and changes nothing; it uses a few AI calls."
    off="Off. Turn this on and the agent tells you once a week how your published game is doing, what worries it, and the first thing it would change."
  />
);
