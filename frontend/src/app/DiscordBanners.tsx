import { useState } from "react";
import { call } from "./ship/api";

// In the order the server's cards use them (CARDS in src/discord.rs).
const BANNERS = [["rules", "RULES"], ["faq", "HELP"], ["codes", "CODES"], ["links", "PLAY"], ["scam-awareness", "STAY SAFE"],
  ["dont-type-here", "DO NOT TYPE"], ["open-a-ticket", "TICKETS"], ["roles", "ROLES"]] as const;

// Game art cropped wide, darkened on the left, with the channel's name on it. 900x300 keeps the request under 1 MB.
const banner = async (file: File, title: string) => {
  const img = await createImageBitmap(file);
  const c = document.createElement("canvas");
  [c.width, c.height] = [900, 300];
  const g = c.getContext("2d")!;
  const scale = Math.max(c.width / img.width, c.height / img.height);
  // A little above centre, where faces usually are.
  g.drawImage(img, (c.width - img.width * scale) / 2, (c.height - img.height * scale) * 0.35, img.width * scale, img.height * scale);
  const shade = g.createLinearGradient(0, 0, c.width, 0);
  shade.addColorStop(0, "rgba(8,8,14,0.92)");
  shade.addColorStop(0.65, "rgba(8,8,14,0)");
  g.fillStyle = shade;
  g.fillRect(0, 0, c.width, c.height);
  await document.fonts.load("italic 800 68px Geist");
  g.font = "italic 800 68px Geist, sans-serif";
  g.fillStyle = "#fff";
  g.textBaseline = "middle";
  g.fillText(title, 44, 150, 560);
  g.fillStyle = "#ff4d6d";
  g.fillRect(46, 198, 110, 8);
  return c.toDataURL("image/png");
};

export function DiscordBanners() {
  const [note, setNote] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-1">
      <label className="flex flex-col gap-1 text-sm text-ink-2">
        Banners from your game art (pick one picture or several)
        <input type="file" accept="image/*" multiple className="text-sm max-md:min-h-11" onChange={async (e) => {
          const files = Array.from(e.target.files ?? []);
          if (!files.length) return;
          try {
            for (const [i, [name, title]] of BANNERS.entries()) {
              setNote(`Making banner ${i + 1} of ${BANNERS.length}…`);
              const r = await call("/api/discord/art", { target: `banner:${name}`, path: await banner(files[i % files.length], title) });
              if (!r.ok) return setNote(r.error ?? "That did not work.");
            }
            setNote("Your channels have their new banners.");
          } catch { setNote("That file is not a picture I can read."); }
        }} />
      </label>
      {note ? <p className="text-sm text-ink-2" role="status">{note}</p> : null}
    </div>
  );
}
