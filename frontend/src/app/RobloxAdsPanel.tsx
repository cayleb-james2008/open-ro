import { useId, useMemo, useState, type ChangeEvent } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Pill } from "@/components/kibo-ui/pill";

export type AdCampaignDraft = {
  id: string;
  name: string;
  objective: string;
  status: "draft" | "ready";
  budgetRobux?: number;
};

export type BreakEvenInputs = {
  cpmRobux: number;
  conversionRatePercent: number;
  revenuePerInstallRobux: number;
  impressions: number;
};

export type AdCreativePack = {
  id: string;
  name: string;
  variant: "A" | "B";
  hook: string;
  format: string;
};

export type RobloxAdsPanelProps = {
  campaigns?: readonly AdCampaignDraft[];
  creatives?: readonly AdCreativePack[];
  initialBreakEven?: BreakEvenInputs;
  /** Draft-only callback. It is never wired to the disabled live submit control. */
  onSubmitDraft?: (draftIds: readonly string[]) => void;
};

const DEFAULT_BREAK_EVEN: BreakEvenInputs = {
  cpmRobux: 1200,
  conversionRatePercent: 4,
  revenuePerInstallRobux: 85,
  impressions: 100000,
};

const number = (value: string): number => {
  const parsed = Number.parseFloat(value);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : 0;
};
const robux = (value: number): string => Math.round(value).toLocaleString("en-US");

/** Growth view: drafts, local break-even math and creative pairs. Live spend is impossible here. */
export function RobloxAdsPanel({
  campaigns = [],
  creatives = [],
  initialBreakEven = DEFAULT_BREAK_EVEN,
  onSubmitDraft,
}: RobloxAdsPanelProps) {
  const baseId = useId();
  const [cpm, setCpm] = useState(String(initialBreakEven.cpmRobux));
  const [conversion, setConversion] = useState(String(initialBreakEven.conversionRatePercent));
  const [perInstall, setPerInstall] = useState(String(initialBreakEven.revenuePerInstallRobux));
  const [impressions, setImpressions] = useState(String(initialBreakEven.impressions));
  const noticeId = baseId + "-spend-notice";

  const model = useMemo(() => {
    const imp = number(impressions);
    const spend = (imp / 1000) * number(cpm);
    const installs = imp * (number(conversion) / 100);
    const revenue = installs * number(perInstall);
    return { spend, installs, revenue, net: revenue - spend };
  }, [cpm, conversion, perInstall, impressions]);

  const draftIds = campaigns.map((campaign) => campaign.id);

  return (
    <section
      data-testid="v148-roblox-ads"
      data-v148="roblox-ads"
      aria-labelledby={baseId + "-title"}
      className="card-stock @container flex min-w-0 flex-col gap-3 p-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="min-w-0">
          <h2 id={baseId + "-title"} className="font-heading text-ui font-medium text-ink">
            Growth and ads
          </h2>
          <p className="mt-1 text-xs leading-4 text-ink-3">
            Draft campaigns and a local break-even calculator. Nothing here spends Robux.
          </p>
        </div>
        <Pill className="bg-tag-neutral-bg text-tag-neutral-fg">Draft workspace</Pill>
      </div>

      <div className="min-w-0">
        <h3 className="text-xs font-medium text-ink-2">Campaign drafts</h3>
        {campaigns.length ? (
          <ul aria-label="Campaign drafts" className="mt-1 flex min-w-0 flex-col gap-1.5">
            {campaigns.map((campaign) => (
              <li
                key={campaign.id}
                className="flex min-w-0 flex-wrap items-center justify-between gap-2 rounded-lg bg-board px-2.5 py-2"
              >
                <div className="min-w-0">
                  <p className="min-w-0 break-words text-sm text-ink">{campaign.name}</p>
                  <p className="text-xs leading-4 text-ink-3">{campaign.objective}</p>
                </div>
                <div className="flex shrink-0 items-center gap-2">
                  <Pill className={campaign.status === "ready"
                    ? "bg-pill-active-bg text-pill-active-fg"
                    : "bg-pill-warn-bg text-pill-warn-fg"}>
                    {campaign.status === "ready" ? "Ready to review" : "Draft"}
                  </Pill>
                  {campaign.budgetRobux !== undefined ? (
                    <code className="font-mono text-xs tabular-nums text-ink-2">
                      {robux(campaign.budgetRobux)} R$
                    </code>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-xs leading-4 text-ink-3">
            No drafts yet. Add a campaign draft to compare ideas before asking for spend approval.
          </p>
        )}
      </div>

      <div className="min-w-0 border-t border-hairline pt-3">
        <h3 className="text-xs font-medium text-ink-2">Break-even simulator</h3>
        <div className="mt-2 grid min-w-0 gap-x-4 gap-y-2 @min-[520px]:grid-cols-2">
          {([
            { id: "cpm", label: "Cost per 1,000 views (R$)", value: cpm, set: setCpm },
            { id: "conversion", label: "Install rate (%)", value: conversion, set: setConversion },
            { id: "per-install", label: "Revenue per install (R$)", value: perInstall, set: setPerInstall },
            { id: "impressions", label: "Planned views", value: impressions, set: setImpressions },
          ] as const).map((field) => (
            <div key={field.id} className="min-w-0">
              <label htmlFor={baseId + "-" + field.id} className="text-xs font-medium text-ink-2">
                {field.label}
              </label>
              <Input
                id={baseId + "-" + field.id}
                name={field.id}
                value={field.value}
                onChange={(event: ChangeEvent<HTMLInputElement>) => field.set(event.target.value)}
                inputMode="decimal"
                autoComplete="off"
                className="mt-1 min-h-11 font-mono tabular-nums"
              />
            </div>
          ))}
        </div>
        <dl className="mt-3 grid min-w-0 gap-x-4 gap-y-2 @min-[520px]:grid-cols-2">
          <div>
            <dt className="text-xs text-ink-2">Estimated spend</dt>
            <dd className="font-mono text-sm tabular-nums text-ink">{robux(model.spend)} R$</dd>
          </div>
          <div>
            <dt className="text-xs text-ink-2">Estimated installs</dt>
            <dd className="font-mono text-sm tabular-nums text-ink">{robux(model.installs)}</dd>
          </div>
          <div>
            <dt className="text-xs text-ink-2">Estimated revenue</dt>
            <dd className="font-mono text-sm tabular-nums text-ink">{robux(model.revenue)} R$</dd>
          </div>
          <div>
            <dt className="text-xs text-ink-2">Break-even result</dt>
            <dd className="font-mono text-sm tabular-nums text-ink">
              {model.net >= 0 ? "+" : "-"}{robux(Math.abs(model.net))} R$
            </dd>
          </div>
        </dl>
        <p role="status" className="mt-1 text-xs leading-4 text-ink-3">
          {model.net >= 0 ? "This plan covers its cost." : "This plan does not cover its cost yet."}
        </p>
      </div>

      <div className="min-w-0 border-t border-hairline pt-3">
        <h3 className="text-xs font-medium text-ink-2">A/B creative pack</h3>
        {creatives.length ? (
          <ul aria-label="A/B creative pack" className="mt-1 flex min-w-0 flex-col gap-1.5">
            {creatives.map((creative) => (
              <li key={creative.id} className="min-w-0 rounded-lg bg-board px-2.5 py-2">
                <div className="flex min-w-0 flex-wrap items-center gap-2">
                  <Pill className="bg-pill-active-bg text-pill-active-fg">{creative.variant}</Pill>
                  <span className="min-w-0 break-words text-sm text-ink">{creative.name}</span>
                  <span className="text-xs text-ink-3">{creative.format}</span>
                </div>
                <p className="mt-1 text-xs leading-4 text-ink-2">{creative.hook}</p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1 text-xs leading-4 text-ink-3">No creative variants yet.</p>
        )}
      </div>

      <div className="flex min-w-0 flex-wrap items-center gap-2 border-t border-hairline pt-3">
        <Button
          data-testid="v148-ads-live-submit"
          disabled
          aria-describedby={noticeId}
          className="min-h-11"
        >
          Submit live campaign
        </Button>
        {onSubmitDraft ? (
          <Button variant="outline" onClick={() => onSubmitDraft(draftIds)} className="min-h-11">
            Save drafts
          </Button>
        ) : null}
        <p id={noticeId} role="note" className="min-w-0 text-xs leading-4 text-ink-2">
          Draft only — spend requires explicit owner approval
        </p>
      </div>
    </section>
  );
}
