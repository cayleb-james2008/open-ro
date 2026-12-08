import { forwardRef, useMemo, type ComponentPropsWithoutRef, type ComponentType } from "react";
import { m } from "motion/react";
import {
  AlertTriangle,
  ChevronDown,
  Coins,
  FileCode2,
  FolderSearch,
  Lock,
  Palette,
  Play,
  Rocket,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Wrench,
  Zap,
} from "lucide-react";
import { Pill } from "@/components/kibo-ui/pill";
import { SegmentedControl, SegmentedControlItem } from "@/components/ui/segmented-control";
import { cn } from "@/components/ui";
import { glide, instant, useReducedMotion } from "@/motion";

export type AutonomyLevel = "always_ask" | "if_risky" | "full_auto";

export type AutonomyCapability = {
  id: string;
  label: string;
  risk: "safe" | "risky" | "destructive";
  icon: ComponentType<{ className?: string; strokeWidth?: number; "aria-hidden"?: boolean }>;
  locked?: boolean;
};

export const OPENRO_AUTONOMY_CAPABILITIES: readonly AutonomyCapability[] = [
  { id: "read_workspace", label: "Read Workspace & Luau scripts", risk: "safe", icon: FolderSearch },
  { id: "run_checks", label: "Run typecheck & headless playtest", risk: "safe", icon: Play },
  { id: "forge_concepts", label: "Generate art & UI concepts", risk: "safe", icon: Palette },
  { id: "write_scripts", label: "Write Luau scripts & Studio parts", risk: "risky", icon: FileCode2 },
  { id: "install_tools", label: "Install tools from library", risk: "risky", icon: Wrench },
  { id: "publish_live", label: "Publish game to Roblox Live", risk: "destructive", icon: Rocket, locked: true },
  { id: "spend_budget", label: "Spend budget or Robux", risk: "destructive", icon: Coins, locked: true },
];

export const AUTONOMY_META: Record<AutonomyLevel, { label: string; short: string }> = {
  always_ask: { label: "Always ask", short: "Always ask" },
  if_risky: { label: "If risky", short: "Asks if risky" },
  full_auto: { label: "Full auto", short: "Full auto" },
};

export const AutonomyTriggerButton = forwardRef<
  HTMLButtonElement,
  {
    value: AutonomyLevel;
    open?: boolean;
    className?: string;
  } & Omit<ComponentPropsWithoutRef<"button">, "value">
>(function AutonomyTriggerButton({ value, open, className, onClick, ...rest }, ref) {
  const Icon =
    value === "always_ask"
      ? ShieldAlert
      : value === "full_auto"
        ? Zap
        : ShieldCheck;
  const iconTone =
    value === "always_ask"
      ? "text-dot-amber"
      : value === "full_auto"
        ? "text-dot-green"
        : "text-blue";

  return (
    <button
      ref={ref}
      type="button"
      data-autonomy-trigger
      data-autonomy-level={value}
      aria-label={`Autonomy level: ${AUTONOMY_META[value].label}`}
      aria-expanded={open}
      onClick={onClick}
      {...rest}
      className={cn(
        "inline-flex h-8 shrink-0 cursor-pointer items-center gap-1.5 rounded-full border border-hairline bg-board/65 px-2.5 text-xs font-medium text-ink-2 transition-[color,background-color,border-color,transform] duration-(--dur-press) ease-(--ease-house) hover:bg-board hover:text-ink active:scale-[0.97] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus max-md:min-h-11",
        className,
      )}
    >
      <Icon className={cn("size-3.5 shrink-0", iconTone)} strokeWidth={1.6} aria-hidden />
      <span className="truncate">{AUTONOMY_META[value].short}</span>
      <ChevronDown className="size-3 shrink-0 text-ink-3" strokeWidth={1.5} aria-hidden />
    </button>
  );
});

/**
 * affectUI-inspired Autonomy Dial: lets the creator dial how independently
 * the Studio swarm operates while keeping destructive publish/spend locked.
 */
export function AutonomyDial({
  value,
  onChange,
  agentLabel = "Studio Swarm",
  capabilities = OPENRO_AUTONOMY_CAPABILITIES,
}: {
  value: AutonomyLevel;
  onChange: (next: AutonomyLevel) => void;
  agentLabel?: string;
  capabilities?: readonly AutonomyCapability[];
}) {
  const reduced = useReducedMotion();

  const { autoList, askList } = useMemo(() => {
    const auto: AutonomyCapability[] = [];
    const ask: AutonomyCapability[] = [];
    for (const item of capabilities) {
      if (item.locked || item.risk === "destructive") {
        ask.push(item);
      } else if (value === "always_ask") {
        ask.push(item);
      } else if (value === "if_risky") {
        if (item.risk === "safe") auto.push(item);
        else ask.push(item);
      } else {
        auto.push(item);
      }
    }
    return { autoList: auto, askList: ask };
  }, [capabilities, value]);

  return (
    <div data-autonomy-dial className="classical-card flex flex-col gap-3 p-3.5 text-ink">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-1.5">
            <Shield className="size-4 shrink-0 text-blue" strokeWidth={1.5} aria-hidden />
            <h3 className="text-sm font-medium text-ink">{agentLabel}</h3>
          </div>
          <p className="mt-0.5 text-xs text-ink-2">What it may do without asking you</p>
        </div>
      </div>

      <SegmentedControl aria-label="Autonomy level" size="sm" className="w-full">
        {(["always_ask", "if_risky", "full_auto"] as const).map((lvl) => (
          <SegmentedControlItem
            key={lvl}
            data-autonomy-option={lvl}
            data-checked={value === lvl ? "" : undefined}
            aria-pressed={value === lvl}
            onClick={() => onChange(lvl)}
            className="flex-1 justify-center max-md:!h-11"
          >
            {AUTONOMY_META[lvl].label}
          </SegmentedControlItem>
        ))}
      </SegmentedControl>

      <div className="flex flex-col gap-2.5">
        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-ink-2">Runs on its own</span>
            <span className="font-mono text-xs tabular-nums text-ink-3">{autoList.length}</span>
          </div>
          {autoList.length === 0 ? (
            <div className="rounded-lg border border-hairline bg-board/50 px-3 py-2 text-center text-xs text-ink-2">
              Every action waits for you
            </div>
          ) : (
            <m.ul
              layout={!reduced}
              transition={reduced ? instant : glide}
              className="m-0 flex list-none flex-col gap-1 p-0"
            >
              {autoList.map((item) => {
                const Icon = item.icon;
                return (
                  <li
                    key={item.id}
                    className="flex items-center justify-between gap-2 rounded-md border border-hairline/70 bg-board/40 px-2.5 py-1.5 text-xs"
                  >
                    <span className="flex min-w-0 items-center gap-2 text-ink">
                      <Icon className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                      <span className="truncate">{item.label}</span>
                    </span>
                    {item.risk === "risky" && (
                      <Pill className="shrink-0 bg-pill-warn-bg px-1.5 py-0 text-xs text-pill-warn-fg">
                        <AlertTriangle className="size-3" strokeWidth={1.75} aria-hidden />
                        Risky
                      </Pill>
                    )}
                  </li>
                );
              })}
            </m.ul>
          )}
        </div>

        <div className="classical-rule" aria-hidden />

        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-ink-2">Asks you first</span>
            <span className="font-mono text-xs tabular-nums text-ink-3">{askList.length}</span>
          </div>
          <m.ul
            layout={!reduced}
            transition={reduced ? instant : glide}
            className="m-0 flex list-none flex-col gap-1 p-0"
          >
            {askList.map((item) => {
              const Icon = item.icon;
              return (
                <li
                  key={item.id}
                  className="flex items-center justify-between gap-2 rounded-md border border-hairline/70 bg-surface/65 px-2.5 py-1.5 text-xs"
                >
                  <span className="flex min-w-0 items-center gap-2 text-ink">
                    <Icon className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
                    <span className="truncate">{item.label}</span>
                  </span>
                  <span className="flex shrink-0 items-center gap-1.5">
                    {item.risk === "risky" && (
                      <Pill className="bg-pill-warn-bg px-1.5 py-0 text-xs text-pill-warn-fg">
                        <AlertTriangle className="size-3" strokeWidth={1.75} aria-hidden />
                        Risky
                      </Pill>
                    )}
                    {item.risk === "destructive" && (
                      <Pill className="bg-pill-pro-bg px-1.5 py-0 text-xs text-pill-pro-fg">
                        Destructive
                      </Pill>
                    )}
                    {item.locked && (
                      <Lock className="size-3 shrink-0 text-ink-3" strokeWidth={1.75} aria-hidden />
                    )}
                  </span>
                </li>
              );
            })}
          </m.ul>
        </div>
      </div>
    </div>
  );
}
