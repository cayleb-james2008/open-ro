import type { KeyboardEvent, ReactNode } from "react";
import { ShieldAlert } from "lucide-react";
import { Pill } from "@/components/kibo-ui/pill";
import { Button } from "@/components/ui/button";
import { Kbd } from "@/components/ui/kbd";
import { cn } from "@/components/ui";

export type GateRisk = "low" | "medium" | "high" | "blocking";

const RISK_STYLE: Record<GateRisk, { label: string; cls: string }> = {
  low: { label: "Low risk", cls: "bg-pill-active-bg text-pill-active-fg" },
  medium: { label: "Medium risk", cls: "bg-pill-warn-bg text-pill-warn-fg" },
  high: { label: "High risk", cls: "bg-pill-pro-bg text-pill-pro-fg" },
  blocking: { label: "Blocking", cls: "bg-pill-warn-bg text-pill-warn-fg" },
};

/**
 * affectUI Human Approval Gate Card with classical hairline framing, risk pill,
 * optional "Always allow" trust check, and keyboard shortcuts (⌘↵ / Esc).
 */
export function ApprovalGateCard({
  title,
  subtitle,
  sourceLabel,
  sourceAvatar,
  risk = "medium",
  statusPill,
  children,
  allowAlwaysLabel,
  alwaysChecked,
  onAlwaysChange,
  approveLabel,
  denyLabel,
  approveAriaLabel,
  denyAriaLabel,
  secondaryActions,
  busy = false,
  onApprove,
  onDeny,
  dataAttr,
  ariaLabel,
  className,
}: {
  title: string;
  subtitle?: string;
  sourceLabel?: string;
  sourceAvatar?: ReactNode;
  risk?: GateRisk;
  statusPill?: ReactNode;
  children?: ReactNode;
  allowAlwaysLabel?: string;
  alwaysChecked?: boolean;
  onAlwaysChange?: (checked: boolean) => void;
  approveLabel?: string;
  denyLabel?: string;
  approveAriaLabel?: string;
  denyAriaLabel?: string;
  secondaryActions?: ReactNode;
  busy?: boolean;
  onApprove?: () => void;
  onDeny?: () => void;
  dataAttr?: Record<string, string>;
  ariaLabel?: string;
  className?: string;
}) {
  const riskInfo = RISK_STYLE[risk];

  const onKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (busy) return;
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && onApprove) {
      e.preventDefault();
      onApprove();
    } else if (e.key === "Escape" && onDeny) {
      e.stopPropagation();
      onDeny();
    }
  };

  return (
    <section
      aria-label={ariaLabel || title}
      data-approval-gate
      onKeyDown={onKeyDown}
      className={cn(
        "classical-card overflow-hidden rounded-card border border-hairline bg-surface text-ink",
        className,
      )}
      {...dataAttr}
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-hairline bg-board/55 px-3.5 py-2.5">
        <div className="flex min-w-0 items-center gap-2">
          {sourceAvatar || <ShieldAlert className="size-4 shrink-0 text-blue" strokeWidth={1.5} aria-hidden />}
          <div className="min-w-0">
            <div className="flex items-center gap-1.5">
              <span className="truncate text-xs font-medium text-ink">{title}</span>
              {sourceLabel && <span className="truncate text-xs text-ink-3">· {sourceLabel}</span>}
            </div>
            {subtitle && <p className="truncate text-xs text-ink-2">{subtitle}</p>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {statusPill}
          <Pill className={cn("px-2 py-0 text-xs font-medium", riskInfo.cls)}>{riskInfo.label}</Pill>
        </div>
      </div>

      <div className="flex flex-col gap-2.5 p-3.5">
        {children}

        {(onApprove || onDeny || secondaryActions || allowAlwaysLabel) && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-hairline pt-2.5">
            <div className="flex flex-wrap items-center gap-2">
              {allowAlwaysLabel && onAlwaysChange && (
                <label className="inline-flex min-h-8 cursor-pointer items-center gap-1.5 text-xs text-ink-2 select-none max-md:min-h-11">
                  <input
                    type="checkbox"
                    checked={Boolean(alwaysChecked)}
                    onChange={(e) => onAlwaysChange(e.target.checked)}
                    className="size-3.5 rounded-sm border border-edge accent-blue"
                  />
                  <span>{allowAlwaysLabel}</span>
                </label>
              )}
              {secondaryActions}
            </div>

            <div className="ms-auto flex flex-wrap items-center gap-1.5">
              {onDeny && denyLabel && (
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  disabled={busy}
                  onClick={onDeny}
                  aria-label={denyAriaLabel || denyLabel}
                  className="gap-1.5 bg-surface text-ink max-md:min-h-11"
                >
                  <span>{denyLabel}</span>
                  <Kbd className="hidden sm:inline-flex">Esc</Kbd>
                </Button>
              )}
              {onApprove && approveLabel && (
                <Button
                  type="button"
                  variant="default"
                  size="xs"
                  disabled={busy}
                  onClick={onApprove}
                  aria-label={approveAriaLabel || approveLabel}
                  className="gap-1.5 max-md:min-h-11"
                >
                  <span>{approveLabel}</span>
                  <Kbd className="hidden border-white/25 bg-white/15 text-primary-foreground sm:inline-flex">⌘↵</Kbd>
                </Button>
              )}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}

export function ApprovalClearState({
  title = "Nothing waits for you",
  subtitle = "New requests show up here as the agents ask.",
}: {
  title?: string;
  subtitle?: string;
}) {
  return (
    <div className="rounded-card border border-hairline bg-board/40 px-3.5 py-4 text-center">
      <p className="text-sm font-medium text-ink">{title}</p>
      <p className="mt-0.5 text-xs text-ink-2">{subtitle}</p>
    </div>
  );
}
