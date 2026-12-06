import { useCallback, useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { BookOpen, Check, ChevronDown, Layers, Plus, Search, Share2, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Pill } from "@/components/kibo-ui/pill";
import { Expandable, ExpandableContent, ExpandableTrigger } from "@/components/ui/expandable";
import type { Place } from "./data";
import { call, enc } from "./ship/api";
import {
  CATEGORY_TAG_CLS,
  GAME_SYSTEMS,
  SYSTEM_CATEGORIES,
  isSystemInPlace,
  type GameSystemDef,
  type SystemCategory,
} from "./systems";

type PlaybookItem = {
  id: string;
  title: string;
  category: string;
  summary: string;
  systems: string[];
  tags: string[];
  recipe_prompt: string;
  adoptions: number;
  lifecycle_stage?: string;
  build_pattern?: string;
};

const STAGE_LABEL: Record<string, string> = {
  prototype: "Prototype",
  studio_verified: "Studio verified",
  production_kit: "Production kit",
};

const PATTERN_LABEL: Record<string, string> = {
  automate: "Automate",
  upgrade: "Upgrade",
  invent: "Invent",
};

type RecommendedItem = {
  playbook: PlaybookItem;
  score: number;
  already_installed: boolean;
  match_reasons: string[];
};

export function SystemLibrary({
  place,
  projectId,
  canBuild,
  busy,
  buildingTitle,
  onAddSystem,
  defaultExpanded = false,
}: {
  place: Place | null | "error";
  projectId?: string | null;
  canBuild: boolean;
  busy: boolean;
  buildingTitle?: string;
  onAddSystem: (sys: GameSystemDef) => void;
  defaultExpanded?: boolean;
}) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const [category, setCategory] = useState<"All" | SystemCategory>("All");
  const [query, setQuery] = useState("");
  const [recommended, setRecommended] = useState<RecommendedItem[]>([]);
  const [playbookBusyId, setPlaybookBusyId] = useState<string>("");

  const loadRecommendations = useCallback(async () => {
    const q = projectId ? `?project_id=${enc(projectId)}&limit=3` : "?limit=3";
    const res = await call<{ recommendations?: RecommendedItem[] }>(`/api/playbooks/recommended${q}`);
    if (res.ok && Array.isArray(res.recommendations)) {
      setRecommended(res.recommendations);
    }
  }, [projectId]);

  useEffect(() => {
    if (expanded) void loadRecommendations();
  }, [expanded, loadRecommendations]);

  const shareAsPlaybook = async (sys: GameSystemDef) => {
    setPlaybookBusyId(`share:${sys.id}`);
    const res = await call("/api/playbooks/publish", {
      id: sys.id,
      title: sys.title,
      category: sys.category,
      summary: sys.summary,
      tags: sys.apiTags,
      systems: [sys.id],
      recipe_prompt: sys.prompt,
      project_id: projectId || undefined,
      lifecycle_stage: "studio_verified",
      build_pattern: "automate",
      verified: true,
    });
    setPlaybookBusyId("");
    if (!res.ok) {
      toast.error(res.error || "Could not share system as playbook.");
      return;
    }
    toast.success(`Shared "${sys.title}" as a Studio Playbook`);
    await loadRecommendations();
  };

  const adoptRecommendation = async (rec: RecommendedItem) => {
    const pb = rec.playbook;
    setPlaybookBusyId(`adopt:${pb.id}`);
    const res = await call("/api/playbooks/adopt", {
      playbook_id: pb.id,
      project_id: projectId || undefined,
    });
    setPlaybookBusyId("");
    if (!res.ok) {
      toast.error(res.error || "Could not adopt playbook.");
      return;
    }
    toast.success(`Adopted "${pb.title}" into project`);
    await loadRecommendations();
    const matched = GAME_SYSTEMS.find(
      (g) => g.id === pb.id || pb.systems.includes(g.id),
    );
    if (matched && canBuild && !busy && !isSystemInPlace(matched, place)) {
      onAddSystem(matched);
    }
  };

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return GAME_SYSTEMS.filter((sys) => {
      if (category !== "All" && sys.category !== category) return false;
      if (!q) return true;
      return `${sys.title} ${sys.id} ${sys.category} ${sys.summary} ${sys.adds.join(" ")} ${sys.apiTags.join(" ")}`
        .toLowerCase()
        .includes(q);
    });
  }, [category, query]);

  const installedCount = useMemo(
    () => GAME_SYSTEMS.filter((s) => isSystemInPlace(s, place)).length,
    [place],
  );

  return (
    <section
      aria-label={`${GAME_SYSTEMS.length} Game Systems Library`}
      className="rounded-card border border-hairline bg-surface"
    >
      <Expandable
        expandDirection="vertical"
        expandBehavior="push"
        expanded={expanded}
        onToggle={() => setExpanded((v) => !v)}
      >
        {({ isExpanded }) => (
          <>
            <div className="flex flex-wrap items-center justify-between gap-2 bg-board/55 px-3.5 py-2.5">
              <div className="flex min-w-0 flex-wrap items-center gap-2">
                <Layers className="size-4 text-icon" strokeWidth={1.5} aria-hidden />
                <h3 className="text-ui font-medium text-ink">Game Systems Library</h3>
                <Pill className="bg-tag-sky-bg px-2 py-0.5 text-xs tabular-nums text-tag-sky-fg">
                  {GAME_SYSTEMS.length} Game Systems
                </Pill>
                {installedCount > 0 && (
                  <Pill className="bg-pill-active-bg px-2 py-0.5 text-xs tabular-nums text-pill-active-fg">
                    {installedCount} in place
                  </Pill>
                )}
              </div>

              <ExpandableTrigger
                aria-label={isExpanded ? `Hide ${GAME_SYSTEMS.length} Game Systems Library` : `Browse all ${GAME_SYSTEMS.length} Game Systems`}
                className="inline-flex min-h-11 items-center gap-1.5 rounded-lg border border-hairline bg-surface px-3 text-xs font-medium text-ink transition-[color,background-color,border-color] duration-(--dur-press) ease-(--ease-house) hover:bg-board focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus md:min-h-8"
              >
                <span>{isExpanded ? "Hide library" : `Browse ${GAME_SYSTEMS.length} systems`}</span>
                <ChevronDown
                  className={`size-3.5 transition-transform duration-(--dur-swap) ease-(--ease-house) ${isExpanded ? "rotate-180" : ""}`}
                  strokeWidth={1.5}
                  aria-hidden
                />
              </ExpandableTrigger>
            </div>

            <ExpandableContent preset="fade">
              <div className="flex flex-col gap-3 border-t border-hairline p-4">
                {recommended.length > 0 && (
                  <section aria-label="Recommended Game Systems" className="flex flex-col gap-2 rounded-sm border border-hairline bg-board/40 p-3">
                    <div className="flex items-center gap-1.5">
                      <BookOpen className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
                      <h4 className="text-xs font-medium text-ink">Recommended Game Systems</h4>
                    </div>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                      {recommended.map((rec) => {
                        const pb = rec.playbook;
                        return (
                          <div
                            key={pb.id}
                            className="flex flex-col justify-between gap-2 rounded-sm border border-hairline bg-surface p-2.5"
                          >
                            <div className="flex flex-col gap-1">
                              <div className="flex flex-wrap items-center justify-between gap-1">
                                <span className="text-xs font-medium text-ink">{pb.title}</span>
                                <Badge variant="outline" className="px-1.5 py-0 text-xs text-ink-2">
                                  {pb.category}
                                </Badge>
                              </div>
                              <div className="flex flex-wrap items-center gap-1">
                                <Pill className="bg-pill-active-bg px-1.5 py-0 text-xs text-pill-active-fg">
                                  {STAGE_LABEL[pb.lifecycle_stage || "studio_verified"] || "Studio verified"}
                                </Pill>
                                {pb.build_pattern && (
                                  <Badge variant="outline" className="px-1.5 py-0 text-xs text-ink-2">
                                    {PATTERN_LABEL[pb.build_pattern] || pb.build_pattern}
                                  </Badge>
                                )}
                              </div>
                              <p className="line-clamp-2 text-xs text-ink-2">{pb.summary}</p>
                              {rec.match_reasons[0] && (
                                <span className="text-xs text-ink-3">{rec.match_reasons[0]}</span>
                              )}
                            </div>
                            <Button
                              variant="outline"
                              size="xs"
                              disabled={playbookBusyId === `adopt:${pb.id}`}
                              onClick={() => void adoptRecommendation(rec)}
                              className="w-full justify-center max-md:min-h-11"
                            >
                              <Plus className="size-3" strokeWidth={1.5} aria-hidden />
                              <span>{playbookBusyId === `adopt:${pb.id}` ? "Adopting…" : "Adopt playbook"}</span>
                            </Button>
                          </div>
                        );
                      })}
                    </div>
                  </section>
                )}

                <div className="flex flex-col gap-2.5 sm:flex-row sm:items-center sm:justify-between">
                  <div className="flex flex-wrap items-center gap-1.5" aria-label="Filter systems by category">
                    {(["All", ...SYSTEM_CATEGORIES] as const).map((cat) => {
                      const active = category === cat;
                      const count =
                        cat === "All"
                          ? GAME_SYSTEMS.length
                          : GAME_SYSTEMS.filter((s) => s.category === cat).length;
                      return (
                        <Button
                          key={cat}
                          variant={active ? "default" : "outline"}
                          size="xs"
                          aria-pressed={active}
                          onClick={() => setCategory(cat)}
                          className="max-md:min-h-11"
                        >
                          <span>{cat}</span>
                          <span className={`font-mono text-xs tabular-nums ${active ? "text-blue-fg" : "text-ink-2"}`}>
                            {count}
                          </span>
                        </Button>
                      );
                    })}
                  </div>

                  <InputGroup className="w-full bg-board/50 sm:w-56">
                    <InputGroupAddon align="inline-start" className="ps-2.5">
                      <Search className="size-3.5 text-icon" strokeWidth={1.5} aria-hidden />
                    </InputGroupAddon>
                    <InputGroupInput
                      type="search"
                      value={query}
                      onChange={(e) => setQuery(e.target.value)}
                      aria-label={`Search ${GAME_SYSTEMS.length} game systems`}
                      placeholder="Search systems…"
                      className="[&_input]:max-md:!min-h-11 [&_input]:md:!h-8"
                    />
                    {query && (
                      <InputGroupAddon align="inline-end" className="has-[>button]:me-0 pe-1">
                        <Button
                          variant="ghost"
                          size="icon-xs"
                          onClick={() => setQuery("")}
                          aria-label="Clear systems search"
                          className="max-md:size-11"
                        >
                          <X className="size-3.5" strokeWidth={1.5} aria-hidden />
                        </Button>
                      </InputGroupAddon>
                    )}
                  </InputGroup>
                </div>

                {filtered.length === 0 ? (
                  <p className="rounded-sm border border-hairline bg-board p-3 text-sm text-ink-2">
                    No Roblox game systems match &ldquo;{query}&rdquo;.
                  </p>
                ) : (
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                    {filtered.map((sys) => {
                      const active = isSystemInPlace(sys, place);
                      const isBuilding = buildingTitle === sys.title;
                      return (
                        <div
                          key={sys.id}
                          className="flex flex-col justify-between gap-2.5 rounded-sm border border-hairline bg-board/40 p-3"
                        >
                          <div className="flex flex-col gap-1.5">
                            <div className="flex flex-wrap items-center justify-between gap-1.5">
                              <Badge className={`border-transparent px-2 py-0.5 text-xs font-medium ${CATEGORY_TAG_CLS[sys.category]}`}>
                                {sys.category}
                              </Badge>
                              <code className="rounded-chip bg-surface px-1.5 py-0.5 font-mono text-xs text-ink-2">
                                {sys.id}
                              </code>
                            </div>
                            <h4 className="text-sm font-medium text-ink">{sys.title}</h4>
                            <p className="text-xs leading-relaxed text-ink-2">{sys.summary}</p>
                            <div className="flex flex-wrap gap-1 pt-0.5">
                              {sys.adds.map((a) => (
                                <Pill key={a} className="bg-surface px-1.5 py-0 text-xs text-ink-2">
                                  {a}
                                </Pill>
                              ))}
                            </div>
                          </div>

                          <div className="border-t border-hairline pt-2">
                            {active ? (
                              <div className="flex flex-wrap items-center justify-between gap-1.5">
                                <div className="inline-flex min-h-8 items-center gap-1.5 rounded-md bg-pill-active-bg px-2.5 py-1 text-xs font-medium text-pill-active-fg">
                                  <Check className="size-3.5" strokeWidth={2} aria-hidden />
                                  <span>In your game</span>
                                </div>
                                <Button
                                  variant="outline"
                                  size="xs"
                                  disabled={playbookBusyId === `share:${sys.id}`}
                                  onClick={() => void shareAsPlaybook(sys)}
                                  aria-label={`Share ${sys.title} as Playbook`}
                                  className="bg-surface max-md:min-h-11"
                                >
                                  <Share2 className="size-3" strokeWidth={1.5} aria-hidden />
                                  <span>{playbookBusyId === `share:${sys.id}` ? "Sharing…" : "Share as Playbook"}</span>
                                </Button>
                              </div>
                            ) : (
                              <Button
                                variant="outline"
                                size="xs"
                                loading={isBuilding}
                                disabled={!canBuild || busy}
                                onClick={() => onAddSystem(sys)}
                                aria-label={`Add ${sys.title} to game`}
                                className="w-full justify-center bg-surface max-md:min-h-11"
                              >
                                <Plus className="size-3.5" strokeWidth={1.5} aria-hidden />
                                Add to game
                              </Button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>
            </ExpandableContent>
          </>
        )}
      </Expandable>
    </section>
  );
}
