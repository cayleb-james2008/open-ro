import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Gauge, LifeBuoy } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { post, read } from "./data";

type Usage = { calls: number; tokens: number; daily_limit: number; limit_reached: boolean };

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
    <section aria-label="AI usage" className="flex flex-col gap-2.5 rounded-card border border-hairline bg-board/50 p-3.5">
      <span className="flex items-center gap-2 text-base font-medium text-ink"><Gauge className="size-4" strokeWidth={1.5} aria-hidden />AI usage</span>
      <p className="text-xs text-ink-2">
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
    </section>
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
    <section aria-label="Help and backup" className="flex flex-col gap-2.5 rounded-card border border-hairline bg-board/50 p-3.5">
      <span className="flex items-center gap-2 text-base font-medium text-ink"><LifeBuoy className="size-4" strokeWidth={1.5} aria-hidden />Help &amp; backup</span>
      <p className="text-xs text-ink-2">Something broke? Copy a short report to send with your question. It has the version and recent errors, with keys and passwords left out, and nothing is sent anywhere.</p>
      <div><Button variant="outline" size="sm" onClick={() => void copy()} className="bg-surface max-md:min-h-11">Copy problem report</Button></div>
      {dir && <p className="text-xs text-ink-2">Your games, chats and settings live in <span className="font-mono">{dir}</span>. To back them up, close Open-Ro and copy that folder somewhere safe. To move to a new computer, put it back in the same place.</p>}
    </section>
  );
}
