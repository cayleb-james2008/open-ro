/**
 * Clean-room countable release-gate telemetry strip backed strictly by live readiness checks,
 * blockers, and safety locks (zero decorative/fabricated charts).
 */
export function TelemetryGateStrip({
  passed,
  blocked,
  locks,
}: {
  passed: number;
  blocked: number;
  locks: number;
}) {
  const total = passed + blocked;
  const cells = [
    ...Array.from({ length: Math.min(passed, 24) }, (_, idx) => ({
      key: `pass-${idx}`,
      cls: "bg-dot-green",
      label: "Verified check",
    })),
    ...Array.from({ length: Math.min(blocked, 24) }, (_, idx) => ({
      key: `blk-${idx}`,
      cls: "bg-status-stopped-fg",
      label: "Release blocker",
    })),
    ...Array.from({ length: Math.min(locks, 12) }, (_, idx) => ({
      key: `lock-${idx}`,
      cls: "bg-blue",
      label: "Safety lock active",
    })),
  ];

  return (
    <div className="flex flex-col gap-1.5 rounded-sm border border-hairline bg-board/60 p-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-xs tabular-nums text-ink-2">
        <span>
          {passed}/{total || locks} checks passed
        </span>
        <span>{locks} protections on</span>
      </div>
      <div aria-hidden="true" className="flex flex-wrap gap-1">
        {cells.map((cell) => (
          <span key={cell.key} title={cell.label} className={`h-2.5 w-2.5 rounded-[2px] ${cell.cls}`} />
        ))}
      </div>
    </div>
  );
}
