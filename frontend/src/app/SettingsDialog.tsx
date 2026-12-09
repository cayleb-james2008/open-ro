import { useCallback, useEffect, useId, useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Box, Check, Cpu, Droplets, ExternalLink, Globe, History, Image as ImageIcon, KeyRound, Laptop, Layers, Moon, Plug, RefreshCw, Rocket, Server, ShieldCheck, SlidersHorizontal, Sun, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { Pill } from "@/components/kibo-ui/pill";
import {
  MorphingDialog,
  MorphingDialogClose,
  MorphingDialogContainer,
  MorphingDialogContent,
  MorphingDialogDescription,
  MorphingDialogTitle,
  MorphingDialogTrigger,
} from "@/components/ui/morphing-dialog";
import { open as dialogSpring } from "@/motion";
import { StudioContextAndRecoveryPanel } from "./AdaptersPanel";
import { post, read, type AntigravityIssue, type AntigravityModel, type ConfigSnap, type WorkspaceMode } from "./data";
import { OpenCloudSettings } from "./ship/OpenCloudSettings";
import { BackgroundSection, CheckinSection, Fold, HelpSection, UsageSection } from "./UsageSection";

const GO_URL = "https://opencode.ai/inference/go/openai/v1";

const SETTINGS_CATS = [
  { id: "general", label: "General", icon: SlidersHorizontal },
  { id: "model", label: "Model", icon: Cpu },
  { id: "studio", label: "Roblox Studio", icon: Server },
  { id: "create", label: "Art & 3D", icon: Box },
] as const;
type SettingsCat = (typeof SETTINGS_CATS)[number]["id"];

/** A closed row in its own box, for settings most people never need. */
const More = (props: { title: string; icon: ReactNode; children: ReactNode }) => (
  <div className="flex-none rounded-card border border-hairline bg-board/50"><Fold {...props} /></div>
);

export function SettingsDialog({
  theme,
  onThemeChange,
  surface = "classic",
  onSurfaceChange,
  open,
  onOpenChange,
  onApplied,
  compactLabel,
  workspaceMode,
  showTrigger = true,
  onOpenCloudChanged,
  onOpenSnapshots,
  onOpenPluginSetup,
  onOpenWizard,
  canCheckUpdate,
  onCheckUpdate,
  activeProjectId,
  startOn,
  children,
}: {
  theme: "light" | "dark";
  onThemeChange: (t: "light" | "dark") => void;
  surface?: "classic" | "glass";
  onSurfaceChange?: (s: "classic" | "glass") => void;
  open: boolean;
  /** Section to show when the dialog opens (for example the model section after a key error). */
  startOn?: SettingsCat;
  onOpenChange: (open: boolean) => void;
  onApplied: (next: {
    studioConnected: boolean;
    modelConfigured: boolean;
    workspaceMode: WorkspaceMode;
    modelId?: string;
    antigravityIssue?: AntigravityIssue | null;
  }) => void;
  compactLabel?: string;
  workspaceMode: WorkspaceMode;
  showTrigger?: boolean;
  onOpenCloudChanged?: () => void;
  onOpenSnapshots?: () => void;
  onOpenPluginSetup?: () => void;
  onOpenWizard?: () => void;
  canCheckUpdate?: boolean;
  onCheckUpdate?: () => void;
  activeProjectId?: string | null;
  children?: ReactNode;
}) {
  const [cat, setCat] = useState<SettingsCat>(startOn ?? "general");
  useEffect(() => { if (open) setCat(startOn ?? "general"); }, [open, startOn]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [refreshingModels, setRefreshingModels] = useState(false);
  const [loadErr, setLoadErr] = useState("");
  const [cfg, setCfg] = useState<ConfigSnap | null>(null);

  const [provider, setProvider] = useState<"antigravity" | "openai">("openai");
  const [backup, setBackup] = useState("none");
  const [agyModels, setAgyModels] = useState<AntigravityModel[]>([]);
  const [agyIssue, setAgyIssue] = useState<AntigravityIssue | null>(null);
  const [baseUrl, setBaseUrl] = useState("");
  const [modelId, setModelId] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [mcpCommand, setMcpCommand] = useState("");
  const [wsMode, setWsMode] = useState("auto");
  const [autoInstallPlugin, setAutoInstallPlugin] = useState(true);
  const [webMode, setWebMode] = useState<"browser" | "byok" | "local_server">("browser");
  const [localServerUrl, setLocalServerUrl] = useState("http://127.0.0.1:8077");
  const [imageProvider, setImageProvider] = useState<"chatgpt" | "auto" | "gemini" | "openai">("chatgpt");
  const [preferredArtWorkflow, setPreferredArtWorkflow] = useState<string>("default");
  const [geminiApiKey, setGeminiApiKey] = useState("");
  const [clearGeminiKey, setClearGeminiKey] = useState(false);
  const [openaiImageKey, setOpenaiImageKey] = useState("");
  const [clearOpenaiImageKey, setClearOpenaiImageKey] = useState(false);
  const [model3dProvider, setModel3dProvider] = useState<"tripo_studio" | "tripo_api" | "blender_mcp">("tripo_studio");
  const [tripoModel, setTripoModel] = useState("v3.1-20260211");
  const [tripoCanvasUrl, setTripoCanvasUrl] = useState("https://studio.tripo3d.ai/canvas");
  const [tripoApiKey, setTripoApiKey] = useState("");
  const [clearTripoKey, setClearTripoKey] = useState(false);
  const [testing3d, setTesting3d] = useState(false);
  const [tripoTestResult, setTripoTestResult] = useState<{ passed: boolean; detail: string } | null>(null);
  const [browserStatus, setBrowserStatus] = useState<{
    camoufox_installed?: boolean;
    profile_dir?: string;
    profile_initialized?: boolean;
    login_window_open?: boolean;
    login_window_url?: string | null;
  } | null>(null);
  const [browserBusy, setBrowserBusy] = useState(false);
  const [browserNotice, setBrowserNotice] = useState<string>("");

  const tripoModelSelectId = useId();
  const tripoCanvasUrlInputId = useId();
  const tripoKeyInputId = useId();
  const tripoKeyHelpId = useId();

  const loadBrowserStatus = useCallback(async () => {
    try {
      const b = await read<{
        camoufox_installed?: boolean;
        profile_dir?: string;
        profile_initialized?: boolean;
        login_window_open?: boolean;
        login_window_url?: string | null;
      }>("/api/browser/status");
      setBrowserStatus(b);
    } catch {
      /* optional on standalone web_engine */
    }
  }, []);

  const loadConfig = useCallback(async () => {
    setLoading(true);
    setLoadErr("");
    try {
      const data = await read<ConfigSnap>("/api/config");
      setCfg(data);
      // Only the saved choice counts; Antigravity is never picked just because it is installed.
      const nextProv: "antigravity" | "openai" = data.provider === "antigravity" ? "antigravity" : "openai";
      setBackup(data.backup_provider || "none");
      setProvider(nextProv);
      setAgyModels(data.antigravity_models ?? []);
      setAgyIssue(data.antigravity_issue ?? null);
      setBaseUrl(data.base_url || "");
      setModelId(data.model_id || (nextProv === "antigravity" ? data.antigravity_default_model || "gemini-4-hydrogen-high" : ""));
      setApiKey("");
      setClearKey(false);
      setMcpCommand(data.mcp_command || "");
      setWsMode(data.workspace_mode || "auto");
      setAutoInstallPlugin(data.auto_install_plugin !== false);
      if (data.web_mode) setWebMode(data.web_mode);
      if (data.local_server_url) setLocalServerUrl(data.local_server_url);
      if (
        data.image_provider === "chatgpt" ||
        data.image_provider === "gemini" ||
        data.image_provider === "openai" ||
        data.image_provider === "auto"
      ) {
        setImageProvider(data.image_provider);
      } else {
        setImageProvider("chatgpt");
      }
      setPreferredArtWorkflow(data.preferred_art_workflow?.trim() || "default");
      setGeminiApiKey("");
      setClearGeminiKey(false);
      setOpenaiImageKey("");
      setClearOpenaiImageKey(false);
      if (
        data.model3d_provider === "tripo_studio" ||
        data.model3d_provider === "tripo_api" ||
        data.model3d_provider === "blender_mcp"
      ) {
        setModel3dProvider(data.model3d_provider);
      } else {
        setModel3dProvider("tripo_studio");
      }
      setTripoModel(data.tripo_model || "v3.1-20260211");
      setTripoCanvasUrl(data.tripo_canvas_url || "https://studio.tripo3d.ai/canvas");
      setTripoApiKey("");
      setClearTripoKey(false);
      setTripoTestResult(null);
      if (!data.web_engine) {
        void loadBrowserStatus();
      }
    } catch (e) {
      setLoadErr(e instanceof Error ? e.message : "Could not load runtime settings.");
    } finally {
      setLoading(false);
    }
  }, [loadBrowserStatus]);

  useEffect(() => {
    if (open) void loadConfig();
  }, [open, loadConfig]);

  const refreshAgyModels = async () => {
    setRefreshingModels(true);
    try {
      const m = await read<{ models?: AntigravityModel[]; issue?: AntigravityIssue | null }>("/api/models?refresh=1");
      if (Array.isArray(m.models)) setAgyModels(m.models);
      if (m.issue !== undefined) setAgyIssue(m.issue);
    } catch {
      toast.error("Could not refresh Antigravity models.");
    } finally {
      setRefreshingModels(false);
    }
  };

  // The model key belongs to the address it was saved for (the server drops it when the
  // address changes without a new key), so "leave blank to keep" would be wrong then.
  const originOf = (u: string) => {
    try {
      return new URL(u.trim()).origin;
    } catch {
      return u.trim();
    }
  };
  const keyAddressChanged =
    provider === "openai" && Boolean(cfg?.has_api_key) && !clearKey && !apiKey.trim() && Boolean(cfg?.base_url) && originOf(baseUrl) !== originOf(cfg?.base_url ?? "");

  const saveConfig = async () => {
    setSaving(true);
    setLoadErr("");
    try {
      const imagePayload = {
        image_provider: imageProvider,
        preferred_art_workflow: preferredArtWorkflow,
        gemini_api_key: geminiApiKey.trim() || undefined,
        clear_gemini_api_key: clearGeminiKey,
        openai_image_api_key: openaiImageKey.trim() || undefined,
        clear_openai_image_api_key: clearOpenaiImageKey,
        ...(cfg?.web_engine
          ? {}
          : {
              model3d_provider: model3dProvider,
              tripo_model: tripoModel,
              tripo_canvas_url: tripoCanvasUrl.trim(),
              tripo_api_key: tripoApiKey.trim() || undefined,
              clear_tripo_api_key: clearTripoKey,
            }),
      };
      const defaultAgy = cfg?.antigravity_default_model || "gemini-4-hydrogen-high";
      const payload: Record<string, unknown> = cfg?.web_engine
        ? {
            web_mode: webMode,
            base_url: baseUrl.trim(),
            model_id: modelId.trim(),
            api_key: apiKey.trim() || undefined,
            clear_api_key: clearKey,
            local_server_url: localServerUrl.trim() || "http://127.0.0.1:8077",
            ...imagePayload,
          }
        : {
            provider,
            backup_provider: backup,
            base_url: provider === "antigravity" ? "agy://antigravity" : baseUrl.trim(),
            model_id: modelId.trim() || (provider === "antigravity" ? defaultAgy : ""),
            api_key: provider === "antigravity" ? undefined : apiKey.trim() || undefined,
            clear_api_key: provider === "antigravity" ? false : clearKey,
            mcp_command: mcpCommand.trim(),
            workspace_mode: wsMode,
            auto_install_plugin: autoInstallPlugin,
            ...imagePayload,
          };
      const res = await post<ConfigSnap & { ok?: boolean; error?: string }>("/api/config", payload);
      if (res.ok === false) {
        setLoadErr(res.error || "Could not save settings.");
        return;
      }
      setCfg(res);
      if (res.antigravity_models) setAgyModels(res.antigravity_models);
      setAgyIssue(res.antigravity_issue ?? null);
      setApiKey("");
      setClearKey(false);
      setGeminiApiKey("");
      setClearGeminiKey(false);
      setOpenaiImageKey("");
      setClearOpenaiImageKey(false);
      setTripoApiKey("");
      setClearTripoKey(false);
      onApplied({
        studioConnected: res.studio_connected,
        modelConfigured: res.model_configured,
        workspaceMode: res.active_backend,
        modelId: res.model_id,
        antigravityIssue: res.antigravity_issue ?? null,
      });
      toast.success(cfg?.web_engine ? "Workspace engine updated" : "Model & Studio settings applied");
      if (res.api_key_dropped) toast.warning("The model address changed, so the old key was removed. Type the key for the new address.");
      onOpenChange(false);
    } catch {
      setLoadErr("Could not load settings. Is OpenRO still running?");
    } finally {
      setSaving(false);
    }
  };

  const test3dConnection = async () => {
    setTesting3d(true);
    setTripoTestResult(null);
    try {
      const res = await post<{ ok?: boolean; passed?: boolean; detail?: string }>("/api/tripo/test", {
        provider: model3dProvider,
        model: tripoModel,
        ...(tripoApiKey.trim() ? { api_key: tripoApiKey.trim() } : {}),
      });
      const passed = Boolean(res.passed);
      setTripoTestResult({
        passed,
        detail: res.detail || (passed ? "3D provider verified." : "Not connected yet."),
      });
    } catch {
      setTripoTestResult({ passed: false, detail: "Could not reach /api/tripo/test." });
    } finally {
      setTesting3d(false);
    }
  };

  const launchSharedLogin = async (service: string) => {
    setBrowserBusy(true);
    setBrowserNotice("");
    try {
      const res = await post<{ ok?: boolean; message?: string; error?: string }>("/api/browser/login", {
        service,
      });
      if (res.ok === false) {
        setBrowserNotice(res.error || "Could not open the sign-in window.");
      } else {
        setBrowserNotice(res.message || "Sign-in window opened. Close it once you are signed in.");
        await loadBrowserStatus();
      }
    } catch {
      setBrowserNotice("Could not reach /api/browser/login.");
    } finally {
      setBrowserBusy(false);
    }
  };

  const closeSharedLogin = async () => {
    setBrowserBusy(true);
    try {
      const res = await post<{ message?: string }>("/api/browser/close-login", {});
      setBrowserNotice(res.message || "Closed login window.");
      await loadBrowserStatus();
    } catch {
      setBrowserNotice("Could not close the sign-in window.");
    } finally {
      setBrowserBusy(false);
    }
  };

  const pickGateway = (gBase: string, gModel: string) => {
    setProvider("openai");
    setBaseUrl(gBase);
    setModelId(gModel);
    setApiKey("");
    setClearKey(true);
  };

  const backendLabel =
    workspaceMode === "studio_mcp"
      ? "Live Studio link"
      : workspaceMode === "local_place"
        ? "Local copy"
        : workspaceMode === "browser_place"
          ? "Browser Engine"
          : "Offline";

  return (
    <MorphingDialog transition={dialogSpring} open={open} onOpenChange={onOpenChange}>
      {showTrigger && (
        <MorphingDialogTrigger
          thing="settings"
          aria-label="Settings"
          className="flex min-h-11 w-full items-center justify-between gap-2 rounded-lg border border-hairline bg-board/60 px-3 text-sm font-medium text-ink transition-[color,background-color,border-color] duration-(--dur-press) ease-(--ease-house) hover:bg-board focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus md:min-h-9"
        >
          <span className="inline-flex min-w-0 items-center gap-2">
            <SlidersHorizontal className="size-4 flex-none text-icon" strokeWidth={1.5} aria-hidden />
            <span className="truncate">Settings</span>
          </span>
          <span className="truncate font-mono text-xs text-ink-3">{compactLabel || backendLabel}</span>
        </MorphingDialogTrigger>
      )}

      <MorphingDialogContainer>
        <MorphingDialogContent className="relative mx-3 flex h-[min(700px,88dvh)] w-full max-w-[880px] flex-col rounded-dialog border border-hairline bg-surface text-ink shadow-lift">
          <div data-settings-dialog className="flex min-h-0 flex-1 flex-col">
            <div className="flex items-start justify-between gap-3 border-b border-hairline px-5 py-4">
              <div className="min-w-0">
                <MorphingDialogTitle className="text-title font-medium text-ink">
                  Settings
                </MorphingDialogTitle>
                <MorphingDialogDescription className="sr-only">
                  Appearance, model, Roblox Studio and creation tools.
                </MorphingDialogDescription>
              </div>
              <MorphingDialogClose
                aria-label="Close settings"
                className="static inline-flex size-11 flex-none cursor-pointer items-center justify-center rounded-lg border border-hairline bg-surface text-ink-2 transition-[color,background-color,border-color] duration-(--dur-press) ease-(--ease-house) hover:bg-board hover:text-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus md:size-8"
              >
                <X className="size-4" strokeWidth={1.5} aria-hidden />
              </MorphingDialogClose>
            </div>

            <div className="flex min-h-0 flex-1 flex-col md:flex-row">
              <nav aria-label="Settings categories" className="flex flex-none gap-1 overflow-x-auto border-b border-hairline p-2 md:w-56 md:flex-col md:overflow-visible md:border-b-0 md:border-r md:p-3">
                {SETTINGS_CATS.map(({ id, label, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    aria-current={cat === id ? "page" : undefined}
                    onClick={() => setCat(id)}
                    className="flex min-h-11 flex-none items-center gap-2.5 whitespace-nowrap rounded-lg px-3 text-left text-[15px] text-ink-2 outline-none hover:bg-board hover:text-ink focus-visible:ring-2 focus-visible:ring-focus aria-[current=page]:bg-board aria-[current=page]:font-medium aria-[current=page]:text-ink md:min-h-9"
                  >
                    <Icon className="size-[18px] text-icon" strokeWidth={1.75} aria-hidden />
                    {label}
                  </button>
                ))}
              </nav>
            <div className="flex min-h-0 min-w-0 flex-1 flex-col gap-5 overflow-y-auto px-5 py-4">
              {cat === "general" && (<>
              {/* 1. Appearance (Light / Dark + Surface Style inside Settings per #67) */}
              <section aria-label="Appearance settings" className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <h3 className="text-base font-medium text-ink">Appearance</h3>
                    <p className="text-xs text-ink-2">Saved to this browser for Light and Dark modes.</p>
                  </div>
                  <SegmentedControl aria-label="Appearance" size="sm">
                    <SegmentedControlItem
                      data-checked={theme === "light" ? "" : undefined}
                      aria-pressed={theme === "light"}
                      onClick={() => onThemeChange("light")}
                      className="gap-1.5 max-md:!h-11 max-md:px-3"
                    >
                      <Sun className="size-3.5" strokeWidth={1.5} aria-hidden />
                      Light
                    </SegmentedControlItem>
                    <SegmentedControlItem
                      data-checked={theme === "dark" ? "" : undefined}
                      aria-pressed={theme === "dark"}
                      onClick={() => onThemeChange("dark")}
                      className="gap-1.5 max-md:!h-11 max-md:px-3"
                    >
                      <Moon className="size-3.5" strokeWidth={1.5} aria-hidden />
                      Dark
                    </SegmentedControlItem>
                  </SegmentedControl>
                </div>

                {onSurfaceChange && (
                  <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-3">
                    <div className="min-w-0">
                      <h4 className="text-base font-medium text-ink">Surface style</h4>
                      <p className="text-xs text-ink-2">Liquid Glass adds optical edge refraction on panels and buttons.</p>
                    </div>
                    <SegmentedControl aria-label="Surface style" size="sm">
                      <SegmentedControlItem
                        data-surface-option="classic"
                        data-checked={surface === "classic" ? "" : undefined}
                        aria-pressed={surface === "classic"}
                        onClick={() => onSurfaceChange("classic")}
                        className="gap-1.5 max-md:!h-11 max-md:px-3"
                      >
                        <Layers className="size-3.5" strokeWidth={1.5} aria-hidden />
                        Classic
                      </SegmentedControlItem>
                      <SegmentedControlItem
                        data-surface-option="glass"
                        data-checked={surface === "glass" ? "" : undefined}
                        aria-pressed={surface === "glass"}
                        onClick={() => onSurfaceChange("glass")}
                        className="gap-1.5 max-md:!h-11 max-md:px-3"
                      >
                        <Droplets className="size-3.5" strokeWidth={1.5} aria-hidden />
                        Liquid Glass
                      </SegmentedControlItem>
                    </SegmentedControl>
                  </div>
                )}
              </section>

              {children}

              </>)}
              {loadErr && (
                <div role="alert" className="rounded-card border border-hairline bg-pill-pro-bg px-3.5 py-2.5 text-sm text-pill-pro-fg">
                  {loadErr}
                </div>
              )}

              {loading && !cfg ? (
                <p className="text-sm text-ink-2">Looking for an AI and Roblox Studio on this computer…</p>
              ) : cfg?.web_engine ? (cat !== "model" ? null :
                /* Standalone Browser Engine Settings */
                <section aria-label="Web Studio engine" className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Globe className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                      <h3 className="text-base font-medium text-ink">Execution Engine</h3>
                    </div>
                    <Pill className="bg-tag-mint-bg px-2 py-0.5 text-xs text-tag-mint-fg">IndexedDB persisted</Pill>
                  </div>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {(
                      [
                        { id: "browser", label: "Browser Compiler", sub: "Zero-key local Luau" },
                        { id: "byok", label: "BYOK LLM", sub: "Session-only key" },
                        { id: "local_server", label: "Local OpenRO", sub: "127.0.0.1:8077" },
                      ] as const
                    ).map((opt) => (
                      <Button
                        key={opt.id}
                        variant={webMode === opt.id ? "default" : "outline"}
                        size="sm"
                        onClick={() => setWebMode(opt.id)}
                        className="h-auto flex-col items-start gap-0.5 whitespace-normal py-2 text-left sm:h-auto max-md:min-h-11"
                      >
                        <span className="text-xs font-medium">{opt.label}</span>
                        <span className={`text-xs ${webMode === opt.id ? "text-blue-fg" : "text-ink-2"}`}>{opt.sub}</span>
                      </Button>
                    ))}
                  </div>

                  {webMode === "byok" && (
                    <div className="flex flex-col gap-2.5 border-t border-hairline pt-3">
                      <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                        <span>OpenAI-compatible Base URL</span>
                        <Input
                          value={baseUrl}
                          onChange={(e) => setBaseUrl(e.target.value)}
                          placeholder="https://api.openai.com/v1 or http://127.0.0.1:8790/v1"
                          className="font-mono text-xs"
                        />
                      </label>
                      <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                        <span>Model ID</span>
                        <Input
                          value={modelId}
                          onChange={(e) => setModelId(e.target.value)}
                          placeholder="gpt-4o-mini or deepseek-v4.1-flash-free"
                          className="font-mono text-xs"
                        />
                      </label>
                      <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                        <span>API Key (stored in sessionStorage only, cleared when tab closes)</span>
                        <Input
                          type="password"
                          value={apiKey}
                          onChange={(e) => {
                            setApiKey(e.target.value);
                            setClearKey(false);
                          }}
                          placeholder={cfg.has_api_key ? `Saved in session (${cfg.api_key_masked})` : "Optional for 127.0.0.1 loopback"}
                          className="font-mono text-xs"
                        />
                      </label>
                    </div>
                  )}

                  {webMode === "local_server" && (
                    <div className="flex flex-col gap-2 border-t border-hairline pt-3">
                      <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                        <span>Local openro-rs URL</span>
                        <Input
                          value={localServerUrl}
                          onChange={(e) => setLocalServerUrl(e.target.value)}
                          placeholder="http://127.0.0.1:8077"
                          className="font-mono text-xs"
                        />
                      </label>
                      <p className="text-xs text-ink-2">
                        Point to a local <code className="rounded-sm bg-surface px-1 font-mono">openro-rs</code> server for desktop tools and builds.
                      </p>
                    </div>
                  )}
                </section>
              ) : (
                <>
                  {cat === "model" && (
                  <>
                  <section aria-label="Model provider" className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Cpu className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                        <h3 className="text-base font-medium text-ink">Model Provider</h3>
                      </div>
                      <Button
                        variant="ghost"
                        size="xs"
                        disabled={refreshingModels}
                        onClick={() => void (provider === "antigravity" ? refreshAgyModels() : loadConfig())}
                        className="text-ink-2 hover:text-ink max-md:min-h-11"
                      >
                        <RefreshCw className={`size-3 ${refreshingModels ? "motion-safe:animate-spin" : ""}`} strokeWidth={1.5} aria-hidden />
                        {provider === "antigravity" ? "Refresh models" : "Find AI on this computer"}
                      </Button>
                    </div>

                    {(cfg?.antigravity_available || provider === "antigravity") && (
                      <SegmentedControl aria-label="Model provider" size="sm" className="w-full">
                        <SegmentedControlItem
                          data-checked={provider === "antigravity" ? "" : undefined}
                          aria-pressed={provider === "antigravity"}
                          onClick={() => {
                            setProvider("antigravity");
                            if (!modelId.trim() || baseUrl.startsWith("http")) {
                              setModelId(cfg?.antigravity_default_model || "gemini-4-hydrogen-high");
                            }
                          }}
                          className="flex-1 justify-center gap-1.5 max-md:!h-11"
                        >
                          <Cpu className="size-3.5" strokeWidth={1.5} aria-hidden />
                          Antigravity
                        </SegmentedControlItem>
                        <SegmentedControlItem
                          data-checked={provider === "openai" ? "" : undefined}
                          aria-pressed={provider === "openai"}
                          onClick={() => {
                            setProvider("openai");
                            if (baseUrl === "agy://antigravity") setBaseUrl("");
                          }}
                          className="flex-1 justify-center gap-1.5 max-md:!h-11"
                        >
                          <Globe className="size-3.5" strokeWidth={1.5} aria-hidden />
                          OpenCode Go or another AI
                        </SegmentedControlItem>
                      </SegmentedControl>
                    )}

                    {agyIssue && (
                      <div
                        role="alert"
                        data-agy-issue
                        className={`flex flex-wrap items-center justify-between gap-2 rounded-sm px-3 py-2 text-sm ${agyIssue.kind === "quota" ? "bg-pill-warn-bg text-pill-warn-fg" : "bg-pill-pro-bg text-pill-pro-fg"}`}
                      >
                        <span>{agyIssue.message}</span>
                        {agyIssue.resets_in && (
                          <span className="text-xs font-medium">resets in <span className="font-mono">{agyIssue.resets_in}</span></span>
                        )}
                      </div>
                    )}

                    {provider === "antigravity" ? (
                      <div className="flex flex-col gap-2" data-agy-picker>
                        <div className="flex items-center justify-between gap-2 text-xs text-ink-2">
                          <span>Select an Antigravity model (Hydrogen default)</span>
                          <span className="font-mono text-ink">{modelId || cfg?.antigravity_default_model || "gemini-4-hydrogen-high"}</span>
                        </div>
                        {agyModels.length > 0 ? (
                          <div className="grid max-h-44 grid-cols-1 gap-1.5 overflow-y-auto sm:grid-cols-2">
                            {agyModels.map((m) => {
                              const active = (modelId.trim() || cfg?.antigravity_default_model || "gemini-4-hydrogen-high") === m.id;
                              return (
                                <Button
                                  key={m.id}
                                  variant={active ? "default" : "outline"}
                                  size="sm"
                                  onClick={() => setModelId(m.id)}
                                  className="h-auto min-h-11 flex-col items-start gap-0.5 py-2 text-left sm:h-auto"
                                >
                                  <span className="flex w-full items-center justify-between gap-1 text-xs font-medium">
                                    <span className="truncate">{m.label || m.id}</span>
                                    {active && <Check className="size-3 flex-none" strokeWidth={2} aria-hidden />}
                                  </span>
                                  <span className={`truncate font-mono text-xs ${active ? "text-blue-fg" : "text-ink-2"}`}>{m.id}</span>
                                </Button>
                              );
                            })}
                          </div>
                        ) : (
                          <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                            <span>Antigravity Model ID</span>
                            <Input
                              value={modelId}
                              onChange={(e) => setModelId(e.target.value)}
                              placeholder={cfg?.antigravity_default_model || "gemini-4-hydrogen-high"}
                              className="font-mono text-xs"
                            />
                          </label>
                        )}
                      </div>
                    ) : (
                      <>
                        <div className="flex flex-col gap-1.5">
                          <Button
                            variant={baseUrl.trim() === GO_URL ? "default" : "outline"}
                            size="sm"
                            onClick={() => { setBaseUrl(GO_URL); setModelId("hy4-flash"); }}
                            className="h-auto min-h-11 w-full flex-col items-start gap-0.5 py-2 text-left sm:h-auto"
                          >
                            <span className="text-xs font-medium">OpenCode Go (recommended)</span>
                            <span className={`text-xs ${baseUrl.trim() === GO_URL ? "text-blue-fg" : "text-ink-2"}`}>Paste your OpenCode Go key below. Any other AI that works like OpenAI also works.</span>
                          </Button>
                          <a href="https://opencode.ai/go" target="_blank" rel="noreferrer" className="text-xs font-medium text-ink underline">Get an OpenCode Go key (opens their website)</a>
                        </div>

                        {cfg && cfg.detected_gateways.length > 0 && (
                          <div className="flex flex-col gap-1.5">
                            <span className="text-xs text-ink-2">AI found on this computer (no key needed)</span>
                            <div className="flex flex-wrap gap-1.5">
                              {cfg.detected_gateways.map((gw) => {
                                const active = baseUrl.trim() === gw.base_url && modelId.trim() === gw.model_id;
                                return (
                                  <Button
                                    key={`${gw.base_url}-${gw.model_id}`}
                                    variant={active ? "default" : "outline"}
                                    size="xs"
                                    onClick={() => pickGateway(gw.base_url, gw.model_id)}
                                    className="max-md:min-h-11"
                                  >
                                    {active && <Check className="size-3" strokeWidth={2} aria-hidden />}
                                    <span className="font-mono text-xs">{gw.model_id}</span>
                                  </Button>
                                );
                              })}
                            </div>
                          </div>
                        )}

                        <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                          <span>Web address of your AI</span>
                          <Input
                            value={baseUrl}
                            onChange={(e) => setBaseUrl(e.target.value)}
                            placeholder="http://127.0.0.1:11434/v1"
                            className="font-mono text-xs"
                          />
                        </label>

                        <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                          <span>Model ID</span>
                          <Input
                            value={modelId}
                            onChange={(e) => setModelId(e.target.value)}
                            placeholder="qwen2.5:3b"
                            className="font-mono text-xs"
                          />
                        </label>

                        <div className="flex flex-col gap-1.5">
                          <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                            <span className="inline-flex items-center gap-1">
                              <KeyRound className="size-3 text-icon" strokeWidth={1.5} aria-hidden />
                              Your key (leave empty for an AI running on this computer)
                            </span>
                            <Input
                              type="password"
                              value={apiKey}
                              onChange={(e) => {
                                setApiKey(e.target.value);
                                setClearKey(false);
                              }}
                              placeholder={
                                cfg?.has_api_key && !clearKey
                                  ? keyAddressChanged
                                    ? "Type the key for this address"
                                    : cfg.key_source === "old_signin_file"
                                      ? "Only the old OpenCode sign-in file is used. Paste your current key"
                                      : `Saved (${cfg.api_key_masked || "configured"}) (leave blank to keep)`
                                  : "Leave empty for an AI running on this computer"
                              }
                              aria-describedby={keyAddressChanged ? "settings-key-address-note" : undefined}
                              className="font-mono text-xs"
                            />
                          </label>
                          {keyAddressChanged && (
                            <p id="settings-key-address-note" className="text-xs text-ink-2">
                              The saved key only goes to {cfg?.base_url}. If you save this new address without typing a key, the saved key is removed.
                            </p>
                          )}
                          {cfg?.has_api_key && !clearKey && (
                            <div>
                              <Button
                                variant="ghost"
                                size="xs"
                                onClick={() => setClearKey(true)}
                                className="text-ink-2 hover:text-ink max-md:min-h-11"
                              >
                                Clear saved key
                              </Button>
                            </div>
                          )}
                        </div>
                      </>
                    )}

                    <label className="flex flex-col gap-1 text-xs font-medium text-ink-2" data-backup-ai>
                      <span>If my AI fails, try:</span>
                      <select
                        name="backup_provider"
                        value={backup}
                        onChange={(e) => setBackup(e.target.value)}
                        className="h-9 rounded-lg border border-[var(--field-border)] bg-surface px-2.5 text-sm text-ink max-md:h-11"
                      >
                        <option value="none">Nothing (recommended)</option>
                        <option value="opencode-go">OpenCode Go</option>
                        <option value="opencode">OpenCode Zen</option>
                        <option value="antigravity">Antigravity</option>
                        <option value="openai-codex">ChatGPT (Codex)</option>
                      </select>
                      <span className="text-xs font-normal text-ink-2">Off unless you pick one. OpenRO only uses the AI you chose above, and says &ldquo;Used your backup AI&rdquo; whenever it uses this one.</span>
                    </label>
                  </section>

                  </>)}
                  {cat === "studio" && (
                  <>
                  <section aria-label="Studio workspace backend" className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Server className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                        <h3 className="text-base font-medium text-ink">Roblox Studio &amp; Place Backend</h3>
                      </div>
                      <Pill className="bg-tag-sky-bg px-2 py-0.5 text-xs text-tag-sky-fg">
                        {cfg?.active_backend === "studio_mcp"
                          ? "Live Studio link"
                          : cfg?.active_backend === "local_place"
                            ? "Local copy"
                            : cfg?.active_backend === "browser_place"
                              ? "Browser Engine"
                              : backendLabel}
                      </Pill>
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      {(
                        [
                          { id: "auto", label: "Auto", sub: "Live Studio, else local copy" },
                          { id: "local_place", label: "Local copy", sub: "Saved on this computer" },
                          { id: "studio_mcp", label: "Live Studio link", sub: "Edit the open Studio" },
                        ] as const
                      ).map((opt) => (
                        <Button
                          key={opt.id}
                          variant={wsMode === opt.id ? "default" : "outline"}
                          size="sm"
                          onClick={() => setWsMode(opt.id)}
                          className="h-auto flex-col items-start gap-0.5 whitespace-normal py-2 text-left sm:h-auto max-md:min-h-11"
                        >
                          <span className="text-xs font-medium">{opt.label}</span>
                          <span className={`text-xs ${wsMode === opt.id ? "text-blue-fg" : "text-ink-2"}`}>{opt.sub}</span>
                        </Button>
                      ))}
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-2">
                      <span className="inline-flex items-center gap-1.5">
                        <Laptop className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
                        {cfg?.vinegar_detected
                          ? "Vinegar Roblox Studio detected"
                          : "Roblox Studio not open; Local Place persists game.rbxlx"}
                      </span>
                      {cfg?.rbxlx_path && (
                        <code className="max-w-full truncate font-mono text-xs text-ink-3">{cfg.rbxlx_path}</code>
                      )}
                    </div>

                    <details className="text-[13px] text-ink-2">
                      <summary className="cursor-pointer py-1 max-md:min-h-11 max-md:py-3">Advanced</summary>
                      <div className="flex flex-col gap-3 pt-2">
                    <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                      <span>Custom Studio link command (optional)</span>
                      <Input
                        value={mcpCommand}
                        onChange={(e) => setMcpCommand(e.target.value)}
                        placeholder={cfg?.vinegar_mcp_path || "~/.local/bin/roblox-studio-mcp"}
                        className="font-mono text-xs"
                      />
                    </label>

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-2.5">
                      <span className="text-xs text-ink-2">Auto-install Studio companion plugin on Vinegar launch</span>
                      <Button
                        variant={autoInstallPlugin ? "default" : "outline"}
                        size="sm"
                        aria-pressed={autoInstallPlugin}
                        onClick={() => setAutoInstallPlugin((v) => !v)}
                        className="max-md:min-h-11"
                      >
                        {autoInstallPlugin ? "Enabled" : "Off"}
                      </Button>
                    </div>
                      </div>
                    </details>
                  </section>
                  </>)}
                </>
              )}

              {/* Roblox Open Cloud: write-only key, always masked */}
              {cat === "studio" && !cfg?.web_engine && <More title="Publishing key (Roblox Open Cloud)" icon={<Plug strokeWidth={1.75} aria-hidden />}><OpenCloudSettings onChanged={onOpenCloudChanged} /></More>}

              {/* Read-only Project Context Snapshot & Tool Recovery Health */}
              {cat === "studio" && <More title="Recovery and context" icon={<History strokeWidth={1.75} aria-hidden />}><StudioContextAndRecoveryPanel projectId={activeProjectId} /></More>}

              {/* 3D Model Generation (Tripo Subscription Default + Free Blender MCP) */}
              {cat === "create" && cfg && !cfg.web_engine && (
                <section aria-label="3D model generation" data-settings-tripo className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Box className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                      <h3 className="text-base font-medium text-ink">3D Model Generation</h3>
                    </div>
                    <Pill className="bg-tag-research-bg px-2 py-0.5 text-xs text-tag-research-fg">
                      {model3dProvider === "tripo_studio"
                        ? "Tripo 3D (your account)"
                        : model3dProvider === "tripo_api"
                          ? cfg.has_tripo_api_key
                            ? "Tripo 3D (key) · Saved"
                            : "Tripo 3D (key)"
                          : "Free Blender"}
                    </Pill>
                  </div>

                  <p className="text-xs text-ink-2">
                    New builds make 3D models with your Tripo account in the built-in browser. Free mode uses Blender on this computer.
                  </p>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                    {(
                      [
                        { id: "tripo_studio", label: "Tripo 3D (your account)", sub: "Built-in browser (default)" },
                        { id: "tripo_api", label: "Tripo 3D (key)", sub: "Uses a Tripo key" },
                        { id: "blender_mcp", label: "Free Blender", sub: "Made for Roblox" },
                      ] as const
                    ).map((opt) => (
                      <Button
                        key={opt.id}
                        type="button"
                        variant={model3dProvider === opt.id ? "default" : "outline"}
                        size="sm"
                        aria-pressed={model3dProvider === opt.id}
                        onClick={() => setModel3dProvider(opt.id)}
                        className="h-auto flex-col items-start gap-0.5 whitespace-normal py-2 text-left sm:h-auto max-md:min-h-11"
                      >
                        <span className="text-xs font-medium">{opt.label}</span>
                        <span className={`text-xs ${model3dProvider === opt.id ? "text-blue-fg" : "text-ink-2"}`}>{opt.sub}</span>
                      </Button>
                    ))}
                  </div>

                  <details className="text-[13px] text-ink-2">
                    <summary className="cursor-pointer py-1 max-md:min-h-11 max-md:py-3">Advanced: project link, model version, key</summary>
                    <div className="flex flex-col gap-3 pt-2">
                  <div className="flex flex-col gap-1">
                    <label htmlFor={tripoCanvasUrlInputId} className="text-xs font-medium text-ink-2">
                      Tripo project link
                    </label>
                    <Input
                      id={tripoCanvasUrlInputId}
                      name="tripo_canvas_url"
                      type="url"
                      autoComplete="off"
                      spellCheck={false}
                      value={tripoCanvasUrl}
                      onChange={(e) => setTripoCanvasUrl(e.target.value)}
                      placeholder="https://studio.tripo3d.ai/canvas/projects/..."
                      className="font-mono text-xs"
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div className="flex flex-col gap-1">
                      <label htmlFor={tripoModelSelectId} className="text-xs font-medium text-ink-2">
                        Tripo model version
                      </label>
                      <select
                        id={tripoModelSelectId}
                        name="tripo_model"
                        value={tripoModel}
                        onChange={(e) => setTripoModel(e.target.value)}
                        className="h-9 rounded-lg border border-[var(--field-border)] bg-surface px-2.5 font-mono text-xs text-ink"
                      >
                        <option value="v3.1-20260211">v3.1-20260211 (Flagship H-Series)</option>
                        <option value="v3.0-20250812">v3.0-20250812 (Standard)</option>
                        <option value="P2-20260801">P2-20260801 (Quad / Low-Poly)</option>
                        <option value="P1-20260311">P1-20260311 (Quad Fast)</option>
                      </select>
                    </div>

                    <div className="flex flex-col gap-1">
                      <label htmlFor={tripoKeyInputId} className="text-xs font-medium text-ink-2">
                        Tripo key (optional, never shown again)
                      </label>
                      <Input
                        id={tripoKeyInputId}
                        name="tripo_api_key"
                        type="password"
                        autoComplete="off"
                        spellCheck={false}
                        aria-describedby={tripoKeyHelpId}
                        value={tripoApiKey}
                        onChange={(e) => {
                          setTripoApiKey(e.target.value);
                          setClearTripoKey(false);
                        }}
                        placeholder={
                          cfg.has_tripo_api_key && !clearTripoKey
                            ? `Saved (${cfg.tripo_api_key_masked || "configured"})`
                            : "tsk_… (only if you use a key)"
                        }
                        className="font-mono text-xs"
                      />
                    </div>
                  </div>
                  <p id={tripoKeyHelpId} className="text-xs text-ink-3">
                    Only needed if you pick "Tripo 3D (key)". Your Tripo account credits work automatically through the built-in browser below.
                  </p>
                    </div>
                  </details>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {cfg.has_tripo_api_key && !clearTripoKey && (
                        <Button
                          type="button"
                          variant="ghost"
                          size="xs"
                          onClick={() => setClearTripoKey(true)}
                          className="text-ink-2 hover:text-ink max-md:min-h-11"
                        >
                          Clear saved Tripo key
                        </Button>
                      )}
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={testing3d}
                      onClick={() => void test3dConnection()}
                      className="gap-1.5 bg-surface max-md:min-h-11"
                    >
                      <Plug className="size-3.5" strokeWidth={1.5} aria-hidden />
                      {testing3d ? "Testing…" : "Test 3D Connection"}
                    </Button>
                  </div>

                  {tripoTestResult && (
                    <div
                      role="status"
                      aria-live="polite"
                      data-tripo-test-result
                      className={`rounded-sm border border-hairline px-3 py-2 text-xs ${
                        tripoTestResult.passed
                          ? "bg-tag-mint-bg text-tag-mint-fg"
                          : "bg-pill-warn-bg text-pill-warn-fg"
                      }`}
                    >
                      {tripoTestResult.detail}
                    </div>
                  )}
                </section>
              )}

              {/* Embedded Shared Headless Camoufox Browser (Login Once Across All Sessions) */}
              {cat === "create" && cfg && !cfg.web_engine && (
                <More title="Built-in browser sign-in" icon={<Plug strokeWidth={1.75} aria-hidden />}>
                <section aria-label="Built-in browser" data-settings-camoufox className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                      <h3 className="text-base font-medium text-ink">Built-in Browser (sign in once)</h3>
                    </div>
                    <Pill className={browserStatus?.login_window_open ? "bg-pill-warn-bg px-2 py-0.5 text-xs text-pill-warn-fg" : browserStatus?.camoufox_installed || cfg.camoufox_available ? "bg-tag-mint-bg px-2 py-0.5 text-xs text-tag-mint-fg" : "bg-surface px-2 py-0.5 text-xs text-ink-2"}>
                      {browserStatus?.login_window_open
                        ? "Login window open"
                        : browserStatus?.camoufox_installed || cfg.camoufox_available
                          ? browserStatus?.profile_initialized
                            ? "Ready"
                            : "Not signed in yet"
                          : "Browser not installed"}
                    </Pill>
                  </div>

                  <p className="text-xs text-ink-2">
                    One private browser that Open-Ro uses for every chat. Sign in once to Tripo, ChatGPT or Creator Hub, close the window, and Open-Ro takes it from there.
                  </p>

                  {(browserStatus?.profile_dir || cfg.camoufox_profile_dir) && (
                    <code className="truncate rounded-sm border border-hairline bg-surface px-2 py-1 font-mono text-xs text-ink-3">
                      {browserStatus?.profile_dir || cfg.camoufox_profile_dir}
                    </code>
                  )}

                  <div className="flex flex-wrap items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={browserBusy || Boolean(browserStatus?.login_window_open)}
                      onClick={() => void launchSharedLogin("tripo")}
                      className="gap-1.5 bg-surface max-md:min-h-11"
                    >
                      <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden />
                      Sign in to Tripo
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={browserBusy || Boolean(browserStatus?.login_window_open)}
                      onClick={() => void launchSharedLogin("chatgpt")}
                      className="gap-1.5 bg-surface max-md:min-h-11"
                    >
                      <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden />
                      ChatGPT
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={browserBusy || Boolean(browserStatus?.login_window_open)}
                      onClick={() => void launchSharedLogin("roblox")}
                      className="gap-1.5 bg-surface max-md:min-h-11"
                    >
                      <ExternalLink className="size-3.5" strokeWidth={1.5} aria-hidden />
                      Creator Hub
                    </Button>
                    {browserStatus?.login_window_open && (
                      <Button
                        type="button"
                        variant="default"
                        size="sm"
                        disabled={browserBusy}
                        onClick={() => void closeSharedLogin()}
                        className="max-md:min-h-11"
                      >
                        Close Login Window
                      </Button>
                    )}
                  </div>

                  {browserNotice && (
                    <p role="status" aria-live="polite" className="text-xs text-ink-2">
                      {browserNotice}
                    </p>
                  )}
                </section>
                </More>
              )}

              {/* Game Asset & Texture Image Generation (Gemini Nano Banana / OpenAI Images) */}
              {cat === "create" && cfg && (
                <More title="Picture generation" icon={<Rocket strokeWidth={1.75} aria-hidden />}>
                <section aria-label="Game asset image generation" className="flex flex-col gap-3 rounded-card border border-hairline bg-board/50 p-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ImageIcon className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                      <h3 className="text-base font-medium text-ink">Game Asset &amp; Texture Generation</h3>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {cfg.secrets_dir_shared && (
                        <Pill className="bg-pill-active-bg px-2 py-0.5 text-xs text-pill-active-fg">Keys shared</Pill>
                      )}
                      <Pill className="bg-tag-research-bg px-2 py-0.5 text-xs text-tag-research-fg">
                        {cfg.has_gemini_api_key || cfg.has_gemini_key || cfg.has_openai_image_api_key
                          ? "Key saved"
                          : imageProvider === "chatgpt"
                            ? "Built-in browser"
                            : "Optional key"}
                      </Pill>
                    </div>
                  </div>

                  <p className="text-xs text-ink-2">
                    By default images come from your signed-in ChatGPT. Keys you add are saved privately and never shown again.
                  </p>

                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {(
                      [
                        { id: "chatgpt", label: "ChatGPT (shared browser)", sub: "Default reference-image flow" },
                        { id: "auto", label: "Auto API", sub: "Gemini -> OpenAI" },
                        { id: "gemini", label: "Gemini Nano Banana", sub: "gemini-2.5-flash-image" },
                        { id: "openai", label: "OpenAI Images", sub: "gpt-image-1" },
                      ] as const
                    ).map((opt) => (
                      <Button
                        key={opt.id}
                        variant={imageProvider === opt.id ? "default" : "outline"}
                        size="sm"
                        onClick={() => setImageProvider(opt.id)}
                        className="h-auto flex-col items-start gap-0.5 whitespace-normal py-2 text-left sm:h-auto max-md:min-h-11"
                      >
                        <span className="text-xs font-medium">{opt.label}</span>
                        <span className={`text-xs ${imageProvider === opt.id ? "text-blue-fg" : "text-ink-2"}`}>{opt.sub}</span>
                      </Button>
                    ))}
                  </div>

                  <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                    <span>Preferred art workflow</span>
                    <select
                      name="preferred_art_workflow"
                      value={preferredArtWorkflow}
                      onChange={(e) => setPreferredArtWorkflow(e.target.value)}
                      className="h-9 rounded-lg border border-[var(--field-border)] bg-surface px-2.5 text-sm text-ink max-md:h-11"
                    >
                      <option value="default">Default (per-asset)</option>
                      <option value="pixel-sprite-forge">Pixel Sprite Forge (generate2dsprite)</option>
                      <option value="poster-character-swap">Poster Character Swap (thumbnails)</option>
                    </select>
                  </label>

                  <div className="flex flex-col gap-2">
                    <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                      <span>Google Gemini API Key (Nano Banana){cfg.web_engine ? " (sessionStorage only)" : ""}</span>
                      <Input
                        type="password"
                        value={geminiApiKey}
                        onChange={(e) => {
                          setGeminiApiKey(e.target.value);
                          setClearGeminiKey(false);
                        }}
                        placeholder={
                          (cfg.has_gemini_api_key || cfg.has_gemini_key) && !clearGeminiKey
                            ? `Saved (${cfg.gemini_api_key_masked || cfg.gemini_key_masked || "configured"}) (leave blank to keep)`
                            : "AIza… (or set GEMINI_API_KEY)"
                        }
                        className="font-mono text-xs"
                      />
                    </label>
                    {(cfg.has_gemini_api_key || cfg.has_gemini_key) && !clearGeminiKey && (
                      <div>
                        <Button
                          variant="ghost"
                          size="xs"
                          onClick={() => setClearGeminiKey(true)}
                          className="text-ink-2 hover:text-ink max-md:min-h-11"
                        >
                          Clear saved Gemini key
                        </Button>
                      </div>
                    )}

                    <label className="flex flex-col gap-1 text-xs font-medium text-ink-2">
                      <span>OpenAI Image API Key (optional){cfg.web_engine ? " (sessionStorage only)" : ""}</span>
                      <Input
                        type="password"
                        value={openaiImageKey}
                        onChange={(e) => {
                          setOpenaiImageKey(e.target.value);
                          setClearOpenaiImageKey(false);
                        }}
                        placeholder={
                          cfg.has_openai_image_api_key && !clearOpenaiImageKey
                            ? `Saved (${cfg.openai_image_api_key_masked || "configured"}) (leave blank to keep)`
                            : "sk-… (or set OPENAI_API_KEY)"
                        }
                        className="font-mono text-xs"
                      />
                    </label>
                    {cfg.has_openai_image_api_key && !clearOpenaiImageKey && (
                      <div>
                        <Button
                          variant="ghost"
                          size="xs"
                          onClick={() => setClearOpenaiImageKey(true)}
                          className="text-ink-2 hover:text-ink max-md:min-h-11"
                        >
                          Clear saved OpenAI Image key
                        </Button>
                      </div>
                    )}
                  </div>
                </section>
                </More>
              )}

              {cat === "general" && (
              <div className="flex-none divide-y divide-hairline rounded-card border border-hairline bg-board/50">
              <UsageSection /><CheckinSection /><BackgroundSection /><HelpSection />

              {(onOpenSnapshots || onOpenPluginSetup || onOpenWizard || canCheckUpdate) && (
                <Fold title="Setup and tools" icon={<Plug strokeWidth={1.75} aria-hidden />}>
                  <div className="flex flex-wrap gap-2">
                    {onOpenSnapshots && (
                      <Button variant="outline" size="sm" onClick={() => { onOpenChange(false); onOpenSnapshots(); }} className="bg-surface max-md:min-h-11">
                        <History className="size-3.5" strokeWidth={1.5} aria-hidden />Snapshots
                      </Button>
                    )}
                    {onOpenPluginSetup && (
                      <Button variant="outline" size="sm" onClick={() => { onOpenChange(false); onOpenPluginSetup(); }} className="bg-surface max-md:min-h-11">
                        <Plug className="size-3.5" strokeWidth={1.5} aria-hidden />Plugin Setup
                      </Button>
                    )}
                    {onOpenWizard && (
                      <Button variant="outline" size="sm" onClick={() => { onOpenChange(false); onOpenWizard(); }} className="bg-surface max-md:min-h-11">
                        <Rocket className="size-3.5" strokeWidth={1.5} aria-hidden />Setup Guide
                      </Button>
                    )}
                    {canCheckUpdate && onCheckUpdate && (
                      <Button variant="outline" size="sm" onClick={() => { onOpenChange(false); onCheckUpdate(); }} className="bg-surface max-md:min-h-11">
                        <RefreshCw className="size-3.5" strokeWidth={1.5} aria-hidden />Check updates
                      </Button>
                    )}
                  </div>
                </Fold>
              )}
              </div>
              )}
            </div>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-hairline px-5 py-3.5">
              <MorphingDialogClose
                aria-label="Cancel settings"
                className="static inline-flex min-h-11 cursor-pointer items-center justify-center rounded-lg border border-hairline bg-surface px-4 text-sm font-medium text-ink transition-[color,background-color,border-color] duration-(--dur-press) ease-(--ease-house) hover:bg-board focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus md:min-h-9"
              >
                Close
              </MorphingDialogClose>
              <Button
                variant="default"
                disabled={saving || loading}
                onClick={() => void saveConfig()}
                className="min-h-11 px-4 md:min-h-9"
              >
                {saving ? "Applying…" : "Save & Apply"}
              </Button>
            </div>
          </div>
        </MorphingDialogContent>
      </MorphingDialogContainer>
    </MorphingDialog>
  );
}
