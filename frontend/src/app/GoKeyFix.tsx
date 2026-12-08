import { useState } from "react";
import { Check, KeyRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Spinner } from "@/components/ui/spinner";
import { post } from "./data";

const GO_URL = "https://opencode.ai/inference/go/openai/v1";

/** True for the plain "key rejected" message the server sends when OpenCode Go says no. */
export const isGoKeyRejected = (text: string) => text.includes("OpenCode Go rejected the key");

/** Paste a current OpenCode Go key right where the error shows, save it, and prove it with a real call. */
export function GoKeyFix() {
  const [key, setKey] = useState("");
  const [state, setState] = useState<"idle" | "busy" | "ok" | "bad">("idle");
  const [note, setNote] = useState("");

  const save = async () => {
    setState("busy");
    setNote("");
    try {
      const saved = await post<{ ok?: boolean; error?: string }>("/api/config", {
        provider: "openai",
        base_url: GO_URL,
        model_id: "hy4-flash",
        api_key: key.trim(),
      });
      if (saved.ok === false) throw new Error(saved.error || "Could not save the key.");
      const test = await post<{ ok?: boolean; error?: string }>("/api/model/test");
      if (!test.ok) throw new Error(test.error || "The key was saved but the test call failed.");
      setKey("");
      setState("ok");
      setNote("Key saved and working. Send your message again.");
    } catch (e) {
      setState("bad");
      setNote(e instanceof Error ? e.message : "Could not save the key.");
    }
  };

  return (
    <form
      className="flex flex-col gap-2 border-t border-pill-pro-fg/20 pt-2"
      onSubmit={(e) => {
        e.preventDefault();
        if (key.trim() && state !== "busy") void save();
      }}
    >
      <label className="flex flex-col gap-1 text-xs font-medium">
        <span className="inline-flex items-center gap-1"><KeyRound className="size-3" strokeWidth={1.5} aria-hidden />Paste your current OpenCode Go key</span>
        <Input type="password" autoComplete="off" spellCheck={false} value={key} onChange={(e) => setKey(e.target.value)} placeholder="Paste your Go key" className="bg-surface font-mono text-xs text-ink" />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="submit" size="sm" disabled={!key.trim() || state === "busy"} className="max-md:min-h-11">
          {state === "busy" ? <Spinner /> : <Check className="size-3.5" strokeWidth={1.5} aria-hidden />}
          Save and test
        </Button>
        {note && <span role="status" className="text-xs">{note}</span>}
      </div>
    </form>
  );
}
