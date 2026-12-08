import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { Check, Cpu, Hammer, Laptop, Rocket, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";
import { ProgressCircle } from "@/components/ProgressCircle/ProgressCircle";
import { MorphingDialog, MorphingDialogClose, MorphingDialogContainer, MorphingDialogContent, MorphingDialogDescription, MorphingDialogTitle } from "@/components/ui/morphing-dialog";
import { open as dialogSpring } from "@/motion";
import { ONBOARDING_KEY, normalizeEmbedStatus, post, read, type AntigravityModel, type ConfigSnap, type StudioEmbedStatus, type WorkspaceMode } from "./data";
import { call, enc } from "./ship/api";

const GO_URL = "https://opencode.ai/inference/go/openai/v1";
const AI_COMPANIES = [
  { name: "OpenCode Go", baseUrl: GO_URL, modelId: "hy4-flash-free", keyUrl: "https://opencode.ai/go" },
  { name: "OpenRouter", baseUrl: "https://openrouter.ai/api/v1", modelId: "anthropic/claude-sonnet-4.5", keyUrl: "https://openrouter.ai/keys" },
  { name: "Claude", baseUrl: "https://api.anthropic.com/v1", modelId: "claude-sonnet-5-5", keyUrl: "https://console.anthropic.com/settings/keys" },
  { name: "ChatGPT (OpenAI)", baseUrl: "https://api.openai.com/v1", modelId: "gpt-4.1", keyUrl: "https://platform.openai.com/api-keys" },
  { name: "Gemini", baseUrl: "https://generativelanguage.googleapis.com/v1beta/openai", modelId: "gemini-2.5-flash", keyUrl: "https://aistudio.google.com/apikey" },
] as const;

export function StartupWizard({
  open,
  onOpenChange,
  studioOk,
  activeProjectId,
  activeProjectName,
  onApplied,
  onDoneFocusComposer,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  studioOk: boolean;
  activeProjectId?: string | null;
  activeProjectName?: string | null;
  onApplied: (next: { studioConnected: boolean; modelConfigured?: boolean; workspaceMode: WorkspaceMode; modelId?: string }) => void;
  onDoneFocusComposer: () => void;
}) {
  const [step, setStep] = useState<1 | 2>(1);
  const [cfg, setCfg] = useState<ConfigSnap | null>(null);
  const [provider, setProvider] = useState<"antigravity" | "openai">("openai");
  const [modelId, setModelId] = useState("hy4-flash-free");
  const [baseUrl, setBaseUrl] = useState(GO_URL);
  const [apiKey, setApiKey] = useState("");
  const [ownAddress, setOwnAddress] = useState(false);
  const [embed, setEmbed] = useState<StudioEmbedStatus | null>(null);
  const [busy, setBusy] = useState("");
  const [liveStudio, setLiveStudio] = useState(false);
  const onAppliedRef = useRef(onApplied);
  onAppliedRef.current = onApplied;

  useEffect(() => {
    if (!open) setLiveStudio(false);
  }, [open, studioOk]);

  const refreshEmbed = useCallback(async () => {
    try {
      const raw = await read<Record<string, unknown>>("/api/studio/embed/status");
      const norm = normalizeEmbedStatus(raw?.status ?? raw);
      setEmbed(norm);
      if (norm.mcp_connected || norm.phase === "connected") {
        setLiveStudio(true);
        onAppliedRef.current({ studioConnected: true, workspaceMode: "studio_mcp" });
      }
    } catch { /* ignore */ }
  }, []);

  const load = useCallback(async () => {
    try {
      const c = await read<ConfigSnap>("/api/config");
      setCfg(c);
      // Antigravity is only shown as chosen when the person chose it; nothing is guessed.
      const useAgy = c.provider === "antigravity";
      const saved = c.provider === "opencode-go" || c.has_api_key;
      setProvider(useAgy ? "antigravity" : "openai");
      setModelId(useAgy ? c.model_id || c.antigravity_default_model || "gemini-4-hydrogen-high" : saved && c.model_id ? c.model_id : "hy4-flash-free");
      setBaseUrl(useAgy ? "" : saved && c.base_url ? c.base_url : GO_URL);
    } catch { /* ignore */ }
    await refreshEmbed();
  }, [refreshEmbed]);

  useEffect(() => {
    if (open) { setStep(1); void load(); }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!open || step !== 2 || liveStudio) return;
    void refreshEmbed();
    const t = window.setInterval(() => { void refreshEmbed(); }, 2500);
    return () => window.clearInterval(t);
  }, [open, step, liveStudio, refreshEmbed]);

  const saveModelAndNext = async () => {
    setBusy("model");
    try {
      const res = await post<ConfigSnap & { ok?: boolean; error?: string }>("/api/config", {
        provider,
        base_url: provider === "antigravity" ? "agy://antigravity" : baseUrl.trim(),
        model_id: modelId.trim() || (provider === "antigravity" ? "gemini-4-hydrogen-high" : "hy4-flash-free"),
        api_key: provider === "openai" && apiKey.trim() ? apiKey.trim() : undefined,
      });
      if (res.ok === false) { toast.error(res.error || "Could not save model."); return; }
      if (res.api_key_dropped) toast.warning("The saved model key was removed: it belonged to the old address. Type the key for this address in Settings.");
      onApplied({ studioConnected: res.studio_connected, modelConfigured: res.model_configured, workspaceMode: res.active_backend, modelId: res.model_id });
      setStep(2);
    } catch {
      toast.error("Could not save model.");
    } finally {
      setBusy("");
    }
  };

  const embedAndOpenProject = async () => {
    setBusy("studio");
    const url = activeProjectId
      ? `/api/projects/${enc(activeProjectId)}/open-in-studio`
      : "/api/studio/embed/transfer";
    const t = await call<Record<string, unknown>>(url, { transfer: true, rebuild: true });
    if (t.ok) {
      const norm = normalizeEmbedStatus(t.status ?? t);
      setEmbed(norm);
      if (norm.mcp_connected || norm.phase === "connected" || t.connected === true || t.place_open === true) {
        setLiveStudio(true);
        onAppliedRef.current({ studioConnected: true, workspaceMode: "studio_mcp" });
        toast.success(activeProjectName ? `Opened ${activeProjectName} in Studio` : "Studio connected");
      } else if (norm.phase === "awaiting_signin") {
        toast("Sign in inside Studio to connect");
      }
      setBusy("");
      await refreshEmbed();
      return;
    }
    await launchOrGrabStudio();
  };

  const launchOrGrabStudio = async () => {
    setBusy("studio");
    if (embed?.studio_running || embed?.already_logged_in) {
      const a = await call<Record<string, unknown>>("/api/studio/embed/attach", {});
      if (a.ok) {
        const norm = normalizeEmbedStatus(a.status ?? a);
        setEmbed(norm);
        if (norm.mcp_connected || norm.phase === "connected") {
          setLiveStudio(true);
          onAppliedRef.current({ studioConnected: true, workspaceMode: "studio_mcp" });
          toast.success("Connected to Roblox Studio");
        } else if (norm.phase === "awaiting_signin") {
          toast("Sign in inside Studio to connect");
        } else {
          setLiveStudio(true);
        }
        setBusy("");
        return;
      }
    }
    const r = await call<{ studio_connected?: boolean; error?: string }>("/api/studio/launch-and-continue", {});
    if (r.ok && r.studio_connected) {
      setLiveStudio(true);
      toast.success("Studio connected");
    } else {
      const e = await call<Record<string, unknown>>("/api/studio/embed/launch", {});
      if (e.ok) {
        const norm = normalizeEmbedStatus(e.status ?? e);
        setEmbed(norm);
        if (norm.mcp_connected || norm.phase === "connected") {
          setLiveStudio(true);
          toast.success("Studio connected");
        } else {
          toast.success("Studio opened");
        }
      } else {
        toast.error(r.error || "Open Roblox Studio to connect.");
      }
    }
    setBusy("");
    await refreshEmbed();
  };

  const finish = () => {
    try { localStorage.setItem(ONBOARDING_KEY, "1"); } catch { /* ignore */ }
    onOpenChange(false);
    setTimeout(onDoneFocusComposer, 80);
  };

  const company = AI_COMPANIES.find((c) => c.baseUrl === baseUrl.trim());
  const onThisComputer = /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])([:/]|$)/i.test(baseUrl.trim());
  const needsKey = provider === "openai" && !!baseUrl.trim() && !onThisComputer && !apiKey.trim() && !cfg?.has_api_key;

  const agyModels: AntigravityModel[] = cfg?.antigravity_models?.length
    ? cfg.antigravity_models.slice(0, 4)
    : [{ id: "gemini-4-hydrogen-high", label: "Gemini 4 Hydrogen" }];

  return (
    <MorphingDialog transition={dialogSpring} open={open} onOpenChange={(next) => { if (!next) try { localStorage.setItem(ONBOARDING_KEY, "1"); } catch {} ; onOpenChange(next); }}>
      <MorphingDialogContainer>
        <MorphingDialogContent className="relative mx-3 flex w-full max-w-[520px] flex-col max-h-[92dvh] overflow-y-auto rounded-dialog border border-hairline bg-surface p-5 text-ink shadow-lift">
          <div data-startup-wizard className="flex flex-col gap-4">
          <div className="flex items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <ProgressCircle value={Math.round((step / 2) * 100)} radius={15} strokeWidth={3.5} className="size-9 flex-none">
                <span className="font-mono text-xs font-medium tabular-nums text-ink">{step}/2</span>
              </ProgressCircle>
              <div>
                <MorphingDialogTitle className="font-heading text-title font-semibold">Set up OpenRO</MorphingDialogTitle>
                <MorphingDialogDescription className="text-sm text-ink-2">
                  {step === 1 ? "Pick the AI that builds your game" : "Connect Roblox Studio"}
                </MorphingDialogDescription>
              </div>
            </div>
            <MorphingDialogClose aria-label="Skip setup" className="static inline-flex size-11 cursor-pointer items-center justify-center rounded-lg border border-hairline bg-surface text-ink-2 hover:bg-board hover:text-ink md:size-8">
              <X className="size-4" strokeWidth={1.5} aria-hidden />
            </MorphingDialogClose>
          </div>

          {step === 1 && (
            <div className="flex flex-col gap-3">
              <p className="text-sm text-ink-2">OpenRO needs an AI to design and write your game. OpenCode Go is the easy choice: get a key from their website and paste it here. You can change this later in Settings. OpenRO only ever uses the AI you pick here.</p>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <Button
                  variant={provider === "openai" ? "default" : "outline"}
                  onClick={() => { setProvider("openai"); if (!baseUrl.trim() || baseUrl === "agy://antigravity") { setBaseUrl(GO_URL); setModelId("hy4-flash-free"); } }}
                  className="h-auto flex-col items-start gap-1 whitespace-normal py-3 text-left sm:h-auto"
                >
                  <span className="inline-flex items-center gap-1.5 text-sm font-medium"><Cpu className="size-4" strokeWidth={1.5} aria-hidden />OpenCode Go (recommended)</span>
                  <span className={`text-xs ${provider === "openai" ? "text-blue-fg" : "text-ink-2"}`}>Paste a key. Any AI that works like OpenAI also works.</span>
                </Button>
                {cfg?.antigravity_available !== false && (
                  <Button
                    variant={provider === "antigravity" ? "default" : "outline"}
                    onClick={() => { setProvider("antigravity"); setModelId(cfg?.antigravity_default_model || "gemini-4-hydrogen-high"); }}
                    className="h-auto flex-col items-start gap-1 whitespace-normal py-3 text-left sm:h-auto"
                  >
                    <span className="inline-flex items-center gap-1.5 text-sm font-medium"><Cpu className="size-4" strokeWidth={1.5} aria-hidden />Antigravity</span>
                    <span className={`text-xs ${provider === "antigravity" ? "text-blue-fg" : "text-ink-2"}`}>Optional. Uses the Antigravity app you are signed in to.</span>
                  </Button>
                )}
              </div>

              {provider === "antigravity" ? (
                <div className="flex flex-wrap gap-1.5">
                  {agyModels.map((m) => (
                    <Button key={m.id} variant={modelId === m.id ? "secondary" : "outline"} size="sm" onClick={() => setModelId(m.id)} className="max-md:min-h-11">
                      {modelId === m.id && <Check className="size-3.5" strokeWidth={2} aria-hidden />}
                      <span>{m.label || m.id}</span>
                    </Button>
                  ))}
                </div>
              ) : (
                <div className="flex flex-col gap-2">
                  {(cfg?.detected_gateways ?? []).length > 0 && (
                    <div className="flex flex-wrap gap-1.5" aria-label="AI found on this computer">
                      {cfg!.detected_gateways.map((gw) => (
                        <Button key={`${gw.base_url}-${gw.model_id}`} variant={baseUrl.trim() === gw.base_url && modelId.trim() === gw.model_id ? "secondary" : "outline"} size="sm" onClick={() => { setBaseUrl(gw.base_url); setModelId(gw.model_id); }} className="h-auto max-w-full flex-wrap justify-start whitespace-normal py-1.5 text-left sm:h-auto max-md:min-h-11">
                          <span>Found on this computer:</span><span className="min-w-0 break-all font-mono">{gw.model_id}</span>
                        </Button>
                      ))}
                    </div>
                  )}
                  <div className="flex flex-wrap gap-1.5" aria-label="Pick your AI company">
                    {AI_COMPANIES.map((c) => (
                      <Button key={c.name} variant={company?.name === c.name ? "secondary" : "outline"} size="sm" onClick={() => { setBaseUrl(c.baseUrl); setModelId(c.modelId); }} className="max-md:min-h-11">
                        {company?.name === c.name && <Check className="size-3.5" strokeWidth={2} aria-hidden />}{c.name}
                      </Button>
                    ))}
                  </div>
                  {company && (
                    <a href={company.keyUrl} target="_blank" rel="noreferrer" className="text-xs font-medium text-ink underline">Get your {company.name} key (opens their website)</a>
                  )}
                  <details open={ownAddress || !baseUrl.trim()} onToggle={(e) => setOwnAddress(e.currentTarget.open)} className="text-[13px] text-ink-2">
                      <summary className="min-h-8 cursor-pointer py-1.5 max-md:min-h-11">Using a different AI?{baseUrl.trim() && <span className="break-all"> Now: {onThisComputer ? "an AI on this computer" : baseUrl.trim().replace(/^https?:\/\//, "").split("/")[0]}</span>}</summary>
                      <div className="flex flex-col gap-2 pt-1">
                      <Input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="Web address of your AI (https://…)" className="font-mono text-xs" aria-label="Web address of your AI" />
                      <Input value={modelId} onChange={(e) => setModelId(e.target.value)} placeholder="Model name" className="font-mono text-xs" aria-label="Model name" />
                      </div>
                  </details>
                  <Input type="password" value={apiKey} onChange={(e) => setApiKey(e.target.value)} placeholder="Your key" className="font-mono text-xs" aria-label="Your key" />
                  <p className="text-xs text-ink-2">
                    {needsKey
                      ? "Paste your key to continue. Your AI company gives it to you in your account, on a page called API keys. It is kept on this computer."
                      : "A key is a password from your AI company. Leave it empty for an AI running on this computer. It is kept here and only sent to the address above."}
                  </p>
                </div>
              )}

              <div className="flex justify-end gap-2 pt-1">
                <Button variant="ghost" onClick={finish} className="max-md:min-h-11">Skip</Button>
                <Button variant="default" disabled={busy === "model" || (provider === "openai" && !baseUrl.trim()) || needsKey} onClick={() => void saveModelAndNext()} className="active:scale-[0.99] max-md:min-h-11">
                  {busy === "model" ? "Saving…" : "Next"}
                </Button>
              </div>
            </div>
          )}

          {step === 2 && (
            <div className="flex flex-col gap-3">
              <div className="flex flex-col gap-2.5 rounded-card border border-hairline bg-board/50 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-2 text-sm font-medium text-ink">
                    {liveStudio ? <Check className="size-4 text-dot-green" strokeWidth={2} aria-hidden /> : <Laptop className="size-4 text-icon" strokeWidth={1.5} aria-hidden />}
                    {liveStudio
                      ? "Roblox Studio connected"
                      : embed?.already_logged_in
                        ? "Found your logged-in Roblox Studio"
                        : embed?.phase === "awaiting_signin"
                          ? "Sign in above: OpenRO connects automatically"
                          : "Connect Roblox Studio"}
                  </span>
                  <Pill className={liveStudio ? "bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg" : "bg-pill-inactive-bg px-2 py-0.5 text-xs text-pill-inactive-fg"}>
                    {liveStudio ? "Connected" : embed?.phase === "awaiting_signin" ? "Waiting" : "Optional"}
                  </Pill>
                </div>

                {!liveStudio && embed?.phase === "awaiting_signin" && embed.running && (
                  <div className="overflow-hidden rounded-sm border border-hairline bg-surface">
                    <img
                      src={embed.stream_url || "/api/studio/stream.mjpg"}
                      alt="Live Roblox Studio sign-in stream"
                      className="max-h-52 w-full object-contain"
                    />
                  </div>
                )}

                {!liveStudio && embed?.phase !== "awaiting_signin" && (
                  <p className="text-xs text-ink-2">
                    {embed?.place_open === false
                      ? embed.guidance || "Studio is on the Start Page. Open your project into Edit mode."
                      : embed?.already_logged_in
                        ? `${embed.running_studios?.[0]?.place_name || "Your open Studio session"} is ready.`
                        : "Studio is optional. You can build and playtest without it, and connect it any time in Settings."}
                  </p>
                )}

                {(!liveStudio || embed?.place_open === false) && embed?.phase !== "awaiting_signin" && (
                  <div className="flex flex-wrap items-center gap-2">
                    <Button variant="default" size="sm" disabled={busy === "studio"} onClick={() => void embedAndOpenProject()} className="max-md:min-h-11">
                      <Rocket className="size-3.5" strokeWidth={1.5} aria-hidden />
                      {busy === "studio" ? "Opening…" : "Open my game in Roblox Studio"}
                    </Button>
                    {(embed?.already_logged_in || embed?.studio_running) && embed?.place_open !== false && (
                      <Button variant="outline" size="sm" disabled={busy === "studio"} onClick={() => void launchOrGrabStudio()} className="max-md:min-h-11">
                        Connect the Studio that is open
                      </Button>
                    )}
                  </div>
                )}
              </div>
              <div className="flex justify-between gap-2 pt-1">
                <Button variant="outline" onClick={() => setStep(1)} className="max-md:min-h-11">Back</Button>
                <Button variant="default" onClick={finish} className="max-md:min-h-11">
                  <Hammer className="size-4" strokeWidth={1.5} aria-hidden />Start Building
                </Button>
              </div>
            </div>
          )}
          </div>
        </MorphingDialogContent>
      </MorphingDialogContainer>
    </MorphingDialog>
  );
}
