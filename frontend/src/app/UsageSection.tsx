import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import { Gauge } from "lucide-react";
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
