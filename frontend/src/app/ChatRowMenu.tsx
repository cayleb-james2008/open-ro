import { useState, type ReactNode } from "react";
import * as Popover from "@radix-ui/react-popover";
import { Archive, ArchiveRestore, MailOpen, MailCheck, MoreHorizontal, Pencil, Pin, PinOff, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Chat } from "./data";

export type ChatAction = "pin" | "unpin" | "archive" | "unarchive" | "read" | "unread" | "rename" | "delete";

const itemCls =
  "flex min-h-9 w-full items-center gap-2.5 rounded-lg px-2.5 text-left text-[15px] text-ink outline-none hover:bg-board focus-visible:ring-2 focus-visible:ring-focus max-md:min-h-11";

function Item({ icon, children, onClick, danger }: { icon: ReactNode; children: ReactNode; onClick: () => void; danger?: boolean }) {
  return (
    <button type="button" onClick={onClick} className={`${itemCls} ${danger ? "text-red-600 dark:text-red-400" : ""}`}>
      <span className="text-icon [&>svg]:size-[18px]" aria-hidden>{icon}</span>
      {children}
    </button>
  );
}

/** The "…" button on a chat row: pin, rename, unread, archive, notifications, delete. */
export function ChatRowMenu({
  chat,
  onAction,
}: {
  chat: Chat;
  onAction: (action: ChatAction, title?: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [mode, setMode] = useState<"menu" | "rename" | "delete">("menu");
  const [title, setTitle] = useState(chat.title);
  const run = (a: ChatAction, t?: string) => {
    setOpen(false);
    onAction(a, t);
  };
  return (
    <Popover.Root
      open={open}
      onOpenChange={(v) => {
        setOpen(v);
        if (v) {
          setMode("menu");
          setTitle(chat.title);
        }
      }}
    >
      <Popover.Trigger asChild>
        <button
          type="button"
          aria-label={`Options for ${chat.title}`}
          className="absolute right-1 top-1/2 z-20 flex size-8 -translate-y-1/2 items-center justify-center rounded-lg bg-board/90 text-ink-2 opacity-0 outline-none transition-opacity hover:text-ink focus-visible:opacity-100 focus-visible:ring-2 focus-visible:ring-focus group-hover/row:opacity-100 data-[state=open]:opacity-100 max-md:size-11 max-md:opacity-100 max-md:bg-transparent"
        >
          <MoreHorizontal className="size-[18px]" strokeWidth={1.75} aria-hidden />
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={4}
          className="z-50 w-[230px] max-w-[calc(100vw-24px)] rounded-card border border-hairline bg-surface p-1.5 text-ink shadow-lift"
        >
          {mode === "menu" && (
            <div className="flex flex-col">
              <Item icon={chat.pinned ? <PinOff /> : <Pin />} onClick={() => run(chat.pinned ? "unpin" : "pin")}>
                {chat.pinned ? "Unpin" : "Pin to top"}
              </Item>
              <Item icon={<Pencil />} onClick={() => setMode("rename")}>Rename</Item>
              <Item icon={chat.unread ? <MailCheck /> : <MailOpen />} onClick={() => run(chat.unread ? "read" : "unread")}>
                {chat.unread ? "Mark as read" : "Mark as unread"}
              </Item>
              <Item icon={chat.archived ? <ArchiveRestore /> : <Archive />} onClick={() => run(chat.archived ? "unarchive" : "archive")}>
                {chat.archived ? "Move back to chats" : "Archive"}
              </Item>
              <div className="my-1 h-px bg-hairline" role="separator" />
              <Item icon={<Trash2 />} danger onClick={() => setMode("delete")}>Delete…</Item>
            </div>
          )}
          {mode === "rename" && (
            <form
              className="flex flex-col gap-2 p-1"
              onSubmit={(e) => {
                e.preventDefault();
                if (title.trim()) run("rename", title.trim());
              }}
            >
              <label htmlFor={`rename-${chat.id}`} className="text-[15px] font-medium">Rename chat</label>
              <input
                id={`rename-${chat.id}`}
                autoFocus
                value={title}
                maxLength={80}
                onChange={(e) => setTitle(e.target.value)}
                className="h-9 rounded-lg border border-hairline bg-surface px-2.5 text-[15px] outline-none focus-visible:ring-2 focus-visible:ring-focus max-md:h-11"
              />
              <div className="flex justify-end gap-1.5">
                <Button type="button" variant="ghost" size="sm" onClick={() => setMode("menu")} className="max-md:min-h-11">Cancel</Button>
                <Button type="submit" size="sm" disabled={!title.trim()} className="max-md:min-h-11">Save</Button>
              </div>
            </form>
          )}
          {mode === "delete" && (
            <div className="flex flex-col gap-2 p-1" role="alertdialog" aria-label="Delete chat">
              <p className="text-[15px] leading-[22px]">Delete this chat for good? Archive keeps it out of the way instead.</p>
              <div className="flex justify-end gap-1.5">
                <Button type="button" variant="ghost" size="sm" autoFocus onClick={() => setMode("menu")} className="max-md:min-h-11">Cancel</Button>
                <Button type="button" variant="outline" size="sm" onClick={() => run("delete")} className="border-red-600 text-red-600 max-md:min-h-11 dark:border-red-400 dark:text-red-400">Delete</Button>
              </div>
            </div>
          )}
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
