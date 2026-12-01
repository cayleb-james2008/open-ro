import { useEffect, useRef, useState } from "react";
import * as Popover from "@radix-ui/react-popover";
import { Check, ChevronDown, FolderCog, FolderKanban } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  MorphingDialog,
  MorphingDialogClose,
  MorphingDialogContainer,
  MorphingDialogContent,
  MorphingDialogDescription,
  MorphingDialogTitle,
} from "@/components/ui/morphing-dialog";
import { Pill } from "@/components/kibo-ui/pill";
import { open as dialogSpring } from "@/motion";
import { ProjectsRail } from "../ship/ProjectsRail";
import type { Ship } from "../ship/useShip";

/**
 * Compact project picker for the Chats pane. Keeps project switching, creation,
 * and folder opening reachable without a dedicated Projects tab in the shell.
 */
export function ProjectSwitcher({
  ship,
  studioOk,
  manageOpen,
  onManageOpenChange,
  onOpenTwoWaySync,
}: {
  ship: Ship;
  studioOk: boolean;
  manageOpen: boolean;
  onManageOpenChange: (open: boolean) => void;
  onOpenTwoWaySync?: () => void;
}) {
  const [pickerOpen, setPickerOpen] = useState(false);
  const previousActiveId = useRef<string | null>(ship.active?.id ?? null);

  // A newly created/opened project should hand the user back to the pane.
  useEffect(() => {
    const id = ship.active?.id ?? null;
    if (id && !previousActiveId.current && manageOpen) onManageOpenChange(false);
    previousActiveId.current = id;
  }, [ship.active?.id, manageOpen, onManageOpenChange]);

  const rawName = ship.active?.name || "No project open";
  const shownName = rawName.length > 20 ? `${rawName.slice(0, 19).trimEnd()}…` : rawName;

  return (
    <>
      <div
        className="flex min-w-0 flex-nowrap items-center gap-1.5"
        data-project-switcher
      >
        <span className="sr-only">Project</span>
        <Popover.Root open={pickerOpen} onOpenChange={setPickerOpen}>
          <Popover.Trigger asChild>
            <Button
              variant="outline"
              size="xs"
              aria-label="Switch project"
              title={rawName}
              className="h-8 min-w-0 flex-1 justify-start gap-1.5 overflow-hidden bg-surface px-2.5 text-left text-sm max-md:min-h-11"
            >
              <FolderKanban className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
              <span className="min-w-0 flex-1 truncate whitespace-nowrap text-left">
                {shownName}
              </span>
              <ChevronDown className="size-3.5 shrink-0 text-icon" strokeWidth={1.5} aria-hidden />
            </Button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content
              align="start"
              sideOffset={6}
              className="z-50 flex w-[300px] max-w-[calc(100vw-24px)] flex-col gap-1.5 rounded-card border border-hairline bg-surface p-2 text-ink shadow-lift"
            >
              <p className="px-1 text-sm font-medium text-ink">Projects</p>
              <ul className="flex max-h-[240px] flex-col gap-1 overflow-y-auto" aria-label="Your projects">
                {ship.loaded && ship.projects.length === 0 && (
                  <li className="px-1 py-1 text-sm text-ink-2">No projects yet.</li>
                )}
                {ship.projects.map((project) => {
                  const current = project.id === ship.active?.id;
                  return (
                    <li key={project.id}>
                      <Button
                        variant="ghost"
                        size="sm"
                        aria-current={current ? "true" : undefined}
                        onClick={() => {
                          setPickerOpen(false);
                          if (!current) void ship.openProject(project.path);
                        }}
                        className="h-auto min-h-11 w-full flex-col items-start gap-0.5 rounded-card px-2 py-1.5 text-left hover:bg-board"
                      >
                        <span className="flex w-full min-w-0 items-center justify-between gap-2">
                          <span className="truncate text-sm font-medium text-ink">{project.name}</span>
                          {current && <Check className="size-4 shrink-0 text-ink" strokeWidth={1.5} aria-hidden />}
                        </span>
                        <span className="w-full truncate font-mono text-xs text-ink-2">{project.path}</span>
                      </Button>
                    </li>
                  );
                })}
              </ul>
              {ship.active && (
                <Pill className="self-start bg-board px-2 py-0.5 text-xs text-ink-2">
                  {ship.active.universeId ? "Linked to Roblox" : "Not linked yet"}
                </Pill>
              )}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => {
                  setPickerOpen(false);
                  onManageOpenChange(true);
                }}
                className="min-h-11 justify-start text-sm"
              >
                New or open project…
              </Button>
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
        <Button
          variant="ghost"
          size="icon-xs"
          aria-label="Manage projects"
          title="Manage projects"
          onClick={() => onManageOpenChange(true)}
          className="size-8 shrink-0 text-ink-2 hover:text-ink max-md:size-11"
        >
          <FolderCog className="size-3.5" strokeWidth={1.5} aria-hidden />
        </Button>
      </div>

      <MorphingDialog transition={dialogSpring} open={manageOpen} onOpenChange={onManageOpenChange}>
        <MorphingDialogContainer>
          <MorphingDialogContent
            data-projects-dialog
            className="relative mx-3 flex max-h-[86dvh] w-full max-w-[560px] flex-col gap-3 overflow-hidden rounded-dialog border border-hairline bg-surface p-4 text-ink shadow-lift sm:p-5"
          >
            <div className="flex flex-none items-start justify-between gap-3">
              <div className="min-w-0">
                <MorphingDialogTitle className="font-heading text-title font-semibold">Projects</MorphingDialogTitle>
                <MorphingDialogDescription className="mt-1 text-sm text-ink-2">
                  Switch projects, or create one and open its Rojo folder.
                </MorphingDialogDescription>
              </div>
              <MorphingDialogClose
                aria-label="Close projects"
                className="static inline-flex min-h-11 shrink-0 items-center rounded-lg border border-hairline bg-surface px-3 text-sm font-medium text-ink outline-none hover:bg-board focus-visible:ring-2 focus-visible:ring-focus"
              >
                Close
              </MorphingDialogClose>
            </div>
            <div className="min-h-0 flex-1 overflow-y-auto pr-0.5">
              <ProjectsRail
                ship={ship}
                studioOk={studioOk}
                onOpenTwoWaySync={() => {
                  onManageOpenChange(false);
                  onOpenTwoWaySync?.();
                }}
              />
            </div>
          </MorphingDialogContent>
        </MorphingDialogContainer>
      </MorphingDialog>
    </>
  );
}
