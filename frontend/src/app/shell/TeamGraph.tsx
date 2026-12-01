/** Who works on what and who waits on whom, as a live node graph (React Flow / xyflow).
 * Director at the top, one shrine gate per card, checkers at the bottom. Click a node to watch that agent. */
import "@xyflow/react/dist/style.css";
import { Background, Handle, MarkerType, Position, ReactFlow, type Edge, type Node, type NodeProps } from "@xyflow/react";
import { createContext, useContext, type ComponentType } from "react";
import type { BriefStatus, SwarmBoardSnapshot } from "../SwarmBoard";

// The pixel art lives in the main bundle; this lazy chunk receives it as props (a lazy chunk may not import the entry).
type Art = { Ninja: ComponentType<{ name: string; size?: number }>; Gate: ComponentType<{ className?: string }> };
const ArtContext = createContext<Art | null>(null);

type GateData = { agent: string; title: string; status: BriefStatus | "lead" | "checker" };

const TONE: Record<GateData["status"], string> = {
  lead: "text-blue",
  checker: "text-ink-3",
  pending: "text-ink-3",
  in_progress: "text-blue",
  awaiting_verification: "text-dot-amber",
  changes_requested: "text-pill-warn-fg",
  verified: "text-dot-green",
};

const LABEL: Record<GateData["status"], string> = {
  lead: "Director",
  checker: "Checker",
  pending: "Queued",
  in_progress: "Working",
  awaiting_verification: "Awaiting check",
  changes_requested: "Sent back",
  verified: "Verified",
};

function GateNode({ data }: NodeProps<Node<GateData>>) {
  const { Ninja: PixelNinja, Gate: ShrineGate } = useContext(ArtContext)!;
  return (
    <div className="flex w-[132px] flex-col items-center rounded-card border border-hairline bg-surface px-2 py-1.5 text-center shadow-none">
      <Handle type="target" position={Position.Top} className="!size-1.5 !border-0 !bg-ink-3" />
      <div className="relative w-[88px]">
        <ShrineGate className={TONE[data.status]} />
        <span className="absolute inset-x-0 bottom-0 flex justify-center"><PixelNinja name={data.agent} size={26} /></span>
      </div>
      <p className="mt-1 w-full truncate text-xs font-medium text-ink">{data.title}</p>
      <p className="w-full truncate text-xs text-ink-2">@{data.agent}, {LABEL[data.status]}</p>
      <Handle type="source" position={Position.Bottom} className="!size-1.5 !border-0 !bg-ink-3" />
    </div>
  );
}

const nodeTypes = { gate: GateNode };

export default function TeamGraph({ snapshot, onWatch, art }: { snapshot: SwarmBoardSnapshot; onWatch?: (agent: string) => void; art: Art }) {
  const director = snapshot.director || "director";
  const checkers = [...new Set(snapshot.briefs.map((b) => b.verifier).filter((v) => v && v !== director))];
  const gap = 156;
  const width = Math.max(snapshot.briefs.length, checkers.length, 1) * gap;
  const nodes: Node<GateData>[] = [
    { id: "lead", type: "gate", position: { x: width / 2 - gap / 2, y: 0 }, data: { agent: director, title: "Plans and checks", status: "lead" } },
    ...snapshot.briefs.map((b, i) => ({
      id: "brief-" + b.id,
      type: "gate",
      position: { x: i * gap, y: 190 },
      data: { agent: b.owner, title: b.title, status: b.status },
    })),
    ...checkers.map((c, i) => ({
      id: "check-" + c,
      type: "gate",
      position: { x: width / 2 - (checkers.length * gap) / 2 + i * gap, y: 380 },
      data: { agent: c, title: "Verifies cards", status: "checker" as const },
    })),
  ];
  const edges: Edge[] = snapshot.briefs.flatMap((b) => {
    const done = b.status === "verified";
    const out: Edge[] = [
      { id: "e-lead-" + b.id, source: "lead", target: "brief-" + b.id, style: { stroke: done ? "var(--dot-green)" : "var(--hairline)", strokeWidth: 1.5 } },
    ];
    if (b.verifier && b.verifier !== director) {
      const waiting = b.status === "awaiting_verification";
      out.push({
        id: "e-check-" + b.id,
        source: "brief-" + b.id,
        target: "check-" + b.verifier,
        animated: waiting,
        markerEnd: { type: MarkerType.ArrowClosed, color: waiting ? "var(--dot-amber)" : "var(--icon)" },
        style: { stroke: waiting ? "var(--dot-amber)" : "var(--hairline)", strokeWidth: 1.5, strokeDasharray: waiting ? "4 3" : undefined },
      });
    }
    return out;
  });

  return (
    <ArtContext.Provider value={art}>
    <div data-team-graph className="h-[440px] w-full overflow-hidden rounded-card border border-hairline bg-board/40 [--xy-background-color:transparent] [--xy-edge-stroke:var(--hairline)]">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        nodeTypes={nodeTypes}
        fitView
        fitViewOptions={{ padding: 0.15 }}
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        onNodeClick={(_, n) => onWatch?.((n.data as GateData).agent)}
        aria-label="Team graph: who works on each card and who checks it"
      >
        <Background gap={24} size={1} color="var(--hairline)" />
      </ReactFlow>
    </div>
    </ArtContext.Provider>
  );
}
